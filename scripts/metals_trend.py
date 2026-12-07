"""Gold and silver direction (user, 2026-12-07: 'build it' after 'what's the best chart to see gold and silver').

  python scripts/metals_trend.py [--broker dhan|zerodha]   writes dhan-live/data/metals_trend.json and zerodha-live/data/metals_trend.json (one separate copy per broker, like nifty_trend.json)
A file is rewritten only when its data changed (generated_at ignored).

Yahoo daily candles of gold (GC=F) and silver (SI=F) futures and USDINR; Supertrend(10,3) and the Heikin-Ashi / 21-day EMA read on completed daily bars (a bar dated today UTC is still forming and is dropped),
the same indicators the stock signals use (scripts/nifty_trend.py helpers). Also the gold / silver ratio and rupee equivalents (dollar price x USDINR, NO import duty or GST: an estimate, not the MCX price).
Information only: no rule, signal or order reads it. The Dashboard's 'Gold and silver' strip draws it.
"""
import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "swing-backtest"))
sys.path.insert(0, str(ROOT / "scripts"))
from indicators import compute_supertrend  # noqa: E402
from nifty_trend import ha_block, write_if_changed  # noqa: E402

IST = timezone(timedelta(hours=5, minutes=30))
OUT = {"dhan": "dhan-live/data/metals_trend.json", "zerodha": "zerodha-live/data/metals_trend.json"}
OZ_G = 31.1035


def candles(sym):
    url = "https://query1.finance.yahoo.com/v8/finance/chart/%s?range=2y&interval=1d" % sym.replace("=", "%3D")
    d = json.loads(urlopen(Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=20).read())["chart"]["result"][0]
    q = d["indicators"]["quote"][0]
    rows = [(datetime.fromtimestamp(t, timezone.utc), o, h, l, c) for t, o, h, l, c in zip(d["timestamp"], q["open"], q["high"], q["low"], q["close"]) if None not in (o, h, l, c)]
    if rows and rows[-1][0].date() == datetime.now(timezone.utc).date():
        rows = rows[:-1]                                   # today's bar is still forming
    return rows


def one(sym):
    rows = candles(sym)
    h, l, c = [r[2] for r in rows], [r[3] for r in rows], [r[4] for r in rows]
    dates = [r[0].strftime("%Y-%m-%d") for r in rows]
    dirs, up, lo = compute_supertrend(h, l, c, 10, 3.0)
    green = dirs[-1] == "up"
    line = lo[-1] if green else up[-1]
    k = len(dirs) - 1
    while k > 0 and dirs[k - 1] == dirs[-1]:
        k -= 1
    return {"as_of": dates[-1], "close": round(c[-1], 2), "chg_pct": round((c[-1] / c[-2] - 1) * 100, 2), "st": "GREEN" if green else "RED", "since": dates[k], "age_td": len(dirs) - 1 - k,
            "line": round(line, 2), "to_flip_pct": round(abs(c[-1] / line - 1) * 100, 2), "ret_20d_pct": round((c[-1] / c[-21] - 1) * 100, 2),
            "ha": ha_block([(dates[i], rows[i][1], h[i], l[i], c[i]) for i in range(len(rows))])}, c, dates


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--broker", choices=sorted(OUT))
    a = ap.parse_args(argv)
    gold, gc, gd = one("GC=F")
    silver, sc, sd = one("SI=F")
    fx = candles("USDINR=X")
    usdinr = fx[-1][4] if fx else None
    ratio = gc[-1] / sc[-1]
    ratio20 = gc[-21] / sc[-21]
    out = {"generated_at": datetime.now(IST).isoformat(timespec="seconds"), "source": "Yahoo GC=F / SI=F futures and USDINR, Supertrend(10,3) and Heikin-Ashi 21 EMA on completed daily bars",
           "gold": gold, "silver": silver, "ratio": round(ratio, 2), "ratio_chg_20d_pct": round((ratio / ratio20 - 1) * 100, 2), "usdinr": round(usdinr, 2) if usdinr else None,
           "gold_inr_10g": round(gc[-1] * usdinr / OZ_G * 10) if usdinr else None, "silver_inr_kg": round(sc[-1] * usdinr / OZ_G * 1000) if usdinr else None}
    wrote = [b for b in ([a.broker] if a.broker else sorted(OUT)) if write_if_changed(ROOT / OUT[b], out)]
    print("written: " + (", ".join(wrote) if wrote else "nothing (unchanged)"))
    print(f"Gold {gold['close']} ({gold['chg_pct']:+.2f}%) ST {gold['st']} since {gold['since']}, HA {gold['ha']['colour']} {gold['ha']['side']} 21EMA | Silver {silver['close']} ST {silver['st']} HA {silver['ha']['colour']} | ratio {out['ratio']} | USDINR {out['usdinr']}")


if __name__ == "__main__":
    main()
