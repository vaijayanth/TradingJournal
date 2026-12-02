"""HA x 21 EMA cross entry study (user, 2026-12-03: 'in option entry signal, give me entry signals of Heikin-Ashi candle crossing 21 EMA').
Signal: the Heikin-Ashi CLOSE crosses the 21-day EMA of the HA close (up: previous HA close <= previous EMA and HA close > EMA -> bull put spread, BPS; down -> call sale, CS).
Variants: every cross; cross confirmed by the HA candle colour (green on an up-cross, red on a down-cross); cross with the 50-day trend agreeing (close above / below the 50-day average).
Same Black-Scholes proxy, exits (60% target + 3x + expiry, no level stop), costs and baseline as ha_flip_rule_study.py (218 F&O stocks, 3 years, 21-session expiry, 0.10-delta short, BPS long 4% lower).
Information only: nothing here changes a rule, signal or order. Run: python swing-backtest/ha_ema21_cross_study.py"""
import json
import sys
from math import sqrt
from pathlib import Path

import numpy as np
import pandas as pd
import yfinance as yf

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ha_flip_rule_study import ROOT, summ, trade  # noqa: E402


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
            col = np.where(hc > ho, 1, -1)
            ema = pd.Series(hc).ewm(span=21, adjust=False).mean().values
            sma50 = pd.Series(cl).rolling(50).mean().values
            vol = np.maximum(pd.Series(np.log(cl)).diff().rolling(30).std().values * sqrt(252) * 1.15, 0.22)
            for i in range(60, n - 1):
                if np.isnan(vol[i]):
                    continue
                up = hc[i - 1] <= ema[i - 1] and hc[i] > ema[i]
                dn = hc[i - 1] >= ema[i - 1] and hc[i] < ema[i]
                if up or dn:
                    side = "BPS" if up else "CS"
                    far = 0.0 if up else 1e12
                    sets.setdefault((side, "every cross"), []).append((cl, i, side, far, vol))
                    if (col[i] == 1) == up:
                        sets.setdefault((side, "cross + HA colour agrees"), []).append((cl, i, side, far, vol))
                    if not np.isnan(sma50[i]) and ((cl[i] > sma50[i]) == up):
                        sets.setdefault((side, "cross + 50-day trend agrees"), []).append((cl, i, side, far, vol))
                if i % 10 == 0:
                    for side in ("BPS", "CS"):
                        sets.setdefault((side, "baseline (every 10 sessions)"), []).append((cl, i, side, 0.0 if side == "BPS" else 1e12, vol))
    out = []
    for (side, name), items in sorted(sets.items()):
        r = summ([t for t in (trade(c, i, sd, lv, vo, "V2") for c, i, sd, lv, vo in items) if t])
        if r:
            out.append(dict(side=side, entries=name, **r))
    d = pd.DataFrame(out)
    (ROOT / "swing-backtest/results").mkdir(exist_ok=True)
    d.to_csv(ROOT / "swing-backtest/results/ha_ema21_cross_summary.csv", index=False)
    pd.set_option("display.width", 220)
    print(d.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
