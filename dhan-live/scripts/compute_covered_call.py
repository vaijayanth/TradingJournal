"""Covered Call Hedging (Dhan investment portfolio) - signals + live option tracker.

Rules (user, 2026-11-08):
  * Universe = the investment-portfolio stocks that have listed options (data/cc_config.json).
  * RSI(14) overrides the colour: RSI > 70 -> sell the call (0.10 delta); RSI < 30 -> bull put spread.
  * Otherwise Supertrend GREEN -> bull put spread: sell the put nearest 0.15 delta, buy the put 2 listed strikes
    lower (no flip-age window for options - any green stock without a put spread is a signal).
  * Supertrend RED   -> sell the call nearest 0.10 delta only (no put spread).
  * Expiry: the current month; after the 15th the next month is shown as well.
  * 1 lot per signal (flagged when the shares held do not cover the lot). Lot sizes: NSE's official F&O lot file
    (data/nse_lots.json, per expiry month, from update_lot_sizes.py); cc_config.json is the fallback.
  * Averaging (the shares themselves): Supertrend green AND loss on the holding <= -6% -> buy 1/10 of the open
    quantity (min 1 share, same rounding as dh252), at most once every 7 days (data/cc_adds.json holds the last add date).
  * Exits: (1) short option price >= 3x its sold premium  -> EXIT
           (2) stock touches the short strike              -> WARN
           (3) end-of-day Supertrend colour change vs the colour at entry -> FLIP (close the structure,
               open the opposite). Needs an entry colour, so it only fires for stocks tagged in data/cc_tags.json.

Inputs are the RAW text the Dhan MCP returns (the refresh-dhan skill saves them verbatim, nothing is retyped):
  data/cc_raw/positions.txt                      portfolio_agent_tool "positions"
  data/cc_raw/chains/<SYMBOL>_<YYYY-MM-DD>.txt   market_data_agent_tool "optionchain" (only for stocks with a signal)
plus holdings_snapshot.json and backtester's supertrend_full.json. Deltas are not provided by Dhan; they are
computed here (Black-Scholes from the chain's IV, r from the config, no dividends), so treat them as estimates.

Usage: python scripts/compute_covered_call.py --supertrend <supertrend_full.json> [--out covered_call_signals.json]
"""

import argparse
import json
import math
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path


def _ban_symbols(data_dir):
    """Symbols in today's NSE F&O ban list (this broker's own data/fno_ban.json); empty when the list could not be fetched."""
    p = Path(data_dir) / "fno_ban.json"
    try:
        j = json.loads(p.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return set(), None
    return (set(j.get("symbols", [])) if j.get("ok") else set()), j.get("trade_date")


def _st_state(highs, lows, closes, period=10, mult=3.0):
    """Supertrend(10,3) as the backtester computes it: (direction of the last bar, final lower band, final upper band)."""
    n = len(closes)
    if n <= period:
        return None, None, None
    tr = [highs[0] - lows[0]] + [max(highs[i] - lows[i], abs(highs[i] - closes[i - 1]), abs(lows[i] - closes[i - 1])) for i in range(1, n)]
    atr = [None] * n
    atr[period - 1] = sum(tr[:period]) / period
    for i in range(period, n):
        atr[i] = (atr[i - 1] * (period - 1) + tr[i]) / period
    s = period - 1
    mid = (highs[s] + lows[s]) / 2
    fu, fl = mid + mult * atr[s], mid - mult * atr[s]
    d = "down" if closes[s] <= fu else "up"
    for i in range(s + 1, n):
        mid = (highs[i] + lows[i]) / 2
        bu, bl = mid + mult * atr[i], mid - mult * atr[i]
        fu = bu if (bu < fu or closes[i - 1] > fu) else fu
        fl = bl if (bl > fl or closes[i - 1] < fl) else fl
        d = ("up" if closes[i] > fu else "down") if d == "down" else ("down" if closes[i] < fl else "up")
    return d, fl, fu


def _st_distances(symbols, data_dir, ttl_minutes=30, flips=None):
    """Distance to the Supertrend flip per stock (user, 2026-11-26): green = % the price can fall to the lower line before the colour turns red, red = % it can rise to the upper line
    before it turns green. Computed from Yahoo daily candles (the last bar can lag a session for some stocks: `bar` says which date it is) and cached in data/st_distance.json
    for ttl_minutes. A failure returns what the cache has (or nothing); it never stops the engine. Information only."""
    cache = Path(data_dir) / "st_distance.json"
    now = datetime.now(timezone.utc)
    rows = {}
    try:
        c = json.loads(cache.read_text(encoding="utf-8"))
        rows = c.get("rows", {})
        age = (now - datetime.fromisoformat(c["fetched_at"])).total_seconds() / 60
        if age <= ttl_minutes and all(s in rows for s in symbols) and (not flips or all(("flip_move_3d" in rows[s]) or not flips.get(s) for s in symbols)):
            return rows
    except Exception:  # noqa: BLE001
        pass
    try:
        import yfinance as yf
        df = yf.download([s + ".NS" for s in symbols], period="1y", interval="1d", auto_adjust=False, progress=False, group_by="ticker", threads=True)
    except Exception:  # noqa: BLE001
        return rows
    out = {}
    for s in symbols:
        try:
            x = df[s + ".NS"].dropna(subset=["Close"]) if len(symbols) > 1 else df.dropna(subset=["Close"])
            d, fl, fu = _st_state(x["High"].tolist(), x["Low"].tolist(), x["Close"].tolist())
            px = float(x["Close"].iloc[-1])
            if d is None or px <= 0:
                continue
            line = fl if d == "up" else fu
            fm = None                      # the 3-day move into the flip bar, in %: a sharp one means a 'spike flip' (user, 2026-11-27: the new structure's tail risk is about double)
            if flips and flips.get(s):
                try:
                    dates = [str(t.date()) for t in x.index]
                    k = next(i for i, dt in enumerate(dates) if dt >= flips[s])
                    if k >= 3:
                        cl = x["Close"].tolist(); fm = round((cl[k] / cl[k - 3] - 1) * 100, 1)
                except Exception:  # noqa: BLE001
                    fm = None
            out[s] = {"flip_move_3d": fm, "colour": "green" if d == "up" else "red", "line": round(float(line), 2), "price": round(px, 2), "dist_pct": round((px - line) / px * 100 if d == "up" else (line - px) / px * 100, 2), "bar": str(x.index[-1].date())}
        except Exception:  # noqa: BLE001
            continue
    if out:
        try:
            cache.write_text(json.dumps({"fetched_at": now.isoformat(timespec="seconds"), "rows": out}, separators=(",", ":")), encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass
        return out
    return rows


def _lvl21(hi, lo, dates):
    """Plain-candle support / resistance (user, 2026-12-13): resistance = the highest high and support = the lowest low of the 21 sessions BEFORE the latest bar, so a close beyond it is a real breakout / breakdown.
    Returns (res, res_date, sup, sup_date). Replaces the Heikin-Ashi flip pivots. Information only."""
    n = len(hi)
    a, b = max(0, n - 22), n - 1
    if b - a < 5:
        return None, None, None, None
    ri = max(range(a, b), key=lambda i: hi[i]); si = min(range(a, b), key=lambda i: lo[i])
    return round(hi[ri], 2), str(dates[ri])[:10], round(lo[si], 2), str(dates[si])[:10]


def _flip_pivots(hi, lo, hc, ho, col, dates):
    """Immediate Heikin-Ashi pivots (user, 2026-11-30): ONE resistance and ONE support. At every HA colour flip the run that just ended leaves a swing level: the highest HA high of a green run
    (resistance) or the lowest HA low of a red run (support). Resistance = the top of the LATEST completed green run, raised to any older flip top within 1% above it and no more than 20 sessions
    old (a cluster of tops is one line, drawn at its highest); support = the floor of the LATEST completed red run, lowered the same way. Only flips within the last 60 sessions count.
    Returns (res, res_date, sup, sup_date); a missing side is None. HA high = max(high, HA open, HA close), HA low = min(low, HA open, HA close)."""
    n = len(col)
    hh = [max(hi[i], ho[i], hc[i]) for i in range(n)]
    ll = [min(lo[i], ho[i], hc[i]) for i in range(n)]
    res, sup, i = [], [], 0
    while i < n:
        j = i
        while j + 1 < n and col[j + 1] == col[i]:
            j += 1
        if j + 1 < n and n - 1 - j <= 60:                       # a COMPLETED run (a flip followed it)
            d, age = str(dates[j + 1])[:10], n - 1 - j
            if col[i] == "green":
                res.append((max(hh[i:j + 2]), d, age))
            else:
                sup.append((min(ll[i:j + 2]), d, age))
        i = j + 1
    r = s = (None, None)
    if res:
        lv, d, _ = res[-1]
        top = max([lv] + [a for a, _, ag in res[:-1] if ag <= 20 and lv <= a <= lv * 1.005])
        r = (round(top, 2), d)
    if sup:
        lv, d, _ = sup[-1]
        bot = min([lv] + [a for a, _, ag in sup[:-1] if ag <= 20 and lv * 0.995 <= a <= lv])
        s = (round(bot, 2), d)
    return r[0], r[1], s[0], s[1]


def _pv_txt(r):
    """Resistance / support wording for the HA prompts (one number each, with the distance from the price)."""
    out = []
    px = r.get("price") or 0
    if r.get("res"):
        out.append(f"resistance {r['res']:g} ({(r['res'] / px - 1) * 100:+.1f}% from the price, flip {r['res_date']})" + (", price is already through it" if px > r["res"] else "")) if px else None
    if r.get("sup"):
        out.append(f"support {r['sup']:g} ({(r['sup'] / px - 1) * 100:+.1f}% from the price, flip {r['sup_date']})" + (", price is already through it" if px < r["sup"] else "")) if px else None
    return "; ".join(out) or f"5-day high {r['high5']:g}"


def _res_lvl(r):
    return r["res"] if r.get("res") and r["res"] > (r.get("price") or 0) else r["high5"]   # a resistance the price already broke is no level to sell above: fall back to the 5-day high


def _ha_chart(op, hi, lo, cl, hc, ho, idx, keep=252):
    """Last `keep` sessions (1 year, end of day) of plain Heikin-Ashi candles for the hover chart on the Options page (user, 2026-11-30: no Supertrend line, just HA with the latest resistance and
    support). HA high / low = max / min of the real high / low and the HA open / close. Compact arrays, prices rounded (whole rupees above 1,000, one decimal above 100), `t` = yymmdd. Information only."""
    n = len(cl); a = n - min(n, keep)
    r2 = lambda v: round(float(v)) if v >= 1000 else round(float(v), 1) if v >= 100 else round(float(v), 2)
    return {"t": [int(idx[i].strftime("%y%m%d")) for i in range(a, n)], "o": [r2(ho[i]) for i in range(a, n)], "c": [r2(hc[i]) for i in range(a, n)],
            "h": [r2(max(hi[i], ho[i], hc[i])) for i in range(a, n)], "l": [r2(min(lo[i], ho[i], hc[i])) for i in range(a, n)]}


def _ha_chart_pack(chart):
    """Compact the hover-chart data (user, 2026-11-30: 'compact it'): one shared date list `t` and per stock only the index `i` of its first bar into it (a stock whose dates are not a consecutive
    slice of the shared list keeps its own `t`); no timestamp, `as_of` = last bar date, so the file only changes when a new session closes (one commit per trading day)."""
    shared = sorted({d for v in chart.values() for d in v["t"]})
    pos = {d: i for i, d in enumerate(shared)}
    bars = {}
    for s, v in chart.items():
        i = pos[v["t"][0]]
        b = {k: v[k] for k in ("o", "h", "l", "c")}
        if shared[i:i + len(v["t"])] == v["t"]:
            b["i"] = i
        else:
            b["t"] = v["t"]
        bars[s] = b
    return {"as_of": shared[-1] if shared else None, "t": shared, "bars": bars}


HA_WICK_MAX, HA_BODY_MIN, HA_NEAR_PCT = 0.05, 0.20, 3.0   # user, 2026-12-01: clean Heikin-Ashi flip at support / resistance (wick on the flip side <= 5% of the HA range, body >= 20% so no doji, close within 3% of the level)


def _ha_setups(hi, lo, cl, hc, ho, col, dates):
    """HA flip setup (user, 2026-12-01, option 1 'update the Heikin-Ashi tab with these signals'): a clean HA flip at support (green candle with no lower wick: bull put spread idea, BPS) or at
    resistance (red candle with no upper wick: call sale idea, CS) within the last 3 completed bars. The level = the lowest HA low (highest HA high) of the opposite-colour run that the flip ended,
    including the flip candle; `dist` = how far the flip candle's real close is from it. Returns the newest qualifying setup {side, age (0 = last completed bar), wick %, body %, level, dist %, date} or None.
    Information only: swing-backtest/ha_flip_rule_study.py (2026-12-01) found no edge in the rule on 3 years of F&O history, so nothing here is a rule, alert, guardrail or order."""
    n = len(col)
    hh = [max(hi[i], ho[i], hc[i]) for i in range(n)]
    ll = [min(lo[i], ho[i], hc[i]) for i in range(n)]
    for k in range(3):
        i = n - 1 - k
        if i < 2 or col[i] == col[i - 1]:
            continue
        j = i - 1
        while j - 1 >= 0 and col[j - 1] == col[i - 1]:
            j -= 1
        rng = hh[i] - ll[i]
        if rng <= 0:
            continue
        body = abs(hc[i] - ho[i]) / rng
        if col[i] == "green":
            lvl = min(ll[j:i + 1]); side, wick, dist = "BPS", (ho[i] - ll[i]) / rng, (cl[i] / lvl - 1) * 100
        else:
            lvl = max(hh[j:i + 1]); side, wick, dist = "CS", (hh[i] - ho[i]) / rng, (lvl / cl[i] - 1) * 100
        if wick <= HA_WICK_MAX and body >= HA_BODY_MIN and 0 <= dist <= HA_NEAR_PCT:
            return {"side": side, "age": k, "wick": round(wick * 100, 1), "body": round(body * 100), "level": round(lvl, 2), "dist": round(dist, 1), "date": str(dates[i])[:10]}
    return None


V2_W_FLIP, V2_W_LOC, V2_W_STRU, V2_DBL_TOL_PCT, V2_N12 = 30, 25, 25, 1.0, 1.175   # Options Strategy V2 (user, 2026-12-02/03): weights (max 80, scaled to 100), double top / bottom tolerance, 0.12-delta z


def _v2_raw(hi, lo, cl, hc, ho, col, dates):
    """V2 raw inputs per stock (Options Strategy V2, OPTIONS_STRATEGY_V2.md): ATR(14), the 50-day average, the HA flip within the last 3 completed bars (age 0-2, colour after the flip, doji flag = body < 20% of
    the HA range) and the last three confirmed real-price 3-bar swing highs / lows (price, bars ago, date) for the double top / lower high (double bottom / higher low) structure. Information only."""
    n = len(cl)
    pc = [cl[0]] + list(cl[:-1])
    atr = max(hi[0] - lo[0], 0.0)
    for i in range(1, n):
        atr = (atr * 13 + max(hi[i] - lo[i], abs(hi[i] - pc[i]), abs(lo[i] - pc[i]))) / 14
    hh = [max(hi[i], ho[i], hc[i]) for i in range(n)]
    ll = [min(lo[i], ho[i], hc[i]) for i in range(n)]
    fl_age = fl_col = fl_doji = None
    for k in range(3):
        i = n - 1 - k
        if i >= 1 and col[i] != col[i - 1]:
            rng = hh[i] - ll[i]
            fl_age, fl_col, fl_doji = k, col[i], bool(rng > 0 and abs(hc[i] - ho[i]) / rng < 0.20)
            break
    f = 3
    sh = [(round(hi[i], 2), n - 1 - i, str(dates[i])[:10]) for i in range(max(f, n - 130), n - f) if hi[i] == max(hi[i - f:i + f + 1])][-3:]
    sl = [(round(lo[i], 2), n - 1 - i, str(dates[i])[:10]) for i in range(max(f, n - 130), n - f) if lo[i] == min(lo[i - f:i + f + 1])][-3:]
    # Heikin-Ashi close crossing its 50-day EMA (user, 2026-12-03: 'entry signals of Heikin-Ashi candle crossing 50 EMA'): up-cross -> bull put spread (BPS), down-cross -> call sale (CS), within the last 3 completed bars
    ema, ex = [hc[0]], None
    for i in range(1, n):
        ema.append(hc[i] * (2 / 52) + ema[-1] * (1 - 2 / 52))
    for k in range(3):
        i = n - 1 - k
        if i >= 1 and n >= 60:
            if hc[i - 1] <= ema[i - 1] and hc[i] > ema[i]:
                ex = {"side": "BPS", "age": k, "ema": round(ema[-1], 2), "dist_pct": round((cl[-1] / ema[-1] - 1) * 100, 1), "date": str(dates[i])[:10]}
                break
            if hc[i - 1] >= ema[i - 1] and hc[i] < ema[i]:
                ex = {"side": "CS", "age": k, "ema": round(ema[-1], 2), "dist_pct": round((cl[-1] / ema[-1] - 1) * 100, 1), "date": str(dates[i])[:10]}
                break
    # HA flip x 50 EMA position rule (user, 2026-12-03): the flip bar's HA close above / below its EMA (fl_pos) and the latest bar's (pos); information only
    hr = None
    if n >= 60:
        fi = n - 1 - fl_age if fl_age is not None else None
        fw = None   # wick on the flip candle's far side (user, 2026-12-03: a red flip needs no head = no upper wick, a green flip needs no tail = no lower wick), share of the HA range
        if fi is not None and hh[fi] - ll[fi] > 0:
            fw = round(((hh[fi] - ho[fi]) if fl_col == "red" else (ho[fi] - ll[fi])) / (hh[fi] - ll[fi]) * 100, 1)
        hr = {"pos": "above" if hc[-1] > ema[-1] else "below", "ema": round(ema[-1], 2), "fl_pos": (("above" if hc[fi] > ema[fi] else "below") if fi is not None else None), "fl_wick": fw}
    return {"atr": round(atr, 4), "sma50": round(sum(cl[-50:]) / 50, 2) if n >= 50 else None, "fl_age": fl_age, "fl_col": fl_col, "fl_doji": fl_doji, "sh": sh, "sl": sl, "ema_x": ex, "hr": hr}


def _double_pat(raw):
    """Double top / double bottom on real-price confirmed 3-bar swings (user, 2026-12-12: 'add filters double top, double bottom'): same definition as the V2 structure score, independent of the HA colour:
    the last two swing highs (lows) within V2_DBL_TOL_PCT of each other, 5-40 bars apart, the latest within 20 bars. Returns {'dt': {...}|None, 'db': {...}|None}. Information only."""
    out = {"dt": None, "db": None}
    for key, name in (("sh", "dt"), ("sl", "db")):
        sw = (raw or {}).get(key) or []
        if len(sw) >= 2:
            (p1, a1, d1), (p2, a2, d2) = sw[-2], sw[-1]
            gap = a1 - a2
            if a2 <= 20 and 5 <= gap <= 40 and p1 and abs(p2 - p1) / p1 * 100 <= V2_DBL_TOL_PCT:
                out[name] = {"level": round((p1 + p2) / 2, 2), "p1": p1, "p2": p2, "bars_ago": a2, "gap": gap, "d1": d1, "d2": d2}
    return out


def _v2_signal(s_, r_, ban, mdate, lots):
    """Options Strategy V2 signal for one stock (user, 2026-12-02 'defaults', 2026-12-03 'approve phase 1'; swing-backtest/v2_score_study.py): direction = the HA colour (red -> call sale CS, green -> bull put spread BPS).
    Score = (flip event 30 [age 0 / 1 / 2 = 30 / 20 / 10] + location up to 25 [distance of the price from the IMMEDIATE HA level in ATR: <= 0.5 -> 25, <= 1 -> 18, <= 2 -> 8] + structure up to 25 [double top / bottom = 25,
    lower high / higher low = 15, on real-price swings within 20 bars]) / 80 x 100. Candle quality is NOT scored (no information in the test); a doji flip candle is a caution. Size: calls follow the score (>= 70 full, 50-69 half,
    below 50 none), puts follow the IVP gate (>= 50 full, 30-49 half), IVP < 30 skips both; naked call only with score >= 60 AND the close below the 50-day average, otherwise a bear call spread. The short strike is a
    Black-Scholes proxy of 0.12 delta from the stock's ATM IV, never inside the level; the real strike comes from the option chain at ticket time. Blocks: F&O ban, results / ex-dividend close window, the same side already open, IVP < 30.
    Information only: no rule, alert, guardrail or order reads it (phase 1)."""
    raw = (r_ or {}).get("v2raw")
    if not raw or not raw.get("atr"):
        return None
    colour, px, atr = r_["colour"], s_["spot"], raw["atr"]
    cs = colour == "red"
    side = "CS" if cs else "BPS"
    flip = {0: V2_W_FLIP, 1: 20, 2: 10}.get(raw["fl_age"], 0) if raw.get("fl_col") == colour else 0
    level = r_.get("res") if cs else r_.get("sup")
    dist = ((level - px) if cs else (px - level)) / atr if level else None
    loc = 0 if dist is None or dist < 0 else (V2_W_LOC if dist <= 0.5 else 18 if dist <= 1 else 8 if dist <= 2 else 0)
    sw = raw["sh"] if cs else raw["sl"]
    stru, stru_txt = 0, None
    if len(sw) >= 2:
        (p1, a1, _), (p2, a2, _) = sw[-2], sw[-1]
        gap = a1 - a2
        if a2 <= 20 and 5 <= gap <= 40 and abs(p2 - p1) / p1 * 100 <= V2_DBL_TOL_PCT:
            stru, stru_txt = V2_W_STRU, "double top" if cs else "double bottom"
        elif a2 <= 20 and gap <= 60 and ((p2 <= p1 * 0.995) if cs else (p2 >= p1 * 1.005)):
            stru, stru_txt = 15, "lower high" if cs else "higher low"
    tot = flip + loc + stru
    score = round(tot / 80 * 100)
    ivp = s_.get("ivp")
    size = ("full" if score >= 70 else "half" if score >= 50 else "none") if cs else ("none" if ivp is None else "full" if ivp >= 50 else "half" if ivp >= 30 else "none")
    if ivp is not None and ivp < 30:
        size = "none"
    exps = sorted(lots or {})
    ok = [e for e in exps if (datetime.strptime(e, "%Y-%m-%d").date() - mdate).days >= 30]
    expiry = ok[0] if ok else (exps[-1] if exps else None)
    dte = (datetime.strptime(expiry, "%Y-%m-%d").date() - mdate).days if expiry else None
    iv = s_.get("iv")
    sig = (iv / 100 if iv and iv > 3 else iv) if iv else None
    strike = None
    if sig and dte:
        k = px * (2.718281828 ** ((1 if cs else -1) * V2_N12 * sig * (dte / 365) ** 0.5))
        if level:
            k = max(k, level) if cs else min(k, level)
        strike = round(k, 2) if k < 100 else round(k)
    sma50 = raw.get("sma50")
    naked = bool(cs and score >= 60 and sma50 and px < sma50)
    shorts = [l for l in s_.get("legs", []) if l["side"] == "SHORT"]
    blocks = []
    if s_["symbol"] in ban:
        blocks.append("F&O ban")
    if s_.get("event_block"):
        blocks.append("results / ex-dividend window")
    if any(l["type"] == ("CE" if cs else "PE") for l in shorts):
        blocks.append("same side already open")
    if ivp is not None and ivp < 30:
        blocks.append("IVP under 30")
    cautions = []
    if raw.get("fl_doji") and flip:
        cautions.append("doji flip candle")
    if dist is not None and dist < 0:
        cautions.append("price already through the level")
    if s_.get("stop_fired"):
        cautions.append("3x stop fired recently")
    emx = None
    if raw.get("ema_x"):
        emx = dict(raw["ema_x"])
        eb = []
        if s_["symbol"] in ban:
            eb.append("F&O ban")
        if s_.get("event_block"):
            eb.append("results / ex-dividend window")
        if any(l["type"] == ("CE" if emx["side"] == "CS" else "PE") for l in shorts):
            eb.append("same side already open")
        if emx["side"] == "BPS" and ivp is not None and ivp < 30:
            eb.append("IVP under 30")
        emx["blocks"] = eb
    # HA x 50 EMA rule (user, 2026-12-03): a fresh HA flip (last 3 bars) to RED -> call sale, half size when the flip bar closed ABOVE its 50 EMA, full size when BELOW; a flip to GREEN -> bull put spread, half size
    # when the flip bar closed BELOW its EMA, full size when ABOVE. Shown even when that side is already open (the page notes it). Exit side: see _ha_alerts. Information only.
    hr, hrule = raw.get("hr"), None
    if hr and raw.get("fl_col") and hr.get("fl_pos") and hr.get("fl_wick") is not None and hr["fl_wick"] <= HA_WICK_MAX * 100:   # only a clean flip candle (no head on red, no tail on green) counts
        rs_ = raw["fl_col"] == "red"
        sz = ("half" if hr["fl_pos"] == "above" else "full") if rs_ else ("half" if hr["fl_pos"] == "below" else "full")
        rb = []
        if s_["symbol"] in ban:
            rb.append("F&O ban")
        if s_.get("event_block"):
            rb.append("results / ex-dividend window")
        hrule = {"side": "CS" if rs_ else "BPS", "size": sz, "age": raw["fl_age"], "flip_pos": hr["fl_pos"], "ema": hr["ema"], "blocks": rb,
                 "open_same": any(l["type"] == ("CE" if rs_ else "PE") for l in shorts)}
    return {"side": side, "score": score, "parts": {"flip": flip, "loc": loc, "stru": stru}, "stru": stru_txt, "size": size, "level": level, "dist_atr": round(dist, 2) if dist is not None else None,
            "dist_pct": round(abs(level - px) / px * 100, 1) if level else None, "structure": ("naked call" if naked else "bear call spread") if cs else "bull put spread", "strike": strike, "expiry": expiry, "dte": dte,
            "below_sma50": bool(sma50 and px < sma50), "flip_age": raw.get("fl_age") if flip else None, "blocks": blocks, "cautions": cautions, "ema_x": emx, "ha_rule": hrule}


def _rsi14(cl, n=14):
    """Wilder RSI(14) of the last completed daily close (user, 2026-12-13: TECHM showed 14-23 from the stale backtester screen, TradingView 67). Same Yahoo bars as the Heikin-Ashi state."""
    if len(cl) <= n:
        return None
    ag = sum(max(cl[i] - cl[i - 1], 0) for i in range(1, n + 1)) / n
    al = sum(max(cl[i - 1] - cl[i], 0) for i in range(1, n + 1)) / n
    for i in range(n + 1, len(cl)):
        d = cl[i] - cl[i - 1]
        ag = (ag * (n - 1) + max(d, 0)) / n
        al = (al * (n - 1) + max(-d, 0)) / n
    return round(100.0, 1) if al == 0 else round(100 - 100 / (1 + ag / al), 1)


def _ha_state(symbols, data_dir, ttl_minutes=30):
    """Heikin-Ashi daily state per stock (user, 2026-11-30): colour of the last completed HA candle, how many days it has lasted, tomorrow's HA open (known today: the candle turns the other
    colour if the day's average price ends past it), the 5-day high / low (the immediate pivot) and the price. HA close = (O+H+L+C)/4, HA open = (previous HA open + previous HA close)/2.
    Yahoo daily candles, today's still-forming bar is dropped before 15:45 IST; cached in data/ha_state.json for ttl_minutes. A failure returns the cache; information only."""
    cache = Path(data_dir) / "ha_state.json"
    now = datetime.now(timezone.utc)
    rows = {}
    try:
        c0 = json.loads(cache.read_text(encoding="utf-8"))
        rows = c0.get("rows", {})
        age = (now - datetime.fromisoformat(c0["fetched_at"])).total_seconds() / 60
        if age <= ttl_minutes and all(s in rows and rows[s].get("pv") == 15 and "rsi" in rows[s] for s in symbols):
            return rows
    except Exception:  # noqa: BLE001
        pass
    if not symbols:
        return rows
    try:
        import yfinance as yf
        df = yf.download([s + ".NS" for s in symbols], period="1y", interval="1d", auto_adjust=False, progress=False, group_by="ticker", threads=True)
    except Exception:  # noqa: BLE001
        return rows
    t_ist = datetime.now(timezone(timedelta(hours=5, minutes=30)))
    out, chart = {}, {}
    for s in symbols:
        try:
            x = df[s + ".NS"].dropna(subset=["Close"]) if len(symbols) > 1 else df.dropna(subset=["Close"])
            if len(x) and str(x.index[-1].date()) == str(t_ist.date()) and (t_ist.hour, t_ist.minute) < (15, 45):
                x = x.iloc[:-1]                                   # today's bar is still forming
            op, hi, lo, cl = (x[k].astype(float).tolist() for k in ("Open", "High", "Low", "Close"))
            n = len(cl)
            if n < 30:
                continue
            hc, ho = list(cl), list(op)                        # plain candles (user, 2026-12-13: Heikin-Ashi retired); the machinery below reads hc / ho as close / open
            col = ["green" if hc[i] > ho[i] else "red" for i in range(n)]
            days = 1
            while days < n and col[n - 1 - days] == col[-1]:
                days += 1
            chart[s] = _ha_chart(op, hi, lo, cl, hc, ho, x.index)
            out[s] = {"colour": col[-1], "days": days, "next_open": round(cl[-1], 2), "high5": round(max(hi[-5:]), 2), "low5": round(min(lo[-5:]), 2),
                      "price": round(cl[-1], 2), "rsi": _rsi14(cl), "bar": str(x.index[-1].date()), "pv": 15, "open": round(op[-1], 2), "prev": round(cl[-2], 2), "sig": _ha_setups(hi, lo, cl, hc, ho, col, x.index), "v2raw": _v2_raw(hi, lo, cl, hc, ho, col, x.index), "v3raw": __import__("v3_signals").v3raw(hi, lo, cl, hc, ho, col, x.index), **dict(zip(("res", "res_date", "sup", "sup_date"), _lvl21(hi, lo, x.index))), **_retest(_lvl21(hi, lo, x.index), hi, lo, cl, x.index)}
        except Exception:  # noqa: BLE001
            continue
    if out:
        try:
            (Path(data_dir) / "ha_chart.json").write_text(json.dumps(_ha_chart_pack(chart), separators=(",", ":")), encoding="utf-8")
            (Path(data_dir) / "ha_chart_asof.json").write_text(json.dumps({"as_of": max(r["bar"] for r in out.values())}), encoding="utf-8")   # tiny file for the dashboard alert (chart not updated by 5 pm IST)
        except Exception:  # noqa: BLE001
            pass
        try:
            cache.write_text(json.dumps({"fetched_at": now.isoformat(timespec="seconds"), "rows": out}, separators=(",", ":")), encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass
        return out
    return rows


def _ha_provisional(ha, data_dir):
    """Today's still-forming Heikin-Ashi colour (user, 2026-11-30): from Zerodha's own live open / high / low / last (`cc_live_ohlc.json`, same IST day only) and the HA open that the last
    completed candle already fixes for today (`next_open`). Returns a COPY of the rows with `prov_colour` / `prov_close` added; a row whose confirmed bar is already today's, or with no live
    bar, is left alone. Provisional: it moves with every tick and the confirmed colour (after 15:45) is the one that counts. Information only."""
    try:
        f = json.loads((Path(data_dir) / "cc_live_ohlc.json").read_text(encoding="utf-8"))
        today = datetime.now(timezone(timedelta(hours=5, minutes=30))).strftime("%Y-%m-%d")
        if str(f.get("fetched_at", ""))[:10] != today:
            return ha
        out = {}
        for s, r in ha.items():
            b = (f.get("bars") or {}).get(s)
            r = dict(r)
            if b and r.get("bar") and r["bar"] < today:
                hc = b["last"]                                  # plain candle: colour = last vs today's open (user, 2026-12-13)
                r["prov_colour"], r["prov_close"], r["live_open"] = ("green" if hc > b["open"] else "red"), round(hc, 2), b["open"]
                r["live_last"], r["live_high"], r["live_low"] = b["last"], b["high"], b["low"]
            out[s] = r
        return out
    except Exception:  # noqa: BLE001
        return ha


def _prov_txt(r):
    return f" (today so far: {r['prov_colour']}, provisional)" if r.get("prov_colour") else ""


def _retest(pv, hi, lo, cl, dates):
    """Retest data for the HA flip levels: the highest high of the last 3 bars AFTER the resistance formed (the bar that flipped the candle is the formation, not a test), the lowest low of the
    last 3 bars after the support formed, and the close 3 bars ago (a breach counts as news only if the level was still intact then)."""
    res, res_d, sup, sup_d = pv
    n, d = len(cl), [str(v)[:10] for v in dates]
    hi3 = max([hi[i] for i in range(max(0, n - 3), n) if res_d and d[i] > res_d], default=None)
    lo3 = min([lo[i] for i in range(max(0, n - 3), n) if sup_d and d[i] > sup_d], default=None)
    return {"hi3": round(hi3, 2) if hi3 else None, "lo3": round(lo3, 2) if lo3 else None, "c4": round(cl[-4], 2) if n >= 4 else None}


def _lvl_states(ha):
    """Did the price just breach the HA flip resistance / support, or fail to (user, 2026-11-30)? Uses the live bar when one was pulled today, else the last completed bar; 'touched' = within 0.3%.
    res_state: 'broke' (price above the resistance, and the close 3 bars ago was still at or under it = a fresh breach) or 'rejected' (a high of the last 3 bars after the level formed reached
    it but the price is back at or below). sup_state: 'broke' (price below the support, close 3 bars ago at or above it) or 'held' (a low of the last 3 bars after it formed reached it but the
    price is back at or above). Returns a COPY of the rows with res_state / sup_state. Information only."""
    out = {}
    for s, r in ha.items():
        r = dict(r)
        px, c4 = r.get("live_last") or r.get("price"), r.get("c4")
        hi3 = max([v for v in (r.get("hi3"), r.get("live_high")) if v] or [0]) or None
        lo3 = min([v for v in (r.get("lo3"), r.get("live_low")) if v] or [0]) or None
        r["res_state"] = r["sup_state"] = None
        if px and r.get("res"):
            if px > r["res"]:
                r["res_state"] = "broke" if c4 is not None and c4 <= r["res"] else None
            elif hi3 and hi3 >= r["res"] * 0.997:
                r["res_state"] = "rejected"
        if px and r.get("sup"):
            if px < r["sup"]:
                r["sup_state"] = "broke" if c4 is not None and c4 >= r["sup"] else None
            elif lo3 and lo3 <= r["sup"] * 1.003:
                r["sup_state"] = "held"
        out[s] = r
    return out


def _gap_alerts(stocks, ha, rules):
    """Gap alert (user, 2026-12-15): today's open against the previous close is at least gap_alert_pct (default 1.5%) in the direction of an open SHORT leg (gap up with a short call,
    gap down with a short put). Today's open is the live bar when the broker feed was pulled today (same IST day), otherwise the last completed bar's own open. Information only."""
    thr = float(rules.get("gap_alert_pct", 1.5))
    today = datetime.now(timezone(timedelta(hours=5, minutes=30))).strftime("%Y-%m-%d")
    out = []
    for s in stocks:
        sym, r = s.get("symbol"), (ha or {}).get(s.get("symbol"))
        if not r or not s.get("spot"):
            continue
        shorts = [l for l in (s.get("legs") or []) if l.get("side") == "SHORT"]
        if not shorts:
            continue
        if r.get("live_open") is not None and r.get("price"):
            op, pv, day = r["live_open"], r["price"], today
        elif r.get("open") and r.get("prev"):
            op, pv, day = r["open"], r["prev"], r.get("bar")
        else:
            continue
        gap = (op / pv - 1) * 100
        if abs(gap) < thr:
            continue
        typ = "CE" if gap > 0 else "PE"
        cand = [l for l in shorts if (l.get("type") or l.get("opt_type")) == typ]
        if not cand:
            continue
        l = min(cand, key=lambda x: abs(x["strike"] / s["spot"] - 1))
        d = abs(l["strike"] / s["spot"] - 1) * 100
        way = "up" if gap > 0 else "down"
        out.append({"level": "WARN", "type": "Gap", "symbol": sym, "expiry": l["expiry"], "strike": l["strike"], "opt_type": typ, "gap_pct": round(gap, 2), "gap_day": day,
                    "concern": f"Gap {way} {abs(gap):.1f}% on {day} (open {op:g} vs close {pv:g}); short {l['strike']:g}{typ} is {d:.1f}% from the price",
                    "action": f"Review the short {l['strike']:g}{typ}: gap {way} {abs(gap):.1f}%, {d:.1f}% from the strike",
                    "text": f"{sym}: gap {way} {abs(gap):.1f}% against the short {l['strike']:g}{typ} ({d:.1f}% from the price)"})
    return out


def _ha_alerts(stocks, ha):
    """Two prompts for the user's DISCRETION (user, 2026-11-30), no rule and no order: (1) `HA red on put spread`: a short put is open and the Heikin-Ashi candle is red, so a call sale above the
    5-day pivot high is possible; (2) `HA green on call`: a short call is open against a GREEN Supertrend and the Heikin-Ashi candle is green again, so the pullback looks over and the call can be closed."""
    return []   # retired 2026-12-05 (strategy v3): HA exit / HA red on put spread / HA green on call are replaced by the v3 Hedge signal / Release signal (v3_signals.py)

    out = []
    for s in stocks:
        r = ha.get(s.get("symbol"))
        legs = s.get("legs") or []
        if not r or not legs:
            continue
        sym, st = s["symbol"], s.get("colour") or s.get("st_colour")
        shorts = [l for l in legs if l.get("side") == "SHORT"]
        puts = [l for l in shorts if l.get("type") == "PE"]
        calls = [l for l in shorts if l.get("type") == "CE"]
        hrp = ((r.get("v2raw") or {}).get("hr") or {}).get("pos")
        if puts and r["colour"] == "red" and hrp == "below":   # HA x 50 EMA exit (user, 2026-12-03): a short put is open, HA is red and below its 50 EMA
            p = puts[0]
            out.append({"level": "EXIT", "type": "HA exit", "symbol": sym, "expiry": p.get("expiry"), "strike": p.get("strike"), "opt_type": "PE",
                        "concern": f"Heikin-Ashi is red ({r['days']}d) and below its 50 EMA while a put is sold: the downtrend is confirmed (price {r['price']:g}; bar {r['bar']})",
                        "action": "Close the put spread", "text": f"{sym}: Heikin-Ashi red below its 50 EMA with a put sold{_prov_txt(r)}"})
        elif puts and r["colour"] == "red":
            p = puts[0]
            out.append({"level": "WARN", "type": "HA red on put spread", "symbol": sym, "expiry": p.get("expiry"), "strike": p.get("strike"), "opt_type": "PE",
                        "concern": f"Heikin-Ashi is red ({r['days']}d) while a bull put spread is open (Supertrend {st}): {_pv_txt(r)}; price {r['price']:g}; the candle turns green if tomorrow's average price is above {r['next_open']:g} (bar {r['bar']})",
                        "action": f"Your call: sell a call above {_res_lvl(r):g}, or hold the put spread", "text": f"{sym}: Heikin-Ashi red {r['days']}d with a put spread open{_prov_txt(r)}"})
        if calls and r["colour"] == "green" and hrp == "above":   # HA x 50 EMA exit (user, 2026-12-03): a short call is open, HA is green and above its 50 EMA (replaces the softer prompt below)
            c0 = calls[0]
            out.append({"level": "EXIT", "type": "HA exit", "symbol": sym, "expiry": c0.get("expiry"), "strike": c0.get("strike"), "opt_type": "CE",
                        "concern": f"Heikin-Ashi is green ({r['days']}d) and above its 50 EMA while a call is sold: the uptrend is confirmed (price {r['price']:g}; bar {r['bar']})",
                        "action": "Close the call", "text": f"{sym}: Heikin-Ashi green above its 50 EMA with a call sold{_prov_txt(r)}"})
        elif calls and r["colour"] == "green" and st == "green":
            c0 = calls[0]
            out.append({"level": "WARN", "type": "HA green on call", "symbol": sym, "expiry": c0.get("expiry"), "strike": c0.get("strike"), "opt_type": "CE",
                        "concern": f"Heikin-Ashi is green again ({r['days']}d) while a call is sold against a green Supertrend: the pullback looks over (price {r['price']:g}, {_pv_txt(r)}; the candle turns red if tomorrow's average price is below {r['next_open']:g}, bar {r['bar']})",
                        "action": "Consider closing the call", "text": f"{sym}: Heikin-Ashi green {r['days']}d with a call sold against a green Supertrend{_prov_txt(r)}"})
    return out


HEDGE_WINDOW_PCT = 3.0   # rule 2 near-line gate: price within 3% of the Supertrend line (backtest 2026-11-30: doubles the share of real reversals, cuts the worst hedge loss from -10.7% to -3.6% of spot)


def _near_flip_alerts(stocks, edge_pct):
    """WARN `Near flip` for a stock with open option legs whose Supertrend is within edge_pct of flipping: a feed difference of a few points could already change the colour."""
    out = []
    for s in stocks:
        d = s.get("st_dist_pct")
        if d is None or not s.get("legs") or d > edge_pct:
            continue
        flip_to = "red" if s.get("st_colour") == "green" else "green"
        out.append({"level": "WARN", "type": "Near flip", "symbol": s["symbol"], "concern": f"Supertrend {s.get('st_colour')} is only {d:.1f}% from turning {flip_to} (line {s.get('st_line'):g}, price {s.get('st_price'):g}, bar {s.get('st_bar')})",
                    "action": f"Watch: a close {'below' if flip_to == 'red' else 'above'} the line flips the structure the colour wants",
                    "text": f"{s['symbol']}: Supertrend within {d:.1f}% of flipping {flip_to}"})
    return out


def _ban_alert(sym, legs, data_dir):
    """F&O ban = EXIT (user, 2026-11-26): a stock in the ban period allows reducing trades only, so an open structure cannot be rolled, added to or replaced: close it."""
    syms, tdate = _ban_symbols(data_dir)
    if sym not in syms or not legs:
        return []
    sh = [l for l in legs if l.get("side") == "SHORT"] or list(legs)
    f = sh[0]
    n = len(legs)
    return [{"expiry": f.get("expiry"), "strike": f.get("strike"), "opt_type": f.get("type") or f.get("opt_type"), "level": "EXIT", "type": "F&O ban", "symbol": sym,
             "concern": f"Stock is in the NSE F&O ban period ({tdate or 'today'}): only reducing trades are allowed, so the {n} open leg{'s' if n > 1 else ''} cannot be rolled or replaced",
             "action": "Close the structure (shorts and hedge) while the ban lasts", "text": f"{sym}: in the F&O ban period - close the open option legs (no rolling or new legs allowed)"}]

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
MONTHS = {m: i for i, m in enumerate(["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"], 1)}


def num(s):
    return float(s.replace(",", ""))


# ---------- parsers for the raw MCP text ----------
POS_HEAD = re.compile(r"^([A-Z0-9&]+)-([A-Za-z]{3})(\d{4})-([\d.]+)-(CE|PE) \[(\w+)\] (LONG|SHORT|CLOSED)")


def parse_positions(text, expiries):
    by_ym = {e[:7]: e for e in expiries}
    legs, cur = [], None
    for line in text.splitlines():
        m = POS_HEAD.match(line.strip())
        if m:
            sym, mon, yr, strike, typ, _, side = m.groups()
            ym = f"{yr}-{MONTHS[mon]:02d}"
            cur = {"symbol": sym, "expiry": by_ym.get(ym, ym), "strike": float(strike), "type": typ, "side": side}
            legs.append(cur)
        elif re.match(r"^\S+\s+\[[A-Z]+\]", line.strip()):
            cur = None      # a non-option block (e.g. a CNC share position): its Net/P&L lines must not overwrite the previous option leg
        elif cur and line.strip().startswith("Net:"):
            cur["qty"] = abs(int(re.search(r"Net:\s*(-?\d+)", line).group(1)))
            b = re.search(r"Buy\s+(\d+)\s*@\s*₹([\d,.]+)", line); s = re.search(r"Sell\s+(\d+)\s*@\s*₹([\d,.]+)", line)
            cur["buy_avg"] = num(b.group(2)) if b else 0.0
            cur["sell_avg"] = num(s.group(2)) if s else 0.0
        elif cur and line.strip().startswith("P&L:"):
            p = re.search(r"([▲▼])\s*₹([\d,.]+)", line)
            cur["pnl_rs"] = (1 if p.group(1) == "▲" else -1) * num(p.group(2))
            r = re.search(r"Realized\s*₹(-?[\d,.]+)", line)
            # Dhan's P&L is TOTAL (realised + unrealised). A contract closed and reopened (or part-closed) the same day also
            # carries a blended average, so neither the P&L nor the average describe the open lot alone (bug found 2026-11-17).
            cur["realized_rs"] = num(r.group(1)) if r else 0.0
            cur["blended"] = abs(cur["realized_rs"]) > 0.005
    return [l for l in legs if "qty" in l and "pnl_rs" in l and l["qty"] > 0]   # a CLOSED row (net 0, realised P&L only) is not an open leg


def leg_premium(l):
    """Current premium of an open leg from Dhan's position row. Dhan's P&L is realised + unrealised, so only the
    unrealised part (P&L minus Realized) moves the premium off the average. Without this a leg that was closed and
    reopened the same day showed a premium far from the real one (DIXON 11500PE: 28.33 instead of 94.20)."""
    unreal = l["pnl_rs"] - l.get("realized_rs", 0.0)
    if l["side"] == "SHORT":
        return round(l["sell_avg"] - unreal / l["qty"], 2)
    return round(l["buy_avg"] + unreal / l["qty"], 2)


def parse_chain(text):
    spot = re.search(r"underlying LTP ₹([\d,.]+)", text)
    rows = []
    for line in text.splitlines():
        m = re.match(r"\s*([\d.]+)\s*\|\s*([\d.]+)\s+(\d+)\s+([\d.]+)\s*\|\s*([\d.]+)\s+(\d+)\s+([\d.]+)", line)
        if m:
            k, cl, co, ci, pl, po, pi = m.groups()
            rows.append({"strike": float(k), "ce_ltp": float(cl), "ce_oi": int(co), "ce_iv": float(ci),
                         "pe_ltp": float(pl), "pe_oi": int(po), "pe_iv": float(pi)})
    return {"spot": num(spot.group(1)) if spot else None, "rows": rows}


# ---------- math ----------
def norm_cdf(x):
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def bs_delta(kind, spot, strike, iv_pct, days, r):
    if iv_pct <= 0 or spot <= 0 or strike <= 0:
        return None
    t, v = max(days, 1) / 365.0, iv_pct / 100.0
    d1 = (math.log(spot / strike) + (r + v * v / 2) * t) / (v * math.sqrt(t))
    return norm_cdf(d1) if kind == "CE" else norm_cdf(d1) - 1


def listed(row):  # placeholder strikes in the chain have no price and no OI
    return row["ce_ltp"] > 0 or row["pe_ltp"] > 0 or row["ce_oi"] > 0 or row["pe_oi"] > 0


# ---------- suggestions ----------
def suggest(kind, chain, expiry, today, rules, lot, spot):
    """kind 'PUT_SPREAD' or 'CALL'. Returns a dict (or {'missing_chain': True})."""
    if not chain or not chain["rows"]:
        return {"expiry": expiry, "structure": kind, "missing_chain": True}
    spot = spot or chain["spot"]
    days = (date.fromisoformat(expiry) - today).days
    r = rules["risk_free_rate"]
    rows = sorted([x for x in chain["rows"] if listed(x)], key=lambda x: x["strike"])
    out = {"expiry": expiry, "days": days, "structure": kind, "expiry_week": days <= rules["expiry_week_days"]}
    if kind == "CALL":
        target, side, ltp_k, iv_k = rules["short_call_delta"], "CE", "ce_ltp", "ce_iv"
        cand = [x for x in rows if x["strike"] > spot and x[ltp_k] > 0 and x[iv_k] > 0]
    else:
        target, side, ltp_k, iv_k = rules["short_put_delta"], "PE", "pe_ltp", "pe_iv"
        cand = [x for x in rows if x["strike"] < spot and x[ltp_k] > 0 and x[iv_k] > 0]
    best = None
    for x in cand:
        d = bs_delta(side, spot, x["strike"], x[iv_k], days, r)
        if d is not None and (best is None or abs(abs(d) - target) < abs(abs(best[1]) - target)):
            best = (x, d)
    if not best:
        out["no_strike"] = True
        return out
    x, d = best
    out["short"] = {"type": side, "strike": x["strike"], "ltp": x[ltp_k], "iv": x[iv_k], "delta": round(d, 3), "oi": x[side.lower() + "_oi"]}
    out["stop_premium"] = round(rules["stop_premium_multiple"] * x[ltp_k], 2)
    if kind == "CALL":
        out["credit"] = x[ltp_k]
        out["credit_rs"] = round(x[ltp_k] * lot, 2) if lot else None
        out["strike_distance_pct"] = round((x["strike"] / spot - 1) * 100, 2)
        return out
    below = [y for y in rows if y["strike"] < x["strike"]]
    n = rules["hedge_strikes_below"]
    out["strike_distance_pct"] = round((x["strike"] / spot - 1) * 100, 2)
    if len(below) < n:
        out["no_hedge"] = True
        return out
    h = below[-n]
    out["hedge"] = {"type": "PE", "strike": h["strike"], "ltp": h["pe_ltp"], "iv": h["pe_iv"]}
    credit = round(x[ltp_k] - h["pe_ltp"], 2)
    out["credit"] = credit
    out["width"] = round(x["strike"] - h["strike"], 2)
    if lot:
        out["credit_rs"] = round(credit * lot, 2)
        out["max_loss_rs"] = round((out["width"] - credit) * lot, 2)
    return out


def lot_for(sym, expiry, lots, uni):
    """Lot size for the symbol in the expiry's month: NSE file first, then cc_config.json."""
    by_month = lots.get(sym, {})
    if expiry and expiry[:7] in by_month:
        return by_month[expiry[:7]]
    if by_month and not expiry:
        return by_month[sorted(by_month)[0]]
    return uni.get(sym, {}).get("lot")


# ---------- main ----------
def strike_zone(l, spot, near_pct):
    """How far the stock is from a leg's strike: beyond_pct > 0 = spot at/past the strike (in the money)."""
    ce = l["type"] == "CE"
    beyond = (spot / l["strike"] - 1) * 100 if ce else (1 - spot / l["strike"]) * 100
    intrinsic = max(0.0, (spot - l["strike"]) if ce else (l["strike"] - spot))
    l["beyond_pct"] = round(beyond, 2)
    l["intrinsic_rs"] = round(intrinsic * l["qty"])
    l["touched"] = beyond >= 0
    l["near"] = (not l["touched"]) and -beyond <= near_pct
    return beyond


def _leg_px(l, sold):
    """Average price of a leg (ND keeps sell_avg / buy_avg, AZ and DI keep avg)."""
    if "sell_avg" in l or "buy_avg" in l:
        return l.get("sell_avg") if sold else l.get("buy_avg")
    return l.get("avg")


def _mark_spreads(my):
    """Options Strategy V2 phase 2 (user, 2026-12-03: 'kickstart phase 2'): a short is part of a SPREAD when long legs of the same type and expiry on the protective side
    (put: lower strike, call: higher strike) cover at least its quantity. Spread shorts get no 3x-premium stop, no leg profit alert and no GTT (the spread alerts below
    replace them); a naked short keeps all three. Sets l['spread'] and returns the spread groups [(type, expiry, shorts, longs)]."""
    out = []
    groups = {}
    for l in my:
        l["spread"] = False
        groups.setdefault((l["type"], l["expiry"]), []).append(l)
    for (typ, exp), ls in groups.items():
        shorts = [l for l in ls if l["side"] == "SHORT"]
        longs = [l for l in ls if l["side"] == "LONG" and any(l["strike"] != s["strike"] for s in shorts)]   # v3 (2026-12-05): a long call BELOW the short call or a long put ABOVE the short put (debit spread) caps the loss as well
        sq, lq = sum(l["qty"] for l in shorts), sum(l["qty"] for l in longs)
        if sq and lq >= sq:
            for s in shorts:
                s["spread"] = True
            out.append((typ, exp, shorts, longs, sq, lq))
    return out


def spread_alerts(sym, groups):
    """V2 spread alerts (user, 2026-12-03). Judged on the SHORT leg the user actually trades: PROFIT when its premium has fallen to 40% of the sold price or less
    (60% earned), EXIT when it has risen to 2x the sold price (spec: loss alert at 2x credit). The hedge leg's own cost is NOT used: a hedge is often left over from an
    earlier trade that was closed for a profit (ANGELONE, 2026-12-03), so its old cost says nothing about the new short; the hedge only caps the loss.
    Information for the user, who closes both legs by hand."""
    return []   # Spread profit and Spread 2x loss are retired (user, 2026-12-05: 'discard'); the code below is kept for reference
    out = []
    for typ, exp, shorts, longs, sq, lq in groups:
        credit = sum(s["qty"] * (_leg_px(s, True) or 0) for s in shorts)
        now = sum(s["qty"] * (s.get("ltp") or 0) for s in shorts)
        if credit <= 0:
            continue
        strikes = "/".join(f"{s['strike']:g}" for s in shorts) + "/" + "/".join(f"{l['strike']:g}" for l in longs)
        base = {"symbol": sym, "expiry": exp, "strike": shorts[0]["strike"], "opt_type": typ, "qty": sq}
        if now <= 0.4 * credit:
            out.append({**base, "level": "PROFIT", "type": "Spread profit", "concern": f"Short premium {now / sq:.2f} against {credit / sq:.2f} sold ({(1 - now / credit) * 100:.0f}% earned)",
                        "action": "Book profit: close both legs", "text": f"{sym} {exp} {strikes}{typ}: short premium {now / sq:.2f} vs {credit / sq:.2f} sold, {(1 - now / credit) * 100:.0f}% earned - close both legs"})
        elif now >= 2 * credit:
            out.append({**base, "level": "EXIT", "type": "Spread 2x loss", "concern": f"Short premium {now / sq:.2f} is {now / credit:.1f}x the {credit / sq:.2f} sold",
                        "action": "Close both legs: loss limit reached", "text": f"{sym} {exp} {strikes}{typ}: short premium {now / sq:.2f} is {now / credit:.1f}x the {credit / sq:.2f} sold - close both legs"})
    return out


def strike_alerts(sym, my_legs, spot, near_pct, stop_alerted):
    """Graded alerts for the stock price against the open legs (spot = the last close in the signals).
    EXIT   = price is through the hedge leg too (the spread is at its maximum loss)
    BREACH = price has reached or passed a short strike
    WARN   = price is within near_pct of a short strike"""
    out = []
    for l in my_legs:
        d = {"expiry": l["expiry"], "strike": l["strike"], "opt_type": l["type"], "qty": l["qty"], "spot": spot,
             "beyond_pct": l["beyond_pct"], "intrinsic_rs": l["intrinsic_rs"]}
        if l["side"] == "SHORT" and l["touched"]:
            hedges = [h for h in my_legs if h["side"] == "LONG" and h["type"] == l["type"] and h["expiry"] == l["expiry"]
                      and ((h["type"] == "CE" and h["strike"] > l["strike"]) or (h["type"] == "PE" and h["strike"] < l["strike"]))]
            thru = [h for h in hedges if h["touched_h"]]
            base = (f"{sym} {l['expiry']}: price {spot:g} is {abs(l['beyond_pct']):.1f}% {'above' if l['type']=='CE' else 'below'} the short "
                    f"{l['strike']:g}{l['type']} (in the money, intrinsic Rs{l['intrinsic_rs']:,} on {l['qty']} qty)")
            if thru:
                out.append({**d, "level": "EXIT", "type": "Through hedge", "hedge_strike": thru[0]["strike"], "symbol": sym,
                            "concern": f"Price {abs(l['beyond_pct']):.1f}% past the short and through the {thru[0]['strike']:g} hedge: max loss, Rs{l['intrinsic_rs']:,} intrinsic", "action": "Close or roll now", "text": base + f"; it is also through the {thru[0]['strike']:g}{thru[0]['type']} hedge - the spread is at maximum loss, decide now"})
            else:
                out.append({**d, "level": "BREACH", "type": "Beyond strike", "symbol": sym,
                            "concern": f"In the money: price {abs(l['beyond_pct']):.1f}% past the strike, Rs{l['intrinsic_rs']:,} intrinsic", "action": "Roll, close or hold", "text": base + "; decide: roll, close, or hold"})
        elif l["side"] == "SHORT" and l["near"]:
            out.append({**d, "level": "WARN", "type": "Near strike", "symbol": sym,
                            "concern": f"Price {abs(l['beyond_pct']):.1f}% from the short strike", "action": "Watch; plan the roll", "text": f"{sym} {l['expiry']}: price {spot:g} is within {abs(l['beyond_pct']):.1f}% of the short {l['strike']:g}{l['type']}"})
    return out


def structure_alerts(sym, my_legs, shares_held, gtt_active):
    """Alerts about how the open legs are set up (not about price): a short leg without hedge, a short leg without a buy-back GTT."""
    out = []
    groups = {}
    for l in my_legs:
        groups.setdefault((l["type"], l["expiry"]), []).append(l)
    for (typ, exp), ls in groups.items():
        short_q = sum(l["qty"] for l in ls if l["side"] == "SHORT")
        if not short_q:
            continue
        long_q = sum(l["qty"] for l in ls if l["side"] == "LONG")
        if typ == "CE" and not long_q:
            continue   # a plain short call is intentionally unhedged (user, 2026-11-13): its protection is the 3x-premium stop and the Supertrend flip alert
        # a call spread (a long call exists, user 2026-11-26) is checked like the put side: under-hedged and over-hedged quantities are flagged
        cover = long_q
        if cover < short_q:
            strikes = "/".join(f"{l['strike']:g}" for l in ls if l["side"] == "SHORT")
            extra = ""
            out.append({"level": "WARN", "type": "No hedge" if cover == 0 else "Partly hedged", "symbol": sym, "expiry": exp, "strike": ls[0]["strike"], "opt_type": typ,
                        "concern": f"{short_q - cover} of {short_q} qty uncovered (hedge {long_q}{extra})", "action": "Buy a hedge",
                        "text": f"{sym} {exp}: short {strikes}{typ} {short_q} qty, hedge {long_q} qty{extra} - {short_q - cover} qty uncovered"})
        elif long_q > short_q * (2 if typ == "PE" else 1):   # over-hedged (v3, 2026-12-05: a BPS plus its turnaround put hedge legitimately holds 2x long puts) (user, 2026-11-26): more long puts than shorts, the extra long qty covers nothing
            strikes = "/".join(f"{l['strike']:g}" for l in ls if l["side"] == "SHORT")
            out.append({"level": "WARN", "type": "Over-hedged", "symbol": sym, "expiry": exp, "strike": ls[0]["strike"], "opt_type": typ,
                        "concern": f"{long_q - short_q} of {long_q} hedge qty has no short to cover (short {short_q})", "action": "Sell the extra long puts or confirm it is deliberate",
                        "text": f"{sym} {exp}: short {strikes}{typ} {short_q} qty, hedge {long_q} qty - {long_q - short_q} qty over-hedged"})
    if gtt_active is not None:
        for l in my_legs:
            if l["side"] == "SHORT" and not l.get("spread") and l.get("tradingsymbol") and l["tradingsymbol"] not in gtt_active:
                out.append({"level": "WARN", "type": "No GTT placed", "symbol": sym, "expiry": l["expiry"], "strike": l["strike"], "opt_type": l["type"], "qty": l["qty"],
                            "concern": "No buy-back GTT on this short", "action": f"Place GTT at {l['stop_at']:g} (3x premium)",
                            "text": f"{sym} {l['expiry']} short {l['strike']:g}{l['type']}: no active buy-back GTT (3x premium stop = {l['stop_at']})"})
    return out


def leftover_hedge_alerts(sym, my_legs, today):
    """A LONG option leg that hedges nothing (user, 2026-11-14): no short in the same stock, expiry and type (the short was closed or expired and the
    hedge was left open), or a long that is not on the protective side of any short (put: not below it, call: not above it). It is the same rule the
    Open positions table uses for 'Long ...' and 'long N not a hedge'. Informational: sell it or let it expire (a profitable one: book it or hold)."""
    out = []
    groups = {}
    for l in my_legs:
        groups.setdefault((l["type"], l["expiry"]), []).append(l)
    for (typ, exp), ls in groups.items():
        shorts = [l for l in ls if l["side"] == "SHORT"]
        longs = [l for l in ls if l["side"] == "LONG"]
        if not longs:
            continue
        # v3 (user, 2026-12-05): a long of the same type and expiry beside a short is a hedge on EITHER side of it (a long call below the short call / a long put above the short put is the
        # v3 debit hedge); only a long with no short at all is a leftover
        stray = [] if shorts else longs
        days = (date.fromisoformat(exp) - today).days
        for l in stray:
            pnl = l.get("pnl_rs") or 0
            sh = "/".join("%g" % s["strike"] for s in shorts)
            why = (f"is not beyond the short {sh}{typ}: it hedges nothing" if shorts else "has no short against it")
            concern = f"Long {l['strike']:g}{typ} ({l['qty']} qty) {why} - P&L Rs{pnl:,.0f}, {days}d to expiry"
            action = "In profit: book it or let it run" if pnl > 0 else "Sell it or let it expire"
            out.append({"level": "WARN", "type": "Leftover hedge", "symbol": sym, "expiry": exp, "strike": l["strike"], "opt_type": typ, "qty": l["qty"],
                        "concern": concern, "action": action, "text": f"{sym} {exp}: {concern} - {action.lower()}"})
    return out


def expiry_alerts(sym, my_legs, spot, shares_held, rules):
    """Stock options are settled by physical delivery at expiry: an in-the-money leg close to expiry means shares to deliver (short call, long put)
    or to buy and pay for (short put, long call). Flag every in-the-money leg within expiry_risk_days of expiry; closing it earlier avoids the delivery."""
    out = []
    window = rules.get("expiry_risk_days", 7)
    today = datetime.now(timezone(timedelta(hours=5, minutes=30))).date()
    for l in my_legs:
        if not l.get("touched"):
            continue
        days = (date.fromisoformat(l["expiry"]) - today).days
        if days < 0 or days > window:
            continue
        side = "short" if l["side"] == "SHORT" else "long"
        delivers = (l["side"] == "SHORT") == (l["type"] == "CE")      # short call / long put: you deliver shares; short put / long call: you take delivery
        value = l["qty"] * l["strike"]
        what = (f"deliver {l['qty']} shares" + (f" (you hold {shares_held})" if shares_held is not None and l["type"] == "CE" else "")) if delivers else f"buy {l['qty']} shares (about Rs{value / 100000:.1f} lakh)"
        out.append({"level": "BREACH" if days <= 3 else "WARN", "type": "Expiry risk", "symbol": sym, "expiry": l["expiry"], "strike": l["strike"], "opt_type": l["type"], "qty": l["qty"],
                    "concern": f"{side.title()} {l['strike']:g}{l['type']} is in the money {days}d before expiry: physical settlement, you would {what}",
                    "action": "Close it before expiry" if days > 1 else "Close it today",
                    "text": f"{sym} {l['expiry']} {side} {l['strike']:g}{l['type']} in the money, {days} days to expiry: physical settlement"})
    return out


def load_events(path):
    """Upcoming results / ex-dividend dates (fetch_option_events.py). Missing file = no event rule can be applied (the page says so)."""
    p = Path(path)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def upcoming_events(sym, events, today):
    """[(label, date, estimated)] for the stock's next results and ex-dividend dates that are still ahead, soonest first."""
    s = (events.get("stocks") or {}).get(sym) or {}
    out = []
    if s.get("earnings"):
        out.append(("Results", date.fromisoformat(s["earnings"]), s.get("earnings_source") != "yahoo calendar"))
    if s.get("ex_div"):
        out.append(("Ex-dividend", date.fromisoformat(s["ex_div"]), bool(s.get("ex_div_estimated"))))
    return sorted((e for e in out if e[1] >= today), key=lambda e: e[1])


def event_alerts(sym, my_legs, events, today, days):
    """User rule (2026-11-09): close EVERY open option 15 days before the stock's results or ex-dividend date, whatever the expiry or structure.
    BREACH = already inside the window (close now), WARN = the window opens within 7 days."""
    ev = upcoming_events(sym, events, today)
    if not ev or not my_legs:
        return []
    label, d, est = ev[0]
    cutoff = d - timedelta(days=days)
    to_go = (d - today).days
    out = []
    for l in my_legs:
        if today >= cutoff:
            lvl, concern, action = "BREACH", f"{label} {d:%d %b}{' (estimated)' if est else ''} is {to_go}d away: inside the {days}-day window", "Close it now (event rule)"
        elif (cutoff - today).days <= 7:
            lvl, concern, action = "WARN", f"{label} {d:%d %b}{' (estimated)' if est else ''}: the {days}-day window opens {cutoff:%d %b}", f"Close by {cutoff:%d %b}"
        else:
            continue
        out.append({"level": lvl, "type": "Event close", "symbol": sym, "expiry": l["expiry"], "strike": l["strike"], "opt_type": l["type"], "qty": l.get("qty"),
                    "concern": concern, "action": action, "text": f"{sym} {l['expiry']} {l['side'].lower()} {l['strike']:g}{l['type']}: {concern} - {action.lower()}"})
    return out


def event_block(sym, expiry, events, today, days):
    """Reason a NEW option expiring on `expiry` is not allowed: its life would reach the 15-day window before the next results / ex-dividend date."""
    if not expiry:
        return None
    exp = date.fromisoformat(expiry)
    for label, d, est in upcoming_events(sym, events, today):
        if exp > d - timedelta(days=days):
            return f"{label} {d:%d %b %Y}{' (estimated)' if est else ''}: the {days}-day close window starts {d - timedelta(days=days):%d %b}, before this expiry"
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--supertrend", required=True)
    ap.add_argument("--holdings", default=str(DATA / "holdings_snapshot.json"))
    ap.add_argument("--config", default=str(DATA / "cc_config.json"))
    ap.add_argument("--tags", default=str(DATA / "cc_tags.json"))
    ap.add_argument("--positions", default=str(DATA / "cc_raw" / "positions.txt"))
    ap.add_argument("--market-screens", default=str(DATA / "cache" / "market_screens_full.json"), help="for RSI14")
    ap.add_argument("--lots", default=str(DATA / "nse_lots.json"))
    ap.add_argument("--adds", default=str(DATA / "cc_adds.json"))
    ap.add_argument("--invest-trades", default=str(DATA / "invest_trades.json"))
    ap.add_argument("--chains-dir", default=str(DATA / "cc_raw" / "chains"))
    ap.add_argument("--out", default=str(ROOT / "covered_call_signals.json"))
    ap.add_argument("--as-of", default=None, help="override 'today' (YYYY-MM-DD)")
    args = ap.parse_args()

    cfg = json.loads(Path(args.config).read_text())
    rules, uni, expiries = cfg["rules"], cfg["universe"], cfg["expiries"]
    tags = json.loads(Path(args.tags).read_text()).get("tags", {}) if Path(args.tags).exists() else {}
    st = json.loads(Path(args.supertrend).read_text())
    st_by = {e["symbol"].replace(".NS", ""): e for e in st["entries"]}
    market_date = st.get("latest_market_date")
    today = date.fromisoformat(args.as_of or market_date or datetime.now(timezone.utc).date().isoformat())
    rsi_by = {}
    if Path(args.market_screens).exists():
        ms = json.loads(Path(args.market_screens).read_text())
        rsi_by = {r["symbol"].replace(".NS", ""): r["rsi14"] for r in ms.get("rsi_all", []) if r.get("rsi14") is not None}
    hold_rows = {h["symbol"]: h for h in json.loads(Path(args.holdings).read_text())["holdings"]}
    held = {k: v["qty"] for k, v in hold_rows.items()}
    lots = json.loads(Path(args.lots).read_text()).get("lots", {}) if Path(args.lots).exists() else {}
    last_add = json.loads(Path(args.adds).read_text()).get("last_add", {}) if Path(args.adds).exists() else {}
    # previous closed trade per stock (invest_trades.py): the next entry reinvests that trade's capital + profit
    inv_path = Path(args.invest_trades)
    prev_trade = {}
    if inv_path.exists():
        for t in sorted(json.loads(inv_path.read_text()).get("closed", []), key=lambda x: x["exit_date"]):
            prev_trade[t["symbol"]] = t

    legs = parse_positions(Path(args.positions).read_text(encoding="utf-8"), expiries) if Path(args.positions).exists() else []
    chains = {}
    for f in Path(args.chains_dir).glob("*_*.txt") if Path(args.chains_dir).exists() else []:
        sym, exp = f.stem.rsplit("_", 1)
        chains.setdefault(sym, {})[exp] = parse_chain(f.read_text(encoding="utf-8"))

    # expiries shown for new suggestions: current month, plus next month after the cut-off day
    future = sorted(e for e in expiries if date.fromisoformat(e) >= today)
    show_exp = future[:1] + (future[1:2] if today.day > rules["show_next_month_after_day"] else [])

    stocks, alerts, shares_rows, share_entries, share_exits = [], [], [], [], []
    mult = rules["stop_premium_multiple"]
    events = load_events(DATA / "option_events.json")
    ev_days = rules.get("event_close_days", 15)
    sf = DATA / "super_scan.json"
    scan = json.loads(sf.read_text(encoding="utf-8")) if sf.exists() else {}
    lp_file = DATA / "cc_live_prices.json"
    live = json.loads(lp_file.read_text(encoding="utf-8")) if lp_file.exists() else {}
    ist_today = datetime.now(timezone(timedelta(hours=5, minutes=30))).strftime("%Y-%m-%d")
    live_px = live.get("prices", {}) if str(live.get("fetched_at", ""))[:10] == ist_today else {}   # only same-day live prices count
    scan_ok = str(scan.get("fetched_at", ""))[:10] == datetime.now(timezone(timedelta(hours=5, minutes=30))).strftime("%Y-%m-%d")
    if scan_ok:   # a scan from an earlier day is not shown as current
        for f in scan.get("findings", []):
            alerts.append({"level": "BREACH" if f["severity"] == "HIGH" else "WARN", "type": "No stop placed" if f["check"] == "S2" else "Invalid stop order",
                           "symbol": f["symbol"], "expiry": f.get("expiry"), "strike": f.get("strike"), "opt_type": f.get("opt_type"),
                           "concern": f"{f['name'].title()}: {f['concern']}", "action": f["action"] + (f" (order {f['order_id']})" if f.get("order_id") and f["order_id"] not in f["action"] else ""),
                           "text": f"{f['symbol']}: {f['concern']}"})
    _ha_pre = _ha_state(sorted(set(uni)), DATA)   # Heikin-Ashi state of every stock, for the hedge-call exemption below (user, 2026-11-30)
    for sym, u in uni.items():
        e = st_by.get(sym)
        if not e:
            stocks.append({"symbol": sym, "status": "NO_DATA", "note": "not in the Supertrend universe file"})
            continue
        spot, colour = e["close"], e["color"]
        spot_now = live_px.get(sym, spot)   # live price when pulled today, else the last close (signals stay end-of-day)
        shares = held.get(sym, 0)
        lot = lot_for(sym, show_exp[0] if show_exp else None, lots, uni)
        # "last flip" = when the current colour began (the recent_flip_* fields are empty once the flip is older
        # than the screener's lookback, which left red stocks blank)
        flip_date = e.get("current_streak_start_date") or e.get("recent_flip_date")
        flip_days = e.get("current_streak_trading_days")
        if flip_days is None:
            flip_days = e.get("recent_flip_trading_days_ago")
        rsi = rsi_by.get(sym)
        my_legs = [l for l in legs if l["symbol"] == sym]
        _spr = _mark_spreads(my_legs)
        for l in my_legs:
            if l["side"] == "SHORT":
                l["ltp"] = leg_premium(l)
                l["stop_at"] = round(mult * l["sell_avg"], 2)
                l["stop_hit"] = l["ltp"] >= l["stop_at"] and not l.get("spread")
            else:
                l["ltp"] = leg_premium(l)
            strike_zone(l, spot_now, rules.get("near_strike_pct", 2))
            l["touched_h"] = l["touched"] if l["side"] == "LONG" else False
            l["dist_pct"] = round((l["strike"] / spot_now - 1) * 100, 2)
            leg_lot = lot_for(sym, l["expiry"], lots, uni)
            l["lot"] = leg_lot
            l["lots"] = round(l["qty"] / leg_lot, 2) if leg_lot else None
            if l["side"] == "SHORT" and l["stop_hit"]:
                alerts.append({"level": "EXIT", "type": "3× premium", "symbol": sym, "expiry": l["expiry"], "strike": l["strike"], "opt_type": l["type"],
                               "concern": f"Premium {l['ltp']:g} is {l['ltp'] / l['sell_avg']:.1f}x the {l['sell_avg']:g} sold", "action": "Close now (3x stop hit)",
                               "text": f"{sym} {l['expiry']} {l['strike']:g}{l['type']}: premium {l['ltp']} >= {mult}x sold {l['sell_avg']} - close it"})
            elif l["side"] == "SHORT" and not l.get("spread") and not l.get("blended") and l["ltp"] <= l["sell_avg"] * (1 - rules.get("profit_exit_decay_pct", 60) / 100):
                alerts.append({"level": "PROFIT", "type": "Profit Exit", "symbol": sym, "expiry": l["expiry"], "strike": l["strike"], "opt_type": l["type"],
                               "concern": f"Premium decayed {(1 - l['ltp'] / l['sell_avg']) * 100:.0f}% (sold {l['sell_avg']:g}, now {l['ltp']:g})", "action": "Book profit: buy back",
                               "text": f"{sym} {l['expiry']} {l['strike']:g}{l['type']}: premium decayed {(1 - l['ltp'] / l['sell_avg']) * 100:.0f}% (sold {l['sell_avg']:g}, now {l['ltp']:g}) - book the profit"})
        alerts.extend(spread_alerts(sym, _spr))
        # spread shorts take no stop order (V2 phase 2): drop the super-order scan's "No stop placed" for them
        alerts[:] = [a for a in alerts if not (a.get("type") == "No stop placed" and a.get("symbol") == sym and (a.get("strike") is None and all(s.get("spread") for s in my_legs if s["side"] == "SHORT") or any(s.get("spread") and s["strike"] == a.get("strike") and s["expiry"] == a.get("expiry") for s in my_legs)))]
        alerts.extend(a for a in strike_alerts(sym, my_legs, spot_now, rules.get("near_strike_pct", 2), None))
        alerts.extend(structure_alerts(sym, my_legs, held.get(sym, 0), None))   # ND: no GTT data, hedge check only
        alerts.extend(leftover_hedge_alerts(sym, my_legs, today))
        alerts.extend(expiry_alerts(sym, my_legs, spot_now, held.get(sym, 0), rules))
        alerts.extend(event_alerts(sym, my_legs, events, today, ev_days))
        alerts.extend(_ban_alert(sym, my_legs, DATA))

        def has_put_spread():
            sp = [l for l in my_legs if l["type"] == "PE" and l["side"] == "SHORT"]
            lp = [l for l in my_legs if l["type"] == "PE" and l["side"] == "LONG"]
            return any(s["expiry"] == b["expiry"] and b["strike"] < s["strike"] for s in sp for b in lp)

        has_call = any(l["type"] == "CE" and l["side"] == "SHORT" for l in my_legs)
        tag = tags.get(sym)
        if not rules.get("rsi_override", True):   # user, 2026-11-09 (ND): the Supertrend colour alone decides - red = sell call, green = bull put spread
            desired, basis = ("PUT_SPREAD", "Supertrend green") if colour == "green" else ("CALL", "Supertrend red")
        elif rsi is not None and rsi > rules["rsi_sell_call_above"]:
            desired, basis = "CALL", f"RSI {rsi:.1f} > {rules['rsi_sell_call_above']:g}"
        elif rsi is not None and rsi < rules["rsi_sell_put_below"]:
            desired, basis = "PUT_SPREAD", f"RSI {rsi:.1f} < {rules['rsi_sell_put_below']:g}"
        else:
            desired, basis = ("PUT_SPREAD" if colour == "green" else "CALL"), f"Supertrend {colour}"
        have = has_put_spread() if desired == "PUT_SPREAD" else has_call
        shorts = [l for l in my_legs if l["side"] == "SHORT"]
        col_rule = "PUT_SPREAD" if colour == "green" else "CALL"   # the Supertrend colour alone (the RSI override never triggers an Exit)
        opp_legs = [l for l in shorts if l["type"] == ("PE" if col_rule == "CALL" else "CE")]   # open legs of the structure the colour no longer wants
        opposite = bool(opp_legs)
        # Hedge call (user, 2026-11-30): Supertrend GREEN + Heikin-Ashi RED + a short call open = the deliberate pullback hedge, not a wrong structure. HOLD while HA stays red; the
        # `HA green on call` prompt (and this exemption ending, so the normal Exit returns) tells the user when to close it. Only calls count.
        hedge = bool(opposite and colour == "green" and col_rule == "PUT_SPREAD" and all(l["type"] == "CE" for l in opp_legs) and (_ha_pre.get(sym) or {}).get("colour") == "red")
        # A tagged colour flip only matters while the structure it opened is still open: with no opposite short open there is nothing to close (stale tag), so no Exit.
        flipped = bool(tag and tag.get("entry_colour") and tag["entry_colour"] != colour and opposite)
        if opposite and not flipped:
            leg_txt = ", ".join(f"{l['strike']:g}{l['type']} {l['expiry']}" for l in opp_legs)
            opp_note = (f"Supertrend is {colour.upper()}: the open {'short put / put spread' if col_rule == 'CALL' else 'short call'} ({leg_txt}) is the opposite of the colour rule - close it and "
                        f"{'sell the call' if col_rule == 'CALL' else 'open the bull put spread'}.")
        def nearest(kind):
            c = [l for l in shorts if l["type"] == kind]
            if not c:
                return None
            l = min(c, key=lambda x: abs(x["dist_pct"]))
            return {"strike": l["strike"], "expiry": l["expiry"], "dist_pct": l["dist_pct"]}

        if hedge:
            status = "HOLD"
            note = f"Hedge call: Supertrend GREEN, Heikin-Ashi RED {(_ha_pre.get(sym) or {}).get('days')}d - hold; close it when HA turns green."
        elif (flipped or opposite) and rules.get("supertrend_option_alerts", False):   # retired 2026-12-07 (user): the Supertrend colour is no longer an option signal; v3 Heikin-Ashi is
            status = "FLIP"
            note = opp_note if (opposite and not flipped) else (f"Supertrend turned {colour.upper()} since entry ({tag.get('entry_colour')}): close the "
                    f"{'put spread' if colour == 'red' else 'short call'} and open the "
                    f"{'short call' if colour == 'red' else 'bull put spread'}.")
            exit_concern = (f"Supertrend turned {colour.upper()} since entry" if flipped else f"Supertrend {colour.upper()} but the {'short put / put spread' if col_rule == 'CALL' else 'short call'} is still open")
            exit_action = "Close it and sell the call" if (col_rule == "CALL") else "Close it and open the bull put spread"
            leg_f = {"expiry": opp_legs[0]["expiry"], "strike": opp_legs[0]["strike"], "opt_type": opp_legs[0]["type"]} if opp_legs else {}
            if len(opp_legs) > 1:
                exit_concern += f" ({len(opp_legs)} legs)"
            alerts.append({**leg_f, "level": "EXIT", "type": "Exit", "symbol": sym, "concern": exit_concern, "action": exit_action, "text": f"{sym}: {note}"})
        elif not rules.get("supertrend_option_alerts", False):
            status, note = "HOLD", "Supertrend colour is not an option signal (v3 Heikin-Ashi rules are active)."
        elif have:
            status, note = "HOLD", f"Open structure matches the rule ({basis})."
        else:
            status = "ENTER"
            note = f"{basis} - no " + ("put spread" if desired == "PUT_SPREAD" else "short call") + " open"
        suggestions = []
        if status in ("ENTER", "FLIP"):
            for ex in show_exp:
                sg = suggest(desired, chains.get(sym, {}).get(ex), ex, today, rules, lot, spot)
                sg["event_block"] = event_block(sym, ex, events, today, ev_days)
                suggestions.append(sg)
            if status == "ENTER":
                alerts.append({"level": "ENTER", "type": "New trade", "symbol": sym, "flip_days": flip_days, "concern": f"{basis}{f', flipped {flip_days}d ago' if flip_days is not None else ''}, no {'put spread' if desired == 'PUT_SPREAD' else 'short call'} open", "action": "Open bull put spread" if desired == "PUT_SPREAD" else "Sell the call", "text": f"{sym}: {note} - {'bull put spread' if desired == 'PUT_SPREAD' else 'sell call'}"})
        # the shares themselves (Shares sub-tab)
        h = hold_rows.get(sym)
        in_shares = sym not in rules.get("moved_to_swing", [])   # user, 2026-12-10: HCLTECH and BANKINDIA moved to dh252 swing shares, so no investment-share rows, exits, averaging or entries; their options stay here
        if h and h.get("avg_cost") and in_shares:
            pl_pct = (spot / h["avg_cost"] - 1) * 100
            la = last_add.get(sym)
            since = (today - date.fromisoformat(la)).days if la else None
            cool = rules["averaging_cooldown_days"]
            eligible = colour == "green" and pl_pct <= rules["averaging_loss_pct"]
            if not eligible:
                ast = "NO"
                anote = "Supertrend red" if colour != "green" else f"P&L {pl_pct:+.1f}% - needs a loss of {abs(rules['averaging_loss_pct']):g}% or more"
            elif since is not None and since < cool:
                ast, anote = "WAIT", f"added {since}d ago - once every {cool} days"
            else:
                ast, anote = "ADD", ("no earlier add recorded" if since is None else f"last add {since}d ago")
            add_qty = max(1, round(h["qty"] * rules["averaging_fraction"]))
            shares_rows.append({"symbol": sym, "spot": spot, "avg_cost": h["avg_cost"], "qty": h["qty"],
                                "invested": round(h["qty"] * h["avg_cost"], 2), "value": round(h["qty"] * spot, 2),
                                "pl_pct": round(pl_pct, 2), "pl_rs": round(h["qty"] * (spot - h["avg_cost"]), 2),
                                "colour": colour, "flip_date": flip_date, "flip_trading_days": flip_days, "rsi": rsi,
                                "avg_status": ast, "add_qty": add_qty,
                                "add_value_rs": round(add_qty * spot, 2), "last_add": la, "days_since_add": since,
                                "avg_note": anote})
            # share EXIT: Supertrend red AND the position is in profit -> sell the whole position
            if colour == "red" and pl_pct > 0:
                share_exits.append({"symbol": sym, "spot": spot, "qty": h["qty"], "avg_cost": h["avg_cost"],
                                    "invested": round(h["qty"] * h["avg_cost"], 2), "value": round(h["qty"] * spot, 2),
                                    "pl_pct": round(pl_pct, 2), "pl_rs": round(h["qty"] * (spot - h["avg_cost"]), 2),
                                    "colour": colour, "flip_date": flip_date, "flip_trading_days": flip_days, "rsi": rsi})
        # share ENTRY: a universe stock you do NOT hold whose Supertrend turned green within the window
        if in_shares and held.get(sym, 0) == 0 and colour == "green" and flip_days is not None and flip_days <= rules["share_entry_window_trading_days"]:
            pt = prev_trade.get(sym)
            cap = round(pt["capital"] + pt["profit"], 2) if pt else None
            qty_buy = max(1, int(cap // spot)) if cap else None
            share_entries.append({"symbol": sym, "spot": spot, "colour": colour, "flip_date": flip_date,
                                  "flip_trading_days": flip_days, "rsi": rsi,
                                  "prev_capital": pt["capital"] if pt else None, "prev_profit": pt["profit"] if pt else None,
                                  "entry_capital": cap, "qty_to_buy": qty_buy,
                                  "sizing_note": (f"previous trade: capital {pt['capital']:,.0f} + profit {pt['profit']:,.0f}" if pt
                                                  else "no previous trade recorded for this stock - quantity must be set by you")})
        stocks.append({
            "symbol": sym, "spot": spot, "colour": colour, "flip_date": flip_date, "flip_trading_days": flip_days,
            "rsi": rsi, "basis": basis, "near_call": nearest("CE"), "near_put": nearest("PE"),
            "shares": shares, "lot": lot, "covered": (shares >= lot) if lot else None,
            "desired": desired, "status": status, "note": note, "hedge_call": hedge,
            "tagged": bool(tag), "suggestions": suggestions, "legs": my_legs,
            "events": [{"label": a, "date": b.isoformat(), "estimated": c, "src": ((events.get("stocks") or {}).get(sym) or {}).get("earnings_source") if a == "Results" else None} for a, b, c in upcoming_events(sym, events, today)],
            "event_block": next((x["event_block"] for x in suggestions if x.get("event_block")), None) if suggestions else None,
        })

    order = {"EXIT": 0, "BREACH": 1, "WARN": 2, "ENTER": 3}
    alerts.sort(key=lambda a: order.get(a["level"], 9))
    # IV percentile (user, 2026-11-26): this broker's own data/ivp.json, written by scripts/ivp_update.py (information only, no rule uses it)
    ivp_file = DATA / "ivp.json"
    ivp_rows = json.loads(ivp_file.read_text()).get("rows", {}) if ivp_file.exists() else {}
    ivp_asof = json.loads(ivp_file.read_text()).get("as_of") if ivp_file.exists() else None
    for s_ in stocks:
        r_ = ivp_rows.get(s_.get("symbol"))
        if r_:
            s_["ivp"], s_["iv"], s_["ivr"] = r_["ivp"], r_["iv"], r_["ivr"]
            s_["iv_tier"], s_["iv_tier_rank"] = r_.get("tier"), r_.get("tier_rank")   # structural IV tier A-E (user, 2026-11-27)
    _std = _st_distances(sorted({s_["symbol"] for s_ in stocks if s_.get("colour") and s_.get("symbol")}), DATA, flips={s_["symbol"]: s_.get("flip_date") for s_ in stocks if s_.get("symbol")})
    for s_ in stocks:
        r_ = _std.get(s_.get("symbol"))
        if r_:
            s_["st_colour"], s_["st_line"], s_["st_price"], s_["st_dist_pct"], s_["st_bar"] = r_["colour"], r_["line"], r_["price"], r_["dist_pct"], r_["bar"]
            s_["st_flip_move_3d"] = r_.get("flip_move_3d")
    # 3x stop fired (user, 2026-11-27): the latest stop-out per stock from this broker's own option ledger (written by compute_insights_facts.py); the Entry tab cools that direction off
    try:
        _led = json.loads((DATA / "option_ledger.json").read_text(encoding="utf-8")).get("entries", [])
        _stops = {}
        for e_ in sorted(_led, key=lambda e: e.get("date", "")):
            if e_.get("side") == "short" and str(e_.get("reason", "")).startswith("3x stop"):
                _stops[e_["symbol"]] = {"date": e_["date"], "type": e_.get("type")}
        for s_ in stocks:
            if s_.get("symbol") in _stops:
                s_["stop_fired"] = _stops[s_["symbol"]]
    except Exception:  # noqa: BLE001
        pass
    if rules.get("supertrend_option_alerts", False):   # retired 2026-12-07 (user)
        alerts.extend(_near_flip_alerts(stocks, rules.get("near_flip_pct", 1.5)))
    _ha = _ha_state(sorted({s_["symbol"] for s_ in stocks if s_.get("symbol")}), DATA)   # Heikin-Ashi state of every stock (prompts for open legs, the HA column on the Options page; user 2026-11-30)
    for s_ in stocks:
        r_ = _ha.get(s_.get("symbol"))
        if r_:
            s_["ha_colour"], s_["ha_days"], s_["ha_next_open"], s_["ha_high5"] = r_["colour"], r_["days"], r_["next_open"], r_["high5"]
            s_["ha_res"], s_["ha_sup"] = r_.get("res"), r_.get("sup")
            s_["ha_bar"] = r_.get("bar")   # date of the last completed Heikin-Ashi bar (the page turns the run length into "flipped today / yesterday")
    _ha = _ha_provisional(_ha, DATA)
    for s_ in stocks:
        r_ = _ha.get(s_.get("symbol"))
        if r_ and s_.get("legs") and r_.get("prov_colour"):
            s_["ha_prov_colour"] = r_["prov_colour"]
    _ha = _lvl_states(_ha)
    for s_ in stocks:
        r_ = _ha.get(s_.get("symbol"))
        if r_ and r_.get("rsi") is not None:
            s_["rsi"] = r_["rsi"]   # display RSI from the same Yahoo bars as the HA state (the backtester screen's RSI can be days old; no rule reads it, rsi_override is off)
    for s_ in stocks:
        r_ = _ha.get(s_.get("symbol"))
        if r_:
            s_["ha_res_state"], s_["ha_sup_state"] = r_.get("res_state"), r_.get("sup_state")
    alerts.extend(_gap_alerts(stocks, _ha, rules))
    alerts.extend(_ha_alerts(stocks, _ha))
    # Options Strategy V2 signals (phase 1, read-only): the ranked entry list of the Options page and the -v2-signal skills. Information only.
    _bans = _ban_symbols(DATA)[0]
    for s_ in stocks:
        try:
            v_ = _v2_signal(s_, _ha.get(s_.get("symbol")), _bans, datetime.strptime(market_date, "%Y-%m-%d").date(), {e: None for e in expiries})
        except Exception:  # noqa: BLE001
            v_ = None
        if v_:
            s_["v2"] = v_
        try:
            s_["pat"] = _double_pat((_ha.get(s_.get("symbol")) or {}).get("v2raw"))   # double top / double bottom for the Options All and Entry filters (user, 2026-12-12)
        except Exception:  # noqa: BLE001
            pass
    # Strategy v3 signals (user, 2026-12-05): entry / add / hedge / release from the Heikin-Ashi candle against its 50 EMA. Information only.
    import v3_signals as p3
    for s_ in stocks:
        try:
            s_["v3"] = p3.signals(s_, _ha.get(s_.get("symbol")), _bans)
        except Exception:  # noqa: BLE001
            s_["v3"] = None
    alerts.extend(p3.alerts(stocks))
    # V2 Phase 2b (user, 2026-12-05): frozen levels, level-break alert, spread DTE alerts, journal. Information only. Own copy per broker.
    try:
        import v2_phase2b as p2b
        _t = DATA / "option_trades_v2.json"
        _led = DATA / "option_ledger.json"
        _atr = {k: (v.get("v2raw") or {}).get("atr") for k, v in _ha.items()}
        _st2 = p2b.track(stocks, json.loads(_t.read_text()) if _t.exists() else None, ist_today, datetime.fromtimestamp(Path(args.positions).stat().st_mtime, timezone(timedelta(hours=5, minutes=30))).isoformat() if Path(args.positions).exists() else None, json.loads(_led.read_text()) if _led.exists() else None, _atr)
        # Level break alert retired 2026-12-05 (strategy v3); the frozen levels and the journal are still kept
        alerts.extend(p2b.spread_dte_alerts(stocks, ist_today))
        p2b.remember_alerts(_st2, alerts)
        _t.write_text(json.dumps(_st2, indent=1))
    except Exception as ex_:  # noqa: BLE001
        print(f"WARNING: V2 phase 2b skipped: {ex_}")
    result = {
        "generated_at": datetime.now(timezone.utc).isoformat(), "market_data_date": market_date, "live_prices_at": live.get("fetched_at") if live_px else None, "super_scan_at": scan.get("fetched_at") if scan_ok else None, "as_of": today.isoformat(),
        "rules": rules, "show_expiries": show_exp, "stocks": stocks, "ivp_as_of": ivp_asof, "alerts": alerts, "events_file_at": events.get("generated_at"), "events_missing": events.get("missing", []),
        "shares": {"rows": shares_rows, "entries": share_entries, "exits": share_exits,
                   "exit_rule": "Supertrend red and the position is in profit: sell the whole position",
                   "entry_window": rules["share_entry_window_trading_days"]},
        "lots_source": "nse_lots.json" if lots else "cc_config.json (fallback)",
        "positions_fetched": Path(args.positions).exists(), "legs_count": len(legs),
        "chains_loaded": {s: sorted(v) for s, v in chains.items()},
        "other_positions": sorted({l["symbol"] for l in legs} - set(uni)),
        # option chains still to fetch (Dhan MCP optionchain) for stocks that have a signal
        "chains_needed": [{"symbol": s["symbol"], "security_id": uni[s["symbol"]]["security_id"], "expiry": g["expiry"]}
                          for s in stocks for g in s.get("suggestions", []) if g.get("missing_chain")],
    }
    Path(args.out).write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    n = lambda s: sum(1 for x in stocks if x.get("status") == s)
    n_add = sum(1 for a in shares_rows if a["avg_status"] == "ADD")
    n_ent = len(share_entries)
    print(f"shares: exits {len(share_exits)}, averaging due {n_add}, entry signals {n_ent} | {len(stocks)} stocks | ENTER {n('ENTER')} HOLD {n('HOLD')} WAIT {n('WAIT')} FLIP {n('FLIP')} | legs {len(legs)} | alerts {len(alerts)}")
    for a in alerts:
        print(f"  {a['level']:5} {a['text']}")
    if result["chains_needed"]:
        print("CHAINS NEEDED (Dhan MCP market_data optionchain; save raw text to data/cc_raw/chains/<SYMBOL>_<EXPIRY>.txt):")
        for c in result["chains_needed"]:
            print(f"  {c['symbol']} UnderlyingScrip={c['security_id']} Expiry={c['expiry']}")
    print("written", args.out)


if __name__ == "__main__":
    main()
