"""Save today's live open / high / low / last for the covered-call stocks (ND, provisional Heikin-Ashi, user 2026-11-30).

Usage: python dhan-live/scripts/cc_ohlc.py <raw market_data ohlc text file>
Raw = the Dhan MCP market_data_agent_tool `ohlc` result for {"NSE_EQ": [<security_id of every stock in data/cc_config.json -> universe>]}. The SAME file also feeds cc_prices.py (it carries the LTP).
Writes data/cc_live_ohlc.json {fetched_at, bars{SYMBOL: {open, high, low, last}}}. compute_covered_call.py uses it, same IST day only, to show today's still-forming Heikin-Ashi colour as
PROVISIONAL next to the confirmed one. Dhan's own data only (ND never reads Zerodha). Information only: no rule, signal or order reads it.
"""
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
NUM = r"([\d,]+(?:\.\d+)?)"


def main(path):
    uni = json.loads((DATA / "cc_config.json").read_text())["universe"]
    by_id = {str(v["security_id"]): k for k, v in uni.items()}
    bars = {}
    for sid, ltp, o, h, l in re.findall(r"(\d+):\s*LTP\s*₹?" + NUM + r"\s*\|\s*O\s*" + NUM + r"\s*H\s*" + NUM + r"\s*L\s*" + NUM, Path(path).read_text(encoding="utf-8")):
        if sid in by_id:
            f = lambda x: float(x.replace(",", ""))
            bars[by_id[sid]] = {"open": f(o), "high": f(h), "low": f(l), "last": f(ltp)}
    ist = timezone(timedelta(hours=5, minutes=30))
    (DATA / "cc_live_ohlc.json").write_text(json.dumps({"fetched_at": datetime.now(ist).isoformat(timespec="seconds"), "bars": bars}, indent=1))
    miss = sorted(set(uni) - set(bars))
    print(f"cc_live_ohlc.json: {len(bars)} live bars" + (f"; MISSING {miss}" if miss else ""))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
