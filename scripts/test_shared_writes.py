"""Self-test: shared refresh scripts write only on change and only for the requested broker.  python scripts/test_shared_writes.py"""
import json, sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import nifty_trend as nt, ivp_update as iu

fails = []
def check(name, ok):
    print(("PASS " if ok else "FAIL ") + name)
    if not ok: fails.append(name)

with tempfile.TemporaryDirectory() as d:
    p = Path(d) / "n.json"
    a = {"generated_at": "2026-12-02T10:00:00+05:30", "as_of": "2026-12-01", "close": 1.0}
    check("nifty: first write", nt.write_if_changed(p, a) is True)
    b = dict(a, generated_at="2026-12-02T23:00:00+05:30")
    check("nifty: same data, new timestamp -> not rewritten", nt.write_if_changed(p, b) is False)
    check("nifty: original timestamp kept", json.loads(p.read_text())["generated_at"] == a["generated_at"])
    check("nifty: changed data -> rewritten", nt.write_if_changed(p, dict(b, close=2.0)) is True)
    q = Path(d) / "sub" / "i.json"
    check("ivp: first write creates dir", iu.write_if_changed(q, "x") is True)
    check("ivp: identical -> skipped", iu.write_if_changed(q, "x") is False)
    check("ivp: changed -> written", iu.write_if_changed(q, "y") is True)
check("nifty: broker choices are dhan/zerodha only", sorted(nt.OUT) == ["dhan", "zerodha"])
check("ivp: broker choices are dhan/zerodha/icici", sorted(iu.BROKERS) == ["dhan", "icici", "zerodha"])
sys.exit(1 if fails else 0)
