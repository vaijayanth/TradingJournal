"""Gate: the insights box must be rewritten in the same refresh (user, 2026-12-10: 'why is this not updated').
Usage: python scripts/insights_fresh.py --broker dhan|zerodha
Exit 0 = insights.json written today (IST) AFTER the newest signals/live-price stamp of this refresh. Exit 12 = stale: write it, run verify_insights.py, then commit.
"""
import argparse, json, sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

IST = timezone(timedelta(hours=5, minutes=30))
ROOT = Path(__file__).resolve().parent.parent

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--broker", required=True, choices=["dhan", "zerodha", "icici"]); a = ap.parse_args()
    d = ROOT / f"{a.broker}-live"
    try:
        w = datetime.fromisoformat(json.loads((d / "insights.json").read_text())["written_at"])
    except Exception as e:
        print(f"INSIGHTS STALE: cannot read insights.json written_at ({e})"); sys.exit(12)
    stamps = []
    for f in ("data/last_run.json", "data/holdings_snapshot.json"):
        try:
            j = json.loads((d / f).read_text()); t = j.get("fetched_at") or j.get("saved_at")
            if t: stamps.append(datetime.fromisoformat(t))
        except Exception:
            pass
    if w.astimezone(IST).date() < datetime.now(IST).date() or (stamps and w < max(stamps) - timedelta(minutes=1)):
        print(f"INSIGHTS STALE: insights.json written {w.astimezone(IST):%d %b %H:%M} IST, older than this refresh. Rewrite it (insights-narrator.md), run verify_insights.py, then commit.")
        sys.exit(12)
    print("insights fresh")

main()
