"""Swing variant: Heikin-Ashi x 21 EMA (user request 2026-12-03). Same engine, universe, costs, slippage, 6% idle cash and sizing ladder as the live ND / AZ results.

  python swing-backtest/ha_ema21_swing_study.py --data /tmp/claude-0/bt/checkpoints

Entry (read at the close, filled at the next open): the Heikin-Ashi close crosses ABOVE its 21-day EMA on that bar AND the HA candle is green with no lower wick
(lower wick <= WICK of the HA range; 0 = exactly none).
Exit: HA close below its 21 EMA AND the HA candle red (state form, 'ha_state'); 'ha_event' = only on the bar where the cross down happens.
Add-ons are off (live rule from 2026-11-30). Variants: no wick filter, wick tolerance 5%, event-only exit, entry only with Supertrend green.
Baselines run through the same harness: ND live (252-high + Supertrend exit) and AZ live (flip-today).
Output: results/ha_ema21_swing.csv and a printed table (full period and 2022+).
"""
import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import swing_backtest_exits as sw  # noqa: E402
from bonde_minervini_test import live_symbols  # noqa: E402
from indicators import compute_supertrend  # noqa: E402

ROOT = HERE.parent


def build_ha(df):
    o, h, l, c = (df[k].to_numpy(float) for k in ("Open", "High", "Low", "Close"))
    n = len(df)
    hc = (o + h + l + c) / 4
    ho = np.empty(n)
    ho[0] = (o[0] + c[0]) / 2
    for i in range(1, n):
        ho[i] = (ho[i - 1] + hc[i - 1]) / 2
    hh = np.maximum(h, np.maximum(ho, hc))
    hl = np.minimum(l, np.minimum(ho, hc))
    ema = pd.Series(hc).ewm(span=21, adjust=False).mean().to_numpy()
    return ho, hc, hh, hl, ema


def make_load(wick, exit_mode, need_st):
    """Return a load() replacement whose bar tuples carry the HA signals in the fields the engine already reads:
    d = 'down' only on the exit signal (else 'up'); age = 0 on an entry signal (AZ strategy) ; roll = 0.5c on entry else 2c (ND strategy, c > roll = entry)."""
    def load(data_dir, symbols, start, with_high_window):
        raw = {}
        for sym in symbols:
            p = data_dir / "raw" / f"{sym.replace('.', '_')}.parquet"
            if not p.exists():
                continue
            df = pd.read_parquet(p)
            df.index = pd.to_datetime(df.index).tz_localize(None)
            df = df.sort_index()
            df = df[~df.index.duplicated()]
            if len(df) < 60:
                continue
            o, h, l, c = (df[k].tolist() for k in ("Open", "High", "Low", "Close"))
            ho, hc, hh, hl, ema = build_ha(df)
            dirs = compute_supertrend(h, l, c, 10, 3.0)[0] if need_st else None
            rows = {}
            for i, dt in enumerate(df.index):
                if dt < start - pd.Timedelta(days=400):
                    continue
                if i < 30:
                    continue
                rng = hh[i] - hl[i]
                green, red = hc[i] > ho[i], hc[i] < ho[i]
                crossed_up = hc[i - 1] <= ema[i - 1] and hc[i] > ema[i]
                crossed_dn = hc[i - 1] >= ema[i - 1] and hc[i] < ema[i]
                nowick = rng > 0 and (ho[i] - hl[i]) <= wick * rng + 1e-9 if wick is not None else True
                entry = crossed_up and green and nowick and (dirs is None or dirs[i] == "up")
                if exit_mode == "ha_state":
                    ext = hc[i] < ema[i] and red
                else:
                    ext = crossed_dn and red
                d = "down" if ext else "up"
                cc = c[i]
                rows[dt] = (o[i], cc, cc * 0.5 if entry else cc * 2.0, d, 0 if entry else None, None, None)
            raw[sym] = rows
        return raw
    return load


def run_one(label, symbols, data_dir, start, strategy, base, step, capital, loader=None, exit_mode="st", count="opened"):
    sw.CFG["az"]["count"] = count
    orig = sw.load
    if loader is not None:
        sw.load = loader
    sw.ADD_TRIGGER = -1e9            # add-ons off (live from 2026-11-30)
    sw.EXIT_MODE = "st"
    try:
        res = sw.run(strategy, data_dir, symbols, start, 0.001, cash_rate=0.06, base=base, step=step, capital=capital)
    finally:
        sw.load = orig
    out, cv, tr = sw.summarise(res, label)
    h2 = cv.loc["2022-01-01":]["eq"]
    yrs = (h2.index[-1] - h2.index[0]).days / 365.25
    return {"variant": label, "cagr%": float(out["cagr%"]), "max_dd%": float(out["max_dd%"]), "pf": float(out["pf"]), "win%": out["win%"], "avg_win%": out["avg_win%"],
            "avg_loss%": out["avg_loss%"], "hold_win_d": out["avg_hold_win_d"], "hold_loss_d": out["avg_hold_loss_d"], "closed": out["closed"],
            "avg_invested%": out["avg_invested%"], "cagr_2022+": round(((h2.iloc[-1] / h2.iloc[0]) ** (1 / yrs) - 1) * 100, 1),
            "dd_2022+": round(((h2 / h2.cummax()) - 1).min() * 100, 1), "yearly%": out["yearly_%"]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--out", default=str(HERE / "results" / "ha_ema21_swing.csv"))
    a = ap.parse_args()
    data_dir = Path(a.data)
    nd = live_symbols(data_dir)
    import json
    man = pd.read_csv(data_dir / "manifest.csv")
    valid = man[man["status"] == "VALIDATED"]["symbol"].tolist()
    uni = json.loads((ROOT / "zerodha-live/data/fno_universe.json").read_text())["symbols"]
    ex = set(json.loads((ROOT / "zerodha-live/data/excluded_symbols.json").read_text())["symbols"])
    az = [s for s in valid if s in {x + ".NS" for x in uni if x not in ex}]
    t0 = pd.Timestamp("2016-11-07")
    rows = []

    def add(r, book):
        r["book"] = book
        rows.append(r)
        print({k: v for k, v in r.items() if k != "yearly%"}, flush=True)

    # ND book: Rs50L, Rs5,000 + Rs2,500 per 100 closed trades
    add(run_one("ND live (252-high + ST exit)", nd, data_dir, t0, "dhan", 5000, 2500, 5_000_000), "ND")
    for lab, wick, ex_m, st in [("HA21 main (wick 0, exit state)", 0.0, "ha_state", False),
                                ("HA21 wick<=5% (as live options)", 0.05, "ha_state", False),
                                ("HA21 no wick filter", None, "ha_state", False),
                                ("HA21 wick 0, exit on cross-day only", 0.0, "ha_event", False),
                                ("HA21 wick 0 + Supertrend green", 0.0, "ha_state", True)]:
        add(run_one(lab, nd, data_dir, t0, "az", 5000, 2500, 5_000_000, make_load(wick, ex_m, st), count="closed"), "ND")
    # AZ book: Rs30L, Rs20,000 + Rs5,000 per 100 trades
    add(run_one("AZ live (flip-today)", az, data_dir, t0, "az", 20000, 5000, 3_000_000, None), "AZ")
    for lab, wick, ex_m, st in [("HA21 main (wick 0, exit state)", 0.0, "ha_state", False),
                                ("HA21 wick<=5%", 0.05, "ha_state", False),
                                ("HA21 no wick filter", None, "ha_state", False)]:
        add(run_one(lab, az, data_dir, t0, "az", 20000, 5000, 3_000_000, make_load(wick, ex_m, st)), "AZ")
    pd.DataFrame(rows).to_csv(a.out, index=False)


if __name__ == "__main__":
    main()
