"""AZ strategy candidate (user, 2026-12-05): Heikin-Ashi x 21 EMA cash swing + call-spread hedge. Information only: nothing here changes a rule, signal or order.

Rules as given:
  Entry   HA close crosses ABOVE its 21-day EMA (read at the close, bought at the next open), no position in the stock.
  Exit    HA close crosses BELOW its 21 EMA AND the position is profitable at that close (sold at the next open). No stop loss.
  Average in   position in loss AND HA close crosses below its 21 EMA: buy 1/10 of the initial entry amount.
  Hedge   position in loss AND HA close below its 21 EMA: sell a 0.2-delta call and buy a 0.1-delta call (call credit spread, quantity = shares held,
          21-session expiry, re-opened at expiry while the condition holds); close both legs when the HA close crosses back above its 21 EMA (or the position is sold).
  Size    Rs20,000 + Rs5,000 for every 100 closed trades (AZ ladder), Rs30L base, F&O universe (zerodha-live/data/fno_universe.json minus exclusions).
Costs: 0.1% slippage each way on shares, 0.04% of spot per option leg trade, 6% on idle cash. Options: Black-Scholes proxy, sigma = max(30d realised x 1.15, 22%), r 6.5%.
Limits: option lots are NOT modelled (the hedge is pro-rata to the share quantity; one real lot is Rs4-15L against a Rs20-25k position), margin is not charged,
the F&O universe is today's list (survivorship), a stock whose data ends is marked at its last price.
Run: python swing-backtest/ha21_user_strategy_study.py --data /tmp/claude-0/bt/checkpoints
"""
import argparse
import json
import warnings
from math import erf, exp, log, sqrt
from pathlib import Path
from statistics import NormalDist

import sys
import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from indicators import compute_supertrend  # noqa: E402
ROOT = HERE.parent
R, SLIP, OPT_COST, EXPIRY = 0.065, 0.001, 0.0004, 21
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
    ema = pd.Series(hc).ewm(span=21, adjust=False).mean().to_numpy()
    up = np.zeros(n, bool)
    dn = np.zeros(n, bool)
    up[1:] = (hc[:-1] <= ema[:-1]) & (hc[1:] > ema[1:])
    dn[1:] = (hc[:-1] >= ema[:-1]) & (hc[1:] < ema[1:])
    below = hc < ema
    green = hc > ho
    red = hc < ho
    vol = np.maximum(pd.Series(np.log(c)).diff().rolling(30).std().to_numpy() * sqrt(252) * 1.15, 0.22)
    vol = np.where(np.isnan(vol), 0.30, vol)
    dirs = compute_supertrend(df["High"].tolist(), df["Low"].tolist(), df["Close"].tolist(), 10, 3.0)[0]
    up_st = np.array([d == "up" for d in dirs])
    flip = np.zeros(n, bool)
    flip[1:] = up_st[1:] & ~up_st[:-1]
    recent = flip.copy()
    recent[1:] |= flip[:-1]
    recent[2:] |= flip[:-2]
    st_entry = recent & up_st          # live AZ: Supertrend flipped green within the last 3 sessions and still green
    st_red = ~up_st
    return dict(st_entry=st_entry, st_red=st_red, o=o, c=c, up=up, dn=dn, below=below, green=green, red=red, vol=vol)


def load(data_dir, t0):
    uni = json.loads((ROOT / "zerodha-live/data/fno_universe.json").read_text())["symbols"]
    ex = set(json.loads((ROOT / "zerodha-live/data/excluded_symbols.json").read_text())["symbols"])
    man = pd.read_csv(data_dir / "manifest.csv")
    valid = set(man[man["status"] == "VALIDATED"]["symbol"])
    syms = [x for x in uni if x not in ex and (x + ".NS") in valid]
    raw = {}
    for s in syms:
        p = data_dir / "raw" / f"{s.replace('.', '_')}_NS.parquet"
        if not p.exists():
            continue
        df = pd.read_parquet(p)
        df.index = pd.to_datetime(df.index).tz_localize(None)
        df = df.sort_index()
        df = df[~df.index.duplicated()].dropna(subset=["Close", "Open"])
        if len(df) < 120:
            continue
        raw[s] = df
    dates = sorted({d for df in raw.values() for d in df.index if d >= t0})
    idx = pd.DatetimeIndex(dates)
    A = {}
    for s, df in raw.items():
        b = build(df)
        pos = idx.get_indexer(df.index)
        ok = pos >= 0
        n = len(idx)
        out = {}
        for k, fill in (("o", np.nan), ("c", np.nan), ("vol", 0.3)):
            a = np.full(n, fill)
            a[pos[ok]] = b[k][ok]
            out[k] = a
        for k in ("up", "dn", "below", "green", "red", "st_entry", "st_red"):
            a = np.zeros(n, bool)
            a[pos[ok]] = b[k][ok]
            out[k] = a
        out["cf"] = pd.Series(out["c"]).ffill().to_numpy()
        A[s] = out
    return idx, A


def run(idx, A, label, avg, hedge, exit_rule, base=20000, step=5000, capital=3_000_000, count="closed", entry_green=False, strat="ha"):
    nT = len(idx)
    cash = float(capital)
    pos, hed = {}, {}
    closed = []
    stats = dict(adds=0, skipped=0, hedge_opens=0, hedge_cash=0.0, max_adds=0)
    eq = np.zeros(nT)
    invested = np.zeros(nT)
    pe, px, pa, ho_, hc_ = set(), set(), set(), set(), set()
    opened = [0]
    size_now = lambda: base + step * ((len(closed) if count == "closed" else opened[0]) // 100)

    def close_hedge(s, t, price):
        nonlocal cash
        h = hed.pop(s)
        T = max((h["exp"] - t) / 252, 0)
        val = bs_call(price, h["k1"], T, h["sg"]) - bs_call(price, h["k2"], T, h["sg"])
        cash -= val * h["q"] + OPT_COST * price * h["q"]
        stats["hedge_cash"] -= val * h["q"] + OPT_COST * price * h["q"]

    for t in range(nT):
        if cash > 0:
            cash *= 1 + 0.06 / 252
        # execute orders from the previous close at today's open
        for s in sorted(px):
            o = A[s]["o"][t]
            if np.isnan(o) or s not in pos:
                px.discard(s)
                continue
            p = pos.pop(s)
            if s in hed:
                close_hedge(s, t, o)
            price = o * (1 - SLIP)
            cash += p["q"] * price
            closed.append(dict(sym=s, pnl=p["q"] * price - p["cost"], pct=(p["q"] * price / p["cost"] - 1) * 100, days=t - p["t0"], adds=p["adds"], date=idx[t]))
            px.discard(s)
        for s in sorted(pe):
            o = A[s]["o"][t]
            if np.isnan(o):
                continue
            pe.discard(s)
            if s in pos:
                continue
            price = o * (1 + SLIP)
            q = max(1, int(size_now() // price))
            if cash < q * price:
                stats["skipped"] += 1
                continue
            cash -= q * price
            pos[s] = dict(q=q, cost=q * price, init=q * price, t0=t, adds=0)
            opened[0] += 1
        for s in sorted(pa):
            o = A[s]["o"][t]
            if np.isnan(o):
                continue
            pa.discard(s)
            if s not in pos:
                continue
            p = pos[s]
            price = o * (1 + SLIP)
            q = max(1, int(p["init"] / 10 // price))
            if cash < q * price:
                stats["skipped"] += 1
                continue
            cash -= q * price
            p["q"] += q
            p["cost"] += q * price
            p["adds"] += 1
            stats["adds"] += 1
            stats["max_adds"] = max(stats["max_adds"], p["adds"])
        for s in sorted(hc_):
            o = A[s]["o"][t]
            if np.isnan(o):
                continue
            hc_.discard(s)
            if s in hed:
                close_hedge(s, t, o)
        for s in sorted(ho_):
            o = A[s]["o"][t]
            if np.isnan(o):
                continue
            ho_.discard(s)
            if s not in pos or s in hed:
                continue
            sg = A[s]["vol"][t - 1] if t > 0 else 0.3
            T = EXPIRY / 252
            k1, k2 = k_delta(o, T, sg, 0.2), k_delta(o, T, sg, 0.1)
            cr = bs_call(o, k1, T, sg) - bs_call(o, k2, T, sg)
            q = pos[s]["q"]
            if cr <= 0:
                continue
            cash += cr * q - OPT_COST * o * q
            stats["hedge_cash"] += cr * q - OPT_COST * o * q
            hed[s] = dict(k1=k1, k2=k2, sg=sg, exp=t + EXPIRY, q=q)
            stats["hedge_opens"] += 1
        # expiries settle at the close
        for s in list(hed):
            h = hed[s]
            if h["exp"] <= t:
                S = A[s]["cf"][t]
                val = max(S - h["k1"], 0) - max(S - h["k2"], 0)
                cash -= val * h["q"]
                stats["hedge_cash"] -= val * h["q"]
                hed.pop(s)
        # signals at the close for tomorrow
        for s, a in A.items():
            c = a["c"][t]
            if np.isnan(c):
                continue
            if s not in pos:
                if (a["st_entry"][t] if strat == "st" else (a["up"][t] and (not entry_green or a["green"][t]))):
                    pe.add(s)
                continue
            p = pos[s]
            val = p["q"] * c
            inloss = val < p["cost"]
            if strat == "st":
                if a["st_red"][t]:
                    px.add(s)
                continue
            if a["dn"][t]:
                if exit_rule == "any" or not inloss:
                    px.add(s)
                elif avg:
                    pa.add(s)
            elif exit_rule == "state" and a["below"][t] and not inloss:
                px.add(s)
            if exit_rule == "any_state" and a["below"][t] and a["red"][t]:
                px.add(s)
            if hedge and s not in px:
                if s in hed:
                    if a["up"][t]:
                        hc_.add(s)
                elif inloss and a["below"][t]:
                    ho_.add(s)
        # equity
        mv = 0.0
        hv = 0.0
        for s, p in pos.items():
            mv += p["q"] * A[s]["cf"][t]
        for s, h in hed.items():
            S = A[s]["cf"][t]
            T = max((h["exp"] - t) / 252, 0)
            hv += (bs_call(S, h["k1"], T, h["sg"]) - bs_call(S, h["k2"], T, h["sg"])) * h["q"]
        eq[t] = cash + mv - hv
        invested[t] = mv
    return summarise(label, idx, eq, invested, pos, A, closed, stats, capital)


def summarise(label, idx, eq, invested, pos, A, closed, stats, capital):
    s = pd.Series(eq, index=idx)
    yrs = (idx[-1] - idx[0]).days / 365.25
    dd = s / s.cummax() - 1
    h2 = s.loc["2022-01-01":]
    y2 = (h2.index[-1] - h2.index[0]).days / 365.25
    cl = pd.DataFrame(closed)
    open_pnl = [(p["q"] * A[sy]["cf"][-1] / p["cost"] - 1) * 100 for sy, p in pos.items()]
    under = [x for x in open_pnl if x < 0]
    inv_pct = invested / np.where(eq > 0, eq, np.nan) * 100
    return {
        "variant": label,
        "cagr%": round(((s.iloc[-1] / capital) ** (1 / yrs) - 1) * 100, 1),
        "max_dd%": round(dd.min() * 100, 1),
        "dd_date": str(dd.idxmin().date()),
        "cagr_2022+": round(((h2.iloc[-1] / h2.iloc[0]) ** (1 / y2) - 1) * 100, 1),
        "dd_2022+": round((h2 / h2.cummax() - 1).min() * 100, 1),
        "end_equity_L": round(s.iloc[-1] / 1e5, 1),
        "closed": len(cl),
        "closed_win%": round((cl["pct"] > 0).mean() * 100, 1) if len(cl) else None,
        "closed_avg%": round(cl["pct"].mean(), 1) if len(cl) else None,
        "avg_hold_d": round(cl["days"].mean(), 0) if len(cl) else None,
        "open_end": len(pos),
        "open_under": len(under),
        "open_avg_pnl%": round(float(np.mean(open_pnl)), 1) if open_pnl else None,
        "open_worst%": round(float(min(open_pnl)), 1) if open_pnl else None,
        "avg_invested%": round(float(np.nanmean(inv_pct)), 1),
        "max_invested%": round(float(np.nanmax(inv_pct)), 1),
        "adds": stats["adds"], "max_adds_one_pos": stats["max_adds"], "skipped_cash": stats["skipped"],
        "hedge_opens": stats["hedge_opens"], "hedge_net_L": round(stats["hedge_cash"] / 1e5, 2),
        "yearly%": {str(y): round((g.iloc[-1] / g.iloc[0] - 1) * 100, 1) for y, g in s.groupby(s.index.year)},
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--out", default=str(HERE / "results" / "ha21_user_strategy.csv"))
    ap.add_argument("--capital", type=float, default=3_000_000)
    ap.add_argument("--base", type=float, default=20000)
    ap.add_argument("--step", type=float, default=5000)
    a = ap.parse_args()
    idx, A = load(Path(a.data), pd.Timestamp("2016-11-07"))
    print(f"{len(A)} stocks, {idx[0].date()} to {idx[-1].date()}", flush=True)
    rows = []
    for lab, avg, hedge, ex, kw in [
        ("A swing only (profit-gated exit, no avg, no hedge)", False, False, "event", {}),
        ("B + averaging", True, False, "event", {}),
        ("C + hedge (no averaging)", False, True, "event", {}),
        ("D FULL: swing + averaging + hedge", True, True, "event", {}),
        ("E full, exit on any state below EMA while profitable", True, True, "state", {}),
        ("F reference: exit on cross-down at any P&L (no avg, no hedge)", False, False, "any", {}),
        ("G harness check: earlier HA21 AZ rule (green entry, exit below EMA and red, count opened)", False, False, "any_state", dict(count="opened", entry_green=True)),
        ("S live AZ Supertrend rule in this harness (count opened)", False, False, "any", dict(count="opened", strat="st")),
        ("S2 same, size ladder counts closed trades", False, False, "any", dict(count="closed", strat="st")),
        ("H = A but size ladder counts opened trades (live AZ rule)", False, False, "event", dict(count="opened")),
    ]:
        r = run(idx, A, lab, avg, hedge, ex, base=a.base, step=a.step, capital=a.capital, **kw)
        rows.append(r)
        print({k: v for k, v in r.items() if k != "yearly%"}, flush=True)
    pd.DataFrame(rows).to_csv(a.out, index=False)
    print()
    print(pd.DataFrame([{**{k: v for k, v in r.items() if k != "yearly%"}} for r in rows]).set_index("variant").T.to_string())
    print()
    for r in rows:
        print(r["variant"], r["yearly%"])


if __name__ == "__main__":
    main()
