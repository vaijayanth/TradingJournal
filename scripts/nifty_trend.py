"""Nifty 50 direction from the Supertrend(10,3) (user, 2026-11-28: 'in the dashboard I need nifty direction based on supertrend').

  python scripts/nifty_trend.py            writes dhan-live/data/nifty_trend.json and zerodha-live/data/nifty_trend.json (one separate copy per broker, like ivp.json)
  python scripts/nifty_trend.py --broker dhan|zerodha   writes only that broker's copy (each refresh uses its own)
A file is rewritten only when its data changed (generated_at is ignored), so an unchanged day keeps its original timestamp.

Daily candles of ^NSEI from Yahoo, Supertrend(10,3) on completed sessions only (today's bar is dropped until 15:45 IST), the same indicator the stock signals use.
Information only: no rule, signal or order reads it. The dashboard's 'Nifty direction' strip draws it.
"""
import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "swing-backtest"))
from indicators import compute_supertrend  # noqa: E402

IST = timezone(timedelta(hours=5, minutes=30))
OUT = {"dhan": "dhan-live/data/nifty_trend.json", "zerodha": "zerodha-live/data/nifty_trend.json"}


ALPHA = 2 / 22                                           # 21-day EMA, same as the stock engines (v3_signals.py)
# Nifty heavyweights: a results date inside the window moves the index (taken from each broker's own option_events.json, when the stock is in it)
HEAVY = ["RELIANCE", "HDFCBANK", "ICICIBANK", "INFY", "TCS", "BHARTIARTL", "ITC", "LT", "SBIN", "KOTAKBANK", "AXISBANK", "M&M", "HINDUNILVR", "BAJFINANCE"]


def ha_block(rows):
    """Heikin-Ashi of the Nifty, its 21-day EMA of the HA close, the side, the last cross and the colour run. rows = [(date, o, h, l, c)]."""
    ho, hc = [], []
    for i, (_, o, h, l, c) in enumerate(rows):
        close = (o + h + l + c) / 4
        hc.append(close)
        ho.append((o + c) / 2 if i == 0 else (ho[-1] + hc[-2]) / 2)
    col = ["green" if hc[i] >= ho[i] else "red" for i in range(len(hc))]
    ema = [hc[0]]
    for i in range(1, len(hc)):
        ema.append(hc[i] * ALPHA + ema[-1] * (1 - ALPHA))
    n = len(hc)
    up = hc[-1] > ema[-1]
    run = 1
    while run < n and ((hc[n - 1 - run] > ema[n - 1 - run]) == up):
        run += 1
    xc = {"side": "above" if up else "below", "age": run - 1, "colour": col[n - run], "date": rows[n - run][0]}
    cr = 1
    while cr < n and col[n - 1 - cr] == col[-1]:
        cr += 1
    return {"colour": col[-1], "run": cr, "ema": round(ema[-1], 2), "hc": round(hc[-1], 2), "side": "above" if up else "below",
            "vs_ema_pct": round((hc[-1] / ema[-1] - 1) * 100, 2), "xc": xc, "date": rows[-1][0]}


def last_tuesday(y, m):
    d = datetime(y + (m == 12), m % 12 + 1, 1) - timedelta(days=1)
    while d.weekday() != 1:
        d -= timedelta(days=1)
    return d.date()


def events_ahead(today, broker, days=7):
    """Dated events in the next `days` calendar days: the macro file (market-data/market_events.json, editable), the monthly Nifty expiry and heavyweight results."""
    out = []
    try:
        for e in json.loads((ROOT / "market-data" / "market_events.json").read_text()).get("events", []):
            out.append({"label": e["label"], "date": e["date"], "estimated": bool(e.get("estimated"))})
    except Exception:  # noqa: BLE001
        pass
    for k in (0, 1):
        y, m = today.year + (today.month + k > 12), (today.month + k - 1) % 12 + 1
        out.append({"label": "Nifty monthly expiry", "date": last_tuesday(y, m).isoformat(), "estimated": False})
    try:
        ev = json.loads((ROOT / ("%s-live" % broker) / "data" / "option_events.json").read_text()).get("stocks", {})
        for sym in HEAVY:
            e = ev.get(sym) or {}
            if e.get("earnings"):
                out.append({"label": sym + " results", "date": e["earnings"], "estimated": "estimate" in str(e.get("earnings_source", "")).lower()})
    except Exception:  # noqa: BLE001
        pass
    res = []
    for e in out:
        n = (datetime.fromisoformat(e["date"]).date() - today).days
        if 0 <= n <= days:
            res.append({**e, "days": n})
    return sorted(res, key=lambda e: (e["days"], e["label"]))


def write_if_changed(path, out):
    """Write out to path unless the stored data (ignoring generated_at) is identical. Returns True when written."""
    try:
        old = json.loads(path.read_text())
    except Exception:  # noqa: BLE001
        old = None
    if old is not None and {k: v for k, v in old.items() if k != "generated_at"} == {k: v for k, v in out.items() if k != "generated_at"}:
        return False
    path.write_text(json.dumps(out, indent=1))
    return True


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--broker", choices=sorted(OUT), help="write only this broker's copy (default: all)")
    a = ap.parse_args(argv)
    url = "https://query1.finance.yahoo.com/v8/finance/chart/%5ENSEI?range=2y&interval=1d"
    d = json.loads(urlopen(Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=20).read())["chart"]["result"][0]
    q = d["indicators"]["quote"][0]
    rows = [(datetime.fromtimestamp(t, IST), o, h, l, c) for t, o, h, l, c in zip(d["timestamp"], q["open"], q["high"], q["low"], q["close"]) if None not in (o, h, l, c)]
    now = datetime.now(IST)
    forming = None
    if rows and rows[-1][0].date() == now.date() and (now.hour, now.minute) < (15, 45):
        forming = rows[-1]
        rows = rows[:-1]                                   # today's bar is still forming
    dates = [r[0].strftime("%Y-%m-%d") for r in rows]
    h, l, c = [r[2] for r in rows], [r[3] for r in rows], [r[4] for r in rows]
    dirs, up, lo = compute_supertrend(h, l, c, 10, 3.0)
    green = dirs[-1] == "up"
    line = lo[-1] if green else up[-1]
    k = len(dirs) - 1
    while k > 0 and dirs[k - 1] == dirs[-1]:
        k -= 1
    sma50, sma200 = sum(c[-50:]) / 50, sum(c[-200:]) / 200
    out = {
        "generated_at": now.isoformat(timespec="seconds"), "as_of": dates[-1], "source": "Yahoo ^NSEI daily candles, Supertrend(10,3), completed sessions only",
        "close": round(c[-1], 2), "prev_close": round(c[-2], 2), "chg_pct": round((c[-1] / c[-2] - 1) * 100, 2),
        "st": "GREEN" if green else "RED", "since": dates[k], "age_td": len(dirs) - 1 - k,
        "line": round(line, 2), "to_flip_pct": round(abs(c[-1] / line - 1) * 100, 2),
        "vs_sma50_pct": round((c[-1] / sma50 - 1) * 100, 2), "vs_sma200_pct": round((c[-1] / sma200 - 1) * 100, 2),
        "ret_20d_pct": round((c[-1] / c[-21] - 1) * 100, 2),
        "recent": [{"date": dates[i], "close": round(c[i], 2), "st": "GREEN" if dirs[i] == "up" else "RED"} for i in range(len(c) - 30, len(c))],
        "flips": [{"date": dates[i], "to": "GREEN" if dirs[i] == "up" else "RED", "close": round(c[i], 2)} for i in range(1, len(dirs)) if dirs[i] != dirs[i - 1]][-6:],
    }
    hrows = [(r[0].strftime("%Y-%m-%d"), r[1], r[2], r[3], r[4]) for r in rows]
    out["ha"] = ha_block(hrows)
    if forming:                                            # today's still-forming bar: provisional HA colour / side / cross, never the confirmed one
        pr = ha_block(hrows + [(forming[0].strftime("%Y-%m-%d"), forming[1], forming[2], forming[3], forming[4])])
        out["ha"]["prov"] = {"colour": pr["colour"], "side": pr["side"], "vs_ema_pct": pr["vs_ema_pct"], "cross_today": pr["xc"]["age"] == 0, "at": now.strftime("%H:%M")}
    out["events"] = events_ahead(now.date(), "dhan" if a.broker == "dhan" else "zerodha" if a.broker == "zerodha" else "zerodha")
    wrote = [b for b in ([a.broker] if a.broker else sorted(OUT)) if write_if_changed(ROOT / OUT[b], out)]
    print("written: " + (", ".join(wrote) if wrote else "nothing (unchanged)"))
    print(f"Nifty 50 {out['as_of']}: close {out['close']} ({out['chg_pct']:+.2f}%), Supertrend {out['st']} since {out['since']} ({out['age_td']} sessions), "
          f"line {out['line']} ({out['to_flip_pct']}% away), vs 200-day {out['vs_sma200_pct']:+.1f}%")


if __name__ == "__main__":
    main()
