"""DI 52-week-low entry nudge (user, 2026-11-30: 'alert me to add position when any dividend stock reaches 52 week low, position size around 1 lakh every week').

Usage: python icici-live/scripts/entry_nudge.py     (runs in the SessionStart hook, .claude/settings.json; prints NOTHING unless there is something to say)
Reads icici_live_signals.json (written by /refresh-icici): every stock whose close is a new 252-session closing low is an ENTRY (buy about Rs1,00,000, whole shares, at most once a week per stock);
a stock inside the 7-day cooldown is listed but not to be bought. When the data is more than 4 days old it also says the check is stale. Offline and instant: it never calls Yahoo or a broker.
"""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
IST = timezone(timedelta(hours=5, minutes=30))


def main():
    p = ROOT / "icici_live_signals.json"
    if not p.exists():
        return
    d = json.loads(p.read_text(encoding="utf-8"))
    S = d.get("stocks", [])
    entries = [s for s in S if s.get("signal") == "ENTRY"]
    cool = [s for s in S if s.get("signal") == "COOLDOWN"]
    md = d.get("market_data_date")
    age = (datetime.now(IST).date() - datetime.strptime(md, "%Y-%m-%d").date()).days if md else None
    out = []
    if entries:
        tier = (d.get("rules") or {}).get("position_rs", 100000)
        total = sum(s.get("cost_at_signal") or 0 for s in entries)
        out.append(f"DI 52-WEEK-LOW SIGNAL (data {md}): {len(entries)} dividend stock(s) closed at a new 52-week low - tell the user in the first reply and ask whether to add a ~Rs{tier:,.0f} position (once a week per stock):")
        for s in entries:
            out.append(f"  - {s['symbol']}: buy {s.get('qty_to_buy')} shares at about Rs{s.get('price')} = Rs{(s.get('cost_at_signal') or 0):,.0f} (yield {s.get('div_yield_pct')}%)")
        out.append(f"  total about Rs{total:,.0f}. Run /refresh-icici first if the data is not today's. The user buys in ICICIdirect; then record the date in data/di_trades.json last_buy.")
    if cool:
        out.append("  in cooldown (bought in the last 7 days, no new buy): " + ", ".join(s["symbol"] for s in cool))
    if entries and datetime.now(IST).weekday() < 5:
        out.append("  NOTE: today is a weekday. DI trades are placed on weekends only: treat this as a heads-up and use the weekend /refresh-icici for the weekly signal.")
    if entries and age is not None and age > 4:
        out.append(f"  NOTE: the DI data is {age} days old, so confirm with /refresh-icici before buying.")
    if out:
        print("\n".join(out))


if __name__ == "__main__":
    main()
