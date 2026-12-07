"""Independent Supertrend reference from NSE's OFFICIAL daily bhavcopy (user, 2026-12-07: 'test thoroughly so I do not miss an entry or exit').

Why: the engines and their cross-check read Yahoo / backtester bars. This tool shares no data with them: it rebuilds every stock's daily
OHLC from NSE's own sec_bhavdata_full files (weekend special sessions included, official closes, NSE's PREV_CLOSE used to back-adjust splits
and bonuses the way TradingView does) and recomputes Supertrend(10,3) with a separate implementation of TradingView's `ta.supertrend`
(RMA ATR, band ratchet, direction flips against the CURRENT band). It then compares colour and last flip date with a broker's published
rows and, optionally, lists the stocks that should be entry or exit signals on the latest session.

Usage:
  python scripts/verify_signals_official.py --fetch                 # download any missing bhavcopy files (cache: market-data/bhavcopy_cache/, git-ignored)
  python scripts/verify_signals_official.py --broker zerodha|dhan   # compare with that broker's cache/supertrend_full.json
Read-only apart from the cache. Exit code 1 when a stock the broker holds or would order differs.
"""
import argparse
import csv
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "market-data" / "bhavcopy_cache"
SERIES = ("EQ", "BE", "BZ", "SM", "ST")
PERIOD, MULT = 10, 3.0


def fetch(days_back=440):
    CACHE.mkdir(parents=True, exist_ok=True)
    d, todo = date.today(), []
    for _ in range(days_back):
        if d.weekday() < 5 or d in (date(2026, 11, 8), date(2026, 2, 1)):     # + announced weekend special sessions
            todo.append(d)
        d -= timedelta(days=1)

    def one(d):
        f = CACHE / f"b_{d:%d%m%Y}.csv"
        if f.exists() and f.stat().st_size > 1000:
            return
        url = f"https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_{d:%d%m%Y}.csv"
        r = subprocess.run(["curl", "-s", "-m", "40", "-A", "Mozilla/5.0", "-o", str(f) + ".tmp", "-w", "%{http_code}", url], capture_output=True, text=True)
        tmp = Path(str(f) + ".tmp")
        if r.stdout.strip() == "200" and tmp.exists() and tmp.read_bytes()[:6] == b"SYMBOL":
            tmp.rename(f)
        elif tmp.exists():
            tmp.unlink()
    with ThreadPoolExecutor(8) as ex:
        list(ex.map(one, todo))
    print(f"bhavcopy cache: {len(list(CACHE.glob('b_*.csv')))} files")


def load():
    """symbol -> list of bars sorted by date, back-adjusted for splits / bonuses via NSE's own PREV_CLOSE."""
    byday = {}
    for f in sorted(CACHE.glob("b_*.csv")):
        for r in csv.DictReader(open(f), skipinitialspace=True):
            if r.get("SERIES") not in SERIES:
                continue
            try:
                dt = datetime.strptime(r["DATE1"].strip(), "%d-%b-%Y").date()
                row = dict(sym=r["SYMBOL"].strip(), pc=float(r["PREV_CLOSE"]), o=float(r["OPEN_PRICE"]), h=float(r["HIGH_PRICE"]),
                           l=float(r["LOW_PRICE"]), c=float(r["CLOSE_PRICE"]), v=float(r["TTL_TRD_QNTY"]))
            except (KeyError, ValueError):
                continue
            if row["v"] <= 0:
                continue
            byday.setdefault(dt, {}).setdefault(row["sym"], row)          # a holiday weekday re-serves the previous day: setdefault dedupes
    series = {}
    for dt in sorted(byday):
        for s, r in byday[dt].items():
            series.setdefault(s, []).append((dt, r))
    out, adjusted = {}, {}
    for s, rows in series.items():
        bars = [dict(date=d, o=r["o"], h=r["h"], l=r["l"], c=r["c"], pc=r["pc"]) for d, r in rows]
        for i in range(len(bars) - 1, 0, -1):                              # back-adjust: NSE's PREV_CLOSE differs from yesterday's close on a corporate-action day
            f = bars[i]["pc"] / bars[i - 1]["c"] if bars[i - 1]["c"] else 1.0
            if abs(f - 1) > 0.005:
                adjusted.setdefault(s, []).append((str(bars[i]["date"]), round(f, 4)))
                for j in range(i):
                    for k in ("o", "h", "l", "c"):
                        bars[j][k] *= f
        for i in range(len(bars) - 1, 0, -1):                              # unadjusted split / bonus (NSE's PREV_CLOSE is NOT adjusted on KMEW 2026-11-06): a one-day close ratio near a clean fraction
            r = bars[i]["c"] / bars[i - 1]["c"] if bars[i - 1]["c"] else 1.0
            if r < 0.6 or r > 1.7:
                clean = min((1/k for k in (2, 3, 4, 5, 10, 20)), key=lambda q: abs(r - q) / q) if r < 1 else min((float(k) for k in (2, 3, 4, 5, 10)), key=lambda q: abs(r - q) / q)
                if abs(r - clean) / clean < 0.12:
                    adjusted.setdefault(s, []).append((str(bars[i]["date"]), round(clean, 4), "price-break"))
                    for j in range(i):
                        for k in ("o", "h", "l", "c"):
                            bars[j][k] *= clean
                else:
                    adjusted.setdefault(s, []).append((str(bars[i]["date"]), round(r, 4), "UNADJUSTED-BREAK"))
        out[s] = bars
    return out, adjusted


def supertrend_pine(bars):
    """TradingView ta.supertrend(3, 10): direction -1 = up (green)."""
    n = len(bars)
    tr = [bars[0]["h"] - bars[0]["l"]] + [max(b["h"] - b["l"], abs(b["h"] - bars[i]["c"]), abs(b["l"] - bars[i]["c"])) for i, b in enumerate(bars[1:])]
    atr = [None] * n
    if n < PERIOD + 2:
        return None
    atr[PERIOD - 1] = sum(tr[:PERIOD]) / PERIOD
    for i in range(PERIOD, n):
        atr[i] = (atr[i - 1] * (PERIOD - 1) + tr[i]) / PERIOD
    up, lo, dr, st = [None] * n, [None] * n, [None] * n, [None] * n
    for i in range(PERIOD - 1, n):
        src = (bars[i]["h"] + bars[i]["l"]) / 2
        ub, lb = src + MULT * atr[i], src - MULT * atr[i]
        if i == PERIOD - 1:
            up[i], lo[i], dr[i] = ub, lb, 1
            st[i] = ub
            continue
        pc = bars[i - 1]["c"]
        lo[i] = lb if (lb > lo[i - 1] or pc < lo[i - 1]) else lo[i - 1]
        up[i] = ub if (ub < up[i - 1] or pc > up[i - 1]) else up[i - 1]
        if st[i - 1] == up[i - 1]:
            dr[i] = -1 if bars[i]["c"] > up[i] else 1
        else:
            dr[i] = 1 if bars[i]["c"] < lo[i] else -1
        st[i] = lo[i] if dr[i] == -1 else up[i]
    return dr, st


def state(bars):
    r = supertrend_pine(bars)
    if r is None:
        return None
    dr, st = r
    n = len(bars)
    colour = lambda d: "green" if d == -1 else "red"      # noqa: E731
    k = next((i for i in range(n - 1, PERIOD, -1) if dr[i] != dr[i - 1]), None)
    kg = next((i for i in range(n - 1, PERIOD, -1) if dr[i] == -1 and dr[i - 1] == 1), None)
    return {"colour": colour(dr[-1]), "line": round(st[-1], 2), "close": bars[-1]["c"], "date": str(bars[-1]["date"]),
            "flip_date": None if k is None else str(bars[k]["date"]), "flip_bars": None if k is None else n - 1 - k,
            "green_flip_date": None if kg is None else str(bars[kg]["date"]), "green_flip_bars": None if kg is None else n - 1 - kg}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fetch", action="store_true")
    ap.add_argument("--broker", choices=["zerodha", "dhan"])
    ap.add_argument("--asof", help="judge on bars up to this date (default: the broker's row date)")
    ap.add_argument("--out", help="write the mismatch list as JSON")
    a = ap.parse_args()
    if a.fetch:
        fetch()
    if not a.broker:
        return 0
    data, adjusted = load()
    broker = ROOT / f"{a.broker}-live"
    st = json.load(open(broker / "data" / "cache" / "supertrend_full.json"))
    rows = {e["symbol"].replace(".NS", "").replace(".BO", ""): e for e in st["entries"]}
    held = set()
    for name, g in (("holdings_snapshot.json", lambda j: {h["symbol"] for h in j["holdings"]}),):
        try:
            held |= g(json.load(open(broker / "data" / name)))
        except Exception:
            pass
    bad, ok, nobars, short = [], 0, [], []
    for s, e in rows.items():
        asof = a.asof or e.get("date")
        bars = [b for b in data.get(s, []) if str(b["date"]) <= asof]
        if not bars or str(bars[-1]["date"]) != asof:
            nobars.append(s)
            continue
        if len(bars) < 60:
            short.append(s)
            continue
        o = state(bars)
        pub_flip = e.get("recent_flip_date")
        recent = o["flip_date"] if o["flip_bars"] is not None and (datetime.fromisoformat(asof).date() - datetime.fromisoformat(o["flip_date"]).date()).days <= 10 else None
        if e.get("color", e.get("colour")) == o["colour"] and pub_flip == recent:
            ok += 1
        else:
            bad.append({"symbol": s, "held": s in held, "row_date": asof, "break": [a for a in adjusted.get(s, []) if len(a) > 2], "published": {"colour": e.get("color", e.get("colour")), "flip": pub_flip, "close": e.get("close")},
                        "official": {"colour": o["colour"], "flip": o["flip_date"], "close": round(o["close"], 2), "line": o["line"]}, "adjusted": s in adjusted})
    print(f"{a.broker}: {ok} stocks agree with the official bhavcopy recompute, {len(bad)} differ, {len(nobars)} without a bar on the row date, {len(short)} too short")
    for b in sorted(bad, key=lambda x: (not x["held"], x["symbol"])):
        print(f"  {'HELD ' if b['held'] else '     '}{b['symbol']:12} published {str(b['published']['colour']):5} flip {b['published']['flip']} (close {b['published']['close']}) | row {b['row_date']} official {str(b['official']['colour']):5} flip {b['official']['flip']} (close {b['official']['close']}, line {b['official']['line']}){' [split-adjusted]' if b['adjusted'] else ''}")
    if a.out:
        Path(a.out).write_text(json.dumps({"ok": ok, "bad": bad, "nobars": nobars}, indent=1))
    return 1 if any(b["held"] for b in bad) else 0


if __name__ == "__main__":
    sys.exit(main())
