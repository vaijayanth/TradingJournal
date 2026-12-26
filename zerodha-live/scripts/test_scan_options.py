"""Every check in scan_options.py must still fire (and a clean book must raise nothing). Run: python zerodha-live/scripts/test_scan_options.py"""
import json
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
IST = timezone(timedelta(hours=5, minutes=30))
NOW = datetime.now(IST)
TS = NOW.isoformat(timespec="seconds")
EARLIER = (NOW - timedelta(days=3)).isoformat(timespec="seconds")


def leg(sym, strike, typ, side, qty, avg, ltp, exp="2026-12-29"):
    mon = {"12": "DEC", "11": "NOV"}[exp[5:7]]
    return {"symbol": sym, "expiry": exp, "strike": float(strike), "type": typ, "side": side, "qty": qty, "avg": avg, "ltp": ltp,
            "pnl_rs": (avg - ltp) * qty if side == "SHORT" else (ltp - avg) * qty, "tradingsymbol": f"{sym}{exp[2:4]}{mon}{strike}{typ}"}


def gtt(i, ts, trig, side="BUY", qty=100, price=None):
    return {"id": i, "type": "two-leg", "created_at": TS, "expires_at": None, "tradingsymbol": ts, "last_price": 1, "triggers": trig,
            "orders": [{"side": side, "qty": qty, "price": price or max(trig), "product": "NRML", "order_type": "LIMIT"}]}


def run(legs, gtts=(), triggered=(), orders=(), scan=(), stale_orders=False):
    d = Path(tempfile.mkdtemp())
    (d / "cc_config.json").write_text(json.dumps({"rules": {"stop_premium_multiple": 3}, "track_from": "2026-11-01"}))
    (d / "cc_positions.json").write_text(json.dumps({"fetched_at": TS, "legs": legs}))
    active = {}
    for g in gtts:
        active.setdefault(g["tradingsymbol"], []).append({"id": g["id"]})
    (d / "cc_gtts.json").write_text(json.dumps({"fetched_at": TS, "active": active, "gtts": list(gtts), "triggered": list(triggered)}))
    (d / "cc_orders_today.json").write_text(json.dumps({"fetched_at": EARLIER if stale_orders else TS, "orders": list(orders)}))
    (d / "gtt_scan.json").write_text(json.dumps({"fetched_at": TS, "gtts_fetched_at": TS, "findings": list(scan)}))
    out = subprocess.run([sys.executable, str(HERE / "scan_options.py"), "--data-dir", str(d), "--json"], capture_output=True, text=True)
    if out.returncode:
        raise SystemExit(out.stderr or out.stdout)
    return json.loads(out.stdout)


def order(ts, status, filled=0, qty=100, gtt_=True, msg=""):
    return {"order_id": "9", "tradingsymbol": ts, "side": "BUY", "qty": qty, "filled": filled, "pending": qty - filled, "price": 2.0, "avg": 0, "status": status, "message": msg, "gtt": gtt_, "time": TS}


fails = []


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)


def has(res, sec, sev=None, text=None):
    return any(f["section"] == sec and (sev is None or f["severity"] == sev) and (text is None or text in f["concern"]) for f in res["findings"])


# clean bull put spread with a GTT: nothing
spread = [leg("AAA", 100, "PE", "SHORT", 100, 5, 4), leg("AAA", 90, "PE", "LONG", 100, 1, 1)]
ok_gtt = [gtt(1, "AAA26DEC100PE", [2, 15])]
r = run(spread, ok_gtt)
check("clean spread with a GTT raises nothing but nothing else", not [f for f in r["findings"] if f["severity"] != "INFO"])
# A orphaned long
r = run([leg("BBB", 50, "PE", "LONG", 100, 2, 1)])
check("A orphaned long (no short at all)", has(r, "A", "WARN", "no short against it"))
r = run([leg("BBB", 50, "PE", "SHORT", 100, 5, 4), leg("BBB", 60, "PE", "LONG", 100, 2, 3)])
check("A (2026-12-09) a long put ABOVE the short is the v3 debit hedge, not an orphan", not has(r, "A"))
r = run([leg("BBB", 50, "PE", "SHORT", 100, 5, 4), leg("BBB", 50, "PE", "LONG", 100, 2, 3)])
check("A a long at the SAME strike as the short is not a hedge", has(r, "A", "WARN", "same strike"))
check("A a real hedge is not flagged", not has(run(spread, ok_gtt), "A"))
# B unhedged short put / naked call
check("B short put with no hedge = HIGH", has(run([leg("CCC", 100, "PE", "SHORT", 100, 5, 4)], [gtt(2, "CCC26DEC100PE", [2, 15])]), "B", "HIGH"))
check("B naked call is INFO only", has(run([leg("DDD", 100, "CE", "SHORT", 100, 5, 4)], [gtt(3, "DDD26DEC100CE", [2, 15])]), "B", "INFO") and not has(run([leg("DDD", 100, "CE", "SHORT", 100, 5, 4)], [gtt(3, "DDD26DEC100CE", [2, 15])]), "B", "HIGH"))
# C no stop GTT
check("C short put with no GTT = WARN", has(run([leg("EEE", 100, "PE", "SHORT", 100, 5, 4), leg("EEE", 90, "PE", "LONG", 50, 2, 1.5)]), "C", "WARN"))
check("C (2026-12-23) a NAKED short call needs NO GTT", not has(run([leg("EEC", 100, "CE", "SHORT", 100, 5, 4)]), "C"))
check("C (2026-12-23) a naked call past 3x is not a section C finding either", not has(run([leg("EEC", 100, "CE", "SHORT", 100, 5, 20)]), "C"))
sp_nogtt = [leg("SPA", 100, "PE", "SHORT", 100, 5, 4), leg("SPA", 90, "PE", "LONG", 100, 2, 1.5)]
check("C (2026-12-09) a hedged short (put spread) with no GTT is flagged: it needs the 2x stop", has(run(sp_nogtt), "C"))
check("C (2026-12-26) a hedged call spread with no GTT is NOT flagged: no GTT on the call side", not has(run([leg("SPB", 100, "CE", "SHORT", 100, 5, 4), leg("SPB", 110, "CE", "LONG", 100, 2, 1.5)]), "C"))
check("C (V2 phase 2) a half-hedged short still needs its GTT", has(run([leg("SPC", 100, "PE", "SHORT", 100, 5, 4), leg("SPC", 90, "PE", "LONG", 50, 2, 1.5)]), "C", "WARN"))
check("C (2026-12-09) a long put ABOVE the short put is the v3 debit hedge: it is a spread (stop-only 2x), not an unhedged put", not has(run([leg("SPD", 840, "PE", "SHORT", 1000, 4.45, 4.15), leg("SPD", 850, "PE", "LONG", 1000, 4.7, 5.55)]), "B", "HIGH"))
check("A (2026-12-09) a long put above its short is not an orphan", not has(run([leg("SPD", 840, "PE", "SHORT", 1000, 4.45, 4.15), leg("SPD", 850, "PE", "LONG", 1000, 4.7, 5.55)]), "A"))
import importlib.util as _iu
_sp = _iu.spec_from_file_location("bgt", HERE / "build_gtt_tickets.py"); _bg = _iu.module_from_spec(_sp); _sp.loader.exec_module(_bg)
_L = lambda s, k, ty, sd, q: {"symbol": s, "expiry": "2026-12-29", "strike": float(k), "type": ty, "side": sd, "qty": q}
check("GTT ticket builder: a spread short is skipped", _bg.is_spread_short(_L("X", 100, "PE", "SHORT", 10), [_L("X", 100, "PE", "SHORT", 10), _L("X", 90, "PE", "LONG", 10)]))
import importlib.util as _iu2
_ccp = _iu2.spec_from_file_location("ccx", HERE / "compute_covered_call.py"); _cc = _iu2.module_from_spec(_ccp); _ccp.loader.exec_module(_cc)
_so = _iu2.spec_from_file_location("sox", HERE / "scan_options.py"); _sox = _iu2.module_from_spec(_so); _so.loader.exec_module(_sox)
def _engine_says(legs):
    my = [dict(l) for l in legs if l["symbol"] == legs[0]["symbol"]]   # the engine works per stock
    _cc._mark_spreads(my)
    return {i for i, l in enumerate(legs) if l["symbol"] == legs[0]["symbol"] and l["side"] == "SHORT" and my[i]["spread"]}
def _scripts_say(legs, mod):
    return {i for i, l in enumerate(legs) if l["side"] == "SHORT" and mod.is_spread_short(l, legs)}
_cases = {
    "put short, long below (BPS)": [_L("X", 100, "PE", "SHORT", 10), _L("X", 90, "PE", "LONG", 10)],
    "put short, long ABOVE (GODREJCP debit shape)": [_L("X", 840, "PE", "SHORT", 10), _L("X", 850, "PE", "LONG", 10)],
    "call short, long above (CS)": [_L("X", 100, "CE", "SHORT", 10), _L("X", 110, "CE", "LONG", 10)],
    "call short, long BELOW (v3 debit hedge)": [_L("X", 100, "CE", "SHORT", 10), _L("X", 90, "CE", "LONG", 10)],
    "half hedged": [_L("X", 100, "PE", "SHORT", 10), _L("X", 90, "PE", "LONG", 5)],
    "long of the other type": [_L("X", 100, "PE", "SHORT", 10), _L("X", 90, "CE", "LONG", 10)],
    "long of another stock": [_L("X", 100, "PE", "SHORT", 10), _L("Y", 90, "PE", "LONG", 10)],
    "long of another expiry": [_L("X", 100, "PE", "SHORT", 10), dict(_L("X", 90, "PE", "LONG", 10), expiry="2027-01-26")],
    "naked call": [_L("X", 100, "CE", "SHORT", 10)],
    "two shorts one long covers both": [_L("X", 100, "PE", "SHORT", 5), _L("X", 95, "PE", "SHORT", 5), _L("X", 90, "PE", "LONG", 10)],
    "long only": [_L("X", 100, "PE", "LONG", 10)],
}
for _n, _legs in _cases.items():
    check(f"spread identification parity (engine = ticket builder = scan): {_n}", _engine_says(_legs) == _scripts_say(_legs, _bg) == _scripts_say(_legs, _sox))
check("spread identification: put debit shape is a spread", _scripts_say(_cases["put short, long ABOVE (GODREJCP debit shape)"], _bg) == {0})
check("spread identification: half hedged / other type / other stock / other expiry / naked are NOT spreads", all(not _scripts_say(_cases[k], _bg) for k in ("half hedged", "long of the other type", "long of another stock", "long of another expiry", "naked call", "long only")))
import json as _js
_real = _js.loads((HERE.parent / "data" / "cc_positions.json").read_text(encoding="utf-8"))["legs"]
_bysym = {}
for _l in _real:
    _bysym.setdefault(_l["symbol"], []).append(_l)
_bad = [sy for sy, ls in _bysym.items() if not (_engine_says(ls) == _scripts_say(ls, _bg) == _scripts_say(ls, _sox))]
check(f"spread identification parity on the real book ({len(_bysym)} stocks, {len(_real)} legs): {_bad[:5]}", not _bad)
check("GTT ticket builder: a naked short is ticketed", not _bg.is_spread_short(_L("X", 100, "CE", "SHORT", 10), [_L("X", 100, "CE", "SHORT", 10)]))
check("C short put past 3x with no GTT = HIGH", has(run([leg("EEE", 100, "PE", "SHORT", 100, 5, 20), leg("EEE", 90, "PE", "LONG", 50, 2, 1.5)]), "C", "HIGH"))
# D fired GTTs
fired = [{"id": 7, "type": "two-leg", "tradingsymbol": "FFF26DEC100CE", "triggers": [2, 15], "triggered_at": TS, "orders": [{"side": "BUY", "qty": 100, "price": 15}]}]
short_f = [leg("FFF", 100, "CE", "SHORT", 100, 5, 20)]
check("D fired + order REJECTED + short open = HIGH", has(run(short_f, triggered=fired, orders=[order("FFF26DEC100CE", "REJECTED", msg="margin")]), "D", "HIGH", "REJECTED"))
check("D fired + order still OPEN = HIGH", has(run(short_f, triggered=fired, orders=[order("FFF26DEC100CE", "OPEN")]), "D", "HIGH", "still OPEN"))
check("D fired + no order found + short still open = HIGH", has(run(short_f, triggered=fired, orders=[]), "D", "HIGH", "no buy-back order"))
check("D fired + order COMPLETE + position closed = fine", not has(run([], triggered=fired, orders=[order("FFF26DEC100CE", "COMPLETE", filled=100)]), "D"))
check("D fired + order COMPLETE but short still open = HIGH", has(run(short_f, triggered=fired, orders=[order("FFF26DEC100CE", "COMPLETE", filled=60)]), "D", "HIGH", "still open"))
old = [dict(fired[0], triggered_at=EARLIER)]
check("D fired days ago and short still open = WARN", has(run(short_f, triggered=old), "D", "WARN", "still open"))
# E trigger passed but GTT still active
check("E premium past the stop trigger, GTT still active = HIGH", has(run([leg("GGG", 100, "CE", "SHORT", 100, 5, 16)], [gtt(8, "GGG26DEC100CE", [2, 15])]), "E", "HIGH"))
check("E premium past the profit trigger = WARN", has(run([leg("GGG", 100, "CE", "SHORT", 100, 5, 1.5)], [gtt(8, "GGG26DEC100CE", [2, 15])]), "E", "WARN"))
check("E premium between the triggers is fine", not has(run([leg("GGG", 100, "CE", "SHORT", 100, 5, 6)], [gtt(8, "GGG26DEC100CE", [2, 15])]), "E"))
# F hygiene passthrough
r = run([], scan=[{"check": "G1", "name": "STALE", "severity": "HIGH", "symbol": "HHH", "tradingsymbol": "HHH26DEC100CE", "gtt_id": 5, "concern": "no position", "action": "Delete"}])
check("F stale-GTT findings are passed through", has(r, "F", "HIGH"))
# stale inputs are called out
check("an order list from another day is reported as stale", any("cc_orders" in s for s in run(spread, ok_gtt, stale_orders=True)["stale_inputs"]))

# user, 2026-12-14: a spread whose hedge is within 2 listed strikes needs no GTT; a wider hedge still does
import importlib.util as _iu
def _mod(n):
    sp = _iu.spec_from_file_location(n, Path(__file__).parent / (n + ".py")); m = _iu.module_from_spec(sp); sp.loader.exec_module(m); return m
_so = _mod("scan_options")
_M = {"NH": {"strikes": {"2026-12-29": {"PE": [80.0, 85.0, 90.0, 95.0, 100.0, 105.0], "CE": []}}}}
def _L(k, side, q=100):
    return {"symbol": "NH", "expiry": "2026-12-29", "type": "PE", "strike": k, "side": side, "qty": q, "avg": 5, "ltp": 4, "tradingsymbol": f"NH{k:g}PE"}
check("near hedge (2 strikes) = no GTT", _so.hedge_is_near(_L(100, "SHORT"), [_L(100, "SHORT"), _L(90, "LONG")], _M))
check("hedge 3 strikes away = GTT still needed", not _so.hedge_is_near(_L(100, "SHORT"), [_L(100, "SHORT"), _L(85, "LONG")], _M))
check("no strike list = GTT still needed", not _so.hedge_is_near(_L(100, "SHORT"), [_L(100, "SHORT"), _L(90, "LONG")], {}))
check("naked short = GTT needed", not _so.hedge_is_near(_L(100, "SHORT"), [_L(100, "SHORT")], _M))

# 2026-12-16: a ROLLED naked short (bought back and re-sold the same day) is stopped at 3x the OPEN lot's price, not at 3x Kite's blended average
_rolled = leg("RRR", 100, "PE", "SHORT", 100, 8.175, 17); _rolled["open_avg"] = 5.45   # 3x blended = 24.5 (not hit), 3x of the true 5.45 = 16.35 (hit)
check("C (rolled short) past 3x of the OPEN lot price = HIGH", has(run([_rolled]), "C", "HIGH"))
_plain = leg("RRR", 100, "PE", "SHORT", 100, 8.175, 17)
check("C (no open_avg) the blended average is used as before: 17 is under 3 x 8.175", not has(run([_plain]), "C", "HIGH"))
import io, contextlib, json as _json
_fake = {"trading_halt.json": {"halt": False}, "cc_positions.json": {"fetched_at": TS, "legs": [dict(_rolled, ltp=4)]}, "cc_gtts.json": {"fetched_at": TS, "active": {}},
         "cc_config.json": _json.loads((HERE.parent / "data" / "cc_config.json").read_text()), "nfo_options.json": {"symbols": {}}}
_bg.load = lambda n: _fake[n]; sys.argv = ["x"]; _buf = io.StringIO()
with contextlib.redirect_stdout(_buf):
    try: _bg.main()
    except SystemExit: pass
check("GTT ticket (rolled short): stop 3 x the open lot's 5.45 = 16.35 (not 3 x the blended 8.175 = 24.5), sold shown as 5.45", "stop    16.35" in _buf.getvalue() and "sold     5.45" in _buf.getvalue())

# 2026-12-23 / 2026-12-26: short calls take no GTT (naked since 12-23, spreads since 12-26); an active GTT on one is G8 clean-up; `Call 2 strikes` retired
_fake2 = {"trading_halt.json": {"halt": False}, "cc_positions.json": {"fetched_at": TS, "legs": [leg("NNN", 100, "CE", "SHORT", 100, 5, 4)]}, "cc_gtts.json": {"fetched_at": TS, "active": {}},
          "cc_config.json": _json.loads((HERE.parent / "data" / "cc_config.json").read_text()), "nfo_options.json": {"symbols": {}}}
_bg.load = lambda n: _fake2[n]; sys.argv = ["x"]; _buf2 = io.StringIO()
with contextlib.redirect_stdout(_buf2):
    try: _bg.main()
    except SystemExit: pass
check("GTT ticket builder: a naked short call is NOT ticketed", "0 short option legs" in _buf2.getvalue())
_cc = _iu.module_from_spec(_iu.spec_from_file_location("cc23", HERE / "compute_covered_call.py")); _cc.__spec__.loader.exec_module(_cc)
_CK = {"NCC": {"strikes": {"2026-12-29": {"CE": [90.0, 95.0, 100.0, 105.0, 110.0, 115.0]}}}}
_nl = lambda k, spread=False: {"side": "SHORT", "type": "CE", "strike": float(k), "expiry": "2026-12-29", "qty": 100, "spread": spread}
check("2026-12-26: the Call 2 strikes alert is retired (the page's 5% Fix-tab alert replaces it)", not hasattr(_cc, "naked_call_alerts"))
check("2026-12-26: every short call, naked or spread, is a call short with no GTT", _cc.is_call_short(_nl(105)) and _cc.is_call_short(_nl(105, spread=True)) and not _cc.is_call_short({"side": "SHORT", "type": "PE", "strike": 100.0}))
_gs = _fake2["cc_positions.json"]; _gs["legs"] = [leg("SPB", 100, "CE", "SHORT", 100, 5, 4), leg("SPB", 110, "CE", "LONG", 100, 2, 1.5)]
_buf3 = io.StringIO()
with contextlib.redirect_stdout(_buf3):
    try: _bg.main()
    except SystemExit: pass
check("GTT ticket builder: a call SPREAD short is not ticketed either", "0 short option legs" in _buf3.getvalue())
_ps = _iu.module_from_spec(_iu.spec_from_file_location("sg23", HERE / "scan_gtts.py")); _ps.__spec__.loader.exec_module(_ps)
_mk = lambda k, sd: {"symbol": "X", "expiry": "2026-12-29", "type": "CE", "strike": float(k), "side": sd, "qty": 10}
check("scan_gtts: a naked call is not 'covered', a call with a long above it is", not _ps._covered(_mk(100, "SHORT"), {"a": _mk(100, "SHORT")}) and _ps._covered(_mk(100, "SHORT"), {"a": _mk(100, "SHORT"), "b": _mk(110, "LONG")}))

print("\nALL SCAN_OPTIONS TESTS PASSED" if not fails else f"\n{len(fails)} FAILED: {fails}")
sys.exit(1 if fails else 0)
