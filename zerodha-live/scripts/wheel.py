#!/usr/bin/env python3
"""VJ WHEEL tracker (AZ only; user, 2026-12-13; spec in VJ_WHEEL_STRATEGY.md). Information only: no order is placed.

Reads this broker's own files (covered_call_signals.json, holdings_snapshot.json, nfo_options.json, option_ledger.json, fno_ban.json, wheel.json)
and writes data/wheel_state.json for the Wheel tab:
  candidates  F&O stocks with RSI(14) < 30 (the user picks, quality and news are his call), with a starter spread plan (0.15 delta put, long one listed strike below, 2 lots)
  wheels      the stocks listed in data/wheel.json: shares, average cost, lots held, open spread / call, realised spread P&L, cycle log
  actions     rule 3 add (daily close below the short put), rule 4 exit (shares in profit and Supertrend red), rule 5 covered call at one lot, re-open spread, uncovered call
Strikes use a Black-Scholes delta from the stock's ATM IV (no live premium feed): estimates, labelled so on the page.

  python scripts/wheel.py            rebuild wheel_state.json
  python scripts/wheel.py --add SYM [--date YYYY-MM-DD]   / --remove SYM   edit data/wheel.json
"""
import argparse
import json
import math
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
IST = timezone(timedelta(hours=5, minutes=30))
RSI_MAX = 30.0
ADD_RS = 100000          # rule 2 / 3: Rs1 lakh of shares per entry or add
SPREAD_LOTS = 2          # rule 2: 2 lots
DELTA = 0.15             # rule 2 / 5
MIN_DTE = 21             # assumption (same as v3): first listed monthly expiry at least this many days out
FULL_LOT_CAP = 5         # rule 1: the cap of 5 counts stocks at a full lot only
RISK_FREE = 0.07


def load(p, default=None):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return default


def _ncdf(x):
    return 0.5 * math.erfc(-x / math.sqrt(2))


def bs(typ, S, K, T, sig, r=RISK_FREE):
    if T <= 0 or sig <= 0:
        return max(0.0, (S - K) if typ == "CE" else (K - S))
    d1 = (math.log(S / K) + (r + 0.5 * sig * sig) * T) / (sig * math.sqrt(T)); d2 = d1 - sig * math.sqrt(T)
    return S * _ncdf(d1) - K * math.exp(-r * T) * _ncdf(d2) if typ == "CE" else K * math.exp(-r * T) * _ncdf(-d2) - S * _ncdf(-d1)


def abs_delta(typ, S, K, T, sig, r=RISK_FREE):
    d1 = (math.log(S / K) + (r + 0.5 * sig * sig) * T) / (sig * math.sqrt(T))
    return _ncdf(d1) if typ == "CE" else _ncdf(-d1)


def pick(typ, S, sig, T, strikes):
    """Listed OTM strike whose model |delta| is closest to DELTA, and the listed strike one step further out (the protection for a put spread)."""
    ks = sorted(strikes or [])
    if not ks or sig is None or sig <= 0 or T <= 0:
        return None
    cand = [k for k in ks if (k < S if typ == "PE" else k > S)]
    if not cand:
        return None
    k0 = min(cand, key=lambda k: abs(abs_delta(typ, S, k, T, sig) - DELTA))
    i = ks.index(k0)
    k1 = ks[i - 1] if typ == "PE" and i > 0 else (ks[i + 1] if typ == "CE" and i + 1 < len(ks) else None)
    return {"sell": k0, "buy": k1, "delta": round(abs_delta(typ, S, k0, T, sig), 3)}


def expiry_for(nfo_sym, today):
    ks = (nfo_sym or {}).get("strikes") or {}
    return next((x for x in sorted(ks) if (date.fromisoformat(x) - today).days >= MIN_DTE), None)


def plan(typ, S, iv_pct, nfo_sym, today, lot, spread):
    """Model strike plan for a 2-lot put spread (spread=True) or a covered call. Returns None without a strike list or IV."""
    exp = expiry_for(nfo_sym, today)
    if not exp or not iv_pct or not lot:
        return None
    T = (date.fromisoformat(exp) - today).days / 365.0
    sig = iv_pct / 100.0
    pk = pick(typ, S, sig, T, ((nfo_sym.get("strikes") or {}).get(exp) or {}).get(typ))
    if not pk:
        return None
    out = {"expiry": exp, "type": typ, "sell": pk["sell"], "buy": pk["buy"] if spread else None, "delta": pk["delta"], "lot": lot, "dte": (date.fromisoformat(exp) - today).days}
    short_px = bs(typ, S, pk["sell"], T, sig)
    if spread:
        if pk["buy"] is None:
            return None
        long_px = bs(typ, S, pk["buy"], T, sig)
        out.update({"lots": SPREAD_LOTS, "credit_est": round((short_px - long_px) * lot * SPREAD_LOTS), "width": round(pk["sell"] - pk["buy"], 2),
                    "max_loss": round((pk["sell"] - pk["buy"]) * lot * SPREAD_LOTS)})
    else:
        out.update({"credit_est_per_lot": round(short_px * lot)})
    return out


def results_date(stock, today, within=30):
    for e in stock.get("events") or []:
        if e.get("label") == "Results" and e.get("date"):
            try:
                d = (date.fromisoformat(e["date"]) - today).days
            except Exception:  # noqa: BLE001
                continue
            if 0 <= d <= within:
                return {"date": e["date"], "days": d, "estimated": bool(e.get("estimated"))}
    return None


def edit_wheel(args):
    p = DATA / "wheel.json"
    w = load(p, {"wheels": {}}) or {"wheels": {}}
    w.setdefault("wheels", {})
    sym = (args.add or args.remove).upper()
    if args.add:
        w["wheels"].setdefault(sym, {"started": args.date or datetime.now(IST).strftime("%Y-%m-%d")})
        print(f"added {sym} to wheel.json")
    else:
        w["wheels"].pop(sym, None)
        print(f"removed {sym} from wheel.json")
    p.write_text(json.dumps(w, indent=1) + "\n", encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--add"); ap.add_argument("--remove"); ap.add_argument("--date")
    args = ap.parse_args()
    if args.add or args.remove:
        edit_wheel(args)
    sig = load(DATA.parent / "covered_call_signals.json")
    if not sig:
        print("wheel: covered_call_signals.json missing, nothing written")
        return 1
    hold = {h["symbol"]: h for h in (load(DATA / "holdings_snapshot.json", {}) or {}).get("holdings", []) if h.get("qty", 0) > 0}
    nfo = (load(DATA / "nfo_options.json", {}) or {}).get("symbols", {})
    ban = set((load(DATA / "fno_ban.json", {}) or {}).get("symbols", []))
    ledger = (load(DATA / "option_ledger.json", {}) or {}).get("entries", [])
    sectors = load(DATA / "equity_sectors.json", {}) or {}
    wheel_cfg = (load(DATA / "wheel.json", {"wheels": {}}) or {}).get("wheels", {})
    today = datetime.now(IST).date()
    stocks = {s["symbol"]: s for s in sig.get("stocks", [])}
    asof = sig.get("market_data_date")

    def px(s):   # last completed close (the daily-close rule); falls back to spot
        return s.get("st_price") or s.get("spot")

    wheels, actions = [], []
    for sym, cfg in sorted(wheel_cfg.items()):
        s = stocks.get(sym)
        if not s:
            wheels.append({"symbol": sym, "missing": True, "started": cfg.get("started")})
            continue
        h = hold.get(sym) or {}
        sh, avg = int(h.get("qty") or 0), float(h.get("avg_cost") or 0)
        lot = (s.get("expiries") or [{}])[0].get("lot") or ((nfo.get(sym) or {}).get("lot") or {}).get(expiry_for(nfo.get(sym), today) or "")
        close, spot = px(s), s.get("spot")
        legs = s.get("legs") or []
        sp = [l for l in legs if l["type"] == "PE" and l["side"] == "SHORT"]
        lp = [l for l in legs if l["type"] == "PE" and l["side"] == "LONG"]
        sc = [l for l in legs if l["type"] == "CE" and l["side"] == "SHORT"]
        lots_held = round(sh / lot, 2) if lot else None
        full = bool(lot and sh >= lot)
        invested = sh * avg
        adds = max(0, round(invested / ADD_RS) - 1) if sh else 0
        pnl_sh = round((spot - avg) * sh) if sh and spot else 0
        profit = bool(sh and close and close > avg)
        started = cfg.get("started")
        led = [e for e in ledger if e.get("symbol") == sym and (not started or (e.get("date") or "") >= started)]
        realised = round(sum(e.get("pnl_rs") or 0 for e in led))
        spreads = []
        for l in sp:
            hedge = [x for x in lp if x["expiry"] == l["expiry"] and x["strike"] < l["strike"]]
            hedge.sort(key=lambda x: -x["strike"])
            spreads.append({"expiry": l["expiry"], "short": l["strike"], "long": hedge[0]["strike"] if hedge else None, "qty": l["qty"], "sold": l.get("avg"), "ltp": l.get("ltp"),
                            "pnl_rs": round((l.get("pnl_rs") or 0) + sum(x.get("pnl_rs") or 0 for x in hedge)),
                            "max_loss": round((l["strike"] - hedge[0]["strike"]) * l["qty"]) if hedge else None, "dist_pct": l.get("dist_pct")})
        calls = [{"expiry": l["expiry"], "strike": l["strike"], "qty": l["qty"], "sold": l.get("avg"), "ltp": l.get("ltp"), "pnl_rs": round(l.get("pnl_rs") or 0),
                  "dist_pct": l.get("dist_pct")} for l in sc]
        call_qty = sum(c["qty"] for c in calls)
        w = {"symbol": sym, "started": started, "shares": sh, "avg_cost": round(avg, 2), "invested": round(invested), "lot": lot, "lots_held": lots_held, "full_lot": full,
             "adds": adds, "price": close, "spot": spot, "st_colour": s.get("st_colour"), "rsi": s.get("rsi"), "pnl_shares": pnl_sh, "realised_spreads": realised, "cycles": len(led),
             "phase": "call" if full else "spread", "spreads": spreads, "calls": calls, "open_pnl": round(sum(l.get("pnl_rs") or 0 for l in legs)), "ban": sym in ban,
             "results": results_date(s, today, 7), "sector": sectors.get(sym),
             "log": [{"date": e.get("date"), "contract": e.get("contract"), "pnl_rs": e.get("pnl_rs"), "reason": e.get("reason")} for e in sorted(led, key=lambda e: e.get("date") or "")]}
        wheels.append(w)
        iv = s.get("iv")
        n = nfo.get(sym)
        # rule 4: exit
        if sh and profit and s.get("st_colour") == "red":
            steps = [f"Sell all {sh} shares at the open (market, AMO). Shares are {((close / avg - 1) * 100):+.1f}% against cost {avg:.1f}."]
            if spreads:
                steps.append("Close the open put spread (both legs): the rule closes it with the equity exit.")
            if calls:
                steps.append("The short call stays open to its expiry (your rule); it is uncovered once the shares go.")
            actions.append({"symbol": sym, "kind": "exit", "level": "warn", "title": "Equity exit", "why": "Supertrend turned red on the daily close and the shares are in profit.", "steps": steps})
            continue
        # rule 5: covered call at one lot
        if full:
            if not calls:
                pl = plan("CE", close or spot, iv, n, today, lot, False)
                steps = ["No new put spreads: shares reached 1 lot." + (" The open put spread runs to expiry." if spreads else "")]
                if pl:
                    nl = max(1, sh // lot)
                    cmp_ = (pl["sell"] / avg - 1) * 100 if avg else None
                    steps.append(f"Sell {nl} lot of the {pl['expiry']} {pl['sell']:g} CE (about {pl['delta']:.2f} delta, model). Estimated credit about Rs{pl['credit_est_per_lot'] * nl:,}. "
                                 f"Strike is {cmp_:+.1f}% against your average cost {avg:.1f}" + (" (assigned below cost is accepted)." if cmp_ is not None and cmp_ < 0 else "."))
                    w["plan"] = pl
                else:
                    steps.append("No listed strikes or IV to plan the call: pick the 0.15 delta monthly call in the broker app.")
                actions.append({"symbol": sym, "kind": "call", "level": "info", "title": "Covered call", "why": f"Holding {sh} shares = {lots_held} lot.", "steps": steps})
            elif call_qty < (sh // lot) * lot:
                actions.append({"symbol": sym, "kind": "call", "level": "info", "title": "Call covers part of the shares", "why": f"{call_qty} short calls against {sh} shares.",
                                "steps": ["Sell more calls only if you want full 100% coverage."]})
            continue
        # rule 3: add when a daily close is below the short put
        itm = [x for x in spreads if close and close < x["short"]]
        if itm:
            x = itm[0]
            pl = plan("PE", close, iv, n, today, lot, True)
            qty = int(ADD_RS // close) if close else 0
            steps = [f"Close the {x['expiry']} {x['long']:g}/{x['short']:g} PE spread, {x['qty']} qty. Result so far Rs{x['pnl_rs']:,}." if x.get("long") else f"Close the {x['expiry']} {x['short']:g} PE, {x['qty']} qty. Result so far Rs{x['pnl_rs']:,}.",
                     f"Buy Rs1 lakh of shares: about {qty} at the open."]
            if pl:
                steps.append(f"Open the {pl['expiry']} spread (model): sell {pl['sell']:g} PE, buy {pl['buy']:g} PE, {SPREAD_LOTS} lots, credit about Rs{pl['credit_est']:,}, max loss Rs{pl['max_loss']:,}.")
                w["plan"] = pl
            else:
                steps.append("Open a fresh 2-lot spread in the next monthly expiry at 0.15 delta (no listed strikes or IV to plan it here).")
            actions.append({"symbol": sym, "kind": "add", "level": "bad", "title": "Add", "why": f"Daily close {close:g} is below the short put {x['short']:g} ({(close / x['short'] - 1) * 100:+.1f}%)." + (" Supertrend is red; rule 3 still applies." if s.get("st_colour") == "red" else ""),
                            "steps": steps})
            continue
        # no spread open and under one lot: start or re-open
        if not spreads and not (sh and s.get("st_colour") == "red" and profit):
            pl = plan("PE", close or spot, iv, n, today, lot, True)
            steps = []
            if not sh:
                qty = int(ADD_RS // (close or spot)) if (close or spot) else 0
                steps.append(f"Buy Rs1 lakh of shares: about {qty}.")
            if pl:
                steps.append(f"Sell the {pl['expiry']} {pl['sell']:g} PE and buy the {pl['buy']:g} PE, {SPREAD_LOTS} lots, credit about Rs{pl['credit_est']:,}, max loss Rs{pl['max_loss']:,} (model).")
                w["plan"] = pl
            else:
                steps.append("Open the 2-lot 0.15 delta monthly put spread (no listed strikes or IV to plan it here).")
            actions.append({"symbol": sym, "kind": "open", "level": "info", "title": "Entry" if not sh else "Open a new spread", "why": "No put spread is open.", "steps": steps})
        # uncovered short call (shares fewer than the call quantity)
        if calls and call_qty > sh:
            actions.append({"symbol": sym, "kind": "naked", "level": "bad", "title": "Uncovered short call", "why": f"{call_qty} short calls against {sh} shares: nothing in the system watches it (wheel stocks are outside the v3 stops).",
                            "steps": ["Decide in the broker app: let it run (your rule), cover it, or close it."]})

    # an exit action that left a call uncovered is also flagged
    for w in wheels:
        if w.get("missing"):
            continue
        if w["calls"] and w["shares"] == 0 and not any(a["symbol"] == w["symbol"] and a["kind"] == "naked" for a in actions):
            actions.append({"symbol": w["symbol"], "kind": "naked", "level": "bad", "title": "Uncovered short call", "why": "Shares are gone and the call is still open.", "steps": ["Your rule: leave it to expiry. Nothing in the system watches it."]})

    cand = []
    for sym, s in stocks.items():
        r = s.get("rsi")
        if r is None or r >= RSI_MAX or sym in wheel_cfg:
            continue
        lot = (s.get("expiries") or [{}])[0].get("lot")
        spot = px(s)
        pl = plan("PE", spot, s.get("iv"), nfo.get(sym), today, lot, True) if spot else None
        cand.append({"symbol": sym, "rsi": r, "price": spot, "st_colour": s.get("st_colour"), "lot": lot, "ivp": s.get("ivp"), "sector": sectors.get(sym),
                     "shares_1l": int(ADD_RS // spot) if spot else None, "ban": sym in ban, "results": results_date(s, today, 30), "plan": pl})
    cand.sort(key=lambda c: c["rsi"])

    active = [w for w in wheels if not w.get("missing")]
    summ = {"wheels": len(active), "full_lot": sum(1 for w in active if w["full_lot"]), "full_lot_cap": FULL_LOT_CAP, "building": sum(1 for w in active if not w["full_lot"]),
            "actions": len(actions), "shares_cost": sum(w["invested"] for w in active), "shares_pnl": sum(w["pnl_shares"] for w in active),
            "spread_max_loss": sum((x.get("max_loss") or 0) for w in active for x in w["spreads"]), "realised_spreads": sum(w["realised_spreads"] for w in active),
            "cycles": sum(w["cycles"] for w in active), "candidates": len(cand), "open_pnl": sum(w["open_pnl"] for w in active)}
    out = {"generated_at": datetime.now(IST).isoformat(timespec="seconds"), "market_data_date": asof, "positions_at": sig.get("generated_at"), "rules": {"rsi_max": RSI_MAX, "add_rs": ADD_RS, "spread_lots": SPREAD_LOTS,
           "delta": DELTA, "min_dte": MIN_DTE, "full_lot_cap": FULL_LOT_CAP}, "summary": summ, "actions": actions, "wheels": wheels, "candidates": cand,
           "note": "Strikes, deltas and credits are Black-Scholes model estimates from each stock's ATM IV (no live premium feed). Information only: nothing here places an order."}
    (DATA / "wheel_state.json").write_text(json.dumps(out, separators=(",", ":")), encoding="utf-8")
    print(f"wheel: {len(active)} wheels ({summ['full_lot']} full lot, {summ['building']} building) | {len(actions)} actions | {len(cand)} candidates with RSI < {RSI_MAX:g}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
