"""Short-call exit study (user, 2026-12-03: 'do you think I should have stops? my exit rule is tight anyway').
Question: on a naked short call, does the 3x-premium stop add anything once the Heikin-Ashi exit rule is in place?
Entries: V2 call-sale signal = a clean red Heikin-Ashi flip (previous HA candle green, upper wick <= 5% of the HA range), opened at that close.
Exit rules compared on the SAME entries (all with the 60% decay target, filled at 40% of the sold premium, and expiry):
  A  3x stop only (no HA exit)            B  HA exit only (no stop)            C  HA exit + 3x stop            D  no stop, no HA exit (target + expiry)
  E  EMA exit only (HA close above its 21 EMA, any colour), no stop            F  EMA exit + 3x stop
HA exit = at a close the HA candle is green AND its close is above its 21-day EMA; filled at the NEXT open (you act after the close).
3x stop = intraday: triggers when the premium at the day's HIGH reaches 3x the sold premium; fills at the trigger if the day opened below it, at the open premium if it gapped through
(a stop-limit that gaps past its limit is not modelled: it would be worse).
Windows containing a single-day move above 35% are dropped (unadjusted splits / demergers in the price files).
Proxy (no option history): Black-Scholes, sigma = max(30d realised vol x 1.15, 22%) held CONSTANT per trade (understates the vol rise on a rally, so real stops fire a little earlier), r 6.5%, 21-session expiry,
short strike at 0.10 delta, costs 0.04% of spot per trade. P&L in % of spot. Information only: nothing here changes a rule, signal or order.
Run: python swing-backtest/ha_exit_vs_stop_study.py --data /tmp/claude-0/bt/checkpoints
"""
import argparse
import json
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from ha_flip_rule_study import COST, ROOT, T0, bs, k10  # noqa: E402

WICK = 0.05
HOLD = 21


def path_for(o, h, l, c, i, s, ks):
    """Per-day call premium at the open, high, low and close for days i+1 .. i+HOLD, plus the stock closes."""
    out = []
    for t in range(i + 1, i + HOLD + 1):
        T = max((i + HOLD - t) / 252, 0.0)
        out.append((float(bs(o[t], ks, T, s, True)), float(bs(h[t], ks, T, s, True)), float(bs(l[t], ks, T, s, True)), float(bs(c[t], ks, T, s, True))))
    return out


def simulate(short0, pr, ha_sig, use_stop, use_ha, target=0.4, stop=3.0):
    """pr: list of (open, high, low, close) premium per day; ha_sig[t]: HA exit signal at the CLOSE of day t (index aligned to pr). Returns (pnl in premium units, reason)."""
    pending = False
    for t, (po, ph, pl, pc) in enumerate(pr):
        if pending:
            return short0 - po, "ha"
        if use_stop and ph >= stop * short0:
            fill = max(stop * short0, po)
            return short0 - fill, "stop-gap" if po >= stop * short0 else "stop"
        if pl <= target * short0:
            return short0 - min(target * short0, po), "target"
        if use_ha and ha_sig[t]:
            pending = True
    return short0 - pr[-1][3], "expiry"


def summ(p):
    p = np.array(p)
    gains, losses = p[p > 0].sum(), -p[p < 0].sum()
    return dict(n=len(p), mean=p.mean(), win=(p > 0).mean() * 100, pf=(gains / losses) if losses > 0 else float("inf"), p5=np.percentile(p, 5), p1=np.percentile(p, 1), worst=p.min(), total=p.sum())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--out", default=str(HERE / "results" / "ha_exit_vs_stop.csv"))
    a = ap.parse_args()
    raw = Path(a.data) / "raw"
    uni = json.loads((ROOT / "zerodha-live/data/fno_universe.json").read_text())["symbols"]
    uni = uni if isinstance(uni, list) else list(uni)
    rules = {"A 3x stop only": (True, False, False), "B HA exit only (no stop)": (False, True, False), "C HA exit + 3x stop": (True, True, False),
             "D no stop, no exit (target + expiry)": (False, False, False), "E EMA exit only (no stop)": (False, True, True), "F EMA exit + 3x stop": (True, True, True)}
    res = {k: [] for k in rules}
    ev = {k: {} for k in rules}
    nstk = 0
    skipped = 0
    for sym in uni:
        p = raw / f"{sym}_NS.parquet"
        if not p.exists():
            p = raw / f"{sym}.parquet"
        if not p.exists():
            continue
        df = pd.read_parquet(p)
        df.index = pd.to_datetime(df.index).tz_localize(None)
        df = df.sort_index()
        df = df[~df.index.duplicated()]
        if len(df) < 300:
            continue
        nstk += 1
        o, h, l, c = (df[k].astype(float).values for k in ("Open", "High", "Low", "Close"))
        n = len(c)
        hc = (o + h + l + c) / 4
        ho = np.empty(n); ho[0] = (o[0] + c[0]) / 2
        for i in range(1, n):
            ho[i] = (ho[i - 1] + hc[i - 1]) / 2
        hh = np.maximum(h, np.maximum(ho, hc))
        hl = np.minimum(l, np.minimum(ho, hc))
        ema = pd.Series(hc).ewm(span=21, adjust=False).mean().values
        green = hc > ho
        vol = np.maximum(pd.Series(np.log(c)).diff().rolling(30).std().values * np.sqrt(252) * 1.15, 0.22)
        last = -99
        for i in range(60, n - HOLD - 1):
            rng = hh[i] - hl[i]
            if not (green[i - 1] and hc[i] < ho[i] and rng > 0 and (hh[i] - ho[i]) <= WICK * rng):
                continue
            if i - last < HOLD or np.isnan(vol[i]):   # one open call per stock at a time
                continue
            if np.abs(c[i + 1:i + HOLD + 1] / c[i:i + HOLD] - 1).max() > 0.35:   # unadjusted split / merger artifact in the data: drop the window
                skipped += 1
                continue
            last = i
            s = vol[i]
            ks = float(k10(c[i], T0, s, True))
            short0 = float(bs(c[i], ks, T0, s, True))
            if short0 <= 0:
                continue
            pr = path_for(o, h, l, c, i, s, ks)
            ha_sig = [bool(green[t] and hc[t] > ema[t]) for t in range(i + 1, i + HOLD + 1)]
            ema_sig = [bool(hc[t] > ema[t]) for t in range(i + 1, i + HOLD + 1)]
            for name, (st, ha, em) in rules.items():
                pnl, why = simulate(short0, pr, ema_sig if em else ha_sig, st, ha)
                res[name].append(pnl / c[i] - COST)
                ev[name][why] = ev[name].get(why, 0) + 1
    rows = []
    print(f"{skipped} windows dropped (a single-day move above 35%: split or data artifact)")
    print(f"{nstk} stocks, {len(res['A 3x stop only'])} red-flip call sales")
    for name in rules:
        r = summ(res[name])
        r["variant"] = name
        r["reasons"] = ev[name]
        rows.append(r)
        print(f"{name:40s} n={r['n']} mean={r['mean']*100:+.3f}% win={r['win']:.0f}% PF={r['pf']:.2f} p5={r['p5']*100:+.2f}% p1={r['p1']*100:+.2f}% worst={r['worst']*100:+.1f}% total={r['total']*100:+.0f}%  {ev[name]}")
    pd.DataFrame(rows).to_csv(a.out, index=False)


if __name__ == "__main__":
    main()
