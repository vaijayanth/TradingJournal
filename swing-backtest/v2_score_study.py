"""Options Strategy V2 score study (user, 2026-12-02: 'defaults'). Does the V2 signal score predict direction and option P&L, and which exit set works?
Score (sell side, 100 points; the put side mirrors it with lows): flip event 30 (tested at age 0) + location up to 25 (flip level = highest HA high of the green run the flip ended, distance from the close in ATR(14): <=0.5 -> 25, <=1 -> 18, <=2 -> 8)
+ structure up to 25 (double top: two confirmed real-price 3-bar swing highs within 1%, 5-40 bars apart, the latter within 20 bars: 25; lower high: latest swing high >= 0.5% below the previous: 15) + candle quality up to 20 (flip candle with no wick on the flip side <= 5% of the HA range and body >= 30%: 20;
wick <= 20% and body >= 20%: 10; else 0, i.e. doji = 0). Buckets: 0-39, 40-59, 60-79, 80-100. Also the unconditional baseline (every 10th bar).
Proxy (no option history here; the real-NSE harness in options-backtest/ needs its data rebuilt): Black-Scholes, sigma = max(30d realised x 1.15, 22%) constant per trade, r 6.5%, no dividends, open at 31 sessions to expiry (about 45 days), exit at the latest after 16 bars (21 days left),
short strike at 0.12 delta, put side = bull put spread with the long put 4% lower, call side = naked call. Exits compared: X1 level break (close beyond the frozen level + 0.5 ATR, exit the next close) + 60% target + 3x backstop (naked only); X2 level break with no buffer;
X3 no level break; X4 = X3 + spread stop at 2x credit. 60% target = value <= 40% of the credit / short premium. Costs 0.04% of spot per trade. P&L in % of spot. Information only. Results: RESULTS.md.
Run: python swing-backtest/v2_score_study.py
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
R, T0, HOLD, COST, N12 = 0.065, 31 / 252, 16, 0.0004, NormalDist().inv_cdf(0.88)
ndtr = lambda x: 0.5 * (1 + erf(x / sqrt(2)))


def bs(S, K, T, s, call):
    T = max(T, 1e-9)
    d1 = (log(S / K) + (R + s * s / 2) * T) / (s * sqrt(T)); d2 = d1 - s * sqrt(T)
    return S * ndtr(d1) - K * exp(-R * T) * ndtr(d2) if call else K * exp(-R * T) * ndtr(-d2) - S * ndtr(-d1)


def k12(S, T, s, call):
    d1 = -N12 if call else N12
    return S * exp(-d1 * s * sqrt(T) + (R + s * s / 2) * T)


def trade(c, atr, i, side, lvl, vol, variant):
    n = len(c); S0 = c[i]; s = vol[i]; call = side == "CS"
    ks = k12(S0, T0, s, call); kl = None if call else ks * 0.96
    short0 = bs(S0, ks, T0, s, call); long0 = 0.0 if call else bs(S0, kl, T0, s, False)
    credit = short0 - long0
    if credit <= 0 or i + HOLD + 1 >= n:
        return None
    buf = {"X1": 0.5, "X2": 0.0}.get(variant)
    pending = False
    for t in range(i + 1, i + HOLD + 1):
        T = T0 - (t - i) / 252
        sh = bs(c[t], ks, T, s, call); lg = 0.0 if call else bs(c[t], kl, T, s, False)
        pnl = (credit - (sh - lg)) / S0 - COST
        if pending:
            return pnl, "level"
        if buf is not None and ((call and c[t] > lvl + buf * atr[i]) or ((not call) and c[t] < lvl - buf * atr[i])):
            pending = True                                  # broken on this close: exit on the next close
        if call and sh >= 3 * short0:
            return pnl, "3x"
        if variant == "X4" and (not call) and (sh - lg) >= 2 * credit:
            return pnl, "2x"
        if sh <= 0.4 * short0 if call else (sh - lg) <= 0.4 * credit:
            return pnl, "target"
    t = i + HOLD; T = T0 - HOLD / 252
    sh = bs(c[t], ks, T, s, call); lg = 0.0 if call else bs(c[t], kl, T, s, False)
    return (credit - (sh - lg)) / S0 - COST, "time"


def summ(rows):
    if not rows:
        return None
    p = np.array([r[0] for r in rows]); why = [r[1] for r in rows]
    g, l = p[p > 0].sum(), -p[p < 0].sum()
    return dict(n=len(p), mean=p.mean() * 100, win=(p > 0).mean() * 100, pf=g / l if l > 0 else float("inf"), p1=np.percentile(p, 1) * 100,
                lvl=why.count("level") / len(p) * 100, tgt=why.count("target") / len(p) * 100, stp=(why.count("3x") + why.count("2x")) / len(p) * 100)


def main():
    u = json.load(open(ROOT / "zerodha-live/data/fno_universe.json"))
    syms = u["symbols"] if isinstance(u["symbols"], list) else list(u["symbols"])
    syms = [s for s in syms if s not in ("NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCPNIFTY", "NIFTYNXT50")]
    ev = []       # one row per HA flip at age 0: side, score, favour move, items for the option sim
    items = []
    for i0 in range(0, len(syms), 40):
        ch = syms[i0:i0 + 40]
        df = yf.download([s + ".NS" for s in ch], period="4y", interval="1d", auto_adjust=False, progress=False, group_by="ticker", threads=False)
        for s in ch:
            try:
                x = df[s + ".NS"].dropna(subset=["Close"])
            except Exception:
                continue
            if len(x) < 400:
                continue
            op, hi, lo, cl = (x[k].astype(float).values for k in ("Open", "High", "Low", "Close")); n = len(cl)
            hc = (op + hi + lo + cl) / 4; ho = np.empty(n); ho[0] = (op[0] + cl[0]) / 2
            for i in range(1, n):
                ho[i] = (ho[i - 1] + hc[i - 1]) / 2
            col = np.where(hc > ho, 1, -1); hh = np.maximum(hi, np.maximum(ho, hc)); ll = np.minimum(lo, np.minimum(ho, hc))
            pc = np.r_[cl[0], cl[:-1]]; tr = np.maximum(hi - lo, np.maximum(abs(hi - pc), abs(lo - pc)))
            atr = pd.Series(tr).ewm(alpha=1 / 14, adjust=False).mean().values
            vol = np.maximum(pd.Series(np.log(cl)).diff().rolling(30).std().values * sqrt(252) * 1.15, 0.22)
            sma50 = pd.Series(cl).rolling(50).mean().values; sma200 = pd.Series(cl).rolling(200).mean().values
            swh = [i for i in range(3, n - 3) if hi[i] == hi[i - 3:i + 4].max()]
            swl = [i for i in range(3, n - 3) if lo[i] == lo[i - 3:i + 4].min()]
            for f in range(80, n - HOLD - 2):
                if col[f] == col[f - 1] or np.isnan(vol[f]):
                    continue
                j = f - 1
                while j - 1 >= 0 and col[j - 1] == col[f - 1]:
                    j -= 1
                rng = hh[f] - ll[f]
                if rng <= 0:
                    continue
                body = abs(hc[f] - ho[f]) / rng
                if col[f] == -1:                                   # red flip: CS side
                    side, lvl = "CS", hh[j:f + 1].max(); dist = (lvl - cl[f]) / atr[f]; wick = (hh[f] - ho[f]) / rng
                    pv = [k for k in swh if k <= f - 3]; pr = [hi[k] for k in pv]
                    dbl = len(pv) >= 2 and abs(pr[-1] - pr[-2]) / pr[-2] <= 0.01 and 5 <= pv[-1] - pv[-2] <= 40 and f - pv[-1] <= 20
                    lhl = len(pv) >= 2 and pr[-1] <= pr[-2] * 0.995 and pv[-1] - pv[-2] <= 60 and f - pv[-1] <= 20
                else:                                              # green flip: BPS side
                    side, lvl = "BPS", ll[j:f + 1].min(); dist = (cl[f] - lvl) / atr[f]; wick = (ho[f] - ll[f]) / rng
                    pv = [k for k in swl if k <= f - 3]; pr = [lo[k] for k in pv]
                    dbl = len(pv) >= 2 and abs(pr[-1] - pr[-2]) / pr[-2] <= 0.01 and 5 <= pv[-1] - pv[-2] <= 40 and f - pv[-1] <= 20
                    lhl = len(pv) >= 2 and pr[-1] >= pr[-2] * 1.005 and pv[-1] - pv[-2] <= 60 and f - pv[-1] <= 20
                loc = 25 if dist <= 0.5 else 18 if dist <= 1 else 8 if dist <= 2 else 0
                stru = 25 if dbl else 15 if lhl else 0
                cand = 20 if (wick <= 0.05 and body >= 0.30) else 10 if (wick <= 0.20 and body >= 0.20) else 0
                score = 30 + loc + stru + cand
                fav = (cl[f + HOLD] / cl[f] - 1) * (-1 if side == "CS" else 1) * 100
                ev.append(dict(side=side, score=score, fav=fav, loc=loc, stru=stru, cand=cand))
                items.append((cl, atr, f, side, lvl, vol, score, int(cl[f] > sma50[f]) if not np.isnan(sma50[f]) else -1))
            for f in range(80, n - HOLD - 2, 10):                  # unconditional baseline: both sides, level = the last 10-bar HA extreme
                if np.isnan(vol[f]):
                    continue
                for side in ("CS", "BPS"):
                    lv = hh[f - 10:f + 1].max() if side == "CS" else ll[f - 10:f + 1].min()
                    items.append((cl, atr, f, side, lv, vol, -1, int(cl[f] > sma50[f]) if not np.isnan(sma50[f]) else -1))
                    ev.append(dict(side=side, score=-1, fav=(cl[f + HOLD] / cl[f] - 1) * (-1 if side == "CS" else 1) * 100, loc=0, stru=0, cand=0))
    e = pd.DataFrame(ev)
    bucket = lambda sc: "baseline" if sc < 0 else "0-39" if sc < 40 else "40-59" if sc < 60 else "60-79" if sc < 80 else "80-100"
    e["bucket"] = e["score"].map(bucket)
    print("Direction (16-session move in the structure's favour, % of spot)")
    d = e.groupby(["side", "bucket"])["fav"].agg(n="count", mean="mean", median="median", up=lambda v: (v > 0).mean() * 100).round(2)
    print(d.to_string())
    for comp in ("loc", "stru", "cand"):
        print(comp, e[e.score >= 0].groupby(["side", comp])["fav"].agg(["count", "mean"]).round(2).to_dict("index"))
    out = []
    groups = {}
    for it in items:
        groups.setdefault((it[3], bucket(it[6])), []).append(it)
    for (side, b), its in sorted(groups.items()):
        for variant in ("X1", "X2", "X3", "X4"):
            if variant == "X4" and side == "CS":
                continue
            r = summ([t for t in (trade(c, a, f, sd, lv, vo, variant) for c, a, f, sd, lv, vo, sc, tr_ in its) if t])
            if r:
                out.append(dict(side=side, bucket=b, exits=variant, **r))
    res = pd.DataFrame(out)
    (ROOT / "swing-backtest/results").mkdir(exist_ok=True)
    res.to_csv(ROOT / "swing-backtest/results/v2_score_summary.csv", index=False)
    pd.set_option("display.width", 200)
    print(res.round(3).to_string(index=False))

    print("\nTrend split (close vs SMA50 at the signal bar; exits X3 and X4), score >= 60 and baseline")
    rows2 = []
    for side in ("CS", "BPS"):
        for label, pick in (("baseline", lambda it: it[6] < 0), ("score>=60", lambda it: it[6] >= 60), ("score 40-59", lambda it: 40 <= it[6] < 60)):
            for tname, tpick in (("below SMA50", lambda it: it[7] == 0), ("above SMA50", lambda it: it[7] == 1)):
                its = [it for it in items if it[3] == side and pick(it) and tpick(it)]
                for variant in (("X3",) if side == "CS" else ("X3", "X4")):
                    r = summ([t for t in (trade(c, a, f, sd, lv, vo, variant) for c, a, f, sd, lv, vo, sc, tr_ in its) if t])
                    if r:
                        rows2.append(dict(side=side, set=label, trend=tname, exits=variant, **r))
    t2 = pd.DataFrame(rows2); t2.to_csv(ROOT / "swing-backtest/results/v2_score_trend_summary.csv", index=False)
    print(t2.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
