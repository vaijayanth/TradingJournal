"""Audit the published Supertrend rows against the SAME bars the TradingView reference chart uses, and correct the ones the
missing special-session bar changed.

Why (user, 2026-12-07: 'whats the guarantee you won't miss the entry and exit rules'): Yahoo and the backtester drop weekend
special sessions (the 8 Nov 2026 Diwali Muhurat session); TradingView and Zerodha keep them. That extra bar moves Wilder's ATR
about 2% and, on 12 of the 218 F&O stocks, moved a Supertrend line across the close (WIPRO flipped green on 26 Nov on TradingView
but on 7 Dec in the engine). The cross-check could not see it because it used the same Yahoo bars.

For every stock that matters (holdings, fills, the covered-call universe and stocks within 8% of their 52-week closing high) the script recomputes Supertrend(10,3) twice on the Yahoo
bars: without and with the special-session bars of market-data/special_sessions.json. Only when the published row equals the
'without' result (so the difference is explained by the missing session) and the 'with' result differs does it overwrite the row's
colour / flip fields in data/cache/supertrend_full.json (`audit_corrected`). Everything else is reported, never changed. Output:
data/signal_audit.json (read by guardrails.py: WARN F7 while any row was corrected). Runs in refresh_dhan.py after the
provisional step and before the signal engine. Own copy per broker (ND / AZ share no code).

Usage: python dhan-live/scripts/signal_audit.py [--dry-run]
"""
import argparse
import json
import sys
import warnings
from datetime import datetime, timedelta, timezone
from pathlib import Path

warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parent.parent
DATA, CACHE = ROOT / "data", ROOT / "data" / "cache"
sys.path.insert(0, str(Path(__file__).resolve().parent))
from crosscheck_signals import supertrend, flip_state, apply_state   # noqa: E402
from special_sessions import dates as special_dates, merge as add_special   # noqa: E402

IST = timezone(timedelta(hours=5, minutes=30))


def strip(s):
    return s[:-3] if s.endswith((".NS", ".BO")) else s


def matter_symbols(ms):
    held = set()
    for name, getter in (
        ("holdings_snapshot.json", lambda j: {h["symbol"] for h in j["holdings"]}),
        ("dh252_trade_log.json", lambda j: {f["symbol"] for f in j.get("fills", [])}),
        ("cc_config.json", lambda j: set(j["universe"])),
    ):
        try:
            held |= getter(json.load(open(DATA / name)))
        except Exception:
            pass
    near = {strip(r["symbol"]) for r in ms.get("week52_all", []) if r.get("pct_from_high") is not None and r["pct_from_high"] >= -8.0}
    return held | near


def same(e, b):
    """Does the published row say what the recompute says (colour and the flip date inside the ~10-day window the backtester publishes)?"""
    recent = b["flip_date"] if (b["flip_cal"] is not None and b["flip_cal"] <= 10) else None
    return e.get("color") == b["colour"] and e.get("recent_flip_date") == recent


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="report only, do not rewrite the cache")
    args = ap.parse_args()
    sd = special_dates()
    sp = CACHE / "supertrend_full.json"
    now = datetime.now(IST)
    if not sd:
        print("signal audit: no special sessions stored; nothing to do")
        return
    st = json.load(open(sp))
    ms = json.load(open(CACHE / "market_screens_full.json"))
    rows = {strip(e["symbol"]): e for e in st.get("entries", [])}
    syms = sorted(s for s in matter_symbols(ms) if s in rows)
    import yfinance as yf
    ok = corrected = skipped = 0
    fixed, unexplained = [], []
    for i in range(0, len(syms), 40):
        ch = syms[i:i + 40]
        try:
            df = yf.download([s + ".NS" for s in ch], period="15mo", auto_adjust=False, progress=False, group_by="ticker", threads=False)
        except Exception as e:
            print("  batch failed:", e)
            skipped += len(ch)
            continue
        for s in ch:
            e = rows[s]
            try:
                d = df[s + ".NS"].dropna(subset=["Close"])
            except Exception:
                skipped += 1
                continue
            d = d[[str(t.date()) <= str(e.get("date")) for t in d.index]]     # judge the row on the bars it was built on
            if len(d) < 100 or str(d.index[-1].date()) != str(e.get("date")):
                skipped += 1                              # Yahoo lags the published row: cannot judge
                continue
            d2 = add_special(d, s)
            sset = set(sd)
            b = flip_state(supertrend(d2["High"].tolist(), d2["Low"].tolist(), d2["Close"].tolist()), d2.index, sset)
            if same(e, b):
                ok += 1
                continue
            a = flip_state(supertrend(d["High"].tolist(), d["Low"].tolist(), d["Close"].tolist()), d.index, sset) if len(d2) != len(d) else b
            pc, pf = e.get("color"), e.get("recent_flip_date")
            if len(d2) != len(d) and same(e, a):          # explained by the missing special session: correct the row
                fixed.append({"symbol": s, "published": {"colour": pc, "flip_date": pf}, "corrected": {"colour": b["colour"], "flip_date": b["flip_date"],
                              "flip_trading_days_ago": b["flip_td"]}})
                if not args.dry_run:
                    apply_state(e, b)
                    e["audit_corrected"] = "special session " + ", ".join(sd)
                corrected += 1
            else:                                          # differs for another reason (official vs last-traded close, ...): report only
                unexplained.append({"symbol": s, "published": {"colour": pc, "flip_date": pf}, "recomputed": {"colour": b["colour"], "flip_date": b["flip_date"]}})
    checked = ok + corrected + len(unexplained)
    doc = {"generated_at": now.isoformat(timespec="seconds"), "market_data_date": st.get("latest_market_date"), "special_sessions": sd,
           "checked": checked, "skipped_no_bar": skipped, "corrected": fixed, "unexplained": unexplained, "dry_run": args.dry_run}
    if not args.dry_run:
        st["audit"] = {"special_sessions": sd, "corrected": [f["symbol"] for f in fixed], "at": doc["generated_at"]}
        json.dump(st, open(sp, "w"))
        (DATA / "signal_audit.json").write_text(json.dumps(doc, indent=1))
    print(f"signal audit: {checked} stocks judged ({skipped} skipped, no same-day Yahoo bar), {corrected} corrected for special sessions {', '.join(sd)}, {len(unexplained)} unexplained differences")
    for f in fixed:
        print(f"  CORRECTED {f['symbol']:12} published {f['published']['colour']} (flip {f['published']['flip_date']}) -> {f['corrected']['colour']} (flip {f['corrected']['flip_date']}, {f['corrected']['flip_trading_days_ago']} trading days ago)")
    for u in unexplained:
        print(f"  UNEXPLAINED {u['symbol']:12} published {u['published']['colour']} {u['published']['flip_date']} vs recomputed {u['recomputed']['colour']} {u['recomputed']['flip_date']}")


if __name__ == "__main__":
    main()
