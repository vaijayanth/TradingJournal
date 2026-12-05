"""Refresh the ICICI (DI) data: options master, prices/dividends/signals, holdings income (dividends per holding), option events, covered-call signals. Reads and writes only icici-live/.
Usage: python icici-live/scripts/refresh_icici.py
"""
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
# DI trades are placed on weekends only (user, 2026-12-05): a refresh on a weekday is for information, the weekly signal comes from the weekend run on Friday's close.
_now = datetime.now(timezone(timedelta(hours=5, minutes=30)))
WEEKDAY_RUN = _now.weekday() < 5
if WEEKDAY_RUN:
    print("\n*** WEEKDAY REFRESH (" + _now.strftime("%a %d %b %H:%M") + " IST): DI trades are placed on weekends only. Use this run for information; run /refresh-icici again on Saturday or Sunday for the weekly signal. ***")
STEPS = ["update_options_master.py", "build_icici_data.py", "build_holdings_income.py", "fetch_option_events.py", "fetch_fno_ban.py", "compute_covered_call.py"]
for s in STEPS:
    print(f"\n$ python {s}")
    r = subprocess.run([sys.executable, str(HERE / s)])
    if r.returncode != 0 and s not in ("fetch_option_events.py", "fetch_fno_ban.py", "build_holdings_income.py"):   # a failed events fetch keeps the old file
        print(f"FAILED: {s}")
        sys.exit(r.returncode)
print("\nDone.")
if WEEKDAY_RUN:
    print("*** REMINDER: this was a WEEKDAY refresh. The weekly DI signal comes from the weekend run (Friday close). ***")
