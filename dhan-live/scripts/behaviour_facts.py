"""ND behaviour FACTS for the insights box (user, 2026-12-11: 'build the missing facts').

Called by compute_insights_facts.py (`facts["behaviour"]`). Read-only, ND only (reads dhan-live/ and its git history; imports nothing from zerodha-live/ or icici-live/).
Every number the narrator may quote about PROCESS (not results) is computed here, in code:

  exit_types      per close reason (profit target, early profit exit, trend flip, 3x stop, hedge closed, loss exit outside the rules): n, P&L, average; how many
                  profit-target wins one 3x stop erases; the same split for IVP >= 50 vs below
  rolls           a short closed and a new short on the same stock and side opened within ROLL_DAYS: count, closed at a loss vs at a profit, P&L of the legs rolled
  naked           shorts with no long of the same stock, expiry and side covering them (the engine's spread definition): today's list with days naked, longest, share of
                  snapshot days with at least one naked short, average count
  concentration   daily top-sector share and deployed capital (invested at cost) from the git history of the signals file: today vs 5 and 10 snapshots ago, peak
  missed_entries  entry signals with no fill: price move since the signal, rupee cost at the signal quantity, and whether the stock is held now (then it is a ledger gap, not a miss)

Daily snapshots come from `git show` of covered_call_signals.json and dhan_live_signals.json, one per IST date (newest commit), cached in data/behaviour_cache.json by commit hash
so the run stays fast. A day with no refresh has no snapshot; 'days' below are calendar days between snapshots, never trading-day claims.
"""
import json
import re
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
REPO = ROOT.parent
DATA = ROOT / "data"
POS_REL = "dhan-live/covered_call_signals.json"
SIG_REL = "dhan-live/dhan_live_signals.json"
IST = timezone(timedelta(hours=5, minutes=30))
ROLL_DAYS = 4            # a new short on the same stock and side within this many calendar days between two snapshots counts as a roll
FROM = "2026-11-20"      # option legs were tracked from the Nov series; earlier snapshots hold no stock-option positions in scope


def _load(p, default=None):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return default


def _r(x, k=1):
    return None if x is None else round(float(x), k)


def _git(*a):
    return subprocess.run(["git", "-C", str(REPO), *a], capture_output=True, text=True, check=True).stdout


def _commits(rel):
    """[(hash, IST date)] newest first for one file."""
    out = []
    for ln in _git("log", "--format=%H %aI", "--", rel).splitlines():
        h, ts = ln.split()
        out.append((h, datetime.fromisoformat(ts).astimezone(IST).strftime("%Y-%m-%d")))
    return out


def _leg_row(lg):
    return {"s": lg.get("symbol"), "t": lg.get("type"), "k": lg.get("strike"), "e": lg.get("expiry"), "q": lg.get("qty"), "side": lg.get("side"), "avg": lg.get("sell_avg") or lg.get("buy_avg")}


def _legs_of(raw):
    st = raw.get("stocks", {})
    st = st.values() if isinstance(st, dict) else st
    return [_leg_row({**lg, "symbol": lg.get("symbol") or v.get("symbol")}) for v in st for lg in (v.get("legs") or [])]


def snapshots():
    """{date: {'legs': [...compact legs...], 'sector': {sector: invested_rs}, 'invested': rs}} newest commit per IST date, cached by hash."""
    cache_p = DATA / "behaviour_cache.json"
    cache = _load(cache_p, {}) or {}
    pos_c, sig_c = dict(cache.get("pos", {})), dict(cache.get("sig", {}))
    changed = False
    for rel, store in ((POS_REL, pos_c), (SIG_REL, sig_c)):
        try:
            commits = _commits(rel)
        except Exception:  # noqa: BLE001
            commits = []
        seen_day = set()
        for h, d in commits:                          # newest first: keep the newest commit of each date only
            if d < FROM or d in seen_day:
                continue
            seen_day.add(d)
            if store.get(d, {}).get("hash") == h:
                continue
            try:
                raw = json.loads(_git("show", f"{h}:{rel}"))
            except Exception:  # noqa: BLE001
                continue
            if rel == POS_REL:
                store[d] = {"hash": h, "legs": _legs_of(raw)}
            else:
                sec = {}
                for x in raw.get("holds", []):
                    sec[x.get("sector") or "?"] = sec.get(x.get("sector") or "?", 0) + (x.get("avg_cost") or 0) * (x.get("qty") or 0)
                store[d] = {"hash": h, "sector": {k: round(v) for k, v in sec.items()}, "n": len(raw.get("holds", []))}
            changed = True
    if changed:
        cache_p.write_text(json.dumps({"pos": pos_c, "sig": sig_c}, indent=0))
    return pos_c, sig_c


def _naked_keys(legs):
    """Contracts (symbol, type, strike, expiry) of short legs not covered by long legs of the same stock, expiry and side (engine definition: any other strike counts)."""
    longs, shorts = {}, []
    for l in legs:
        key = (l["s"], l["e"], l["t"])
        if l["side"] == "LONG":
            longs[key] = longs.get(key, 0) + (l["q"] or 0)
        elif l["side"] == "SHORT":
            shorts.append(l)
    by = {}
    for l in shorts:
        by.setdefault((l["s"], l["e"], l["t"]), []).append(l)
    naked = []
    for key, g in by.items():
        if longs.get(key, 0) < sum(x["q"] or 0 for x in g):
            naked += [(x["s"], x["t"], x["k"], x["e"]) for x in g]
    return naked


def _days(a, b):
    return (datetime.strptime(b, "%Y-%m-%d") - datetime.strptime(a, "%Y-%m-%d")).days


_MON = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]


def _tsym(k):
    """Ledger contract name of a (symbol, type, strike, expiry) key, ND style: BPCL-Dec2026-340-CE."""
    strike = int(k[2]) if float(k[2]).is_integer() else k[2]
    return f"{k[0]}-{_MON[int(k[3][5:7]) - 1].title()}{k[3][:4]}-{strike}-{k[1]}"


def exit_types(ledger):
    by = {}
    for e in ledger:
        if e.get("side") != "short" and e.get("reason") != "hedge closed":
            continue
        x = by.setdefault(e.get("reason") or "not classified", {"n": 0, "pnl": 0.0, "wins": [], "losses": []})
        x["n"] += 1
        x["pnl"] += e["pnl_rs"]
        (x["wins"] if e["pnl_rs"] > 0 else x["losses"]).append(e["pnl_rs"])
    rows = {k: {"n": v["n"], "pnl_rs": _r(v["pnl"], 0), "avg_rs": _r(v["pnl"] / v["n"], 0), "avg_win_rs": _r(np.mean(v["wins"]), 0) if v["wins"] else None,
                "avg_loss_rs": _r(np.mean(v["losses"]), 0) if v["losses"] else None} for k, v in sorted(by.items(), key=lambda kv: -kv[1]["n"])}
    stop = next((v for k, v in rows.items() if k.startswith("3x stop")), None)
    tgt = rows.get("profit target")
    out = {"by_reason": rows}
    if stop and tgt and stop.get("avg_loss_rs") and tgt.get("avg_win_rs"):
        out["one_stop_erases_n_target_wins"] = _r(abs(stop["avg_loss_rs"]) / tgt["avg_win_rs"], 1)
        out["stop_vs_target"] = {"stops_n": stop["n"], "stops_pnl_rs": stop["pnl_rs"], "targets_n": tgt["n"], "targets_pnl_rs": tgt["pnl_rs"],
                                 "net_rs": _r(stop["pnl_rs"] + tgt["pnl_rs"], 0)}
    hi = [e for e in ledger if e.get("side") == "short" and (e.get("ivp") or 0) >= 50]
    lo = [e for e in ledger if e.get("side") == "short" and e.get("ivp") is not None and e["ivp"] < 50]
    out["ivp_split"] = {"ivp_50_plus": {"n": len(hi), "pnl_rs": _r(sum(e["pnl_rs"] for e in hi), 0)}, "ivp_under_50": {"n": len(lo), "pnl_rs": _r(sum(e["pnl_rs"] for e in lo), 0)}}
    return out


def rolls_and_naked(pos, ledger):
    days = sorted(pos)
    if not days:
        return {"error": "no position snapshots"}, {"error": "no position snapshots"}
    legs_by_day = {d: pos[d]["legs"] for d in days}
    shorts_by_day = {d: {(l["s"], l["t"], l["k"], l["e"]): l for l in legs_by_day[d] if l["side"] == "SHORT"} for d in days}
    naked_by_day = {d: set(_naked_keys(legs_by_day[d])) for d in days}
    # ---- rolls: a short present on one snapshot and gone on the next (closed, not expired), a new short on the same stock and side within ROLL_DAYS
    pnl_of = {}
    for e in ledger:
        pnl_of.setdefault(e["contract"], e["pnl_rs"])
    events, closed_n = [], 0
    for i in range(1, len(days)):
        a, b = days[i - 1], days[i]
        gone = [k for k in shorts_by_day[a] if k not in shorts_by_day[b] and k[3] >= b]          # expiry not yet reached = closed early
        new = [k for k in shorts_by_day[b] if k not in shorts_by_day[a]]
        for g in gone:
            closed_n += 1
            m = [n for n in new if n[0] == g[0] and n[1] == g[1] and _days(a, b) <= ROLL_DAYS]
            if m:
                pnl = pnl_of.get(_tsym(g))
                events.append({"date": b, "symbol": g[0], "side": g[1], "from": [g[2], g[3]], "to": [m[0][2], m[0][3]], "closed_pnl_rs": pnl})
    losers = [e for e in events if (e.get("closed_pnl_rs") or 0) < 0]
    winners = [e for e in events if (e.get("closed_pnl_rs") or 0) > 0]
    rolls = {"snapshots": len(days), "first_snapshot": days[0], "last_snapshot": days[-1], "shorts_closed_early": closed_n, "rolls_n": len(events), "rolled_at_a_loss_n": len(losers),
             "rolled_at_a_profit_n": len(winners), "closed_pnl_of_rolled_legs_rs": _r(sum(e.get("closed_pnl_rs") or 0 for e in events), 0),
             "latest": events[-6:], "note": "A roll = a short leg closed before expiry and a new short on the same stock and side first seen on the next snapshot. Snapshots exist only for days a refresh ran, so a roll made and undone between two refreshes is not seen, and legs closed and re-opened the same day are not seen at all."}
    # ---- naked: days naked for the contracts that are naked today, history of the count
    today = days[-1]
    cur = naked_by_day[today]
    detail = []
    for k in sorted(cur):
        start = today
        for d in reversed(days[:-1]):
            if k in naked_by_day[d]:
                start = d
            else:
                break
        l = shorts_by_day[today][k]
        detail.append({"contract": f"{k[0]} {int(k[2]) if float(k[2]).is_integer() else k[2]}{k[1]}", "expiry": k[3], "qty": l["q"], "naked_since": start, "days_naked": _days(start, today)})
    detail.sort(key=lambda x: -x["days_naked"])
    puts = [x for x in detail if x["contract"].endswith("PE")]
    calls = [x for x in detail if x["contract"].endswith("CE")]
    counts = [len(naked_by_day[d]) for d in days]
    naked = {"today_n": len(cur), "unhedged_puts_n": len(puts), "unhedged_puts": puts[:8], "naked_calls_n": len(calls), "naked_calls_longest": calls[:4],
             "longest_current_days": max((x["days_naked"] for x in detail), default=0), "longest_put_days": max((x["days_naked"] for x in puts), default=0),
             "share_of_snapshots_with_a_naked_short_pct": _r(100 * sum(1 for c in counts if c) / len(counts), 0), "avg_naked_per_snapshot": _r(np.mean(counts), 1), "peak_naked": max(counts),
             "peak_date": days[counts.index(max(counts))],
             "note": "Naked calls are the strategy's design (CS sold without a hedge, protected by the 3x stop; a v3 hedge signal asks for a hedge only on a clean green candle), so an unhedged PUT is the real exposure. Naked = a short with no long of the same stock, expiry and side covering its quantity (the engine's spread definition). Days are calendar days between the first snapshot it appears in and today."}
    return rolls, naked


def concentration(sig_c):
    days = sorted(sig_c)
    rows = []
    for d in days:
        sec, tot = sig_c[d].get("sector", {}), sum(sig_c[d].get("sector", {}).values())
        if not tot:
            continue
        top = max(sec.items(), key=lambda kv: kv[1])
        rows.append({"date": d, "invested_rs": tot, "top_sector": top[0], "top_share_pct": _r(100 * top[1] / tot, 1), "positions": sig_c[d].get("n")})
    if not rows:
        return {"error": "no signal snapshots"}
    cur = rows[-1]
    at = lambda back: rows[-1 - back] if len(rows) > back else None
    p5, p10 = at(5), at(10)
    peak = max(rows, key=lambda r: r["top_share_pct"])
    fin = [r for r in rows if r["top_sector"] == cur["top_sector"]]
    return {"snapshots": len(rows), "today": cur, "five_snapshots_ago": p5, "ten_snapshots_ago": p10,
            "top_share_change_5_pts": _r(cur["top_share_pct"] - p5["top_share_pct"], 1) if p5 and p5["top_sector"] == cur["top_sector"] else None,
            "top_share_change_10_pts": _r(cur["top_share_pct"] - p10["top_share_pct"], 1) if p10 and p10["top_sector"] == cur["top_sector"] else None,
            "deployed_change_10_pct": _r(100 * (cur["invested_rs"] / p10["invested_rs"] - 1), 0) if p10 and p10["invested_rs"] else None,
            "peak_top_share": {"date": peak["date"], "sector": peak["top_sector"], "share_pct": peak["top_share_pct"]},
            "series_tail": [{"date": r["date"], "top_share_pct": r["top_share_pct"], "invested_rs": r["invested_rs"]} for r in rows[-8:]],
            "limit_pct": (_load(DATA / "guardrails_config.json", {}) or {}).get("sector_warn_pct"),
            "note": "Sector shares of invested capital at cost, from the git history of the signals file (newest commit per day). 'five / ten snapshots ago' counts refresh days, not trading days; a change is shown only when the top sector is the same."}


def missed_entries(adh, cc):
    stocks = cc.get("stocks", {})
    stocks = stocks if isinstance(stocks, dict) else {x["symbol"]: x for x in stocks}
    held = {h["symbol"] for h in (_load(ROOT / "dhan_live_signals.json", {}) or {}).get("holds", [])} | {h["symbol"] for h in (_load(DATA / "holdings_snapshot.json", {}) or {}).get("holdings", [])}
    px = {}
    for r in (_load(DATA / "cache" / "market_screens_full.json", {}) or {}).get("week52_all", []):          # last close of every stock in the ND universe
        px[str(r.get("symbol", "")).replace(".NS", "")] = r.get("close")
    rows = []
    led = adh.get("_ledger") or []
    for r in led:
        if r["kind"] != "entry" or r["outcome"] != "missed":
            continue
        spot = (stocks.get(r["symbol"]) or {}).get("spot") or px.get(r["symbol"])
        mv = _r((spot / r["ref_price"] - 1) * 100, 1) if spot and r.get("ref_price") else None
        cost = _r((spot - r["ref_price"]) * (r.get("signal_qty") or 0), 0) if spot and r.get("ref_price") else None
        rows.append({"symbol": r["symbol"], "signal_date": r["date"], "ref_price": r.get("ref_price"), "price_now": spot, "move_pct": mv, "rs_at_signal_qty": cost,
                     "held_now": r["symbol"] in held, "reading": "ledger gap (held now)" if r["symbol"] in held else "real miss"})
    real = [x for x in rows if not x["held_now"]]
    fl = [r for r in led if r["kind"] == "entry" and r["outcome"] == "filled" and r.get("delay_days") is not None]
    return {"missed_n": len(rows), "real_miss_n": len(real), "ledger_gap_n": len(rows) - len(real), "rows": rows[:8],
            "avg_move_real_misses_pct": _r(np.mean([x["move_pct"] for x in real if x["move_pct"] is not None]), 1) if any(x["move_pct"] is not None for x in real) else None,
            "rs_at_signal_qty_real_misses": _r(sum(x["rs_at_signal_qty"] or 0 for x in real), 0),
            "entries_filled_n": len(fl), "entries_filled_late_n": sum(1 for r in fl if r["delay_days"] >= 3), "median_delay_days": _r(np.median([r["delay_days"] for r in fl]), 1) if fl else None,
            "note": "Move = price now vs the signal close for entries with no recorded fill; a stock held now is a recording gap, not a miss. The rupee figure uses the signal quantity (the tier size), not a forecast."}


def behaviour(sig, cc, adh_ledger):
    """adh_ledger = the full signal ledger rows from signal_ledger() (compute_insights_facts passes it in)."""
    out = {}
    led = (_load(DATA / "option_ledger.json", {}) or {}).get("entries", [])
    pos, sigc = snapshots()
    try:
        out["exit_types"] = exit_types(led)
    except Exception as e:  # noqa: BLE001
        out["exit_types"] = {"error": f"{type(e).__name__}: {e}"}
    try:
        out["rolls"], out["naked"] = rolls_and_naked(pos, led)
    except Exception as e:  # noqa: BLE001
        out["rolls"] = out["naked"] = {"error": f"{type(e).__name__}: {e}"}
    try:
        out["concentration"] = concentration(sigc)
    except Exception as e:  # noqa: BLE001
        out["concentration"] = {"error": f"{type(e).__name__}: {e}"}
    try:
        out["missed_entries"] = missed_entries({"_ledger": adh_ledger}, cc)
    except Exception as e:  # noqa: BLE001
        out["missed_entries"] = {"error": f"{type(e).__name__}: {e}"}
    return out
