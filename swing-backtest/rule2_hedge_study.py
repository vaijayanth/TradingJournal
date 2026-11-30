"""Rule 2 study (user, 2026-11-30): the interim-reversal hedge. Base structure follows the Supertrend (green = BPS, red = CS); when HA flips against it a hedge is opened (green ST: sell a call;
mirror, red ST: sell a put spread) and closed when the reversal stops: HA turns back to the trend colour OR the close breaks the flip level (resistance / support), whichever comes first.
Also closed on: the Supertrend flipping (the hedge becomes the base), the 3x premium stop, the 60% decay target, or 21 sessions (expiry).
Variants: V0 every HA flip; V1 + price within 3% of the Supertrend line; V2 + the flip level is a lower high (higher low) than the prior 20 sessions by 1%+; V3 = V1 + V2.
Proxy (no option history): Black-Scholes, sigma = 30d realised vol x 1.15 (floor 22%), constant over the trade, r 6.5%, no dividends, 21-session expiry, hedge short strike at 0.10 delta, long put 4% under the short put,
base BPS short put 0.10 delta / long 4% lower, base CS short call 0.10 delta, all opened on the trigger day (a window proxy for the open base position), cost 0.04% of spot per hedge. Results: RESULTS.md.
Run: python swing-backtest/rule2_hedge_study.py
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
cdf = lambda x: 0.5 * (1 + erf(x / sqrt(2)))


def bs(S, K, T, s, call):
    if T <= 1e-9:
        return max(S - K, 0.0) if call else max(K - S, 0.0)
    d1 = (log(S / K) + (R + s * s / 2) * T) / (s * sqrt(T)); d2 = d1 - s * sqrt(T)
    return S * cdf(d1) - K * exp(-R * T) * cdf(d2) if call else K * exp(-R * T) * cdf(-d2) - S * cdf(-d1)


def k10(S, T, s, call):                                   # strike with |delta| = 0.10
    d1 = -N10 if call else N10
    return S * exp(-d1 * s * sqrt(T) + (R + s * s / 2) * T)


def supertrend(h, l, c, n=10, m=3.0):
    pc = c.shift(1); tr = pd.concat([h - l, (h - pc).abs(), (l - pc).abs()], axis=1).max(axis=1)
    atr = tr.ewm(alpha=1.0 / n, adjust=False).mean(); hl2 = (h + l) / 2
    ub, lb, cv = (hl2 + m * atr).values, (hl2 - m * atr).values, c.values
    fu, fl = ub.copy(), lb.copy(); dirn, line = np.ones(len(c)), np.full(len(c), np.nan)
    for i in range(1, len(c)):
        fu[i] = ub[i] if (ub[i] < fu[i - 1] or cv[i - 1] > fu[i - 1]) else fu[i - 1]
        fl[i] = lb[i] if (lb[i] > fl[i - 1] or cv[i - 1] < fl[i - 1]) else fl[i - 1]
        dirn[i] = (-1 if cv[i] < fl[i] else 1) if dirn[i - 1] == 1 else (1 if cv[i] > fu[i] else -1)
        line[i] = fl[i] if dirn[i] == 1 else fu[i]
    return dirn, line


def ha(o, h, l, c):
    hc = (o + h + l + c) / 4; ho = np.empty(len(c)); ho[0] = (o[0] + c[0]) / 2
    for i in range(1, len(c)):
        ho[i] = (ho[i - 1] + hc[i - 1]) / 2
    return np.where(hc > ho, 1, -1), np.maximum(h, np.maximum(ho, hc)), np.minimum(l, np.minimum(ho, hc))


def run_stock(d, mode, trig="flip"):
    o, h, l, c = (d[k].values for k in ("Open", "High", "Low", "Close")); n = len(c)
    st, line = supertrend(d["High"], d["Low"], d["Close"]); hc, hh, hl = ha(o, h, l, c)
    vol = np.maximum(np.log(pd.Series(c)).diff().rolling(30).std().values * sqrt(252) * 1.15, 0.22)
    out, busy = [], -1
    cands = []                                        # (bar, call, put, run start, level, flip bar)
    for i0 in range(60, n - 22):
        if hc[i0] == hc[i0 - 1]:
            continue
        call, put = hc[i0] == -1 and st[i0] == 1, hc[i0] == 1 and st[i0] == -1   # green ST + HA flipped red: sell a call; red ST + HA flipped green: sell a put spread
        if not (call or put):
            continue
        s = i0 - 1                                    # the completed run that just ended
        while s > 0 and hc[s - 1] == hc[i0 - 1]:
            s -= 1
        lvl = hh[s:i0].max() if call else hl[s:i0].min()
        if trig == "flip":
            cands.append((i0, call, put, s, lvl, i0))
        else:                                         # first REJECTED retest within 15 sessions: HA still against the trend, ST unchanged, price reached the level (within 0.3%) and closed back inside
            for k in range(i0 + 1, min(i0 + 16, n - 22)):
                if hc[k] != hc[i0] or st[k] != st[i0]:
                    break
                if (h[k] >= lvl * 0.997 and c[k] < lvl) if call else (l[k] <= lvl * 1.003 and c[k] > lvl):
                    cands.append((k, call, put, s, lvl, i0)); break
    for i, call, put, s, lvl, i0 in sorted(cands):
        if i <= busy:
            continue
        prior = h[max(0, s - 20):s].max() if call else l[max(0, s - 20):s].min()
        newlvl = (h[s:i0].max() <= prior * 0.99) if call else (l[s:i0].min() >= prior * 1.01)
        S, sg = c[i], vol[i]
        near = ((S - line[i]) / S if call else (line[i] - S) / S) <= 0.03
        if call:
            hk = k10(S, T0, sg, True); hedge0 = bs(S, hk, T0, sg, True)
            bk = k10(S, T0, sg, False); bl = bk * 0.96; base0 = bs(S, bk, T0, sg, False) - bs(S, bl, T0, sg, False)
        else:
            hk = k10(S, T0, sg, False); hl_ = hk * 0.96; hedge0 = bs(S, hk, T0, sg, False) - bs(S, hl_, T0, sg, False)
            bk = k10(S, T0, sg, True); base0 = bs(S, bk, T0, sg, True)
        why, j = "expiry", i + 21
        for j in range(i + 1, i + 22):
            T = max(T0 - (j - i) / 252, 0.0)
            if call:
                px = bs(c[j], hk, T, sg, True)
            else:
                px = bs(c[j], hk, T, sg, False) - bs(c[j], hl_, T, sg, False)
            if st[j] != st[i]:
                why = "st_flip"
            elif px >= 3 * hedge0:
                why = "stop"
            elif px <= 0.4 * hedge0:
                why = "target"
            elif mode == "user" and hc[j] == (1 if call else -1):
                why = "ha_back"
            elif mode == "user" and ((c[j] > lvl) if call else (c[j] < lvl)):
                why = "broke_level"
            elif j == i + 21:
                why = "expiry"
            else:
                continue
            break
        T = max(T0 - (j - i) / 252, 0.0)
        if call:
            hedge_pnl = hedge0 - bs(c[j], hk, T, sg, True)
            base_pnl = (bs(S, bk, T0, sg, False) - bs(S, bl, T0, sg, False)) - (bs(c[j], bk, T, sg, False) - bs(c[j], bl, T, sg, False))
        else:
            hedge_pnl = hedge0 - (bs(c[j], hk, T, sg, False) - bs(c[j], hl_, T, sg, False))
            base_pnl = base0 - bs(c[j], bk, T, sg, True)
        hedge_pnl -= COST * S
        flipped = bool((st[i + 1:i + 11] != st[i]).any())
        jf = next((q for q in range(i + 1, i + 22) if st[q] != st[i]), i + 21); Tf = max(T0 - (jf - i) / 252, 0.0)   # the whole reversal: the base position held to the Supertrend flip (or expiry)
        if call:
            bfull = (base0 - (bs(c[jf], bk, Tf, sg, False) - bs(c[jf], bl, Tf, sg, False))) / S * 100
        else:
            bfull = (base0 - bs(c[jf], bk, Tf, sg, True)) / S * 100
        out.append(dict(date=d.index[i], side="call" if call else "put", near=near, newlvl=newlvl, why=why, days=j - i, flip10=flipped,
                        lag=i - i0, hedge=hedge_pnl / S * 100, base_full=bfull, base=base_pnl / S * 100, net=(hedge_pnl + base_pnl) / S * 100))
        busy = j
    return out


def summ(g):
    f = g[g.flip10]; q = g.net.quantile(0.05)
    return pd.Series({"n": len(g), "per_stock_yr": len(g) / 216 / 6, "hedge_mean%": g.hedge.mean(), "hedge_win%": (g.hedge > 0).mean() * 100, "hedge_p5%": g.hedge.quantile(.05),
                      "base_mean%": g.base.mean(), "net_mean%": g.net.mean(), "base_p5%": g.base.quantile(.05), "net_p5%": q, "base_worst%": g.base.min(), "net_worst%": g.net.min(),
                      "base_full_true%": f.base_full.mean() if len(f) else np.nan, "true_rev_n": len(f), "true_rev_hedge%": f.hedge.mean() if len(f) else np.nan, "false_n": len(g) - len(f), "false_hedge%": g[~g.flip10].hedge.mean()})


def main():
    uni = json.loads((ROOT / "zerodha-live" / "data" / "fno_universe.json").read_text())["symbols"]
    data = yf.download([s + ".NS" for s in uni], period="6y", interval="1d", group_by="ticker", auto_adjust=False, threads=True, progress=False)
    rows = []
    for s in uni:
        try:
            d = data[s + ".NS"].dropna()
        except Exception:  # noqa: BLE001
            continue
        if len(d) < 400:
            continue
        for trig in ("flip", "retest"):
            for mode in ("user", "hold"):
                rows += [dict(r, symbol=s, mode=mode, trig=trig) for r in run_stock(d, mode, trig)]
    df = pd.DataFrame(rows); out = ROOT / "swing-backtest" / "results" / "rule2_hedge_events.csv"; df.to_csv(out, index=False)
    var = {"V0 every HA flip": lambda g: g, "V1 near ST line (<=3%)": lambda g: g[g.near], "V2 lower high / higher low": lambda g: g[g.newlvl], "V3 V1 + V2": lambda g: g[g.near & g.newlvl]}
    pd.set_option("display.width", 250); pd.set_option("display.max_columns", 30)
    for mode in ("user", "hold"):
        print(f"\n##### exit policy: {'YOUR RULE (HA green again OR close breaks the level)' if mode == 'user' else 'HOLD the hedge until ST flips / 3x stop / 60% target / expiry'} #####")
        for side in ("call", "put"):
            print(f"--- {side} hedge, all periods ---")
            base = df[(df.side == side) & (df['mode'] == mode)]
            print(pd.DataFrame({k: summ(f(base)) for k, f in var.items()}).T.round(2).to_string())
    df = df[df['mode'] == 'user']
    for per, flt in (("ALL", lambda g: g), ("since 2023", lambda g: g[g.date >= "2023-01-01"]), ("before 2023", lambda g: g[g.date < "2023-01-01"])):
        for side in ("call", "put"):
            print(f"\n=== {per} | hedge = {'sell call on green ST' if side == 'call' else 'sell put spread on red ST'} ===")
            base = flt(df[df.side == side])
            print(pd.DataFrame({k: summ(f(base)) for k, f in var.items() if len(f(base))}).T.round(2).to_string())
    print("\nExit reasons (V0, all):"); print(df.groupby(["side", "why"]).agg(n=("net", "size"), hedge=("hedge", "mean"), days=("days", "mean")).round(2).to_string())


if __name__ == "__main__":
    main()
