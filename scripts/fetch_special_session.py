"""Store the NSE bars of a special trading session (Muhurat, Sunday / holiday special sessions) in market-data/special_sessions.json.

Why (user, 2026-12-07: WIPRO showed a Supertrend entry that TradingView had flipped green on 26 Nov): Yahoo and the backtester drop
sessions that fall on a weekend (the 8 Nov 2026 Diwali Muhurat session), TradingView and Zerodha keep them. One extra low-range bar
changes Wilder's ATR by about 2%, enough to move a Supertrend line across a close that sits within 0.2% of it. The broker scripts
(`special_sessions.merge`) insert these bars into Yahoo history before every Supertrend recompute.

Usage:  python scripts/fetch_special_session.py 2026-11-08 [--label "Diwali Muhurat"]
Source: NSE cash bhavcopy sec_bhavdata_full_DDMMYYYY.csv (nsearchives.nseindia.com). Idempotent: re-running a date replaces it.
Add every announced special session (the NSE circular lists them) once; the file is shared market data like iv_history.json.
"""
import argparse
import csv
import io
import json
import urllib.request
from datetime import datetime
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "market-data" / "special_sessions.json"
SERIES = {"EQ", "BE", "BZ", "SM", "ST"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("date", help="YYYY-MM-DD")
    ap.add_argument("--label", default="special session")
    ap.add_argument("--file", help="use a local bhavcopy csv instead of downloading")
    a = ap.parse_args()
    d = datetime.strptime(a.date, "%Y-%m-%d")
    if a.file:
        text = Path(a.file).read_text()
    else:
        url = f"https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_{d:%d%m%Y}.csv"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        text = urllib.request.urlopen(req, timeout=60).read().decode()
    bars = {}
    for r in csv.DictReader(io.StringIO(text), skipinitialspace=True):
        r = {k.strip(): (v or "").strip() for k, v in r.items()}
        if r.get("SERIES") not in SERIES:
            continue
        try:
            o, h, l, c, v = (float(r["OPEN_PRICE"]), float(r["HIGH_PRICE"]), float(r["LOW_PRICE"]), float(r["CLOSE_PRICE"]), float(r["TTL_TRD_QNTY"]))
        except (KeyError, ValueError):
            continue
        if v > 0 and r["SYMBOL"] not in bars:     # first series wins (EQ before BE)
            bars[r["SYMBOL"]] = [o, h, l, c, int(v)]
    doc = json.loads(OUT.read_text()) if OUT.exists() else {}
    doc[a.date] = {"label": a.label, "source": "NSE sec_bhavdata_full bhavcopy", "bars": bars}
    OUT.write_text(json.dumps(doc, separators=(",", ":")))
    print(f"{a.date}: {len(bars)} symbols stored in {OUT.relative_to(OUT.parent.parent)}")


if __name__ == "__main__":
    main()
