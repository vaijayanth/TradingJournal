"""Self-test of the Heikin-Ashi x 21 EMA cross in zerodha-live/scripts/compute_covered_call.py (_v2_raw 'ema_x'), added 2026-12-03 (user: 'entry signals of Heikin-Ashi candle crossing 21 EMA').
Up-cross (HA close from <= EMA21 to > EMA21 within the last 3 completed bars) -> BPS; down-cross -> CS; older than 2 bars or no cross -> None. Run: python zerodha-live/scripts/test_ema_cross.py"""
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


def raw(hc):
    n = len(hc)
    ho = [hc[0]] + list(hc[:-1])
    col = [1 if hc[i] > ho[i] else -1 for i in range(n)]
    dates = [f"2026-01-{(i % 28) + 1:02d}" for i in range(n)]
    return cc._v2_raw([h + 1 for h in hc], [h - 1 for h in hc], list(hc), list(hc), ho, col, dates)


down = [200 - i for i in range(60)]                    # steady decline: HA close stays below its EMA
up = [100 + i for i in range(60)]                      # steady rise: HA close stays above its EMA
check("steady decline: no cross", raw(down)["ema_x"] is None)
check("steady rise: no cross", raw(up)["ema_x"] is None)
r = raw(down + [210])
check("a jump above the EMA on the last bar = BPS, age 0", r["ema_x"] and r["ema_x"]["side"] == "BPS" and r["ema_x"]["age"] == 0)
r = raw(down + [210, 211])
check("the same cross one bar earlier = BPS, age 1", r["ema_x"] and r["ema_x"]["side"] == "BPS" and r["ema_x"]["age"] == 1)
r = raw(down + [210, 211, 212])
check("the cross two bars earlier = BPS, age 2", r["ema_x"] and r["ema_x"]["age"] == 2)
r = raw(down + [210, 211, 212, 213])
check("a cross three bars earlier is no longer a signal", r["ema_x"] is None)
r = raw(up + [60])
check("a drop below the EMA on the last bar = CS, age 0", r["ema_x"] and r["ema_x"]["side"] == "CS" and r["ema_x"]["age"] == 0)
check("the EMA and the distance are reported", r["ema_x"] and r["ema_x"]["ema"] > 0 and isinstance(r["ema_x"]["dist_pct"], float))
check("fewer than 40 bars: no signal and no crash", raw([100 + (i % 3) for i in range(30)])["ema_x"] is None)
print("\nALL EMA-CROSS TESTS PASSED" if not fails else f"\n{len(fails)} FAILED: {fails}")
sys.exit(1 if fails else 0)
