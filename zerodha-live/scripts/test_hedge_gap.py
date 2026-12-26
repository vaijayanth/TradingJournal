"""Hedge-gap marker (user, 2026-12-26): listed strikes strictly between a short and the long legs that cover it."""
import importlib.util, pathlib
here = pathlib.Path(__file__).parent
spec = importlib.util.spec_from_file_location("ccc", here / "compute_covered_call.py"); c = importlib.util.module_from_spec(spec); spec.loader.exec_module(c)
M = {"X": {"strikes": {"E": {"PE": [90., 95., 100., 105., 110., 115.]}}}}
L = lambda side, k, q: {"symbol": "X", "type": "PE", "expiry": "E", "side": side, "strike": k, "qty": q}
def gap(legs):
    c._mark_hedge_gap("X", legs, M); return [l["hedge_gap"] for l in legs if l["side"] == "SHORT"]
assert gap([L("SHORT", 105, 100), L("LONG", 100, 100)]) == [0]          # adjacent strike
assert gap([L("SHORT", 105, 100), L("LONG", 95, 100)]) == [1]           # one strike between: allowed
assert gap([L("SHORT", 105, 100), L("LONG", 90, 100)]) == [2]           # two between: too far
assert gap([L("SHORT", 105, 100)]) == [None]                            # no hedge
assert gap([L("SHORT", 105, 100), L("LONG", 100, 50)]) == [None]        # partly hedged
assert gap([L("SHORT", 105, 100), L("LONG", 100, 50), L("LONG", 90, 50)]) == [2]   # covered by two longs, the far one counts
assert gap([L("SHORT", 107.5, 100), L("LONG", 100, 100)]) == [None]     # strike not in the list
print("test_hedge_gap OK")
