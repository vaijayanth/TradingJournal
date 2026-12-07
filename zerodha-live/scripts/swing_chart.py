"""Swing Trading hover-chart data for AZ (user, 2026-12-07: 'in swing trading we do not have chart hover; same specification, but in line with the swing strategy:
normal candles, Supertrend, 52-week high, in entry, exit, open etc').

Writes data/swing_chart.json: the last 252 sessions of PLAIN daily candles, the Supertrend(10, 3) line (TradingView's, special sessions included) and the rolling
252-session closing high for every stock on the Swing Trading tabs (entries, exits, add-ons, open positions). The page (index.html, `swcChart*`) draws it when the user
hovers a stock name on any Swing Trading table. Information only: no rule, signal or order reads it. Own copy for AZ: reads only zerodha-live/.

Usage: python zerodha-live/scripts/swing_chart.py [--signals PATH] [--out PATH]
A Yahoo failure leaves the old file in place and never blocks a refresh (exit code 0).
"""
import argparse
import json
import sys
import warnings
from datetime import datetime
from pathlib import Path

warnings.filterwarnings("ignore")
sys.path.insert(0, str(Path(__file__).resolve().parent))
ROOT = Path(__file__).resolve().parent.parent
PERIOD, MULT, WINDOW, SHOW = 10, 3.0, 252, 252


def supertrend_line(h, l, c, period=PERIOD, mult=MULT):
    """Wilder ATR band-ratchet Supertrend (same as crosscheck_signals.supertrend) returning (direction 'up' / 'down' per bar, the plotted line: lower band when up, upper band when down)."""
    n = len(c)
    d, line = [None] * n, [None] * n
    if n < period + 1:
        return d, line
    tr = [h[0] - l[0]] + [max(h[i] - l[i], abs(h[i] - c[i - 1]), abs(l[i] - c[i - 1])) for i in range(1, n)]
    atr = [None] * n
    atr[period - 1] = sum(tr[:period]) / period
    for i in range(period, n):
        atr[i] = (atr[i - 1] * (period - 1) + tr[i]) / period
    fu, fl = [None] * n, [None] * n
    s0 = period - 1
    m = (h[s0] + l[s0]) / 2
    fu[s0], fl[s0] = m + mult * atr[s0], m - mult * atr[s0]
    d[s0] = "down" if c[s0] <= fu[s0] else "up"
    line[s0] = fl[s0] if d[s0] == "up" else fu[s0]
    for i in range(s0 + 1, n):
        m = (h[i] + l[i]) / 2
        bu, bl = m + mult * atr[i], m - mult * atr[i]
        fu[i] = bu if (bu < fu[i - 1] or c[i - 1] > fu[i - 1]) else fu[i - 1]
        fl[i] = bl if (bl > fl[i - 1] or c[i - 1] < fl[i - 1]) else fl[i - 1]
        d[i] = ("up" if c[i] > fu[i] else "down") if d[i - 1] == "down" else ("down" if c[i] < fl[i] else "up")
        line[i] = fl[i] if d[i] == "up" else fu[i]
    return d, line


def rnd(v):
    """Compact price: whole rupees from 1,000, one decimal from 100, else two."""
    return round(v) if v >= 1000 else round(v, 1) if v >= 100 else round(v, 2)


def pack(rows):
    """One shared date list; per stock the index `i` of its first bar into it (a stock whose dates are not a consecutive slice keeps its own `t`)."""
    shared = sorted({d for v in rows.values() for d in v["t"]})
    pos = {d: i for i, d in enumerate(shared)}
    bars = {}
    for s, v in rows.items():
        b = {k: v[k] for k in ("o", "h", "l", "c", "st", "hh", "d")}
        i = pos[v["t"][0]]
        if shared[i:i + len(v["t"])] == v["t"]:
            b["i"] = i
        else:
            b["t"] = v["t"]
        bars[s] = b
    return {"as_of": None, "t": shared, "bars": bars}


def build(x, s, overlay_rows, md, add_special, pd):
    """One stock's chart row from a Yahoo frame (+ special sessions + the broker's own (Zerodha) bars), or None."""
    x = add_special(x, s)                                           # special sessions: same bars as TradingView
    if md:
        x = x[[str(d.date()) <= md for d in x.index]]               # nothing newer than the signals
        add = [o for o in overlay_rows if o["date"] <= md]          # the broker's own (Zerodha) bars replace / extend Yahoo's
        if add:
            r = pd.DataFrame([{"Open": o["open"], "High": o["high"], "Low": o["low"], "Close": o["close"], "Volume": o["volume"]} for o in add],
                             index=pd.to_datetime([o["date"] for o in add]))
            x = x[["Open", "High", "Low", "Close", "Volume"]]
            x = pd.concat([x[~x.index.isin(r.index)], r]).sort_index()
    o_, h, l, c = (x[k].astype(float).tolist() for k in ("Open", "High", "Low", "Close"))
    d, line = supertrend_line(h, l, c)
    n = len(c)
    hh = [max(c[max(0, i - WINDOW + 1):i + 1]) for i in range(n)]   # rolling closing high of up to 252 sessions
    k0 = max(PERIOD, n - SHOW)
    return {"t": [int(d_.strftime("%y%m%d")) for d_ in x.index[k0:]],
            "o": [rnd(v) for v in o_[k0:]], "h": [rnd(v) for v in h[k0:]], "l": [rnd(v) for v in l[k0:]], "c": [rnd(v) for v in c[k0:]],
            "st": [rnd(v) for v in line[k0:]], "hh": [rnd(v) for v in hh[k0:]],
            "d": "".join("1" if v == "up" else "0" for v in d[k0:])}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--signals", default=str(ROOT / "zerodha_live_signals.json"))
    ap.add_argument("--out", default=str(ROOT / "data" / "swing_chart.json"))
    args = ap.parse_args()
    try:
        import pandas as pd
        import yfinance as yf
        from special_sessions import merge as add_special

        sig = json.loads(Path(args.signals).read_text())
        md = sig.get("market_data_date")
        syms = sorted({r["symbol"] for k in ("entries", "exits", "addons", "holds") for r in sig.get(k, [])})
        if not syms:
            print("swing chart: no stocks on the Swing Trading tabs")
            return
        df = yf.download([s + ".NS" for s in syms], period="5y", progress=False, auto_adjust=False, threads=True)
        overlay_path = ROOT / "data" / "zerodha_bars_overlay.json"
        overlay = json.loads(overlay_path.read_text()).get("bars", {}) if overlay_path.exists() else {}
        rows, skipped = {}, []
        for s in syms:
            try:
                x = df.xs(s + ".NS", axis=1, level=1).dropna(subset=["Close"])
            except Exception:
                x = None
            if x is None or len(x) < PERIOD + 2:
                skipped.append(s)
                continue
            rows[s] = build(x, s, overlay.get(s, []), md, add_special, pd)
        if not rows:
            print("swing chart: no price history; file left as it was")
            return
        out = pack(rows)
        out["as_of"] = datetime.strptime(str(max(v["t"][-1] for v in rows.values())), "%y%m%d").date().isoformat()
        Path(args.out).write_text(json.dumps(out, separators=(",", ":")), encoding="utf-8")
        print(f"swing chart: {len(rows)} stocks, last bar {out['as_of']}" + (f", no history for {', '.join(skipped)}" if skipped else ""))
    except Exception as e:   # information only: never block a refresh
        print(f"swing chart: skipped ({type(e).__name__}: {e})")


if __name__ == "__main__":
    main()
