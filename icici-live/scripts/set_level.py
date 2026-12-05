"""Override or clear the frozen level of an AZ short option (V2 Phase 2b, user 2026-12-05). Usage:
  python zerodha-live/scripts/set_level.py list
  python zerodha-live/scripts/set_level.py set <TRADINGSYMBOL> <level>
  python zerodha-live/scripts/set_level.py clear <TRADINGSYMBOL>
Then run compute_covered_call.py. Edits only zerodha-live/data/option_trades_v2.json. Information only."""
import json
import sys
from pathlib import Path

F = Path(__file__).resolve().parent.parent / "data" / "option_trades_v2.json"


def main(argv):
    d = json.loads(F.read_text())
    if not argv or argv[0] == "list":
        for k, r in sorted(d["open"].items()):
            print(f"{k:28} {r['label']:5} level {r['level']} ({r['level_src']})" + (f" override {r['level_override']}" if r.get("level_override") else ""))
        return 0
    if len(argv) < 2 or argv[1] not in d["open"]:
        print("unknown contract; run `list`")
        return 1
    if argv[0] == "set":
        d["open"][argv[1]]["level_override"] = float(argv[2])
    elif argv[0] == "clear":
        d["open"][argv[1]]["level_override"] = None
    else:
        print(__doc__)
        return 1
    F.write_text(json.dumps(d, indent=1))
    print("saved; run compute_covered_call.py to apply")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
