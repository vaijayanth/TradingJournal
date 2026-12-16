"""Tests for cc_positions.open_lots (user, 2026-12-16: LODHA 1120PE showed 251% of max profit because Kite blends a same-day
buy-back and re-sale into one net average). Run: python zerodha-live/scripts/test_cc_positions.py"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from cc_positions import open_lots

def row(**k):
    base = dict(quantity=0, overnight_quantity=0, buy_quantity=0, sell_quantity=0, buy_price=0, sell_price=0, buy_value=0, sell_value=0,
                day_buy_quantity=0, day_sell_quantity=0, day_buy_price=0, day_sell_price=0, last_price=0, pnl=0)
    base.update(k); return base

ok = True
def check(name, got, want):
    global ok
    good = (got is None and want is None) or (got is not None and want is not None and all(abs(got[k] - want[k]) < 0.01 for k in want))
    ok &= good; print(("PASS " if good else "FAIL ") + name, "" if good else f"got {got} want {want}")

# LODHA 1120PE: short 625 sold 10.90 overnight, bought back 3.85, re-sold 5.45, last 5.00
check("rolled short (LODHA)", open_lots(row(quantity=-625, overnight_quantity=-625, sell_quantity=1250, sell_price=8.175, sell_value=10218.75, buy_quantity=625, buy_price=3.85,
      day_buy_quantity=625, day_buy_price=3.85, day_sell_quantity=625, day_sell_price=5.45, last_price=5.0, pnl=4687.5)),
      {"open_avg": 5.45, "open_pnl": 281.25, "booked_rs": 4406.25, "booked_prem": 6812.5})
# plain overnight short, nothing traded today -> fall back
check("no day trades", open_lots(row(quantity=-100, overnight_quantity=-100, sell_quantity=100, sell_price=10, sell_value=1000, last_price=8, pnl=200)), None)
# short sold today only
check("sold today", open_lots(row(quantity=-100, sell_quantity=100, sell_price=10, sell_value=1000, day_sell_quantity=100, day_sell_price=10, last_price=8, pnl=200)),
      {"open_avg": 10, "open_pnl": 200, "booked_rs": 0, "booked_prem": 0})
# partly bought back: 200 short overnight @10, bought 50 @4 today
check("partial buy-back", open_lots(row(quantity=-150, overnight_quantity=-200, sell_quantity=200, sell_price=10, sell_value=2000, buy_quantity=50, buy_price=4, buy_value=200,
      day_buy_quantity=50, day_buy_price=4, last_price=8, pnl=300 + 150 * 2)),
      {"open_avg": 10, "open_pnl": 300, "booked_rs": 300, "booked_prem": 500})
# long bought overnight @7, sold 50 @9 and bought 50 @6 today (FIFO: the sale closes overnight lots, the open 100 = 50 @7 + 50 @6)
check("long, FIFO", open_lots(row(quantity=100, overnight_quantity=100, buy_quantity=150, buy_price=(700 + 300) / 150, buy_value=1000, sell_quantity=50, sell_price=9, sell_value=450,
      day_buy_quantity=50, day_buy_price=6, day_sell_quantity=50, day_sell_price=9, last_price=8, pnl=450 - 1000 + 800)),
      {"open_avg": 6.5, "open_pnl": 150, "booked_rs": 100, "booked_prem": 350})
# fields that do not reconcile -> fall back, never a wrong price
check("inconsistent overnight", open_lots(row(quantity=-625, overnight_quantity=-100, sell_quantity=1250, sell_value=10218.75, day_sell_quantity=625, day_sell_price=5.45, day_buy_quantity=625, day_buy_price=3.85, last_price=5, pnl=1)), None)
check("missing fields", open_lots({"quantity": -5}), None)
print("ALL PASS" if ok else "FAILED"); sys.exit(0 if ok else 1)
