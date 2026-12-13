"""Self-test of the strategy v3 signals (v3_signals.py, 2026-12-05). Run: python <broker>-live/scripts/test_v3_signals.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import v3_signals as v  # noqa: E402

fails = []


def check(n, ok):
    print(("PASS " if ok else "FAIL ") + n)
    if not ok:
        fails.append(n)


def bar(colour="red", pos="below", cross=None, flip=False, clean=True, date="2026-12-04"):
    return {"colour": colour, "pos": pos, "cross": cross, "flip": flip, "wick": 0.0 if clean else 30.0, "body": 60.0, "clean": clean, "date": date}


def row(bars, prov=None):
    r = {"v3raw": {"bars": bars, "last": {"hc": 100.0, "ema": 101.0, "colour": bars[0]["colour"]}}}
    if prov:
        r.update(prov)
    return r


def leg(t, strike, side="SHORT", qty=100, exp="2026-12-29"):
    return {"type": t, "strike": float(strike), "side": side, "qty": qty, "expiry": exp}


def stock(legs=None, **k):
    return {"symbol": "AAA", "legs": legs or [], **k}


idle = [bar("red", "below", "down", True), bar("green", "below"), bar("green", "above")]
e = v.signals(stock(), row(idle), set())["entries"]
check("clean red cross down, nothing open = call-sale entry", len(e) == 1 and e[0]["side"] == "CS" and e[0]["kind"] == "entry" and e[0]["how"] == "crossed")
e = v.signals(stock([leg("CE", 120)]), row(idle), set())["entries"]
check("same with a short call open = add", e[0]["kind"] == "add")
unclean = [bar("red", "below", "down", True, clean=False), bar("green", "below"), bar("green", "above")]
check("an unclean candle still gives an entry on a cross (clean rule removed 2026-12-13)", bool(v.signals(stock(), row(unclean), set())["entries"]))
flip = [bar("red", "below", None, True), bar("red", "below"), bar("red", "below")]
e = v.signals(stock(), row(flip), set())["entries"]
check("a colour flip with no cross is NO entry (flip retired 2026-12-13)", not e)
up = [bar("green", "above", "up", True), bar("red", "above"), bar("red", "below")]
e = v.signals(stock(), row(up), set())["entries"]
check("clean green cross up = BPS entry", len(e) == 1 and e[0]["side"] == "BPS")
check("F&O ban shows as a block", v.signals(stock(), row(idle), {"AAA"})["entries"][0]["blocks"] == ["F&O ban"])
check("event window shows as a block", v.signals(stock(event_block=True), row(idle), set())["entries"][0]["blocks"] == ["results / ex-dividend window"])
# hedge on a short call
g = [bar("green", "above", "up", True), bar("red", "below"), bar("red", "below")]
h = v.signals(stock([leg("CE", 120)]), row(g), set())
check("short call + clean green above EMA = hedge signal", h["hedge"] and h["hedge"]["side"] == "CS" and not h["release"])
h = v.signals(stock([leg("CE", 120), leg("CE", 115, "LONG")]), row(g), set())
check("a long call BELOW the short = hedged, no hedge signal", h["hedge"] is None and h["open"]["call_hedged"])
h = v.signals(stock([leg("CE", 120), leg("CE", 130, "LONG")]), row(g), set())
check("a long call ABOVE (bear call spread) is not the v3 hedge", h["hedge"] is not None and not h["open"]["call_hedged"])
# release
r1 = [bar("red", "above", None, True), bar("green", "above"), bar("green", "above")]
h = v.signals(stock([leg("CE", 120), leg("CE", 115, "LONG")]), row(r1), set())
check("hedged call + clean red (any side of the EMA) = release", h["release"] and h["release"]["side"] == "CS")
r2 = [bar("green", "above"), bar("red", "above"), bar("green", "above")]
check("a fresher clean green above the EMA cancels the release", v.signals(stock([leg("CE", 120), leg("CE", 115, "LONG")]), row(r2), set())["release"] is None)
# put side mirror
pg = [bar("red", "below", "down", True), bar("green", "above"), bar("green", "above")]
h = v.signals(stock([leg("PE", 100), leg("PE", 90, "LONG")]), row(pg), set())
check("BPS with only its protective put below = hedge signal on clean red below EMA", h["hedge"] and h["hedge"]["side"] == "BPS" and not h["open"]["put_hedged"])
h = v.signals(stock([leg("PE", 100), leg("PE", 90, "LONG"), leg("PE", 105, "LONG")]), row(pg), set())
check("a long put ABOVE the short = put hedge held", h["open"]["put_hedged"] and h["hedge"] is None)
pr = [bar("green", "below", None, True), bar("red", "below"), bar("red", "below")]
h = v.signals(stock([leg("PE", 100), leg("PE", 105, "LONG")]), row(pr), set())
check("hedged put + clean green = release", h["release"] and h["release"]["side"] == "BPS")
# provisional
pv = row([bar("green", "above"), bar("green", "above"), bar("green", "above")], {"prov_colour": "red", "prov_close": 96.0, "next_open": 104.0, "live_high": 104.0, "live_low": 95.0})
pv["v3raw"]["last"] = {"hc": 103.0, "ema": 101.0, "colour": "green"}
e = v.signals(stock(), pv, set())["entries"]
check("today's forming clean red bar under the EMA = provisional entry (age -1)", e and e[0]["prov"] and e[0]["age"] == -1 and e[0]["side"] == "CS")
al = v.alerts([{**stock([leg("CE", 120)]), "v3": v.signals(stock([leg("CE", 120)]), row(g), set()), "symbol": "AAA"}])
check("hedge signal becomes a WARN alert on the short leg", len(al) == 1 and al[0]["type"] == "Hedge signal" and al[0]["level"] == "WARN" and al[0]["strike"] == 120.0)
# crossing age (user, 2026-12-06): flat then a 3-bar rise through the EMA
import datetime as _dt
_n = 60; _hc = [100.0] * 50 + [90.0] * 5 + [101.0, 103.0, 105.0, 107.0, 109.0]   # below the EMA, then crosses up on bar 55
_ho = [h - 0.5 for h in _hc]; _col = ["green" if _hc[i] >= _ho[i] else "red" for i in range(_n)]
_dates = [_dt.date(2026, 1, 1) + _dt.timedelta(days=i) for i in range(_n)]
_r = v.v3raw(_hc, _hc, _hc, _hc, _ho, _col, _dates)
check("crossing age counts bars since the cross", _r["xc"] and _r["xc"]["side"] == "above" and _r["xc"]["age"] == 4 and _r["xc"]["colour"] == "green")
_s = v.signals({"symbol": "X", "legs": []}, {"v3raw": _r}, set())
check("signals carries xc", _s["xc"]["age"] == 4)
# validity of old setups (user, 2026-12-07: LTM)
old_cs = [bar("green", "above", "up", True, date="2026-12-07"), bar("red", "below", "down", True, date="2026-12-04"), bar("green", "above", date="2026-12-03")]
e = [x for x in v.signals(stock(), row(old_cs), set())["entries"] if x["side"] == "CS"]
check("old CS setup is invalid once a later completed bar crossed back above the EMA", e and e[0]["age"] == 1 and e[0]["valid"] is False and "above" in e[0]["invalid"])
old_ok = [bar("red", "below", None, False, clean=False, date="2026-12-07"), bar("red", "below", "down", True, date="2026-12-04"), bar("green", "above", date="2026-12-03")]
e = v.signals(stock(), row(old_ok), set())["entries"]
check("old CS setup stays valid while every later bar is still below the EMA", e and e[0]["age"] == 1 and e[0]["valid"] is True)
prov = {"prov_colour": "green", "prov_close": 103.0, "next_open": 99.0, "live_high": 104.0, "live_low": 98.5}
r = row(old_ok, prov); r["v3raw"]["last"] = {"hc": 100.0, "ema": 101.0, "colour": "red"}
e = v.signals(stock(), r, set())["entries"]
check("old CS setup is invalid when today's forming bar closes above the EMA", [x for x in e if x["side"] == "CS" and x["age"] == 1 and x["valid"] is False])
check("a fresh setup (age 0) is always valid", v.signals(stock(), row(idle), set())["entries"][0]["valid"] is True)
old_bps = [bar("red", "below", "down", True, date="2026-12-07"), bar("green", "above", "up", True, date="2026-12-04"), bar("red", "below", date="2026-12-03")]
e = [x for x in v.signals(stock(), row(old_bps), set())["entries"] if x["side"] == "BPS"]
check("old BPS setup is invalid once a later bar crossed back below the EMA", e and e[0]["valid"] is False and "below" in e[0]["invalid"])

print("ALL PASS" if not fails else f"{len(fails)} FAILED")
sys.exit(1 if fails else 0)
