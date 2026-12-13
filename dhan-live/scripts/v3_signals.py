"""Options strategy v3 signals (user, 2026-12-05; OPTIONS_STRATEGY_V2.md 'User option strategy v3'). Signals only: no strike, delta, size or premium. Information only; nothing here places an order.
Per stock, from the last 3 completed Heikin-Ashi bars (plus today's forming bar, provisional) and its 50-day EMA of the HA close:
  * a CLEAN candle: red = no upper wick, green = no lower wick (wick <= 5% of the HA range) and not a doji (body >= 20% of the range).
  * ENTRY / ADD: call sale (CS) when a clean red candle closes below the EMA on a cross down or a green-to-red flip; bull put spread (BPS) is the mirror. 'add' when that side is already open (strong trend).
  * HEDGE: a short call with no long call on the same expiry: clean green candle closed above the EMA = buy a call one strike below the short and open a BPS; a short put with no long put: clean red below the EMA =
    buy a put one strike above and open a CS.
  * RELEASE: the hedge is held and a clean candle in the original direction appears (CS: clean red, BPS: clean green) = close the bought leg; no new hedge until the next clean candle against the position beyond the EMA."""

WICK_MAX = 5.0
BODY_MIN = 20.0
ALPHA = 2 / 52


def _bar(i, hh, ll, ho, hc, col, ema, dates, cl=None):
    rng = hh[i] - ll[i]
    red = col[i] == "red"
    wick = ((hh[i] - ho[i]) if red else (ho[i] - ll[i])) / rng * 100 if rng > 0 else 100.0
    body = abs(hc[i] - ho[i]) / rng * 100 if rng > 0 else 0.0
    cross = None
    if i >= 1:
        if hc[i - 1] <= ema[i - 1] and hc[i] > ema[i]:
            cross = "up"
        elif hc[i - 1] >= ema[i - 1] and hc[i] < ema[i]:
            cross = "down"
    return {"colour": col[i], "pos": "above" if hc[i] > ema[i] else "below", "cross": cross, "flip": bool(i >= 1 and col[i] != col[i - 1]), "wick": round(wick, 1), "body": round(body, 1),
            "clean": bool(wick <= WICK_MAX and body >= BODY_MIN), "date": str(dates[i])[:10],
            "hh": round(float(hh[i]), 2), "ll": round(float(ll[i]), 2), "close": None if cl is None else round(float(cl[i]), 2)}


def v3raw(hi, lo, cl, hc, ho, col, dates):
    """Last 3 completed bars (index 0 = latest) with colour, side of the EMA, cross, flip and clean flag, plus the last HA close / EMA (to build today's provisional bar)."""
    n = len(cl)
    if n < 60:
        return None
    hh = [max(hi[i], ho[i], hc[i]) for i in range(n)]
    ll = [min(lo[i], ho[i], hc[i]) for i in range(n)]
    ema = [hc[0]]
    for i in range(1, n):
        ema.append(hc[i] * ALPHA + ema[-1] * (1 - ALPHA))
    # crossing age (user, 2026-12-06): completed bars since the HA close last crossed its 50 EMA (0 = the latest bar crossed), the colour of that crossing bar and its date
    up = hc[-1] > ema[-1]
    run = 1
    while run < n and ((hc[n - 1 - run] > ema[n - 1 - run]) == up):
        run += 1
    xc = None if run >= n else {"side": "above" if up else "below", "age": run - 1, "colour": col[n - run], "date": str(dates[n - run])[:10]}
    return {"bars": [_bar(n - 1 - k, hh, ll, ho, hc, col, ema, dates, cl) for k in range(3)], "last": {"hc": round(hc[-1], 4), "ema": round(ema[-1], 4), "colour": col[-1]}, "xc": xc}


def _prov_bar(raw, r):
    """Today's forming bar from the live open / high / low / last that the engine already folded into the row (prov_close, next_open, live_high, live_low)."""
    if not r.get("prov_colour") or r.get("prov_close") is None or r.get("next_open") is None:
        return None
    ho, hc = r.get("live_open") or r["next_open"], r["prov_close"]
    hh, ll = max(r.get("live_high") or hc, ho, hc), min(r.get("live_low") or hc, ho, hc)
    last = raw["last"]
    ema = hc * ALPHA + last["ema"] * (1 - ALPHA)
    rng = hh - ll
    col = r["prov_colour"]
    wick = ((hh - ho) if col == "red" else (ho - ll)) / rng * 100 if rng > 0 else 100.0
    body = abs(hc - ho) / rng * 100 if rng > 0 else 0.0
    cross = "up" if last["hc"] <= last["ema"] and hc > ema else "down" if last["hc"] >= last["ema"] and hc < ema else None
    return {"colour": col, "pos": "above" if hc > ema else "below", "cross": cross, "flip": col != last["colour"], "wick": round(wick, 1), "body": round(body, 1),
            "clean": bool(wick <= WICK_MAX and body >= BODY_MIN), "date": "today", "prov": True, "hh": round(float(hh), 2), "ll": round(float(ll), 2), "close": None}


def signals(s_, r_, ban):
    raw = (r_ or {}).get("v3raw")
    if not raw:
        return None
    seq = []
    pb = _prov_bar(raw, r_)
    if pb:
        seq.append({**pb, "age": -1})
    seq += [{**b, "age": k} for k, b in enumerate(raw["bars"])]
    legs = s_.get("legs", [])
    sh = lambda t: [l for l in legs if l["side"] == "SHORT" and l["type"] == t]   # noqa: E731
    lg = lambda t: [l for l in legs if l["side"] == "LONG" and l["type"] == t]    # noqa: E731
    cs, bps = sh("CE"), sh("PE")
    # the v3 hedge is a long call BELOW the short call / a long put ABOVE the short put (debit spread); a normal BPS protective put below the short, or a bear call spread's call above it, is NOT the v3 hedge
    hedged = lambda shorts, longs, below: bool(shorts) and all(sum(x["qty"] for x in longs if x["expiry"] == s["expiry"] and ((x["strike"] < s["strike"]) if below else (x["strike"] > s["strike"]))) >= s["qty"] for s in shorts)   # noqa: E731
    call_h, put_h = hedged(cs, lg("CE"), True), hedged(bps, lg("PE"), False)
    blocks = []
    if s_["symbol"] in ban:
        blocks.append("F&O ban")
    if s_.get("event_block"):
        blocks.append("results / ex-dividend window")
    top = seq[0]

    def pick(fn):
        for b in seq:
            if fn(b):
                return b
        return None
    entries = []
    for side, colr, pos, cx, open_ in (("CS", "red", "below", "down", bool(cs)), ("BPS", "green", "above", "up", bool(bps))):
        b = pick(lambda b: b["pos"] == pos and b["cross"] == cx)   # user, 2026-12-13: no clean-candle rule for entries; the user judges the candle
        if b:
            # validity (user, 2026-12-07, LTM: 'big green candle above the 50 EMA, then why CS?'): an OLD setup (the signal bar is not the latest bar) is dead as soon as ANY later bar, today's forming bar included,
            # has its HA close back on the wrong side of the 50 EMA (the user's exit rule: HA crosses back through the EMA). One definition for every table; the page and the CLI list only valid setups.
            later = [x for x in seq if x["age"] < b["age"]]
            bad = next((x for x in later if x["pos"] != pos), None)   # user, 2026-12-13: the signal needs the price to END on its side of the 50 EMA (today's forming bar included), age 0 too
            entries.append({"side": side, "kind": "add" if open_ else "entry", "age": b["age"], "prov": bool(b.get("prov")), "how": "crossed", "date": b["date"], "blocks": blocks,
                            "ha_hi": b.get("hh"), "ha_lo": b.get("ll"), "sig_close": b.get("close"), "valid": bad is None,
                            "invalid": "" if bad is None else ("HA close is back %s its 50 EMA (%s)" % ("above" if pos == "below" else "below", "today so far" if bad.get("prov") else bad["date"]))})
    hedge = release = None
    if cs and not call_h:
        b = pick(lambda b: b["clean"] and b["colour"] == "green" and b["pos"] == "above")
        if b and top["pos"] == "above":
            hedge = {"side": "CS", "age": b["age"], "prov": bool(b.get("prov")), "date": b["date"], "open_bps": bool(bps)}
    if bps and not put_h:
        b = pick(lambda b: b["clean"] and b["colour"] == "red" and b["pos"] == "below")
        if b and top["pos"] == "below":
            hedge = hedge or {"side": "BPS", "age": b["age"], "prov": bool(b.get("prov")), "date": b["date"], "open_cs": bool(cs)}
    for side, held, rel_col, hedge_col, hedge_pos in (("CS", cs and call_h, "red", "green", "above"), ("BPS", bps and put_h, "green", "red", "below")):
        if not held:
            continue
        b = pick(lambda b: b["clean"] and ((b["colour"] == rel_col) or (b["colour"] == hedge_col and b["pos"] == hedge_pos)))
        if b and b["colour"] == rel_col:
            release = release or {"side": side, "age": b["age"], "prov": bool(b.get("prov")), "date": b["date"]}
    lst = raw["last"]; vs = round((lst["hc"] / lst["ema"] - 1) * 100, 2) if lst.get("ema") else None   # HA close vs its 50 EMA, % (Options tabs column, 2026-12-05)
    xc = raw.get("xc")   # crossing age: today's forming bar on the other side of the EMA = a provisional cross today (age -1)
    if pb and xc and pb["pos"] != xc["side"]:
        xc = {"side": pb["pos"], "age": -1, "colour": pb["colour"], "date": "today", "prov": True}
    return {"entries": entries, "hedge": hedge, "release": release, "vs": vs, "xc": xc, "open": {"cs": bool(cs), "bps": bool(bps), "call_hedged": call_h, "put_hedged": put_h}}


MIN_DTE = 21      # plan uses the first listed expiry at least this many days out (assumption, 2026-12-06)


def plan(e, m, today):
    """Strike plan for a v3 entry (user, 2026-12-06): CS = first listed CE strike above the signal candle's HA high, hedge two listed strikes further up;
    BPS = last listed PE strike below the HA low, hedge two strikes further down. Returns None without a strike list or candle level. Information only."""
    from datetime import date as _d
    ks = (m or {}).get("strikes") or {}
    lots = (m or {}).get("lot") or {}
    exp = next((x for x in sorted(ks) if (_d.fromisoformat(x) - today).days >= MIN_DTE), None)
    if not exp:
        return None
    cs = e["side"] == "CS"
    lvl = e.get("ha_hi") if cs else e.get("ha_lo")
    lst = sorted(ks[exp].get("CE" if cs else "PE") or [])
    if lvl is None or not lst:
        return None
    if cs:
        i = next((k for k, v in enumerate(lst) if v > lvl), None)
        j = None if i is None else i + 2
    else:
        i = next((k for k in range(len(lst) - 1, -1, -1) if lst[k] < lvl), None)
        j = None if i is None else i - 2
    if i is None or j is None or j < 0 or j >= len(lst):
        return None
    return {"expiry": exp, "sell": lst[i], "buy": lst[j], "type": "CE" if cs else "PE", "lot": lots.get(exp), "level": lvl}


def alerts(stocks):
    """WARN alerts for open positions: 'Hedge signal' and 'Release signal' (Exit tab / Open positions Action; WARN so guardrail P3 is unaffected)."""
    out = []
    for s in stocks:
        v = s.get("v3")
        if not v:
            continue
        for key, typ in (("hedge", "Hedge signal"), ("release", "Release signal")):
            h = v.get(key)
            if not h:
                continue
            call = h["side"] == "CS"
            shorts = [l for l in s.get("legs", []) if l["side"] == "SHORT" and l["type"] == ("CE" if call else "PE")]
            if not shorts:
                continue
            l0 = shorts[0]
            when = "today so far (provisional)" if h["prov"] else f"bar {h['date']}"
            if key == "hedge":
                act = ("Hedge the call: buy a call one strike below the short" + ("" if h.get("open_bps") else ", and open a BPS")) if call else ("Hedge the put: buy a put one strike above the short" + ("" if h.get("open_cs") else ", and open a CS"))
                why = f"HA clean {'green' if call else 'red'} candle closed {'above' if call else 'below'} its 50 EMA ({when}) while the {'call' if call else 'put'} is unhedged"
            else:
                act = "Close the bought " + ("call" if call else "put") + " (release the hedge)"
                why = f"HA clean {'red, no upper wick' if call else 'green, no lower wick'} candle ({when}) with the {'call' if call else 'put'} hedged"
            out.append({"level": "WARN", "type": typ, "symbol": s["symbol"], "expiry": l0["expiry"], "strike": l0["strike"], "opt_type": l0["type"], "qty": l0["qty"], "concern": why, "action": act,
                        "text": f"{s['symbol']} {l0['expiry']} {l0['strike']:g}{l0['type']}: {why} - {act}"})
    return out
