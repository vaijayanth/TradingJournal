"""Standalone call-sale income study (user, 2026-12-05: 'yes, test for 1 lot and 2 lots'). Information only: nothing here changes a rule, signal or order.

Signal (the live V2 entry for a call sale, `v2.ha_rule`): the Heikin-Ashi candle flips to RED (previous HA candle green) and the flip candle is clean (upper wick <= 5% of its HA range),
read at the close, sold at the next open. One open trade per stock. Stock price >= Rs50 (AZ rule). Filter variants: every clean red flip, or only flips with the HA close BELOW its 21 EMA (the 'full size' flips).
Structures with the LIVE exit rules of each: naked 0.10-delta call (70% decay target, 3x stop on the day's high, gap fills at the open) and a call spread 0.10 short / 0.05 long (no stop; the live spread alerts:
exit both legs when the SHORT leg's premium is at 40% of the sold price or less (60% earned) or at 2x or more (2x loss, checked on the day's high)). Expiry 21 sessions, settled at intrinsic on the close.
Lots: 1 and 2 per signal. 'One lot' = today's lot quantity x today's price (constant rupee contract value per stock, so old years carry the same exposure as today; qty = contract value / price on the day).
Margin (not exchange-exact): naked = 20% of contract value per lot, spread = width x quantity; new trades are skipped when open margin would pass 70% of Rs30L (random order among the day's signals).
Costs: 0.04% of spot per round trip for a naked call, 0.06% for a spread (the earlier option studies used 0.04% a trade); a x2 sensitivity is run. Black-Scholes proxy, sigma = max(30d realised x 1.15, 22%) held constant per trade (real vol rises on a rally, so real stops fire earlier), r 6.5%, no dividends. No interest on idle capital.
Universe: today's Nifty F&O list (survivorship). Run: python swing-backtest/ha_call_income_study.py --data /tmp/claude-0/bt/checkpoints
"""
import argparse
import json
import random
import warnings
from math import erf, exp, log, sqrt
from pathlib import Path
from statistics import NormalDist

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
R, COST, EXPIRY, CAPITAL, MARGIN_CAP = 0.065, 0.0004, 21, 3_000_000, 0.70
TARGET_NAKED, COSTX = 0.30, 1.0      # naked target = 30% of the sold price (70% decay, live); COSTX scales the round-trip cost (sensitivity)
ND = NormalDist()
cdf = lambda x: 0.5 * (1 + erf(x / sqrt(2)))


def bs_call(S, K, T, s):
    if T <= 0:
        return max(S - K, 0.0)
    d1 = (log(S / K) + (R + s * s / 2) * T) / (s * sqrt(T))
    return S * cdf(d1) - K * exp(-R * T) * cdf(d1 - s * sqrt(T))


def k_delta(S, T, s, delta):
    return S * exp(-ND.inv_cdf(delta) * s * sqrt(T) + (R + s * s / 2) * T)


def build(df):
    o, h, l, c = (df[k].to_numpy(float) for k in ("Open", "High", "Low", "Close"))
    n = len(c)
    hc = (o + h + l + c) / 4
    ho = np.empty(n)
    ho[0] = (o[0] + c[0]) / 2
    for i in range(1, n):
        ho[i] = (ho[i - 1] + hc[i - 1]) / 2
    hh = np.maximum(h, np.maximum(ho, hc))
    hl = np.minimum(l, np.minimum(ho, hc))
    ema = pd.Series(hc).ewm(span=21, adjust=False).mean().to_numpy()
    red = hc < ho
    green = hc > ho
    rng = hh - hl
    clean = (rng > 0) & ((hh - ho) <= 0.05 * rng + 1e-9)
    sig = np.zeros(n, bool)
    sig[1:] = red[1:] & green[:-1] & clean[1:]
    sig_full = sig & (hc < ema)
    vol = np.maximum(pd.Series(np.log(c)).diff().rolling(30).std().to_numpy() * sqrt(252) * 1.15, 0.22)
    vol = np.where(np.isnan(vol), 0.30, vol)
    return dict(o=o, h=h, c=c, sig=sig, sig_full=sig_full, vol=vol)


def load(data_dir, t0):
    uni = json.loads((ROOT / "zerodha-live/data/fno_universe.json").read_text())["symbols"]
    ex = set(json.loads((ROOT / "zerodha-live/data/excluded_symbols.json").read_text())["symbols"])
    nfo = json.loads((ROOT / "zerodha-live/data/nfo_options.json").read_text())["symbols"]
    man = pd.read_csv(data_dir / "manifest.csv")
    valid = set(man[man["status"] == "VALIDATED"]["symbol"])
    raw, lot = {}, {}
    for s in uni:
        if s in ex or (s + ".NS") not in valid or s not in nfo:
            continue
        lots = nfo[s].get("lot") or {}
        if not lots:
            continue
        p = data_dir / "raw" / f"{s.replace('.', '_')}_NS.parquet"
        if not p.exists():
            continue
        df = pd.read_parquet(p)
        df.index = pd.to_datetime(df.index).tz_localize(None)
        df = df.sort_index()
        df = df[~df.index.duplicated()].dropna(subset=["Close", "Open", "High"])
        if len(df) < 120:
            continue
        raw[s] = df
        lot[s] = float(sorted(lots.items())[0][1])
    idx = pd.DatetimeIndex(sorted({d for df in raw.values() for d in df.index if d >= t0}))
    n = len(idx)
    A, cv = {}, {}
    for s, df in raw.items():
        b = build(df)
        pos = idx.get_indexer(df.index)
        ok = pos >= 0
        out = {}
        for k, fill in (("o", np.nan), ("h", np.nan), ("c", np.nan), ("vol", 0.3)):
            a = np.full(n, fill)
            a[pos[ok]] = b[k][ok]
            out[k] = a
        for k in ("sig", "sig_full"):
            a = np.zeros(n, bool)
            a[pos[ok]] = b[k][ok]
            out[k] = a
        out["cf"] = pd.Series(out["c"]).ffill().to_numpy()
        A[s] = out
        cv[s] = lot[s] * float(df["Close"].iloc[-1])      # today's contract value of one lot
    return idx, A, cv


def run(idx, A, cv, structure, lots, key):
    n = len(idx)
    cands = {}
    for s, a in A.items():
        for i in np.nonzero(a[key])[0]:
            if i + 1 < n and a["c"][i] >= 50:
                cands.setdefault(i + 1, []).append(s)
    pos = {}
    trades, daily = [], np.zeros(n)
    skipped = 0
    margin_peak = 0.0
    conc = np.zeros(n)
    real = 0.0
    eq = np.zeros(n)
    for t in range(n):
        # entries at today's open
        order = sorted(cands.get(t, []), key=lambda s: random.Random(f"{t}|{s}").random())
        for s in order:
            o = A[s]["o"][t]
            if s in pos or np.isnan(o):
                continue
            sg = A[s]["vol"][t - 1]
            T = EXPIRY / 252
            k1 = k_delta(o, T, sg, 0.10)
            q = lots * cv[s] / o
            if structure == "naked":
                k2, short0, long0 = None, bs_call(o, k1, T, sg), 0.0
                margin = 0.20 * lots * cv[s]
            else:
                k2 = k_delta(o, T, sg, 0.05)
                short0, long0 = bs_call(o, k1, T, sg), bs_call(o, k2, T, sg)
                margin = (k2 - k1) * q
            credit = short0 - long0
            if credit <= 0:
                continue
            if sum(p["margin"] for p in pos.values()) + margin > MARGIN_CAP * CAPITAL:
                skipped += 1
                continue
            cost = COST * COSTX * o * q * (1.0 if structure == "naked" else 1.5)   # round trip, charged once at the exit
            pos[s] = dict(k1=k1, k2=k2, sg=sg, exp=t + EXPIRY, q=q, short0=short0, credit=credit, margin=margin, t0=t, o0=o, cost=cost)
        margin_peak = max(margin_peak, sum(p["margin"] for p in pos.values()) / CAPITAL)
        # manage open trades
        for s in list(pos):
            p = pos[s]
            a = A[s]
            if np.isnan(a["c"][t]):
                continue
            T = max((p["exp"] - t) / 252, 0)
            spot_o, spot_h, spot_c = a["o"][t], a["h"][t], a["c"][t]
            ex = None
            sh_o, sh_h, sh_c = (bs_call(x, p["k1"], T, p["sg"]) for x in (spot_o, spot_h, spot_c))
            if structure == "naked":
                trig = 3 * p["short0"]
                if sh_o >= trig:
                    ex = (sh_o, "stop")
                elif sh_h >= trig:
                    ex = (trig, "stop")
                elif sh_c <= TARGET_NAKED * p["short0"]:
                    ex = (sh_c, "target")
                val = ex[0] if ex else None
            else:
                trig = 2 * p["short0"]
                lg = lambda x: bs_call(x, p["k2"], T, p["sg"])
                if sh_o >= trig:
                    ex = (sh_o - lg(spot_o), "2x")
                elif sh_h >= trig:
                    ex = (trig - lg(spot_h), "2x")        # long leg marked at the high (conservative: its value is higher there)
                elif sh_c <= 0.40 * p["short0"]:
                    ex = (sh_c - lg(spot_c), "target")
            if p["exp"] <= t and not ex:
                ex = (max(spot_c - p["k1"], 0) - (max(spot_c - p["k2"], 0) if structure == "spread" else 0), "expiry")
            if ex:
                val, why = ex
                pnl = (p["credit"] - val) * p["q"] - p["cost"]
                real += pnl
                trades.append(dict(sym=s, date=idx[t], pnl=pnl, pct_spot=(p["credit"] - val) / p["o0"] * 100, why=why, days=t - p["t0"], t=t))
                pos.pop(s)
        conc[t] = len(pos)
        # mark to market
        m = 0.0
        for s, p in pos.items():
            S = A[s]["cf"][t]
            T = max((p["exp"] - t) / 252, 0)
            v = bs_call(S, p["k1"], T, p["sg"]) - (bs_call(S, p["k2"], T, p["sg"]) if structure == "spread" else 0.0)
            m += (p["credit"] - v) * p["q"] - p["cost"]
        eq[t] = real + m
    return trades, eq, conc, skipped, margin_peak


def summarise(label, idx, trades, eq, conc, skipped, margin_peak):
    s = pd.Series(eq, index=idx)
    d = pd.DataFrame(trades)
    yrs = (idx[-1] - idx[0]).days / 365.25
    peak = s.cummax()
    dd = (s - peak)
    mth = s.resample("ME").last().diff().fillna(s.resample("ME").last().iloc[0])
    gp, gl = d.loc[d.pnl > 0, "pnl"].sum(), -d.loc[d.pnl < 0, "pnl"].sum()
    yr = {str(y): round((g.iloc[-1] - (s.loc[:g.index[0]].iloc[-2] if len(s.loc[:g.index[0]]) > 1 else 0)) / CAPITAL * 100, 1) for y, g in s.groupby(s.index.year)}
    return {
        "variant": label, "trades": len(d), "per_year": round(len(d) / yrs, 0), "win%": round((d.pnl > 0).mean() * 100, 1),
        "total_pnl_L": round(s.iloc[-1] / 1e5, 1), "avg_yr_pct_of_cap": round(s.iloc[-1] / CAPITAL / yrs * 100, 1),
        "pf": round(gp / gl, 2) if gl else None, "avg_trade_Rs": round(d.pnl.mean()), "worst_trade_Rs": round(d.pnl.min()),
        "worst_trade_pct_cap": round(d.pnl.min() / CAPITAL * 100, 1), "max_dd_Rs_L": round(dd.min() / 1e5, 1), "max_dd_pct_cap": round(dd.min() / CAPITAL * 100, 1),
        "dd_date": str(dd.idxmin().date()), "worst_month_pct_cap": round(mth.min() / CAPITAL * 100, 1), "worst_month": str(mth.idxmin().date())[:7],
        "stop_or_2x%": round(d.why.isin(["stop", "2x"]).mean() * 100, 1), "target%": round((d.why == "target").mean() * 100, 1), "avg_hold_d": round(d.days.mean(), 1),
        "avg_open": round(float(conc.mean()), 1), "max_open": int(conc.max()), "peak_margin%": round(margin_peak * 100, 0), "skipped_margin": skipped,
        "yearly_pct_cap": yr, "capital_L": CAPITAL / 1e5,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--out", default=str(HERE / "results" / "ha_call_income.csv"))
    ap.add_argument("--capital", type=float, default=3_000_000)
    a = ap.parse_args()
    global CAPITAL
    CAPITAL = a.capital
    idx, A, cv = load(Path(a.data), pd.Timestamp("2016-11-07"))
    vals = sorted(cv.values())
    print(f"{len(A)} stocks, {idx[0].date()} to {idx[-1].date()}; one-lot contract value today: median Rs{vals[len(vals)//2]/1e5:.1f}L, min Rs{vals[0]/1e5:.1f}L, max Rs{vals[-1]/1e5:.1f}L", flush=True)
    rows = []
    for key, kname in (("sig", "all clean red flips"), ("sig_full", "full-size flips only (HA below 21 EMA)")):
        for structure in ("naked", "spread"):
            for lots in (1, 2):
                lab = f"{structure} {lots} lot, {kname}"
                tr, eq, conc, sk, mp = run(idx, A, cv, structure, lots, key)
                r = summarise(lab, idx, tr, eq, conc, sk, mp)
                rows.append(r)
                print({k: v for k, v in r.items() if k != "yearly_pct_cap"}, flush=True)
    global TARGET_NAKED, COSTX
    for lab, tn, cx in (("cost x2", 0.30, 2.0), ("60% target (naked), cost x1", 0.40, 1.0), ("60% target, cost x2", 0.40, 2.0)):
        TARGET_NAKED, COSTX = tn, cx
        for structure in ("naked", "spread"):
            tr, eq, conc, sk, mp = run(idx, A, cv, structure, 1, "sig")
            r = summarise(f"SENS {lab}: {structure} 1 lot, all clean red flips", idx, tr, eq, conc, sk, mp)
            rows.append(r)
            print({k: v for k, v in r.items() if k != "yearly_pct_cap"}, flush=True)
    TARGET_NAKED, COSTX = 0.30, 1.0
    pd.DataFrame(rows).to_csv(a.out, index=False)
    print()
    print(pd.DataFrame([{k: v for k, v in r.items() if k != "yearly_pct_cap"} for r in rows]).set_index("variant").T.to_string())
    print()
    for r in rows:
        print(r["variant"], r["yearly_pct_cap"])


if __name__ == "__main__":
    main()
