"""Self-test of the HA flip x 21 EMA rule (user, 2026-12-03) in compute_covered_call.py: _v2_raw 'hr', _v2_signal 'ha_rule' and the 'HA exit' alert of _ha_alerts.
Flip to RED above its 21 EMA = call sale half size, below = full; flip to GREEN below = BPS half, above = full; shown even when that side is open. Exit: short call + HA green above EMA, short put + HA red below EMA.
Run: python zerodha-live/scripts/test_ha_rule.py"""
import importlib.util
import sys
from datetime import date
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


def raw(hc, spike=0):
    n = len(hc)
    ho = [hc[0]] + list(hc[:-1])
    col = ["green" if hc[i] > ho[i] else "red" for i in range(n)]
    dates = [f"2026-{1 + i // 28:02d}-{(i % 28) + 1:02d}" for i in range(n)]
    hi, lo = [h + 1 for h in hc], [h - 1 for h in hc]
    if spike:   # a wick on the last bar's far side: head on a red candle (high above its open), tail on a green one (low below its open)
        if col[-1] == "red":
            hi[-1] = ho[-1] + spike
        else:
            lo[-1] = ho[-1] - spike
    return cc._v2_raw(hi, lo, list(hc), list(hc), ho, col, dates), col


def sig(hc, legs=(), ban=(), event=False, spike=0):
    r, col = raw(hc, spike)
    s_ = {"symbol": "TST", "spot": hc[-1], "legs": list(legs), "ivp": 60, "event_block": event}
    return cc._v2_signal(s_, {"colour": col[-1], "v2raw": r, "res": hc[-1] + 5, "sup": hc[-1] - 5}, set(ban), date(2026, 12, 3), {"2027-01-27": 100})


up = [100 + i for i in range(60)]
down = [200 - i for i in range(60)]
h = sig(up + [158])["ha_rule"]
check("flip red above EMA = CS half", h and h["side"] == "CS" and h["size"] == "half" and h["flip_pos"] == "above" and h["age"] == 0)
h = sig(down + [150, 149])["ha_rule"]
check("flip red below EMA = CS full", h and h["side"] == "CS" and h["size"] == "full" and h["flip_pos"] == "below")
h = sig(down + [142])["ha_rule"]
check("flip green below EMA = BPS half", h and h["side"] == "BPS" and h["size"] == "half" and h["flip_pos"] == "below")
h = sig(up + [158, 170])["ha_rule"]
check("flip green above EMA = BPS full", h and h["side"] == "BPS" and h["size"] == "full" and h["flip_pos"] == "above")
check("no flip in the last 3 bars = no rule", sig(up)["ha_rule"] is None)
check("flip 3 bars ago is too old", sig(up + [158, 157, 156, 155])["ha_rule"] is None)
ce = {"side": "SHORT", "type": "CE", "strike": 170, "expiry": "2027-01-27", "qty": 100}
h = sig(up + [158], legs=[ce])["ha_rule"]
check("call already open: the call-sale signal is still given (open_same flagged, not blocked)", h and h["open_same"] is True and h["blocks"] == [])
check("F&O ban blocks it", sig(up + [158], ban=["TST"])["ha_rule"]["blocks"] == ["F&O ban"])
check("results window blocks it", sig(up + [158], event=True)["ha_rule"]["blocks"] == ["results / ex-dividend window"])
check("red flip WITH a head (upper wick) = no signal", sig(up + [158], spike=6)["ha_rule"] is None)
check("green flip WITH a tail (lower wick) = no signal", sig(up + [158, 170], spike=6)["ha_rule"] is None)
# exit alerts
ha = {}


def alerts(hc, legs):
    r, col = raw(hc)
    row = {"colour": col[-1], "days": 1, "price": hc[-1], "bar": "2026-12-02", "next_open": hc[-1], "high5": hc[-1] + 2, "low5": hc[-1] - 2, "res": hc[-1] + 5, "sup": hc[-1] - 5,
           "v2raw": r, "res_date": "2026-11-01", "sup_date": "2026-11-01"}
    return cc._ha_alerts([{"symbol": "TST", "colour": "green", "legs": legs}], {"TST": row})


pe = {"side": "SHORT", "type": "PE", "strike": 140, "expiry": "2027-01-27", "qty": 100}
a = [x for x in alerts(up + [158, 170], [ce]) if x["type"] == "HA exit"]
check("short call + HA green above EMA = HA exit (EXIT, CE)", len(a) == 1 and a[0]["level"] == "EXIT" and a[0]["opt_type"] == "CE")
check("...and the softer 'HA green on call' prompt is not duplicated", not [x for x in alerts(up + [158, 170], [ce]) if x["type"] == "HA green on call"])
a = [x for x in alerts(down + [150, 149], [pe]) if x["type"] == "HA exit"]
check("short put + HA red below EMA = HA exit (EXIT, PE)", len(a) == 1 and a[0]["level"] == "EXIT" and a[0]["opt_type"] == "PE")
check("short call but HA green BELOW the EMA = no HA exit", not [x for x in alerts(down + [142], [ce]) if x["type"] == "HA exit"])
check("short put but HA red ABOVE the EMA = no HA exit", not [x for x in alerts(up + [158], [pe]) if x["type"] == "HA exit"])
check("no short leg = no HA exit", not [x for x in alerts(up + [158, 170], []) if x["type"] == "HA exit"])
sys.exit(1 if fails else 0)
