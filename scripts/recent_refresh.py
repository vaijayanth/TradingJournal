"""Was this broker refreshed within the last N hours? (user, 2026-12-07: 'if I invoke a refresh skill, check if I did it within the last 2 hours and ask whether I want to run; balance token cost against freshness')

  python scripts/recent_refresh.py --broker dhan|zerodha|icici [--hours 2]

Prints one line and exits 10 when the latest refresh stamp is younger than --hours (the skill then asks the user), 0 when it is older or unknown.
Exits 11 when NOTHING NEW CAN HAVE ARRIVED (user, 2026-12-07: 'if I ask refresh zerodha and dhan where there are no further updates, say end of day before market open, then you need to prompt me'): the market is closed now (outside Mon-Fri 09:15-15:30 IST) and the last refresh stamp is already after the close (15:45 IST) of the latest completed weekday session, so no new session and no trading has happened since. 11 wins over 10. Exchange holidays come from market-data/nse_holidays.json (a holiday missing from that file is treated as a session).
The stamp is the newest of the broker's own holdings / positions pull, signals build and live-price pull (all in that broker's folder, nothing shared).
Read-only.
"""
import argparse
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
IST = timezone(timedelta(hours=5, minutes=30))
FILES = {
    "dhan": [("dhan-live/data/holdings_snapshot.json", "fetched_at"), ("dhan-live/dhan_live_signals.json", "generated_at"), ("dhan-live/data/cc_live_prices.json", "fetched_at")],
    "zerodha": [("zerodha-live/data/holdings_snapshot.json", "fetched_at"), ("zerodha-live/zerodha_live_signals.json", "generated_at"), ("zerodha-live/data/cc_live_prices.json", "fetched_at")],
    "icici": [("icici-live/icici_live_signals.json", "generated_at"), ("icici-live/covered_call_signals.json", "generated_at")],
}


def stamp(path, key):
    try:
        v = json.loads((ROOT / path).read_text()).get(key)
        t = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
        return t if t.tzinfo else t.replace(tzinfo=IST)
    except Exception:  # noqa: BLE001
        return None

def _holidays():
    try:
        return set(json.loads((ROOT / "market-data" / "nse_holidays.json").read_text()).get("holidays", []))
    except Exception:  # noqa: BLE001
        return set()


HOL = _holidays()


def is_td(d):
    """Trading day = Mon-Fri and not an NSE holiday listed in market-data/nse_holidays.json (user, 2026-12-26)."""
    return d.weekday() < 5 and d.isoformat() not in HOL


def last_session_close(now):
    """The 15:45 IST close stamp of the latest weekday session that has closed by `now` (IST)."""
    d = now.date()
    while True:
        if is_td(d):
            c = datetime(d.year, d.month, d.day, 15, 45, tzinfo=IST)
            if c <= now:
                return c
        d -= timedelta(days=1)


def market_open(now):
    t = now.hour * 60 + now.minute
    return is_td(now.date()) and 9 * 60 + 15 <= t < 15 * 60 + 30


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--broker", required=True, choices=sorted(FILES))
    ap.add_argument("--hours", type=float, default=2.0)
    a = ap.parse_args()
    found = [t for t in (stamp(p, k) for p, k in FILES[a.broker]) if t]
    if not found:
        print("no refresh stamp found: run the refresh")
        return 0
    last = max(found)
    age = datetime.now(timezone.utc) - last.astimezone(timezone.utc)
    mins = int(age.total_seconds() // 60)
    when = last.astimezone(IST).strftime("%a %d %b %H:%M IST")
    now = datetime.now(IST)
    if os.environ.get("REFRESH_NOW"):
        now = datetime.fromisoformat(os.environ["REFRESH_NOW"]).replace(tzinfo=IST)
        age = now - last.astimezone(IST)
        mins = int(age.total_seconds() // 60)
    close = last_session_close(now)
    if not market_open(now) and last.astimezone(IST) >= close:
        print(f"NOTHING NEW: {a.broker} was refreshed {when}, after the {close.strftime('%a %d %b')} close, and the market has not traded since: a refresh would return the same data. Ask the user whether to run it anyway")
        return 11
    if age < timedelta(hours=a.hours):
        print(f"RECENT: {a.broker} was refreshed {mins} min ago ({when}), inside the {a.hours:g}-hour window: ask the user whether to run it again")
        return 10
    print(f"OK to run: {a.broker} last refreshed {mins // 60} h {mins % 60} min ago ({when})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
