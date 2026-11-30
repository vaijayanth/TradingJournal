"""Save today's live open / high / low / last for the stocks with open option legs (provisional Heikin-Ashi, user 2026-11-30).

Usage: python zerodha-live/scripts/cc_ohlc.py <raw market ohlc json file>
The raw file is the Zerodha MCP `market` `mode: "ohlc"` output for NSE:<SYMBOL> of every stock with an open option leg. The SAME file also feeds cc_prices.py (it carries last_price).
Writes data/cc_live_ohlc.json {fetched_at, bars{SYMBOL: {open, high, low, last}}}. compute_covered_call.py uses it, same IST day only, to show today's still-forming Heikin-Ashi colour
as PROVISIONAL next to the confirmed one. Zerodha's own data only (AZ never reads Dhan). Information only: no rule, signal or order reads it.
"""
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"


def main(path):
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    raw = raw.get("data", raw)
    bars = {}
    for k, v in raw.items():
        o = v.get("ohlc") or {}
        if v.get("last_price") and o.get("open") and o.get("high") and o.get("low"):
            bars[k.split(":", 1)[1]] = {"open": o["open"], "high": o["high"], "low": o["low"], "last": v["last_price"]}
    ist = timezone(timedelta(hours=5, minutes=30))
    (DATA / "cc_live_ohlc.json").write_text(json.dumps({"fetched_at": datetime.now(ist).isoformat(timespec="seconds"), "bars": bars}, indent=1))
    print(f"cc_live_ohlc.json: {len(bars)} live bars")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
