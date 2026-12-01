"""Provisional screens: roll the backtester's cached screens forward to the latest session from Yahoo bars.

Why (user, 2026-12-01: 'if the backtester has not landed, update from live data'): the backtester's daily OHLC publish
can be hours late, while the swing signals need the day's close. When the cached screens are older than the newest
completed NSE session, this script recomputes the 252-session closing high and Supertrend(10,3) on that session for
the stocks that matter (within 8% of their 52-week closing high, every holding, the covered-call universe) from
Yahoo bars and rewrites those rows in data/cache/market_screens_full.json and supertrend_full.json, then stamps a
`provisional` block in both. Everything downstream (entry screener, live signals, order tickets, guardrails) then
runs on the new date unchanged. Guardrail F6 shows a WARN while the screens are provisional. The next refresh that
finds the backtester's own publish for that date downloads fresh files and the provisional block disappears.

Limits: Yahoo's last traded price can differ slightly from NSE's official close; only the stocks listed above are
rolled forward (the rest keep the backtester's date); a stock whose Yahoo bar is missing stays on the old date.
Information for ordering only: it never touches holdings, fills or orders.

Usage: python dhan-live/scripts/provisional_screens.py [--force]   (called by refresh_dhan.py after the download)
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
from crosscheck_signals import supertrend   # noqa: E402  (same Supertrend(10,3) as the cross-check)

IST = timezone(timedelta(hours=5, minutes=30))
NEAR_HIGH_PCT = 8.0
CLOSE_AFTER_IST = (16, 0)        # a bar dated today is final only after the close (+ settling time)


def strip(s):
    return s[:-3] if s.endswith((".NS", ".BO")) else s


def latest_session(yf, now):
    """Newest completed NSE session per Yahoo's Nifty 50 bars (today's bar only after the close)."""
    h = yf.Ticker("^NSEI").history(period="10d")
    if h.empty:
        return None
    dates = [i.date() for i in h.index]
    last = dates[-1]
    if last == now.date() and (now.hour, now.minute) < CLOSE_AFTER_IST:
        dates = dates[:-1]
    return max(dates) if dates else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="run even if the screens already match the newest session")
    args = ap.parse_args()
    import yfinance as yf

    mp, sp = CACHE / "market_screens_full.json", CACHE / "supertrend_full.json"
    ms, st = json.load(open(mp)), json.load(open(sp))
    base = st.get("latest_market_date")
    now = datetime.now(IST)
    target = latest_session(yf, now)
    if target is None:
        print("provisional: could not read Yahoo's latest session; screens left as published")
        return
    tgt = target.isoformat()
    if base is None or tgt <= base:
        if not args.force:
            print(f"provisional: screens are already at {base} (newest session {tgt}); nothing to do")
            return
    if not args.force and base and (datetime.fromisoformat(tgt).date() - datetime.fromisoformat(base).date()).days > 5:
        print(f"provisional: screens are {base}, more than a week old; refusing to roll forward (fix the publish)")
        return

    held = set()
    try:
        held = {h["symbol"] for h in json.load(open(DATA / "holdings_snapshot.json"))["holdings"]}
    except Exception:
        pass
    try:
        held |= {f["symbol"] for f in json.load(open(DATA / "dh252_trade_log.json")).get("fills", [])}
    except Exception:
        pass
    try:
        held |= set(json.load(open(DATA / "cc_config.json"))["universe"])
    except Exception:
        pass
    near = {strip(r["symbol"]) for r in ms.get("week52_all", []) if r.get("pct_from_high") is not None and r["pct_from_high"] >= -NEAR_HIGH_PCT}
    syms = sorted(near | held)
    print(f"provisional: rolling {len(syms)} symbols from {base} to {tgt} with Yahoo bars")

    rolled = {}
    for i in range(0, len(syms), 40):
        ch = syms[i:i + 40]
        try:
            df = yf.download([s + ".NS" for s in ch], period="15mo", auto_adjust=False, progress=False,
                             group_by="ticker", threads=False)
        except Exception as e:                      # a failed batch just leaves those symbols on the old date
            print("  batch failed:", e)
            continue
        for s in ch:
            try:
                d = df[s + ".NS"].dropna(subset=["Close"])
            except Exception:
                continue
            if len(d) < 260 or str(d.index[-1].date()) != tgt:
                continue
            h, l, c = d["High"].tolist(), d["Low"].tolist(), d["Close"].tolist()
            dirs = supertrend(h, l, c)
            hi = max(c[-252:])
            rolled[s] = {"close": round(c[-1], 2), "hi": round(hi, 2), "dir": dirs[-1], "prev": dirs[-2]}
    if not rolled:
        print("provisional: no symbol had the new bar; screens left as published")
        return

    gap_td = 1
    gap_cal = (datetime.fromisoformat(tgt).date() - datetime.fromisoformat(base).date()).days if base else 1
    wk_n = 0
    for key in ("week52_all", "week52_high"):
        for r in ms.get(key, []):
            x = rolled.get(strip(r["symbol"]))
            if not x:
                continue
            r["close"], r["high_52w"], r["date"] = x["close"], x["hi"], tgt
            r["pct_from_high"] = round((x["close"] / x["hi"] - 1) * 100, 2)
            if key == "week52_all":
                wk_n += 1
    st_n = 0
    for e in st.get("entries", []):
        x = rolled.get(strip(e["symbol"]))
        if not x:
            continue
        colour = "green" if x["dir"] == "up" else "red"
        flipped = x["dir"] != x["prev"]
        e["close"], e["date"], e["color"], e["flipped_today"] = x["close"], tgt, colour, flipped
        e["data_lag_trading_days"], e["stale_data"] = 0, False
        if flipped:
            e["recent_flip_days_ago"] = e["recent_flip_trading_days_ago"] = 0
            e["recent_flip_date"], e["recent_flip_direction"] = tgt, x["dir"]
            e["current_streak_days"] = e["current_streak_trading_days"] = 0
            e["current_streak_start_date"] = tgt
            if x["dir"] == "up":
                e["recent_bullish_flip_days_ago"] = e["recent_bullish_flip_trading_days_ago"] = 0
                e["recent_bullish_flip_date"] = tgt
            elif e.get("recent_bullish_flip_days_ago") is not None:
                e["recent_bullish_flip_days_ago"] += gap_cal
                e["recent_bullish_flip_trading_days_ago"] = (e.get("recent_bullish_flip_trading_days_ago") or 0) + gap_td
        else:
            for k, g in (("recent_flip_days_ago", gap_cal), ("recent_bullish_flip_days_ago", gap_cal),
                         ("recent_flip_trading_days_ago", gap_td), ("recent_bullish_flip_trading_days_ago", gap_td),
                         ("current_streak_days", gap_td), ("current_streak_trading_days", gap_td)):
                if e.get(k) is not None:
                    e[k] += g
        st_n += 1
    prov = {"source": "Yahoo daily bars (not the backtester)", "from": base, "to": tgt, "symbols_rolled": len(rolled),
            "rolled_at": now.isoformat(timespec="seconds"),
            "note": "Backtester had not published this session; last traded price may differ slightly from NSE's official close."}
    for doc in (ms, st):
        doc["provisional"] = prov
        doc["latest_market_date"] = tgt
        doc["expected_last_session"] = tgt
    json.dump(ms, open(mp, "w"))
    json.dump(st, open(sp, "w"))
    print(f"provisional: rolled {len(rolled)} symbols to {tgt} ({wk_n} screen rows, {st_n} Supertrend rows)")


if __name__ == "__main__":
    main()
