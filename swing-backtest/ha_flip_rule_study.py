"""HA flip option rule study (user, 2026-12-01: 'i am changing my option strategy ... test first').
Rule under test: a clean Heikin-Ashi flip at support / resistance opens the structure: green flip near the HA support = bull put spread (BPS), red flip near the HA resistance = naked call sale (CS).
Clean flip: previous HA candle the opposite colour, wick on the flip side <= 5% of the HA range (green: lower wick, red: upper wick), body >= 20% of the range (no doji).
Near: the flip candle's close within 3% of the level (support = lowest HA low of the red run that just ended incl. the flip bar; resistance = highest HA high of the green run just ended).
Exits compared on the SAME entries: V1 level stop (a daily close beyond the level) + 60% target + 3x premium backstop + expiry; V2 no level stop (60% target + 3x + expiry, the old exit set);
V3 level stop with a 2% buffer beyond the level + target + 3x; V4 level stop + expiry only (no premium rules).
Entry filters compared with V1/V2: every HA flip, near only, clean only, clean + near (the rule), and an unconditional baseline (one entry every 10 sessions per stock, same structure per side).
Proxy (no option history): Black-Scholes, sigma = max(30d realised vol x 1.15, 22%) constant per trade, r 6.5%, no dividends, 21-session expiry, short strike at 0.10 delta, BPS long put 4% under the short put,
marked daily on the close, costs 0.04% of spot per trade. P&L in % of spot. Information only: nothing here changes a rule, signal or order. Results: RESULTS.md.
Run: python swing-backtest/ha_flip_rule_study.py
"""
import json
import warnings
from math import erf, exp, log, sqrt
from pathlib import Path
from statistics import NormalDist

import numpy as np
import pandas as pd
import yfinance as yf

warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parent.parent
R, T0, COST, N10 = 0.065, 21 / 252, 0.0004, NormalDist().inv_cdf(0.90)
WICK, BODY, NEAR = 0.05, 0.20, 3.0


ndtr = lambda x: 0.5 * (1 + erf(x / sqrt(2)))


def bs(S, K, T, s, call):
    T = max(T, 1e-9)
    d1 = (log(S / K) + (R + s * s / 2) * T) / (s * sqrt(T)); d2 = d1 - s * sqrt(T)
    return S * ndtr(d1) - K * exp(-R * T) * ndtr(d2) if call else K * exp(-R * T) * ndtr(-d2) - S * ndtr(-d1)


def k10(S, T, s, call):
    d1 = -N10 if call else N10
    return S * exp(-d1 * s * sqrt(T) + (R + s * s / 2) * T)


def trade(c, i, side, lvl, vol, variant):
    """Open at the close of bar i, mark each close; returns P&L in % of spot and the exit reason."""
    n = len(c); S0 = c[i]; s = vol[i]
    call = side == "CS"
    ks = k10(S0, T0, s, call)
    kl = None if call else ks * 0.96
    short0 = float(bs(S0, ks, T0, s, call)); long0 = 0.0 if call else float(bs(S0, kl, T0, s, False))
    credit = short0 - long0
    if credit <= 0:
        return None
    end = min(i + 21, n - 1)
    buf = 0.02 if variant == "V3" else 0.0
    for t in range(i + 1, end + 1):
        T = max((i + 21 - t) / 252, 0.0)
        sh = float(bs(c[t], ks, T, s, call)); lg = 0.0 if call else float(bs(c[t], kl, T, s, False))
        pnl = (credit - (sh - lg)) / S0 - COST
        lvl_hit = (side == "BPS" and c[t] < lvl * (1 - buf)) or (side == "CS" and c[t] > lvl * (1 + buf))
        if variant in ("V1", "V3", "V4") and lvl_hit:
            return pnl, "level"
        if variant != "V4":
            if sh >= 3 * short0:
                return pnl, "3x"
            if sh <= 0.4 * short0:
                return pnl, "target"
        if t == end and (i + 21) <= n - 1:
            return pnl, "expiry"
    # data ended before expiry: mark at the last bar
    t = n - 1; T = max((i + 21 - t) / 252, 0.0)
    sh = float(bs(c[t], ks, T, s, call)); lg = 0.0 if call else float(bs(c[t], kl, T, s, False))
    return (credit - (sh - lg)) / S0 - COST, "open"


def summ(rows):
    if not rows:
        return None
    p = np.array([r[0] for r in rows]); why = [r[1] for r in rows]
    gains, losses = p[p > 0].sum(), -p[p < 0].sum()
    return dict(n=len(p), mean=p.mean(), median=np.median(p), win=(p > 0).mean() * 100, pf=(gains / losses) if losses > 0 else float("inf"),
                p1=np.percentile(p, 1), worst=p.min(), lvl=why.count("level") / len(p) * 100, x3=why.count("3x") / len(p) * 100, tgt=why.count("target") / len(p) * 100)


def main():
    u = json.load(open(ROOT / "zerodha-live/data/fno_universe.json"))
    syms = u["symbols"] if isinstance(u["symbols"], list) else list(u["symbols"])
    syms = [s for s in syms if s not in ("NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCPNIFTY", "NIFTYNXT50")]
    sets = {}
    for i0 in range(0, len(syms), 40):
        ch = syms[i0:i0 + 40]
        df = yf.download([s + ".NS" for s in ch], period="3y", interval="1d", auto_adjust=False, progress=False, group_by="ticker", threads=False)
        for s in ch:
            try:
                x = df[s + ".NS"].dropna(subset=["Close"])
            except Exception:
                continue
            if len(x) < 300:
                continue
            op, hi, lo, cl = (x[k].astype(float).values for k in ("Open", "High", "Low", "Close")); n = len(cl)
            hc = (op + hi + lo + cl) / 4; ho = np.empty(n); ho[0] = (op[0] + cl[0]) / 2
            for i in range(1, n):
                ho[i] = (ho[i - 1] + hc[i - 1]) / 2
            col = np.where(hc > ho, 1, -1); hh = np.maximum(hi, np.maximum(ho, hc)); ll = np.minimum(lo, np.minimum(ho, hc))
            vol = np.maximum(pd.Series(np.log(cl)).diff().rolling(30).std().values * sqrt(252) * 1.15, 0.22)
            for i in range(60, n - 1):
                if np.isnan(vol[i]):
                    continue
                flip = col[i] != col[i - 1]
                if flip:
                    j = i - 1
                    while j - 1 >= 0 and col[j - 1] == col[i - 1]:
                        j -= 1
                    rng = hh[i] - ll[i]
                    if rng <= 0:
                        continue
                    body = abs(hc[i] - ho[i])
                    if col[i] == 1:
                        side, wick, lvl, dist = "BPS", (ho[i] - ll[i]) / rng, ll[j:i + 1].min(), (cl[i] / ll[j:i + 1].min() - 1) * 100
                    else:
                        side, wick, lvl, dist = "CS", (hh[i] - ho[i]) / rng, hh[j:i + 1].max(), (hh[j:i + 1].max() / cl[i] - 1) * 100
                    clean, near = wick <= WICK and body / rng >= BODY, dist <= NEAR
                    for name, ok in (("every flip", True), ("near only", near), ("clean only", clean), ("clean+near (rule)", clean and near)):
                        if ok and (name != "every flip" or i % 5 == 0):
                            sets.setdefault((side, name), []).append((cl, i, side, lvl, vol))
                if i % 10 == 0:                                   # unconditional baseline: the level is the last HA extreme of the opposite run
                    k = i
                    while k - 1 >= 0 and col[k - 1] == col[i]:
                        k -= 1
                    for side in ("BPS", "CS"):
                        lv = ll[max(0, i - 10):i + 1].min() if side == "BPS" else hh[max(0, i - 10):i + 1].max()
                        sets.setdefault((side, "baseline (every 10 sessions)"), []).append((cl, i, side, lv, vol))
    out = []
    for (side, name), items in sorted(sets.items()):
        for variant in ("V1", "V2", "V3", "V4"):
            r = summ([t for t in (trade(c, i, sd, lv, vo, variant) for c, i, sd, lv, vo in items) if t])
            if r:
                out.append(dict(side=side, entries=name, exits=variant, **r))
    df = pd.DataFrame(out)
    (ROOT / "swing-backtest/results").mkdir(exist_ok=True)
    df.to_csv(ROOT / "swing-backtest/results/ha_flip_rule_summary.csv", index=False)
    pd.set_option("display.width", 220); pd.set_option("display.max_rows", 200)
    print(df.round(2).to_string(index=False))


if __name__ == "__main__":
    main()
