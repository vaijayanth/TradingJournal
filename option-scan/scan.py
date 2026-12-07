"""Intraday HK (Heikin-Ashi) scan for ALL F&O stocks + Nifty / Bank Nifty, the F&O ban list, and one action table per broker (ND, AZ, DI).

Usage (the /option-scan skill runs this; safe to run many times a day):
  python option-scan/scan.py [--live-file <Zerodha market ohlc json>] [--az-positions <raw Zerodha get_positions json>] [--no-net] [--json out.json]

Standalone and READ-ONLY (user, 2026-12-04): it writes only inside option-scan/cache/ (git-ignored). It reads the universe and each broker's own engine file
(<broker>-live/covered_call_signals.json) but never writes to, imports from or changes any broker folder, so ND, AZ and DI signals cannot influence each other.

Signals (v3, 2026-12-05): clean-candle entry / add rows, Hedge and Release signals; the older flip / cross text below is history. HK flip (HA colour change, last 3 bars, clean = no wick on the far side and body >= 20%, size by the HA close vs its 21 EMA),
HK x 21 EMA (HA close crosses its 21-day EMA, last 3 bars), HK level breach (price through the immediate HA flip resistance / support, or a rejected / held retest).
A bar still forming is PROVISIONAL (marked); only completed bars are confirmed.

Delta pulls: completed daily bars are cached (cache/daily.json) and only the sessions missing since the last run are downloaded (nothing on most runs); the live bar comes from ONE call
(Zerodha `market ohlc` file, else one Yahoo batch of 2 days). The ban list is cached 15 minutes. Information only: no order is placed, no rule changed.
"""
import argparse
import json
import re
import sys
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
CACHE = HERE / "cache"
IST = timezone(timedelta(hours=5, minutes=30))
INDEX = {"NIFTY": "^NSEI", "BANKNIFTY": "^NSEBANK"}
ZK_INDEX = {"NIFTY": "NSE:NIFTY 50", "BANKNIFTY": "NSE:NIFTY BANK"}
BAN_URL = "https://nsearchives.nseindia.com/content/fo/fo_secban.csv"
WICK_MAX, BODY_MIN, MIN_BARS = 0.05, 0.20, 60
BROKERS = [("ND", "Dhan", "dhan-live"), ("AZ", "Zerodha", "zerodha-live"), ("DI", "ICICI", "icici-live")]


def now_ist():
    return datetime.now(IST)


# ---------------------------------------------------------------- Heikin-Ashi maths
def ha_series(o, h, l, c):
    n = len(c)
    hc = [(o[i] + h[i] + l[i] + c[i]) / 4 for i in range(n)]
    ho = [(o[0] + c[0]) / 2]
    for i in range(1, n):
        ho.append((ho[i - 1] + hc[i - 1]) / 2)
    hh = [max(h[i], ho[i], hc[i]) for i in range(n)]
    hl = [min(l[i], ho[i], hc[i]) for i in range(n)]
    col = ["green" if hc[i] > ho[i] else "red" for i in range(n)]
    ema = [hc[0]]
    for i in range(1, n):
        ema.append(hc[i] * (2 / 22) + ema[-1] * (1 - 2 / 22))
    return {"hc": hc, "ho": ho, "hh": hh, "hl": hl, "col": col, "ema": ema}


def flip_pivots(hi, lo, hc, ho, col, dates):
    """Immediate HA flip levels (own copy of the engines' _flip_pivots): resistance = top of the latest completed green run (raised to older tops within 0.5% above, <= 20 sessions old),
    support = floor of the latest completed red run (lowered the same way); only flips in the last 60 sessions count. -> (res, res_date, sup, sup_date)."""
    n = len(col)
    hh = [max(hi[i], ho[i], hc[i]) for i in range(n)]
    ll = [min(lo[i], ho[i], hc[i]) for i in range(n)]
    res, sup, i = [], [], 0
    while i < n:
        j = i
        while j + 1 < n and col[j + 1] == col[i]:
            j += 1
        if j + 1 < n and n - 1 - j <= 60:
            d, age = str(dates[j + 1])[:10], n - 1 - j
            if col[i] == "green":
                res.append((max(hh[i:j + 2]), d, age))
            else:
                sup.append((min(ll[i:j + 2]), d, age))
        i = j + 1
    r = s = (None, None)
    if res:
        lv, d, _ = res[-1]
        r = (round(max([lv] + [a for a, _, ag in res[:-1] if ag <= 20 and lv <= a <= lv * 1.005]), 2), d)
    if sup:
        lv, d, _ = sup[-1]
        s = (round(min([lv] + [a for a, _, ag in sup[:-1] if ag <= 20 and lv * 0.995 <= a <= lv]), 2), d)
    return r[0], r[1], s[0], s[1]


def analyse(bars, live=None):
    """bars = completed daily bars {d,o,h,l,c}; live = {open, high, low, last} of the forming bar or None. Returns the HK facts for one instrument, or None when there is too little history."""
    n = len(bars["c"])
    if n < MIN_BARS:
        return None
    d = list(bars["d"])
    o, h, l, c = list(bars["o"]), list(bars["h"]), list(bars["l"]), list(bars["c"])
    conf = ha_series(o, h, l, c)
    res, res_d, sup, sup_d = flip_pivots(h, l, conf["hc"], conf["ho"], conf["col"], d)
    out = {"bars": n, "last_bar": d[-1], "price": c[-1], "res": res, "res_date": res_d, "sup": sup, "sup_date": sup_d, "conf_col": conf["col"][-1], "conf_ema": round(conf["ema"][-1], 2), "live": bool(live)}
    px = c[-1]
    if live:
        lo_, hi_, op_, px = live["low"], live["high"], live["open"], live["last"]
        today = now_ist().strftime("%Y-%m-%d")
        d2 = d + [today]
        s = ha_series(o + [op_], h + [hi_], l + [lo_], c + [px])
        out["price"] = px
    else:
        d2, s = d, conf
    m = len(d2)
    hc, ho, hh, hl, col, ema = s["hc"], s["ho"], s["hh"], s["hl"], s["col"], s["ema"]
    out.update({"ha_col": col[-1], "ha_close": round(hc[-1], 2), "ema21": round(ema[-1], 2), "ha_vs_ema": "above" if hc[-1] > ema[-1] else "below", "date": d2[-1]})
    # ---- HK flip: age 0 = the newest bar (the forming one when live), up to 2 bars back; must still be the current colour
    fl = None
    for k in range(3):
        i = m - 1 - k
        if i >= 1 and col[i] != col[i - 1]:
            rng = hh[i] - hl[i]
            if rng > 0 and col[i] == col[-1]:
                wick = ((hh[i] - ho[i]) if col[i] == "red" else (ho[i] - hl[i])) / rng
                body = abs(hc[i] - ho[i]) / rng
                pos = "above" if hc[i] > ema[i] else "below"
                half = (col[i] == "red" and pos == "above") or (col[i] == "green" and pos == "below")
                fl = {"age": k, "provisional": bool(live) and k == 0, "colour": col[i], "side": "CS" if col[i] == "red" else "BPS", "clean": bool(wick <= WICK_MAX and body >= BODY_MIN),
                      "wick_pct": round(wick * 100, 1), "body_pct": round(body * 100), "pos": pos, "size": "half" if half else "full", "date": d2[i]}
            break
    out["flip"] = fl
    # ---- HK x 21 EMA cross
    ex = None
    for k in range(3):
        i = m - 1 - k
        if i < 1:
            break
        up, dn = hc[i - 1] <= ema[i - 1] and hc[i] > ema[i], hc[i - 1] >= ema[i - 1] and hc[i] < ema[i]
        if (up and hc[-1] > ema[-1]) or (dn and hc[-1] < ema[-1]):
            ex = {"age": k, "provisional": bool(live) and k == 0, "dir": "up" if up else "down", "side": "BPS" if up else "CS", "date": d2[i]}
            break
    out["ema_cross"] = ex
    # ---- options strategy v3 (user, 2026-12-05): window = last 3 completed bars (age 0-2) plus the forming bar (provisional); CLEAN candle only
    cb = []
    for k in range(4 if live else 3):
        i = m - 1 - k
        if i < 1:
            break
        prov = bool(live) and k == 0
        age = -1 if prov else (k - 1 if live else k)
        rng = hh[i] - hl[i]
        wick = ((hh[i] - ho[i]) if col[i] == "red" else (ho[i] - hl[i])) / rng if rng > 0 else 1
        body = abs(hc[i] - ho[i]) / rng if rng > 0 else 0
        clean = bool(rng > 0 and wick <= WICK_MAX and body >= BODY_MIN)
        up, dn = hc[i - 1] <= ema[i - 1] and hc[i] > ema[i], hc[i - 1] >= ema[i - 1] and hc[i] < ema[i]
        cb.append({"age": age, "prov": prov, "col": col[i], "clean": clean, "above": hc[i] > ema[i], "cross_up": up, "cross_dn": dn, "flip": col[i] != col[i - 1], "date": d2[i]})
    ents = []
    for bi, b in enumerate(cb):
        # validity (user, 2026-12-07): an older setup is dead once ANY later bar (the forming bar included) has its HA close back on the wrong side of the 21 EMA
        later = cb[:bi]
        if b["clean"] and b["col"] == "red" and not b["above"] and (b["cross_dn"] or b["flip"]):
            ents.append({"side": "CS", "age": b["age"], "prov": b["prov"], "how": "crossed below the 21 EMA" if b["cross_dn"] else "flipped to red", "date": b["date"], "valid": not any(x["above"] for x in later)})
        if b["clean"] and b["col"] == "green" and b["above"] and (b["cross_up"] or b["flip"]):
            ents.append({"side": "BPS", "age": b["age"], "prov": b["prov"], "how": "crossed above the 21 EMA" if b["cross_up"] else "flipped to green", "date": b["date"], "valid": not any(not x["above"] for x in later)})
    out["v3"] = {"entries": ents, "bars": cb}
    # ---- level breach / retest against the immediate HA levels (completed-bar levels, live price)
    lv = []
    n_ = len(c)
    c4 = c[-4] if n_ >= 4 else None
    if res:
        hi3 = max([h[i] for i in range(max(0, n_ - 3), n_) if d[i] > res_d] + ([live["high"]] if live else []), default=None)
        if px > res:
            if c4 is not None and c4 <= res:
                lv.append({"level": "resistance", "state": "broke", "at": res, "side": "BPS", "dist_pct": round((px / res - 1) * 100, 2)})
        elif hi3 and hi3 >= res * 0.997:
            lv.append({"level": "resistance", "state": "rejected", "at": res, "side": "CS", "dist_pct": round((px / res - 1) * 100, 2)})
    if sup:
        lo3 = min([l[i] for i in range(max(0, n_ - 3), n_) if d[i] > sup_d] + ([live["low"]] if live else []), default=None)
        if px < sup:
            if c4 is not None and c4 >= sup:
                lv.append({"level": "support", "state": "broke", "at": sup, "side": "CS", "dist_pct": round((px / sup - 1) * 100, 2)})
        elif lo3 and lo3 <= sup * 1.003:
            lv.append({"level": "support", "state": "held", "at": sup, "side": "BPS", "dist_pct": round((px / sup - 1) * 100, 2)})
    out["levels"] = lv
    return out


# ---------------------------------------------------------------- data: universe, daily cache (delta), live bar, ban
def universe():
    syms = json.loads((ROOT / "zerodha-live/data/fno_universe.json").read_text(encoding="utf-8"))["symbols"]
    syms = [s for s in (syms if isinstance(syms, list) else list(syms)) if s not in ("NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCPNIFTY", "NIFTYNXT50")]
    return syms + list(INDEX)


def yf_ticker(sym):
    return INDEX.get(sym) or sym + ".NS"


def expected_session(t=None):
    """Newest session whose daily bar is complete: today from 15:45 IST on a weekday, else the previous weekday (exchange holidays are not known: a run on one just finds nothing new)."""
    t = t or now_ist()
    d = t.date()
    if not (d.weekday() < 5 and (t.hour, t.minute) >= (15, 45)):
        d -= timedelta(days=1)
    while d.weekday() >= 5:
        d -= timedelta(days=1)
    return d.strftime("%Y-%m-%d")


def load_daily():
    try:
        return json.loads((CACHE / "daily.json").read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {"bars": {}, "checked_at": None}


def update_daily(syms, net=True):
    """Delta update of the completed-bar cache. Returns (cache, stats). Downloads only when some symbol's last cached date is older than the newest complete session, and only from that date on."""
    cache = load_daily()
    bars = cache.setdefault("bars", {})
    want = expected_session()
    missing_hist = [s for s in syms if s not in bars or len(bars[s]["c"]) < 250]
    stale = [s for s in syms if s in bars and bars[s]["d"] and bars[s]["d"][-1] < want]
    stats = {"want": want, "downloaded": 0, "new_bars": 0, "seeded": 0, "failed": 0, "lagging": 0}
    last_chk = cache.get("checked_at")
    recently = bool(last_chk) and (now_ist() - datetime.fromisoformat(last_chk)).total_seconds() < 1800
    stats["lagging"] = len(stale)
    if not net or not (missing_hist or (stale and not recently)):
        return cache, stats
    try:
        import yfinance as yf
    except Exception:  # noqa: BLE001
        return cache, stats
    t_now = now_ist()
    todo = missing_hist if missing_hist else stale
    kw = {"period": "400d"} if missing_hist else {"start": (datetime.fromisoformat(min(bars[s]["d"][-1] for s in stale)) - timedelta(days=4)).strftime("%Y-%m-%d")}
    try:
        df = yf.download([yf_ticker(s) for s in todo], interval="1d", auto_adjust=False, progress=False, group_by="ticker", threads=True, **kw)
    except Exception:  # noqa: BLE001
        return cache, stats
    stats["downloaded"] = len(todo)
    for s in todo:
        try:
            raw_df = df[yf_ticker(s)] if len(todo) > 1 else df
            x = raw_df.dropna(subset=["Close"])
        except Exception:  # noqa: BLE001
            stats["failed"] += 1
            continue
        try:                                                              # a session row with O/H/L but no Close yet: keep its O/H/L, the broker's last price supplies the close
            pr = raw_df[(raw_df["Close"].isna()) & raw_df["Open"].notna() & raw_df["High"].notna() & raw_df["Low"].notna()]
            if len(pr) and str(pr.index[-1].date()) == want:
                cache.setdefault("partial", {})[s] = {"d": want, "o": float(pr["Open"].iloc[-1]), "h": float(pr["High"].iloc[-1]), "l": float(pr["Low"].iloc[-1])}
        except Exception:  # noqa: BLE001
            pass
        rows = [(str(i.date()), float(r["Open"]), float(r["High"]), float(r["Low"]), float(r["Close"])) for i, r in x.iterrows()]
        rows = [r for r in rows if r[0] <= want]                       # the forming bar is never cached
        if s in missing_hist:
            if len(rows) >= MIN_BARS:
                bars[s] = {k: [r[j] for r in rows] for j, k in enumerate(("d", "o", "h", "l", "c"))}
                stats["seeded"] += 1
            else:
                stats["failed"] += 1
            continue
        have = bars[s]["d"][-1]
        new = [r for r in rows if r[0] > have]
        for r in new:
            for j, k in enumerate(("d", "o", "h", "l", "c")):
                bars[s][k].append(r[j])
        stats["new_bars"] += len(new)
        for k in ("d", "o", "h", "l", "c"):                              # keep ~400 sessions
            bars[s][k] = bars[s][k][-420:]
    cache["checked_at"] = t_now.isoformat(timespec="seconds")
    stats["lagging"] = sum(1 for s in syms if s in bars and bars[s]["d"] and bars[s]["d"][-1] < want)
    CACHE.mkdir(exist_ok=True)
    (CACHE / "daily.json").write_text(json.dumps(cache, separators=(",", ":")), encoding="utf-8")
    return cache, stats


def live_from_zerodha(path):
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    raw = raw.get("data", raw)
    inv = {v: k for k, v in ZK_INDEX.items()}
    out = {}
    for k, v in raw.items():
        o = v.get("ohlc") or {}
        if v.get("last_price") and o.get("open") and o.get("high") and o.get("low"):
            sym = inv.get(k) or k.split(":", 1)[-1]
            out[sym] = {"open": o["open"], "high": o["high"], "low": o["low"], "last": v["last_price"]}
    return out, f"Zerodha ohlc file (live), {len(out)} instruments"


def dhan_ids():
    """symbol -> Dhan NSE_EQ security id, from option-scan/data/dhan_ids.json plus the ND files (read-only)."""
    ids = {}
    for f in (ROOT / "dhan-live/data/dhan_security_ids.json", HERE / "data/dhan_ids.json"):
        try:
            ids.update({k: int(v) for k, v in json.loads(f.read_text(encoding="utf-8")).items()})
        except Exception:  # noqa: BLE001
            pass
    try:
        for k, v in json.loads((ROOT / "dhan-live/data/cc_config.json").read_text(encoding="utf-8"))["universe"].items():
            ids.setdefault(k, int(v["security_id"]))
    except Exception:  # noqa: BLE001
        pass
    return ids


def live_from_dhan(path):
    """Dhan market_data ohlc text: '<security_id>: LTP Rs<x> | O <o> H <h> L <l>' per line."""
    import re
    num = r"([\d,]+(?:\.\d+)?)"
    by_id = {str(v): k for k, v in dhan_ids().items()}
    out, flat = {}, 0
    for sid, ltp, o, h, l in re.findall(r"(\d+):\s*LTP\s*\u20b9?\s*" + num + r"\s*\|\s*O\s*" + num + r"\s*H\s*" + num + r"\s*L\s*" + num, Path(path).read_text(encoding="utf-8")):
        if sid in by_id:
            f = lambda x: float(x.replace(",", ""))
            v = {"open": f(o), "high": f(h), "low": f(l), "last": f(ltp)}
            if not (v["open"] and v["high"] and v["low"]):   # Dhan returns O/H/L = 0 outside market hours: only the last price is usable
                flat += 1
                v.update(open=v["last"], high=v["last"], low=v["last"], flat=True)
            out[by_id[sid]] = v
    return out, f"Dhan ohlc file (live), {len(out)} instruments" + (f", {flat} without O/H/L (last price only, market closed)" if flat else "")


def live_from_yahoo(syms):
    """One batched call for the last 2 days; only a bar dated today counts as the forming bar (it may lag the exchange by several minutes)."""
    try:
        import yfinance as yf
        df = yf.download([yf_ticker(s) for s in syms], period="2d", interval="1d", auto_adjust=False, progress=False, group_by="ticker", threads=True)
    except Exception:  # noqa: BLE001
        return {}, "Yahoo live bar failed"
    today, out = now_ist().strftime("%Y-%m-%d"), {}
    for s in syms:
        try:
            x = df[yf_ticker(s)].dropna(subset=["Close"])
            r = x.iloc[-1]
            if str(x.index[-1].date()) == today:
                out[s] = {"open": float(r["Open"]), "high": float(r["High"]), "low": float(r["Low"]), "last": float(r["Close"])}
        except Exception:  # noqa: BLE001
            continue
    return out, f"Yahoo batch (may lag the exchange), {len(out)} instruments"


def ban_list(net=True):
    p = CACHE / "ban.json"
    try:
        c = json.loads(p.read_text(encoding="utf-8"))
        if (now_ist() - datetime.fromisoformat(c["fetched_at"])).total_seconds() < 900 or not net:
            return c
    except Exception:  # noqa: BLE001
        c = {"symbols": [], "ok": False}
    if not net:
        return c
    try:
        req = urllib.request.Request(BAN_URL, headers={"User-Agent": "Mozilla/5.0", "Referer": "https://www.nseindia.com/"})
        text = urllib.request.urlopen(req, timeout=25).read().decode("utf-8", "replace")
        m = re.search(r"Trade Date\s+(\d{1,2}-[A-Za-z]{3}-\d{4})", text)
        syms = [x[1].upper() for x in ([y.strip() for y in ln.split(",")] for ln in text.splitlines()) if len(x) >= 2 and x[0].isdigit() and x[1]]
        c = {"ok": True, "fetched_at": now_ist().isoformat(timespec="seconds"), "trade_date": m.group(1) if m else None, "symbols": syms}
        CACHE.mkdir(exist_ok=True)
        p.write_text(json.dumps(c), encoding="utf-8")
    except Exception as e:  # noqa: BLE001
        c = dict(c, ok=False, error=str(e)[:120])
    return c


# ---------------------------------------------------------------- positions and actions
def load_legs(folder):
    """Open option legs from the broker's own engine file (read-only) -> (legs, as_of text, stocks dict)."""
    try:
        d = json.loads((ROOT / folder / "covered_call_signals.json").read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return [], "no engine file", {}
    st = d["stocks"] if isinstance(d["stocks"], list) else list(d["stocks"].values())
    legs, stocks = [], {}
    for s in st:
        stocks[s["symbol"]] = s
        for l in s.get("legs") or []:
            legs.append(dict(l, symbol=s["symbol"]))
    return legs, f"engine {str(d.get('generated_at', ''))[:16]}, prices {str(d.get('live_prices_at') or '')[:16] or 'n/a'}", stocks


def overlay_az(legs, path):
    """Refresh AZ leg premiums / quantities from a fresh raw Zerodha get_positions pull. Returns (legs, note)."""
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    raw = raw.get("data", raw) if isinstance(raw, dict) else raw
    last = {}
    for i, x in enumerate(raw):
        last[(x.get("tradingsymbol"), x.get("product"))] = i
    net = {x["tradingsymbol"]: x for i, x in enumerate(raw) if last[(x.get("tradingsymbol"), x.get("product"))] == i and x.get("exchange") == "NFO"}
    out, closed, upd = [], 0, 0
    for l in legs:
        x = net.get(l.get("tradingsymbol"))
        if x is None or not x.get("quantity"):
            closed += 1
            continue
        out.append(dict(l, ltp=x["last_price"], pnl_rs=x["pnl"], qty=abs(x["quantity"])))
        upd += 1
    known = {l.get("tradingsymbol") for l in legs}
    new = [t for t, x in net.items() if x.get("quantity") and t not in known and re.search(r"(CE|PE)$", t) and not t.startswith(tuple(INDEX) + ("FINNIFTY", "MIDCPNIFTY"))]
    return out, f"live positions pulled: {upd} legs repriced, {closed} no longer open, {len(new)} not in the engine file (new since the last refresh: {', '.join(new[:6])})" if new or closed else f"live positions pulled: {upd} legs repriced"


def dte(expiry):
    try:
        return (datetime.fromisoformat(expiry).date() - now_ist().date()).days
    except Exception:  # noqa: BLE001
        return 99


def leg_action(l, sig, banned, stock):
    """-> (urgency 0-3, action text). 0 = do now, 1 = today, 2 = plan, 3 = hold. Short legs carry the rules; longs follow their short."""
    sym, typ, side = l["symbol"], l["type"], l["side"]
    sold = l.get("avg") or l.get("sell_avg") or 0
    p, K, spot = l.get("ltp"), l["strike"], (sig or {}).get("price") or (stock or {}).get("spot")
    spread = bool(l.get("spread"))
    if side == "LONG":
        if sym in banned:
            return 1, "Sell the hedge together with the short (F&O ban)"
        return 3, "Hedge: follows its short"
    if sym in banned:
        return 0, "CLOSE: stock in F&O ban"
    if p and sold:
        if spread and p >= 2 * sold:
            return 0, f"CLOSE both legs: short at 2x ({p:g} vs sold {sold:g})"
        if not spread and p >= 3 * sold:
            return 0, f"CLOSE NOW: 3x stop ({p:g} vs sold {sold:g})"
        if p <= 0.4 * sold:
            return 1, f"Book profit{' (both legs)' if spread else ''}: 60% decayed ({p:g} vs sold {sold:g})"
    if spot and ((typ == "CE" and spot > K) or (typ == "PE" and spot < K)):
        return 0, f"CLOSE: strike breached (price {spot:g} vs {K:g})"
    if (stock or {}).get("event_block"):
        return 1, f"Close before the event: {stock['event_block']}"
    if dte(l["expiry"]) <= 7:
        return 2, f"Expiry in {dte(l['expiry'])} days: close or let expire"
    return 3, "Hold"


def v3_leg_signal(l, legs, sig):
    """Hedge / Release signal for a SHORT leg (v3). legs = this broker's legs of the stock. -> text or None."""
    if not sig or l["side"] != "SHORT":
        return None
    typ, K = l["type"], l["strike"]
    longs = [x for x in legs if x["side"] == "LONG" and x["type"] == typ and x["expiry"] == l["expiry"]]
    below = typ == "CE"
    hedged = sum(x["qty"] for x in longs if ((x["strike"] < K) if below else (x["strike"] > K))) >= l["qty"]
    bars = sig["v3"]["bars"]
    if not bars:
        return None
    want_col, want_above = ("green", True) if typ == "CE" else ("red", False)
    fresh = [b for b in bars if b["clean"] and b["col"] == want_col and b["above"] == want_above]
    orig_col = "red" if typ == "CE" else "green"
    back = [b for b in bars if b["clean"] and b["col"] == orig_col and b["above"] != want_above]
    latest_ok = bars[0]["above"] == want_above
    if not hedged and fresh and latest_ok:
        return f"Hedge signal: clean {want_col} candle {'above' if want_above else 'below'} the 21 EMA: buy the {typ} one strike {'below' if below else 'above'} and open the {'BPS' if below else 'CS'}"
    if hedged and back and not fresh:
        return f"Release signal: clean {orig_col} candle is back: close the bought {typ} hedge"
    return None


def when(x):
    if x["provisional"]:
        return "today so far (provisional)"
    return "on the last completed bar" if x["age"] == 0 else f"{x['age']} bar(s) before it"


def short_name(l):
    return f"{l['symbol']} {l['strike']:g}{l['type']} {l['expiry'][5:]}"


# ---------------------------------------------------------------- run
def run(a):
    t = now_ist()
    syms = universe()
    cache, stats = update_daily(syms, net=not a.no_net)
    bars = cache.get("bars", {})
    if a.live_file:
        live, live_src = (live_from_zerodha if Path(a.live_file).read_text(encoding='utf-8').lstrip().startswith('{') else live_from_dhan)(a.live_file)
    elif a.no_net:
        live, live_src = {}, "no live bar (offline)"
    else:
        live, live_src = live_from_yahoo(syms)
    market_open = t.weekday() < 5 and (9, 15) <= (t.hour, t.minute) < (15, 45)
    patched = 0
    if live and not market_open:       # Yahoo sometimes publishes a session without its close: the broker feed's last price after the close IS the close
        for s in syms:
            b = bars.get(s)
            if b and live.get(s) and b["d"][-1] < stats["want"]:
                v = dict(live[s])
                pt = (cache.get("partial") or {}).get(s)
                if pt and pt["d"] == stats["want"] and v.get("flat"):   # broker gave only a last price: take O/H/L from Yahoo's unfinished row
                    v.update(open=pt["o"], high=max(pt["h"], v["last"]), low=min(pt["l"], v["last"]))
                bars[s] = {k: list(b[k]) + [x] for k, x in zip(("d", "o", "h", "l", "c"), (stats["want"], v["open"], v["high"], v["low"], v["last"]))}
                patched += 1
        stats["patched"] = patched
        live = {}
    if not market_open:
        live = {}                                                   # outside 09:15-15:45 there is no forming bar
    res = {}
    for s in syms:
        if s in bars:
            r = analyse(bars[s], live.get(s) if live.get(s) and (not bars[s]["d"] or bars[s]["d"][-1] < t.strftime("%Y-%m-%d")) else None)
            if r:
                res[s] = r
    ban = ban_list(net=not a.no_net)
    banned = set(ban.get("symbols", []))
    # ---- new-since-last-run
    prev = {}
    try:
        prev = json.loads((CACHE / "last_signals.json").read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        pass
    keys = {}
    for s, r in res.items():
        for e in r["v3"]["entries"]:
            if e.get("valid") is False:
                continue
            keys[f"{s}|v3|{e['side']}|{e['date']}"] = 1
    new = {k for k in keys if k not in prev.get("keys", {})} if prev else set()
    CACHE.mkdir(exist_ok=True)
    (CACHE / "last_signals.json").write_text(json.dumps({"at": t.isoformat(timespec="seconds"), "keys": keys}), encoding="utf-8")
    # ---- brokers
    held = {}
    broker_legs = {}
    for code, _, folder in BROKERS:
        legs, asof, stocks = load_legs(folder)
        note = ""
        if code == "AZ" and a.az_positions:
            legs, note = overlay_az(legs, a.az_positions)
        broker_legs[code] = (legs, asof, stocks, note)
        for l in legs:
            held.setdefault(l["symbol"], {}).setdefault(code, set()).add("BPS" if (l["type"] == "PE" and l["side"] == "SHORT") else ("CS" if l["type"] == "CE" and l["side"] == "SHORT" else "long"))
    out = {"at": t.isoformat(timespec="seconds"), "market_open": market_open, "stats": stats, "live_src": live_src, "ban": ban, "res": res, "new": sorted(new)}
    lines = [f"OPTION SCAN {t.strftime('%a %d %b %H:%M')} IST | market {'OPEN' if market_open else 'closed'} | {len(res)} of {len(syms)} instruments scored | last completed session {stats['want']}"]
    lines.append(f"Data: live bar = {live_src}; daily cache delta = {stats['new_bars']} new bars, {stats['seeded']} seeded, {stats['failed']} failed; {stats.get('patched', 0)} last bars patched from the live feed, {stats['lagging'] - stats.get('patched', 0)} instruments still lag the last session (Yahoo has no close yet)" + (f"; positions: {broker_legs['AZ'][3]}" if broker_legs["AZ"][3] else ""))

    def open_in(s):
        h = held.get(s, {})
        return ", ".join(f"{c}:{'/'.join(sorted(v))}" for c, v in h.items()) or "-"

    rows = []
    for s, r in res.items():
        for e in r["v3"]["entries"]:
            if e.get("valid") is False and not a.all:   # cancelled by a later bar
                continue
            k = f"{s}|v3|{e['side']}|{e['date']}"
            h = held.get(s, {})
            add = any(e["side"] in v for v in h.values())
            when_ = "today so far (provisional)" if e["prov"] else ("on the last completed bar" if e["age"] == 0 else f"{e['age']} bar(s) before it")
            rows.append((e["age"], s, "Add" if add else "Entry", f"clean candle {e['how']} {when_}", e["side"], k in new, r))
    rows.sort(key=lambda x: (not x[5], x[0], x[1]))
    lines.append("")
    lines.append(f"## 1 v3 signals ({len(rows)} entry / add rows, {sum(1 for x in rows if x[5])} new since last run{'' if prev else ' (first run: no baseline)'}; signals only, no strike or size)")
    lines.append("| New | Instrument | Kind | Detail | Side | Banned | Open positions |")
    lines.append("|---|---|---|---|---|---|---|")
    shown = rows[: a.limit] if not a.all else rows
    for _, s, kind, det, side, isnew, _r in shown:
        lines.append(f"| {'NEW' if isnew else ''} | {s} | {kind} | {det} | {side} | {'BAN' if s in banned else ''} | {open_in(s)} |")
    if len(rows) > len(shown):
        lines.append(f"({len(rows) - len(shown)} more rows hidden; rerun with --all)")
    # ---- ban
    lines.append("")
    lines.append(f"## 2 F&O ban ({len(banned)} stocks, list for {ban.get('trade_date')}{'' if ban.get('ok') else ', NOT refreshed: ' + str(ban.get('error', 'no data'))})")
    if banned:
        lines.append("| Stock | ND | AZ | DI | Action |")
        lines.append("|---|---|---|---|---|")
        for s in sorted(banned):
            h = held.get(s, {})
            cell = lambda c: "/".join(sorted(h[c])) if c in h else "-"
            lines.append(f"| {s} | {cell('ND')} | {cell('AZ')} | {cell('DI')} | {'CLOSE in the broker app (only reducing trades are allowed)' if h else 'No position'} |")
    else:
        lines.append("None.")
    # ---- per broker
    n_sec = 3
    for code, name, folder in BROKERS:
        legs, asof, stocks, note = broker_legs[code]
        acts = []
        for l in legs:
            ac = leg_action(l, res.get(l["symbol"]), banned, stocks.get(l["symbol"]))
            if ac[0] == 3:
                v3t = v3_leg_signal(l, [x for x in legs if x["symbol"] == l["symbol"]], res.get(l["symbol"]))
                if v3t:
                    ac = (1, v3t)
            acts.append((ac[0], l["symbol"], l, ac[1]))
        acts.sort(key=lambda x: (x[0], x[1]))
        todo = [x for x in acts if x[0] < 3]
        lines.append("")
        lines.append(f"## {n_sec} {code} ({name}) positions: {len(todo)} need action of {len(legs)} legs ({asof})")
        n_sec += 1
        if todo:
            lines.append("| When | Leg | Side | P&L | Action |")
            lines.append("|---|---|---|---|---|")
            for u, s, l, txt in todo:
                lines.append(f"| {['NOW', 'TODAY', 'PLAN'][u]} | {short_name(l)} | {l['side']} | {round(l.get('pnl_rs') or 0):,} | {txt} |")
        else:
            lines.append("No leg needs action on these rules.")
        out.setdefault("actions", {})[code] = [{"urgency": u, "leg": short_name(l), "side": l["side"], "action": txt} for u, s, l, txt in todo]
    text = "\n".join(lines)
    print(text)
    if a.json:
        Path(a.json).write_text(json.dumps(out, default=list), encoding="utf-8")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--live-file", help="Zerodha market ohlc json for NSE:<SYMBOL> of every F&O stock plus the two indices")
    ap.add_argument("--az-positions", help="raw Zerodha get_positions json (reprices the AZ legs)")
    ap.add_argument("--no-net", action="store_true", help="use only the cache and the files (no downloads)")
    ap.add_argument("--all", action="store_true", help="list every signal row, including the unclean and older ones")
    ap.add_argument("--limit", type=int, default=60)
    ap.add_argument("--json")
    run(ap.parse_args())


if __name__ == "__main__":
    main()
