"""V2 Phase 2b for AZ (user, 2026-12-05 'build all'; spec OPTIONS_STRATEGY_V2.md): frozen levels, level-break alert, spread DTE alerts, V2 journal.
Pure functions used by compute_covered_call.py; state lives in zerodha-live/data/option_trades_v2.json. Information only: nothing here places or changes an order.
  * Frozen level: the first time the engine sees a short leg it stores the HA level that protects it (call: immediate HA resistance, falling back to the 5-day high when the price is already above it;
    put: immediate HA support). The level never moves afterwards; `level_override` (set_level.py) replaces it. Legacy positions (open before go-live) get the level at first sight and keep their 3x GTT.
  * Level break (EXIT alert, not an automatic exit): the last completed close is beyond the frozen level by more than 0.5 ATR. Ignored once 60% of the premium is captured (short premium <= 40% of sold).
  * Spread DTE alerts (WARN): 'Spread 21 DTE' (manage) and 'Spread 7 DTE' (close or let expire), one per spread.
  * Journal: each tracked short records the V2 score parts, ha_rule, ivp and entry context at first sight; when it disappears from a fresh positions pull it is closed with P&L and reason from option_ledger.json."""
from datetime import date, datetime

ATR_BUF = 0.5
CAPTURE = 0.4          # short premium at 40% of sold = 60% captured
FRESH_DAYS = 5         # a positions pull older than this does not CLOSE tracked trades (freezing a level at first sight always works)


def _sold(l):
    return l.get("sell_avg") if ("sell_avg" in l or "buy_avg" in l) else l.get("avg")


def _label(l):
    if l["type"] == "CE":
        return "CS" if l.get("spread") else "CALL"
    return "BPS" if l.get("spread") else "PUT"


def pick_level(typ, spot, res, sup, hi5):
    """Level frozen at first sight: (level, source)."""
    if typ == "CE":
        if res and spot < res:
            return res, "ha_res"
        return (hi5, "ha_high5") if hi5 else (res, "ha_res_breached") if res else (None, "none")
    if sup and spot > sup:
        return sup, "ha_sup"
    return (sup, "ha_sup_breached") if sup else (None, "none")


def track(stocks, prev, today, pos_fetched, ledger, atr_of):
    """Update the tracker. Returns the new state; annotates every short leg with v2_level / v2_level_src / v2_first_seen / v2_level_override / v2_label."""
    st = prev or {}
    openp, closed = dict(st.get("open", {})), list(st.get("closed", []))
    fresh = False
    if pos_fetched:
        try:
            fresh = (date.fromisoformat(today) - date.fromisoformat(str(pos_fetched)[:10])).days <= FRESH_DAYS
        except ValueError:
            fresh = False
    seen = set()
    for s in stocks:
        for l in s.get("legs", []):
            if l.get("side") != "SHORT":
                continue
            key = l.get("tradingsymbol") or f"{s['symbol']}|{l['expiry']}|{l['strike']:g}{l['type']}"
            seen.add(key)
            rec = openp.get(key)
            if rec is None:
                lvl, src = pick_level(l["type"], s.get("spot"), s.get("ha_res"), s.get("ha_sup"), s.get("ha_high5"))
                v2 = s.get("v2") or {}
                hr = v2.get("ha_rule") or {}
                rec = {"symbol": s["symbol"], "type": l["type"], "label": _label(l), "strike": l["strike"], "expiry": l["expiry"], "qty": l["qty"], "spread": bool(l.get("spread")),
                       "sold_avg": _sold(l), "first_seen": today, "legacy": True, "level": lvl, "level_src": src, "level_override": None, "atr": atr_of.get(s["symbol"]),
                       "spot_at_first_seen": s.get("spot"), "ha_colour": s.get("ha_colour"), "ivp": s.get("ivp"),
                       "v2": {"side": v2.get("side"), "score": v2.get("score"), "parts": v2.get("parts"), "size": v2.get("size"), "rule_side": hr.get("side"), "rule_size": hr.get("size"), "rule_age": hr.get("age")},
                       "last_alerts": []}
                openp[key] = rec
            if rec is not None:
                rec["qty"], rec["spread"], rec["label"] = l["qty"], bool(l.get("spread")), _label(l)
                if atr_of.get(s["symbol"]):
                    rec["atr"] = atr_of[s["symbol"]]
                l["v2_level"] = rec["level_override"] if rec.get("level_override") else rec["level"]
                l["v2_level_src"] = "override" if rec.get("level_override") else rec["level_src"]
                l["v2_first_seen"] = rec["first_seen"]
    if fresh:
        by_c = {}
        for e in (ledger or {}).get("entries", []):
            by_c.setdefault(e.get("contract"), []).append(e)
        for key in [k for k in openp if k not in seen]:
            rec = openp.pop(key)
            mon = datetime.strptime(rec["expiry"], "%Y-%m-%d").strftime("%b%Y")
            alt = f"{rec['symbol']}-{mon}-{rec['strike']:g}-{rec['type']}"   # ND ledger contract names, e.g. BANKINDIA-Dec2026-140-PE
            es = [e for e in by_c.get(key, []) + by_c.get(alt, []) if e.get("date", "") >= rec["first_seen"]]
            e = es[-1] if es else None
            reason = (e or {}).get("reason") or (rec["last_alerts"][-1] if rec.get("last_alerts") else "closed, reason not recorded")
            closed.append({**rec, "contract": key, "closed_date": (e or {}).get("date") or today, "pnl_rs": (e or {}).get("pnl_rs"), "exit_reason": reason,
                           "exit_source": "ledger" if e else ("alert" if rec.get("last_alerts") else "unknown")})
    return {"_note": "V2 Phase 2b tracker (compute_covered_call.py via v2_phase2b.py). level = frozen at first sight; level_override wins when set (scripts/set_level.py). Information only.",
            "level_atr_buffer": ATR_BUF, "as_of": today, "positions_fetched_at": pos_fetched, "open": openp, "closed": closed}


def level_break_alerts(stocks, state):
    out = []
    for s in stocks:
        for l in s.get("legs", []):
            if l.get("side") != "SHORT":
                continue
            key = l.get("tradingsymbol") or f"{s['symbol']}|{l['expiry']}|{l['strike']:g}{l['type']}"
            rec = state["open"].get(key)
            lvl = l.get("v2_level")
            if not rec or not lvl or not rec.get("atr") or s.get("spot") is None:
                continue
            sold, ltp = _sold(l), l.get("ltp")
            if sold and ltp is not None and ltp <= CAPTURE * sold:
                continue
            buf = ATR_BUF * rec["atr"]
            call = l["type"] == "CE"
            br = (s["spot"] - lvl) if call else (lvl - s["spot"])
            if br > buf:
                a = {"level": "EXIT", "type": "Level break", "symbol": s["symbol"], "expiry": l["expiry"], "strike": l["strike"], "opt_type": l["type"], "qty": l["qty"],
                     "concern": f"Close {s['spot']:g} is {br / rec['atr']:.1f} ATR {'above' if call else 'below'} the frozen level {lvl:g} ({l.get('v2_level_src')})",
                     "action": "Decide: close the structure (level broken)",
                     "text": f"{s['symbol']} {l['expiry']} {l['strike']:g}{l['type']}: close {s['spot']:g} is {br / rec['atr']:.1f} ATR {'above' if call else 'below'} the frozen level {lvl:g} - level broken, decide to close"}
                out.append(a)
    return out


def spread_dte_alerts(stocks, today):
    out, td = [], date.fromisoformat(today)
    for s in stocks:
        done = set()
        for l in s.get("legs", []):
            if l.get("side") != "SHORT" or not l.get("spread") or (l["expiry"], l["type"]) in done:
                continue
            done.add((l["expiry"], l["type"]))
            dte = (datetime.strptime(l["expiry"], "%Y-%m-%d").date() - td).days
            if dte < 0 or dte > 21:
                continue
            seven = dte <= 7
            out.append({"level": "WARN", "type": "Spread 7 DTE" if seven else "Spread 21 DTE", "symbol": s["symbol"], "expiry": l["expiry"], "strike": l["strike"], "opt_type": l["type"], "qty": l["qty"],
                        "concern": f"{dte} days to expiry", "action": "Close or let expire" if seven else "Manage: 21 days left",
                        "text": f"{s['symbol']} {l['expiry']} {l['strike']:g}{l['type']} spread: {dte} days to expiry - {'close or let expire' if seven else 'manage'}"})
    return out


def remember_alerts(state, alerts):
    """Keep the last alert types per tracked short so a close with no ledger entry still gets a reason."""
    names = {"Level break": "level break", "Spread profit": "spread profit", "Spread 2x loss": "spread 2x loss", "HA exit": "HA exit", "3× premium": "3x stop", "Profit Exit": "profit target",
             "Through hedge": "through hedge", "Beyond strike": "beyond strike"}
    for rec_key, rec in state["open"].items():
        rec["last_alerts"] = []
        for a in alerts:
            if a.get("type") in names and a.get("symbol") == rec["symbol"] and a.get("expiry") == rec["expiry"] and a.get("opt_type") == rec["type"]:
                rec["last_alerts"].append(names[a["type"]])
