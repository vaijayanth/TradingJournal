"""Self-test of the V2 phase 2a spread logic in zerodha-live/scripts/compute_covered_call.py (_mark_spreads, spread_alerts), added 2026-12-03.
Rules (user, 2026-12-03 'kickstart phase 2'): a short whose same-stock, same-expiry, same-type long legs on the protective side (put: lower strike, call: higher) cover its
quantity is a spread; spread alerts: PROFIT when the spread's value is <= 40% of its credit, EXIT when >= 2x the credit. Run: python zerodha-live/scripts/test_spread_alerts.py"""
import importlib.util
import sys
from pathlib import Path

spec = importlib.util.spec_from_file_location("cc", Path(__file__).resolve().parent / "compute_covered_call.py")
cc = importlib.util.module_from_spec(spec)
sys.argv = ["x"]
spec.loader.exec_module(cc)
fails = []


def check(name, ok):
    print(("PASS " if ok else "FAIL ") + name)
    if not ok:
        fails.append(name)


ND = False


def leg(strike, side, qty, avg, ltp, typ="PE", exp="2026-12-29"):
    d = {"symbol": "AAA", "expiry": exp, "strike": float(strike), "type": typ, "side": side, "qty": qty, "ltp": ltp, "pnl_rs": 0.0}
    if ND:
        d["sell_avg"], d["buy_avg"] = (avg, None) if side == "SHORT" else (None, avg)
    else:
        d["avg"] = avg
    return d


def alerts(legs):
    return cc.spread_alerts("AAA", cc._mark_spreads(legs))


# put spread: sold 100 @ 10, bought 90 @ 4 -> credit 6 per share
ps = [leg(100, "SHORT", 50, 10, 6), leg(90, "LONG", 50, 4, 2)]
g = cc._mark_spreads(ps)
check("put spread: the short is marked as a spread", ps[0]["spread"] is True and len(g) == 1)
check("put spread inside its limits raises nothing", alerts([leg(100, "SHORT", 50, 10, 6), leg(90, "LONG", 50, 4, 2)]) == [])
a = alerts([leg(100, "SHORT", 50, 10, 4), leg(90, "LONG", 50, 4, 1.8)])   # value 2.2 <= 40% of 6 (2.4)
check("spread profit: value 2.2 against credit 6 is 63% earned -> PROFIT", len(a) == 1 and a[0]["type"] == "Spread profit" and a[0]["level"] == "PROFIT")
a = alerts([leg(100, "SHORT", 50, 10, 4.1), leg(90, "LONG", 50, 4, 1.6)])   # value 2.5 > 2.4
check("spread profit: value 2.5 (58% earned) is below the 60% target -> nothing", a == [])
a = alerts([leg(100, "SHORT", 50, 10, 16), leg(90, "LONG", 50, 4, 3)])   # value 13 >= 12
check("spread loss: value 13 against credit 6 (>= 2x) -> EXIT", len(a) == 1 and a[0]["type"] == "Spread 2x loss" and a[0]["level"] == "EXIT")
a = alerts([leg(100, "SHORT", 50, 10, 15), leg(90, "LONG", 50, 4, 3.5)])   # value 11.5 < 12
check("spread loss: value 11.5 (< 2x credit 12) -> nothing", a == [])
# call spread: sold 200 @ 8, bought 210 @ 3 -> credit 5
cs = [leg(200, "SHORT", 40, 8, 5, "CE"), leg(210, "LONG", 40, 3, 2, "CE")]
cc._mark_spreads(cs)
check("call spread: the short is marked (long call ABOVE the short)", cs[0]["spread"] is True)
cw = [leg(200, "SHORT", 40, 8, 5, "CE"), leg(190, "LONG", 40, 3, 2, "CE")]
cc._mark_spreads(cw)
check("a long call BELOW the short call is not a hedge: the short stays naked", cw[0]["spread"] is False)
pw = [leg(100, "SHORT", 50, 10, 6), leg(110, "LONG", 50, 4, 2)]
cc._mark_spreads(pw)
check("a long put ABOVE the short put is not a hedge: the short stays naked", pw[0]["spread"] is False)
half = [leg(100, "SHORT", 50, 10, 6), leg(90, "LONG", 25, 4, 2)]
cc._mark_spreads(half)
check("a hedge covering only half the quantity leaves the short naked", half[0]["spread"] is False)
over = [leg(100, "SHORT", 50, 10, 6), leg(90, "LONG", 100, 4, 2)]
cc._mark_spreads(over)
check("an over-hedge still makes it a spread", over[0]["spread"] is True)
other = [leg(100, "SHORT", 50, 10, 6), leg(90, "LONG", 50, 4, 2, exp="2027-01-26")]
cc._mark_spreads(other)
check("a long in a different expiry is not a hedge", other[0]["spread"] is False)
naked = [leg(100, "SHORT", 50, 10, 6)]
check("a naked short raises no spread alert and stays naked", alerts(naked) == [] and naked[0]["spread"] is False)
check("a long-only position raises nothing", alerts([leg(90, "LONG", 50, 4, 2)]) == [])
check("a spread with no net credit (hedge cost >= short) raises nothing", alerts([leg(100, "SHORT", 50, 4, 9), leg(90, "LONG", 50, 4, 1)]) == [])
two = [leg(100, "SHORT", 50, 10, 4), leg(90, "LONG", 50, 4, 1.8), leg(120, "SHORT", 30, 6, 6, "CE"), leg(130, "LONG", 30, 2, 2, "CE")]
a = alerts(two)
check("a put spread and a call spread on one stock are judged separately", len(a) == 1 and a[0]["opt_type"] == "PE")
check("the alert carries the whole structure's P&L and the strike", "structure P&L" in a[0]["concern"] and a[0]["strike"] == 100.0)
print("\nALL SPREAD TESTS PASSED" if not fails else f"\n{len(fails)} FAILED: {fails}")
sys.exit(1 if fails else 0)
