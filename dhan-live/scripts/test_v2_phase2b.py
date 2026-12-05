"""Self-test of V2 Phase 2b (v2_phase2b.py), 2026-12-05. Run: python zerodha-live/scripts/test_v2_phase2b.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import v2_phase2b as p  # noqa: E402

fails = []


def check(n, ok):
    print(("PASS " if ok else "FAIL ") + n)
    if not ok:
        fails.append(n)


def stock(spot=100, legs=None, res=110, sup=90):
    return {"symbol": "AAA", "spot": spot, "ha_res": res, "ha_sup": sup, "ha_high5": 112, "ha_colour": "red", "ivp": 50, "v2": {"score": 72, "side": "CS", "parts": {}}, "legs": legs or []}


def leg(typ, strike, side="SHORT", exp="2026-12-29", ltp=5, avg=10, spread=False):
    return {"tradingsymbol": f"AAA26DEC{strike}{typ}", "expiry": exp, "strike": float(strike), "type": typ, "side": side, "qty": 100, "avg": avg, "ltp": ltp, "spread": spread}


check("call level = HA resistance", p.pick_level("CE", 100, 110, 90, 112) == (110, "ha_res"))
check("call already through resistance falls back to 5-day high", p.pick_level("CE", 115, 110, 90, 120) == (120, "ha_high5"))
check("put level = HA support", p.pick_level("PE", 100, 110, 90, 112) == (90, "ha_sup"))
s = [stock(legs=[leg("CE", 120)])]
st = p.track(s, None, "2026-12-05", "2026-12-05T10:00:00", None, {"AAA": 2.0})
check("freeze at first sight", st["open"]["AAA26DEC120CE"]["level"] == 110 and s[0]["legs"][0]["v2_level"] == 110)
st2 = p.track([stock(spot=105, res=130, legs=[leg("CE", 120)])], st, "2026-12-06", "2026-12-06T10:00:00", None, {"AAA": 2.0})
check("level stays frozen", st2["open"]["AAA26DEC120CE"]["level"] == 110)
s = [stock(spot=112, legs=[leg("CE", 120)])]
st3 = p.track(s, st2, "2026-12-06", "2026-12-06T10:00:00", None, {"AAA": 2.0})
check("112 is beyond 110 + 0.5*2", len(p.level_break_alerts(s, st3)) == 1)
s = [stock(spot=110.9, legs=[leg("CE", 120)])]
check("110.9 not beyond 111", not p.level_break_alerts(s, p.track(s, st2, "2026-12-06", "2026-12-06T10:00:00", None, {"AAA": 2.0})))
s = [stock(spot=112.5, legs=[leg("CE", 120)])]
a = p.level_break_alerts(s, p.track(s, st2, "2026-12-06", "2026-12-06T10:00:00", None, {"AAA": 2.0}))
check("call close 112.5 breaks 110 + 1 ATR buffer", len(a) == 1 and a[0]["level"] == "EXIT" and a[0]["type"] == "Level break")
s = [stock(spot=112.5, legs=[leg("CE", 120, ltp=3.5)])]
check("suppressed once 60% captured", not p.level_break_alerts(s, p.track(s, st2, "2026-12-06", "2026-12-06T10:00:00", None, {"AAA": 2.0})))
ov = {**st2, "open": {k: {**v, "level_override": 118} for k, v in st2["open"].items()}}
s = [stock(spot=112.5, legs=[leg("CE", 120)])]
check("override replaces the level", not p.level_break_alerts(s, p.track(s, ov, "2026-12-06", "2026-12-06T10:00:00", None, {"AAA": 2.0})) and s[0]["legs"][0]["v2_level_src"] == "override")
pe = [stock(spot=87, legs=[leg("PE", 80)])]
stp = p.track(pe, None, "2026-12-05", "2026-12-05T10:00:00", None, {"AAA": 2.0})
check("put frozen at support 90 and breaks below 89", stp["open"]["AAA26DEC80PE"]["level"] == 90 and len(p.level_break_alerts(pe, stp)) == 1)
d = p.spread_dte_alerts([stock(legs=[leg("PE", 80, spread=True, exp="2026-12-20"), leg("PE", 70, "LONG", exp="2026-12-20")])], "2026-12-05")
check("15 days = Spread 21 DTE", len(d) == 1 and d[0]["type"] == "Spread 21 DTE")
d = p.spread_dte_alerts([stock(legs=[leg("PE", 80, spread=True, exp="2026-12-10")])], "2026-12-05")
check("5 days = Spread 7 DTE", d and d[0]["type"] == "Spread 7 DTE")
check("naked short gets no DTE alert", not p.spread_dte_alerts([stock(legs=[leg("CE", 120, exp="2026-12-10")])], "2026-12-05"))
check("25 days = no alert", not p.spread_dte_alerts([stock(legs=[leg("PE", 80, spread=True, exp="2026-12-30")])], "2026-12-05"))
led = {"entries": [{"date": "2026-12-07", "contract": "AAA26DEC120CE", "pnl_rs": 800.0, "reason": "profit target"}]}
stc = p.track([stock(legs=[])], st2, "2026-12-07", "2026-12-07T10:00:00", led, {})
check("journal closes with ledger P&L and reason", not stc["open"] and stc["closed"][0]["pnl_rs"] == 800.0 and stc["closed"][0]["exit_reason"] == "profit target")
stn = p.track([stock(legs=[])], st2, "2026-12-07", "2026-11-20T10:00:00", led, {})
check("stale positions pull closes nothing", len(stn["open"]) == 1 and not stn["closed"])
print("ALL PASS" if not fails else f"{len(fails)} FAILED")
sys.exit(1 if fails else 0)
