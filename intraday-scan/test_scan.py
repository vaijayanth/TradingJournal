"""Self-test for intraday-scan/scan.py (no network). Run: python intraday-scan/test_scan.py"""
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import scan  # noqa: E402


def bars(closes, wiggle=1.0):
    d0 = datetime(2026, 1, 1)
    d, o, h, l, c = [], [], [], [], []
    prev = closes[0]
    for i, x in enumerate(closes):
        d.append((d0 + timedelta(days=i)).strftime("%Y-%m-%d"))
        o.append(prev); c.append(x)
        h.append(max(prev, x) + wiggle); l.append(min(prev, x) - wiggle)
        prev = x
    return {"d": d, "o": o, "h": h, "l": l, "c": c}


def test_ha_math():
    b = bars([100, 102, 101, 105])
    s = scan.ha_series(b["o"], b["h"], b["l"], b["c"])
    assert abs(s["hc"][0] - (b["o"][0] + b["h"][0] + b["l"][0] + b["c"][0]) / 4) < 1e-9
    assert abs(s["ho"][1] - (s["ho"][0] + s["hc"][0]) / 2) < 1e-9
    assert s["hh"][2] >= max(b["h"][2], s["ho"][2], s["hc"][2]) - 1e-9


def test_too_short():
    assert scan.analyse(bars([100] * 10)) is None


def test_uptrend_then_drop_flips_red():
    up = [100 + i for i in range(70)]
    down = [up[-1] - 6 * (i + 1) for i in range(3)]
    r = scan.analyse(bars(up + down))
    assert r["ha_col"] == "red"
    assert r["flip"] is None or r["flip"]["side"] == "CS"


def test_steady_uptrend_green_no_flip():
    r = scan.analyse(bars([100 + i for i in range(80)]))
    assert r["ha_col"] == "green" and r["flip"] is None


def test_live_bar_is_provisional():
    b = bars([100 + i for i in range(80)])
    r = scan.analyse(b, live={"open": 180, "high": 181, "low": 150, "last": 152})
    assert r["live"] and r["price"] == 152


def L(**k):
    base = {"symbol": "XYZ", "type": "CE", "side": "SHORT", "strike": 100, "expiry": "2099-01-01", "avg": 10, "ltp": 10, "spread": False}
    base.update(k)
    return base


def sig(col="red", vs="above", live=False, price=90):
    return {"ha_col": col, "ha_vs_ema": vs, "live": live, "price": price}


def test_leg_rules():
    assert scan.leg_action(L(), sig(), {"XYZ"}, {})[0] == 0                        # ban
    assert "3x" in scan.leg_action(L(ltp=30), sig(), set(), {})[1]                 # naked 3x stop
    assert scan.leg_action(L(ltp=30, spread=True), sig(), set(), {})[1].startswith("CLOSE both")
    assert scan.leg_action(L(ltp=19, spread=True), sig(), set(), {})[0] == 3       # spread has no stop below 2x
    assert scan.leg_action(L(ltp=3.9), sig(), set(), {})[0] == 1                   # 60% decayed
    assert scan.leg_action(L(), sig(price=105), set(), {})[1].startswith("CLOSE: strike")
    assert scan.leg_action(L(), sig("green", "above"), set(), {})[1].startswith("Close the call")
    assert scan.leg_action(L(type="PE", strike=80), sig("red", "below", price=90), set(), {})[1].startswith("Close the put")
    assert scan.leg_action(L(), sig("green", "above", live=True), set(), {})[0] == 1   # provisional colour: today, not now
    assert scan.leg_action(L(), sig(), set(), {"event_block": "results 10 Dec"})[0] == 1
    assert scan.leg_action(L(), sig(), set(), {})[0] == 3                           # nothing wrong = hold
    assert scan.leg_action(L(side="LONG"), sig(), {"XYZ"}, {})[0] == 1             # hedge of a banned stock


if __name__ == "__main__":
    n = 0
    for k, v in list(globals().items()):
        if k.startswith("test_"):
            v(); n += 1
    print(f"{n} tests passed")
