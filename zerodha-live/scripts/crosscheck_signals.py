"""Cross-check every dh252 signal against an independent calculation on complete Yahoo price history.

Why: the backtester's stored OHLC once had an 11-trading-day hole (21 Oct - 4 Nov 2026), which silently changed
Supertrend colours (3 of 28 signal stocks disagreed with a recompute on complete data, incl. an EXIT). Signals
are only as good as that history, so before any order every signal stock is recomputed here and compared.

Rules checked (same as dh252, entry on the CLOSING high as decided by the user):
  entry : Supertrend(10, 3) GREEN  AND  last close >= highest close of the last 252 sessions
  add-on: Supertrend GREEN         (the P&L / cooldown part of the rule uses holdings, not prices)
  exit  : Supertrend RED
Calculation: Wilder ATR(10) (SMA-seeded) and the standard band-ratchet Supertrend - identical to TradingView's
default and to backtester/scripts/indicators.py - on 5 years of UNADJUSTED daily bars from Yahoo (TradingView's
default also does not adjust for dividends). The intraday 52-week high is reported for reference only.

Output: data/signal_crosscheck.json (read by build_order_ticket.py, which blocks flagged signals).
Usage:  python zerodha-live/scripts/crosscheck_signals.py [--signals PATH] [--out PATH] [--mode dh252|flip]
  --mode flip (Zerodha, Nifty F&O): an entry needs Supertrend GREEN and a red->green flip within the entry window (ENTRY_WINDOW, 3 trading bars since 2026-11-23)
  (recomputed from Yahoo); the 252-session closing-high test is not applied. Add-ons and exits are checked as above.
"""
import argparse
import json
import sys
import warnings
from datetime import datetime, timezone
from pathlib import Path

warnings.filterwarnings("ignore")
sys.path.insert(0, str(Path(__file__).resolve().parent))
from special_sessions import merge as add_special   # noqa: E402  (Muhurat etc. sessions Yahoo drops; TradingView keeps them)
ROOT = Path(__file__).resolve().parent.parent
PERIOD, MULT, WINDOW = 10, 3.0, 252


def supertrend(h, l, c, period=PERIOD, mult=MULT):
    n = len(c)
    tr = [h[0] - l[0]] + [max(h[i] - l[i], abs(h[i] - c[i - 1]), abs(l[i] - c[i - 1])) for i in range(1, n)]
    atr = [None] * n
    atr[period - 1] = sum(tr[:period]) / period
    for i in range(period, n):
        atr[i] = (atr[i - 1] * (period - 1) + tr[i]) / period
    fu, fl, d = [None] * n, [None] * n, [None] * n
    s0 = period - 1
    m = (h[s0] + l[s0]) / 2
    fu[s0], fl[s0] = m + mult * atr[s0], m - mult * atr[s0]
    d[s0] = "down" if c[s0] <= fu[s0] else "up"
    for i in range(s0 + 1, n):
        m = (h[i] + l[i]) / 2
        bu, bl = m + mult * atr[i], m - mult * atr[i]
        fu[i] = bu if (bu < fu[i - 1] or c[i - 1] > fu[i - 1]) else fu[i - 1]
        fl[i] = bl if (bl > fl[i - 1] or c[i - 1] < fl[i - 1]) else fl[i - 1]
        d[i] = ("up" if c[i] > fu[i] else "down") if d[i - 1] == "down" else ("down" if c[i] < fl[i] else "up")
    return d


def flip_state(dirs, idx, special=()):
    """Colour, last flip (any direction) and last bullish flip of a Supertrend direction series ('up' / 'down' per bar).
    Trading-day counts skip the special-session dates in `special` (a Sunday Muhurat bar is not a trading day for the entry window)."""
    n = len(dirs)
    last = idx[-1].date()

    def tdays(k):
        return sum(1 for j in range(k + 1, n) if idx[j].date().isoformat() not in special)

    kf = next((k for k in range(n - 1, 0, -1) if dirs[k] != dirs[k - 1]), None)
    kb = next((k for k in range(n - 1, 0, -1) if dirs[k] == "up" and dirs[k - 1] == "down"), None)
    return {"colour": "green" if dirs[-1] == "up" else "red", "flip_date": None if kf is None else idx[kf].date().isoformat(),
            "flip_dir": None if kf is None else dirs[kf], "flip_cal": None if kf is None else (last - idx[kf].date()).days,
            "flip_td": None if kf is None else tdays(kf), "bull_date": None if kb is None else idx[kb].date().isoformat(),
            "bull_cal": None if kb is None else (last - idx[kb].date()).days, "bull_td": None if kb is None else tdays(kb)}


def apply_state(e, b):
    """Write a flip_state result into a supertrend_full.json row (same fields the backtester publishes; flips older than the
    backtester's ~10-day window are published as None, so they are stored as None here too)."""
    e["color"] = b["colour"]
    recent = b["flip_cal"] is not None and b["flip_cal"] <= 10
    e["flipped_today"] = b["flip_td"] == 0
    e["recent_flip_date"] = b["flip_date"] if recent else None
    e["recent_flip_direction"] = b["flip_dir"] if recent else None
    e["recent_flip_days_ago"] = b["flip_cal"] if recent else None
    e["recent_flip_trading_days_ago"] = b["flip_td"] if recent else None
    brecent = b["bull_cal"] is not None and b["bull_cal"] <= 10
    e["recent_bullish_flip_date"] = b["bull_date"] if brecent else None
    e["recent_bullish_flip_days_ago"] = b["bull_cal"] if brecent else None
    e["recent_bullish_flip_trading_days_ago"] = b["bull_td"] if brecent else None
    e["current_streak_start_date"] = b["flip_date"]
    e["current_streak_days"], e["current_streak_trading_days"] = b["flip_cal"], b["flip_td"]


ENTRY_WINDOW = json.loads((Path(__file__).resolve().parent.parent / "data" / "rules.json").read_text())["entry_window_trading_days"]   # trading bars since the red-to-green flip that still count as a fresh entry (data/rules.json, user 2026-11-23: 3)
BACKTESTER_FINAL = True   # user 2026-11-16: per-signal cross-check flags are advisory only (set False to block flagged signals again)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--signals", default=str(ROOT / "zerodha_live_signals.json"))
    ap.add_argument("--out", default=str(ROOT / "data" / "signal_crosscheck.json"))
    ap.add_argument("--mode", choices=["dh252", "flip"], default="flip")
    args = ap.parse_args()

    import numpy as np
    import yfinance as yf

    sig = json.loads(Path(args.signals).read_text())
    md = sig.get("market_data_date")
    todo = ([("entry", r) for r in sig.get("entries", [])] + [("addon", r) for r in sig.get("addons", [])]
            + [("exit", r) for r in sig.get("exits", [])])
    syms = sorted({r["symbol"] for _, r in todo})
    # no signals today = nothing to cross-check (yf.download([]) raises "No objects to concatenate")
    df = yf.download([s + ".NS" for s in syms], period="5y", progress=False, auto_adjust=False, threads=True) if syms else None

    results, last_bars, dropped = [], set(), set()
    # Daily bars from the Zerodha MCP (data/zerodha_bars_overlay.json) fill sessions Yahoo has not published yet; they are only ever
    # APPENDED after Yahoo's last bar (never overwrite Yahoo) and never past the signals' market_data_date. Zerodha's own source only:
    # no Dhan data is read here (ND and AZ stay separate).
    overlay_path = ROOT / "data" / "zerodha_bars_overlay.json"
    overlay = json.loads(overlay_path.read_text()).get("bars", {}) if overlay_path.exists() else {}
    for kind, r in todo:
        s = r["symbol"]
        res = {"symbol": s, "kind": kind, "ok": False, "reasons": []}
        try:
            x = df.xs(s + ".NS", axis=1, level=1).dropna(subset=["Close"])
        except Exception:
            x = None
        if x is not None and len(x):
            x = add_special(x, s)          # special sessions (user, 2026-12-07): same bars as the TradingView reference
        if x is not None and md:
            # a bar dated after the signals is not what they were built on (while the market is open it is also unfinished): leave it out
            later = [d for d in x.index if str(d.date()) > md]
            if later:
                dropped.update(str(d.date()) for d in later)
                x = x[[str(d.date()) <= md for d in x.index]]
        if x is not None and md and overlay.get(s):
            import pandas as pd
            # Zerodha's own prices are final (user, 2026-11-13): a Zerodha bar REPLACES Yahoo's bar for the same date, and fills later dates
            add = [o for o in overlay[s] if o["date"] <= md]
            if add:
                rows = pd.DataFrame([{"Open": o["open"], "High": o["high"], "Low": o["low"], "Close": o["close"], "Volume": o["volume"]} for o in add],
                                    index=pd.to_datetime([o["date"] for o in add]))
                x = x[["Open", "High", "Low", "Close", "Volume"]]
                x = pd.concat([x[~x.index.isin(rows.index)], rows]).sort_index()
                res["zerodha_bars_added"] = [o["date"] for o in add]
        if x is None or len(x) < PERIOD + 2:
            res["reasons"].append("not enough Yahoo history to verify")
            res["flagged"] = True
            res["ok"] = BACKTESTER_FINAL
            results.append(res)
            continue
        if len(x) < WINDOW:
            res["note"] = f"recent listing: only {len(x)} sessions of history (closing high taken over those)"
        h, l, c = x["High"].tolist(), x["Low"].tolist(), x["Close"].tolist()
        dirs = supertrend(h, l, c)
        colour = "green" if dirs[-1] == "up" else "red"
        flip_bars = None                       # bars since the last red -> green flip (0 = flipped on the last bar)
        for k in range(len(dirs) - 1, 0, -1):
            if dirs[k] == "up" and dirs[k - 1] == "down":
                flip_bars = len(dirs) - 1 - k
                break
        win = x.tail(WINDOW)
        close = c[-1]
        hi_close, hi_intra = float(win["Close"].max()), float(win["High"].max())
        last_bar = str(x.index[-1].date())
        last_bars.add(last_bar)
        published = r.get("supertrend_color")
        pub_close = r.get("close") if kind == "entry" else r.get("cmp")
        res.update({
            "published_colour": published, "recomputed_colour": colour, "yahoo_last_bar": last_bar,
            "close": round(close, 2), "published_close": pub_close, "closing_high_252": round(hi_close, 2),
            "intraday_high_252": round(hi_intra, 2), "flip_bars_ago": flip_bars, "pct_from_intraday_high": round((close / hi_intra - 1) * 100, 2),
        })
        if md and np.busday_count(np.datetime64(last_bar) + 1, np.datetime64(md) + 1) > 0:   # a session between Yahoo's last bar and the signal date is missing (a weekend signal date is fine)
            res["reasons"].append(f"last bar is {last_bar}" + (" (Yahoo + Zerodha)" if res.get("zerodha_bars_added") else " (Yahoo)") + f", signals are dated {md}")
        if pub_close and abs(close / pub_close - 1) > 0.005:
            res["reasons"].append(f"close {close:.2f} differs from the signal's {pub_close}")
        if kind in ("entry", "addon") and colour != "green":
            res["reasons"].append(f"Supertrend is {colour.upper()} on complete data (signal says {published})")
        if kind == "exit" and colour != "red":
            res["reasons"].append(f"Supertrend is {colour.upper()} on complete data (signal says {published}) - not an exit")
        if kind == "entry" and args.mode == "dh252" and round(close, 2) < round(hi_close, 2):
            res["reasons"].append(f"close {close:.2f} is below the 252-session closing high {hi_close:.2f}")
        if kind == "entry" and args.mode == "flip" and (flip_bars is None or flip_bars > ENTRY_WINDOW):
            res["reasons"].append(f"no red-to-green Supertrend flip within the last {ENTRY_WINDOW} trading bars on complete data (last flip {flip_bars} bars ago)")
        # Policy (user, 2026-11-16): the backtester's signal is FINAL. A disagreement is kept as an advisory (flagged + reasons) and shown,
        # but it no longer blocks the signal (ok stays True). A mass disagreement still raises the global guardrail F5 (broken data).
        res["flagged"] = bool(res["reasons"])
        res["ok"] = (not res["reasons"]) or BACKTESTER_FINAL
        results.append(res)

    bad = [x for x in results if x.get("flagged", not x["ok"])]
    out = {"generated_at": datetime.now(timezone.utc).isoformat(), "market_data_date": md, "yahoo_last_bars": sorted(last_bars), "bars_after_signal_date_ignored": sorted(dropped),
           "checked": len(results), "flagged": len(bad), "results": results}
    Path(args.out).write_text(json.dumps(out, indent=1))
    print(f"cross-check of {len(results)} signals (market data {md}): {len(results) - len(bad)} agree, {len(bad)} flagged")
    for x in bad:
        print(f"  FLAG {x['kind']:5} {x['symbol']:12} " + "; ".join(x["reasons"]))


if __name__ == "__main__":
    main()
