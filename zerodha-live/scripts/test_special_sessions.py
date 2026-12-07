"""Regression tests for special-session bars (user, 2026-12-07: WIPRO's Supertrend flipped green on 26 Nov on TradingView but on 7 Dec in the engine).

Offline: the fixture is WIPRO's real daily candles from Zerodha, 1 Oct to 7 Dec 2026 (the 8 Nov Muhurat session is NOT in it, like Yahoo).
Run: python zerodha-live/scripts/test_special_sessions.py
"""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import special_sessions as ss   # noqa: E402
from crosscheck_signals import apply_state, flip_state, supertrend   # noqa: E402

rows=[("2026-10-01",158.61,160.95,157.25,159.35),("2026-10-05",163,164.3,161.43,162.14),("2026-10-06",161.96,162.88,160.54,161.84),("2026-10-07",160.6,162.2,158.7,159.6),("2026-10-08",159.55,162.21,158.38,158.38),("2026-10-09",158.3,164.3,158.3,162.57),("2026-10-12",162.5,163.98,161.06,161.8),("2026-10-13",163.5,169,162.12,169),("2026-10-14",169.82,172.45,169.1,170.92),("2026-10-15",173.01,174.69,172.71,174.05),("2026-10-16",170.2,185.69,170,184.4),("2026-10-19",184,185.85,181.48,182.14),("2026-10-21",183.99,189.75,183.72,189.17),("2026-10-22",190.5,192.88,188.97,190.41),("2026-10-23",194.5,197.25,188.63,189.84),("2026-10-26",185.55,189.7,185.31,189.2),("2026-10-27",187.49,188.89,184.82,187),("2026-10-28",183.28,186.15,182.25,184.5),("2026-10-29",186,190.45,185.43,190.1),("2026-10-30",190.8,198.31,190.8,198.31),("2026-11-02",198.5,200.11,195.01,196.4),("2026-11-03",198,198.5,196.01,198),("2026-11-04",196.6,197.27,192.4,194.55),("2026-11-05",197.5,199.21,195.75,198.4),("2026-11-06",199.9,201.7,197.56,198),("2026-11-09",197,199,194.7,199),("2026-11-11",202,202,196.18,197.99),("2026-11-12",196.4,197.4,194.43,196.2),("2026-11-13",195.56,197.45,194.1,194.6),("2026-11-16",195.21,197.83,192,193.54),("2026-11-17",192.2,193.32,189.89,189.89),("2026-11-18",188.2,189.32,185.14,185.14),("2026-11-19",183.81,184.71,180.25,183.93),("2026-11-20",181,187.81,181,185.7),("2026-11-23",187.75,190.45,186.52,187.29),("2026-11-25",191,192.5,187.01,189.05),("2026-11-26",190.6,197.4,190.6,196.54),("2026-11-27",197.4,197.4,191.79,192.1),("2026-11-30",193,196.1,190.48,193.56),("2026-12-01",192.59,196.5,190.55,195.68),("2026-12-02",192.94,193.99,191.1,193.02),("2026-12-03",194.01,194.97,189.9,190.55),("2026-12-04",192,195.49,191.5,195.49),("2026-12-07",195.51,201.95,195.51,201.3)]
SPECIAL = {"2026-11-08": {"label": "Diwali Muhurat", "bars": {"WIPRO": [197.79, 198.89, 197.2, 197.55, 842259]}}}
ss._CACHE["d"] = SPECIAL            # never read the repo data file in a test
fails = []


def check(name, ok):
    print(("PASS " if ok else "FAIL ") + name)
    if not ok:
        fails.append(name)


df = pd.DataFrame(rows, columns=["Date", "Open", "High", "Low", "Close"]).set_index("Date")
df.index = pd.to_datetime(df.index)


def st(d):
    return flip_state(supertrend(d.High.tolist(), d.Low.tolist(), d.Close.tolist()), d.index, set(SPECIAL))


d2 = ss.merge(df, "WIPRO.NS")
check("merge inserts the Sunday session between its neighbours", len(d2) == len(df) + 1 and pd.Timestamp("2026-11-08") in d2.index)
check("merge is idempotent", len(ss.merge(d2, "WIPRO")) == len(d2))
check("merge leaves a stock with no special bar alone", len(ss.merge(df, "TCS")) == len(df))
check("merge ignores a session after the last bar", len(ss.merge(df[df.index < "2026-11-08"], "WIPRO")) == len(df[df.index < "2026-11-08"]))
a, b = st(df), st(d2)
check("without the session WIPRO looks like a 7 Dec flip (the engine's old answer)", a["colour"] == "green" and a["flip_date"] == "2026-12-07")
check("with the session the flip is 26 Nov, 7 trading days ago (TradingView)", b["colour"] == "green" and b["flip_date"] == "2026-11-26" and b["flip_td"] == 7)
e = {}
apply_state(e, b)
check("apply_state stores a flip older than 10 calendar days as None (backtester convention)", e["recent_flip_date"] is None and e["flipped_today"] is False and e["color"] == "green")
e2 = {}
apply_state(e2, a)
check("apply_state marks a flip on the last bar as today", e2["flipped_today"] is True and e2["recent_bullish_flip_trading_days_ago"] == 0)
print("ALL PASS" if not fails else f"{len(fails)} FAILED")
sys.exit(1 if fails else 0)
