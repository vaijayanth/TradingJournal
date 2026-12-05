"""V2 journal for AZ (V2 Phase 2b, user 2026-12-05): open trades with their frozen level and entry context, closed trades with P&L and exit reason, and a summary
by exit reason, structure and score bucket (recalibrate the weights after about 50 closed trades). Reads zerodha-live/data/option_trades_v2.json. Read-only.
Usage: python zerodha-live/scripts/option_journal.py [--open]"""
import json
import sys
from collections import defaultdict
from pathlib import Path

F = Path(__file__).resolve().parent.parent / "data" / "option_trades_v2.json"


def bucket(sc):
    return "n/a" if sc is None else "70+" if sc >= 70 else "50-69" if sc >= 50 else "<50"


def main(argv):
    d = json.loads(F.read_text())
    op, cl = d["open"], d["closed"]
    print(f"V2 journal as of {d['as_of']}: {len(op)} open shorts, {len(cl)} closed")
    if "--open" in argv:
        for k, r in sorted(op.items()):
            print(f"  {k:26} {r['label']:5} first seen {r['first_seen']} level {r.get('level_override') or r['level']} score {r['v2'].get('score')}")
    if not cl:
        print("no closed trades tracked yet (closures are recorded from the first fresh positions pull after go-live)")
        return 0
    for title, keyf in (("exit reason", lambda r: r["exit_reason"]), ("structure", lambda r: r["label"]), ("score bucket", lambda r: bucket(r["v2"].get("score")))):
        g = defaultdict(list)
        for r in cl:
            g[keyf(r)].append(r.get("pnl_rs"))
        print(f"by {title}:")
        for k, v in sorted(g.items()):
            known = [x for x in v if x is not None]
            print(f"  {k:28} n {len(v):3}  P&L Rs{sum(known):>10,.0f}  ({len(v) - len(known)} without P&L)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
