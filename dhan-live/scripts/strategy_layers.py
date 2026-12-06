"""ND strategy-health LAYERS for the insights box (user, 2026-12-05: 'build these layers into the insights').

Five computed layers the narrator turns into plain-language inference (it never computes):
  book_shape  closed trades vs the open book, open-book age cohorts (closed-trade bias), loss size vs the backtest, tail losses, deployed capital, sizing-gate note
  quality     Yahoo fundamentals of the open book (growth, ROE, debt, PE) and whether they separate the winners from the losers
  entries     today's entry (and exit) names scored on three tests: EPS growth >= 25%, sales growth >= 15%, ROE >= 15%
  batches     entry-day cohorts (open + closed): green share by entry date, big entry days (15+ names) against quiet days
  tilt        market-cap buckets and sector concentration / sector medians

Called by compute_insights_facts.py (`facts["strategy_layers"]`); can also run alone: python dhan-live/scripts/strategy_layers.py
Fundamentals are Yahoo's CURRENT trailing figures (not as of entry), cached 7 days in data/fundamentals_cache.json; a Yahoo failure leaves the fundamentals layers empty, never blocks.
ND only: reads dhan-live/ files, imports nothing from zerodha-live/ or icici-live/ (AZ has its own copy).
Evidence tiers are code-assigned: n < 10 anecdote, 10-29 weak, >= 30 moderate.
"""
import json
import statistics as st
import sys
import time
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent          # dhan-live/
DATA = ROOT / "data"
SIG = ROOT / "dhan_live_signals.json"
CACHE = DATA / "fundamentals_cache.json"
IST = timezone(timedelta(hours=5, minutes=30))
CACHE_DAYS = 7
FETCH_BUDGET_S = 240
BIG_BATCH = 15                       # entry day with this many names or more
MICRO_CR = 2000                      # market cap under Rs2,000 Cr
BT_AVG_LOSS = -9.0                   # backtest reference (CLAUDE.md)
KEYS = ["marketCap", "returnOnEquity", "profitMargins", "earningsGrowth", "revenueGrowth", "debtToEquity", "trailingPE"]


def tier(n):
    return "anecdote" if n < 10 else ("weak" if n < 30 else "moderate")


def r1(x):
    return None if x is None else round(float(x), 1)


def med(v):
    v = [a for a in v if a is not None]
    return r1(st.median(v)) if v else None


def share(v, fn):
    v = [a for a in v if a is not None]
    return round(100 * sum(1 for a in v if fn(a)) / len(v)) if v else None


# ---------------------------------------------------------------- fundamentals (Yahoo, cached)
def fundamentals(symbols):
    try:
        cache = json.loads(CACHE.read_text())
    except Exception:  # noqa: BLE001
        cache = {}
    now = time.time()
    need = [s for s in symbols if s not in cache or now - cache[s].get("t", 0) > CACHE_DAYS * 86400]
    if need:
        try:
            import concurrent.futures as cf
            import yfinance as yf

            def one(sym):
                for suf in (".NS", ".BO"):
                    try:
                        i = yf.Ticker(sym + suf).info
                        if i and i.get("marketCap"):
                            return sym, {k: i.get(k) for k in KEYS}
                    except Exception:  # noqa: BLE001
                        pass
                return sym, None
            t0 = time.time()
            with cf.ThreadPoolExecutor(12) as ex:
                futs = [ex.submit(one, s) for s in need]
                for f in futs:
                    left = FETCH_BUDGET_S - (time.time() - t0)
                    if left <= 0:
                        break
                    try:
                        sym, d = f.result(timeout=left)
                        if d is not None:
                            cache[sym] = {"t": now, "d": d}
                    except Exception:  # noqa: BLE001
                        pass
            CACHE.write_text(json.dumps(cache, indent=0))
        except Exception as e:  # noqa: BLE001
            print(f"WARNING fundamentals fetch: {type(e).__name__}: {e}", file=sys.stderr)
    return {s: (cache.get(s) or {}).get("d") for s in symbols}


def gv(F, sym, k):
    v = (F.get(sym) or {}).get(k)
    return v if isinstance(v, (int, float)) and v == v else None


def fq(F, sym):
    """Flat quality record in plain units (percent, Rs Cr)."""
    def pc(k):
        v = gv(F, sym, k)
        return None if v is None else v * 100
    mc = gv(F, sym, "marketCap")
    return {"mcap_cr": None if mc is None else mc / 1e7, "roe": pc("returnOnEquity"), "eps_g": pc("earningsGrowth"), "rev_g": pc("revenueGrowth"),
            "margin": pc("profitMargins"), "de": gv(F, sym, "debtToEquity"), "pe": gv(F, sym, "trailingPE")}


def passes(q):
    return sum([q["eps_g"] is not None and q["eps_g"] >= 25, q["rev_g"] is not None and q["rev_g"] >= 15, q["roe"] is not None and q["roe"] >= 15])


# ---------------------------------------------------------------- layers
BT_CAGR, BT_DD = 28.0, -15.4            # 10-year live-rule backtest (CLAUDE.md, swing-backtest/RESULTS.md); Calmar = CAGR / |max drawdown|
CALMAR_MIN_SESSIONS = 250             # a live Calmar is shown only after about a year of curve


def calmar(sig):
    """Backtest, walk-forward note and live Calmar. Live is suppressed until the curve has ~250 sessions (annualising weeks is noise)."""
    ec = sig.get("equity_curve") or []
    eq = [p["equity"] for p in ec if p.get("equity")]
    live = {"sessions": len(eq), "available": False}
    if eq:
        peak, dd = eq[0], 0.0
        for v in eq:
            peak = max(peak, v)
            dd = min(dd, v / peak - 1)
        live.update({"max_drawdown_pct": r1(100 * dd), "return_pct": r1(100 * (eq[-1] / eq[0] - 1)), "from": ec[0].get("date"), "to": ec[-1].get("date")})
        if len(eq) >= CALMAR_MIN_SESSIONS and dd < 0:
            yrs = len(eq) / 250
            c = (eq[-1] / eq[0]) ** (1 / yrs) - 1
            live.update({"available": True, "cagr_pct": r1(100 * c), "calmar": round(c / -dd, 2)})
        else:
            live["note"] = f"Too early: {len(eq)} sessions of curve, a live Calmar needs about {CALMAR_MIN_SESSIONS}. The drawdown so far is shown for information."
    return {"backtest": {"cagr_pct": BT_CAGR, "max_drawdown_pct": BT_DD, "calmar": round(BT_CAGR / -BT_DD, 2)},
            "walk_forward_note": "ND walk-forward since 2022 about 20-23% CAGR and about -15% drawdown (Calmar about 1.3-1.5)",
            "live": live,
            "reading": "Calmar = CAGR / max drawdown. Backtest is the benchmark; judge live against it only after about a year. Below 1.0 on a live year means the book earns less than one point per point of drawdown suffered."}


def book_shape(sig, Q):
    holds, closed = sig.get("holds") or [], sig.get("closed_trades") or []
    pl = [h["pl_pct"] for h in holds]
    wins = sum(1 for t in closed if t["pl_pct"] > 0)
    out = {"closed": {"n": len(closed), "tier": tier(len(closed)), "wins": wins, "win_rate_pct": round(100 * wins / len(closed)) if closed else None,
                      "avg_loss_pct": r1(st.mean([t["pl_pct"] for t in closed if t["pl_pct"] <= 0])) if any(t["pl_pct"] <= 0 for t in closed) else None,
                      "backtest_avg_loss_pct": BT_AVG_LOSS},
           "open": {"n": len(holds), "tier": tier(len(holds)), "green_n": sum(1 for p in pl if p > 0), "green_pct": round(100 * sum(1 for p in pl if p > 0) / len(pl)) if pl else None,
                    "median_pl_pct": med(pl)}}
    coh = []
    for lo, hi, lab in ((0, 7, "0-7 days"), (8, 14, "8-14 days"), (15, 30, "15-30 days"), (31, 60, "31-60 days"), (61, 9999, "over 60 days")):
        g = [h["pl_pct"] for h in holds if lo <= h["age_days"] <= hi]
        if g:
            coh.append({"age": lab, "n": len(g), "green_pct": round(100 * sum(1 for p in g if p > 0) / len(g)), "median_pl_pct": med(g)})
    out["open_age_cohorts"] = coh
    old = [h["pl_pct"] for h in holds if h["age_days"] > 30]
    out["open_over_30_days"] = {"n": len(old), "green_pct": round(100 * sum(1 for p in old if p > 0) / len(old)) if old else None, "median_pl_pct": med(old)}
    out["tail_losses"] = [{"symbol": t["symbol"], "pl_pct": r1(t["pl_pct"]), "mcap_cr": None if Q.get(t["symbol"], {}).get("mcap_cr") is None else round(Q[t["symbol"]]["mcap_cr"])}
                          for t in sorted(closed, key=lambda t: t["pl_pct"]) if t["pl_pct"] <= -15]
    deployed = sum(h["qty"] * h["avg_cost"] for h in holds)
    base = (sig.get("capital_base") or {}).get("initial_capital")
    sz = sig.get("sizing") or {}
    out["money"] = {"deployed_rs": round(deployed), "capital_base_rs": base, "deployed_pct_of_base": r1(100 * deployed / base) if base else None,
                    "realised_pl_rs": sz.get("realized_pl_rs"), "unrealised_pl_rs": sz.get("unrealized_pl_rs"), "combined_pl_rs": sz.get("combined_pl_rs"),
                    "combined_pl_pct_of_deployed": r1(100 * sz["combined_pl_rs"] / deployed) if deployed and sz.get("combined_pl_rs") is not None else None}
    out["calmar"] = calmar(sig)
    out["note_closed_bias"] = ("The closed trades are only what the Supertrend stop has already ejected, so their win rate understates the system (winners are still open); "
                               "part of the rising green share with age is survivorship, because failed trades leave the cohort. Judge the open book and wait for the winners to exit.")
    out["scale_up_gate"] = {"closed_trades_needed": 100, "closed_trades_now": len(closed),
                            "note": "The gate counts closed trades, whose profit factor reads poorly until winners exit; the open book shows the mark-to-market state."}
    return out


def quality(sig, Q):
    holds = sig.get("holds") or []
    have = [h for h in holds if Q.get(h["symbol"]) and Q[h["symbol"]]["mcap_cr"] is not None]
    if len(have) < 10:
        return {"available": False, "note": "Yahoo fundamentals not available for enough holdings"}
    srt = sorted(have, key=lambda h: -h["pl_pct"])
    k = max(1, len(srt) // 4)
    top, bot = srt[:k], srt[-k:]

    def stats(rows):
        qs = [Q[h["symbol"]] for h in rows]
        return {"n": len(rows), "median_eps_growth_pct": med([q["eps_g"] for q in qs]), "median_sales_growth_pct": med([q["rev_g"] for q in qs]),
                "median_roe_pct": med([q["roe"] for q in qs]), "median_debt_to_equity_pct": med([q["de"] for q in qs]), "median_pe": med([q["pe"] for q in qs]),
                "eps_growth_25_pct_share": share([q["eps_g"] for q in qs], lambda a: a >= 25), "sales_growth_15_pct_share": share([q["rev_g"] for q in qs], lambda a: a >= 15),
                "roe_15_pct_share": share([q["roe"] for q in qs], lambda a: a >= 15), "low_debt_share_pct": share([q["de"] for q in qs], lambda a: a <= 50),
                "loss_making_share_pct": share([q["eps_g"] for q in qs], lambda a: a < 0), "micro_cap_share_pct": share([q["mcap_cr"] for q in qs], lambda a: a < MICRO_CR)}
    A, T, B = stats(have), stats(top), stats(bot)
    diffs = [(T[k2] or 0) - (B[k2] or 0) for k2 in ("eps_growth_25_pct_share", "sales_growth_15_pct_share", "roe_15_pct_share")]
    gap = round(sum(diffs) / len(diffs))
    lead = [{"symbol": h["symbol"], "pl_pct": r1(h["pl_pct"]), "eps_growth_pct": r1(Q[h["symbol"]]["eps_g"]), "roe_pct": r1(Q[h["symbol"]]["roe"])}
            for h in srt if h["pl_pct"] >= 15 and ((Q[h["symbol"]]["eps_g"] is not None and Q[h["symbol"]]["eps_g"] < 0) or (Q[h["symbol"]]["roe"] is not None and Q[h["symbol"]]["roe"] < 0))]
    return {"available": True, "coverage_n": len(have), "tier": tier(len(have)), "open_book": A, "top_quartile": T, "bottom_quartile": B,
            "top_minus_bottom_quality_gap_pts": gap, "fundamentals_separate_winners": gap >= 15,
            "price_ahead_of_earnings": lead[:6],
            "note": "Yahoo trailing figures as of today, not as of entry; the gap is the average top-minus-bottom difference in the share passing EPS growth 25%, sales growth 15% and ROE 15%."}


def entries_layer(sig, Q):
    def row(x):
        q = Q.get(x["symbol"])
        if not q or q["mcap_cr"] is None:
            return {"symbol": x["symbol"], "passes": None}
        return {"symbol": x["symbol"], "passes": passes(q), "mcap_cr": round(q["mcap_cr"]), "eps_growth_pct": r1(q["eps_g"]), "sales_growth_pct": r1(q["rev_g"]),
                "roe_pct": r1(q["roe"]), "debt_to_equity_pct": r1(q["de"]), "pe": r1(q["pe"])}
    ent = [row(x) for x in sig.get("entries") or []]
    ex = [row(x) for x in sig.get("exits") or []]
    scored = [e for e in ent if e["passes"] is not None]
    strong = [e["symbol"] for e in scored if e["passes"] == 3]
    weak = [e["symbol"] for e in scored if e["passes"] <= 1 or (e.get("roe_pct") is not None and e["roe_pct"] < 10) or (e.get("pe") and e["pe"] > 150)]
    flags = [e["symbol"] for e in scored if e.get("mcap_cr") is not None and e["mcap_cr"] < MICRO_CR * 1.0 and (e.get("eps_growth_pct") or 0) > 200]
    return {"n_entries": len(ent), "scored_n": len(scored), "passes_all_three": strong, "weak_on_quality": weak, "tiny_base_flags": flags, "entries": ent, "exits": ex,
            "test": "three tests: EPS growth >= 25%, sales growth >= 15%, ROE >= 15% (Yahoo trailing)"}


def batches(sig):
    holds, closed = sig.get("holds") or [], sig.get("closed_trades") or []
    asof = date.fromisoformat(sig["market_data_date"])
    by = defaultdict(list)
    for h in holds:
        by[h["entry_date"]].append((h["pl_pct"], False))
    for t in closed:
        by[t["entry_date"]].append((t["pl_pct"], True))
    rows = []
    for d in sorted(by):
        v = by[d]
        rows.append({"entry_date": d, "age_days": (asof - date.fromisoformat(d)).days, "n": len(v), "green_pct": round(100 * sum(1 for p, _ in v if p > 0) / len(v)),
                     "closed_n": sum(1 for _, c in v if c), "median_pl_pct": med([p for p, _ in v])})
    mature = [r for r in rows if r["age_days"] >= 10]
    big = [r for r in mature if r["n"] >= BIG_BATCH]
    small = [r for r in mature if r["n"] < BIG_BATCH]

    def wg(rs):
        n = sum(r["n"] for r in rs)
        return round(sum(r["green_pct"] * r["n"] for r in rs) / n) if n else None
    return {"big_batch_threshold": BIG_BATCH, "big_days": {"cohorts": len(big), "names": sum(r["n"] for r in big), "green_pct": wg(big)},
            "quiet_days": {"cohorts": len(small), "names": sum(r["n"] for r in small), "green_pct": wg(small)}, "tier": tier(len(big)),
            "today_batch_size": len(sig.get("entries") or []), "weakest_mature_days": sorted([r for r in mature if r["n"] >= 5], key=lambda r: r["green_pct"])[:3], "recent": rows[-6:],
            "note": "Cohorts aged 10+ days only; a handful of big entry days is a pattern to watch, not a rule."}


def tilt(sig, Q):
    holds, closed = sig.get("holds") or [], sig.get("closed_trades") or []

    def bucket(rows, key):
        v = [Q[r["symbol"]]["mcap_cr"] for r in rows if Q.get(r["symbol"]) and Q[r["symbol"]]["mcap_cr"] is not None]
        if not v:
            return None
        return {"n": len(v), "micro_pct": round(100 * sum(1 for a in v if a < MICRO_CR) / len(v)), "median_mcap_cr": round(st.median(v))}
    srt = sorted(holds, key=lambda h: -h["pl_pct"])
    k = max(1, len(srt) // 4)
    sec = defaultdict(list)
    for h in holds:
        sec[h.get("sector") or "Unknown"].append(h["pl_pct"])
    rows = sorted(({"sector": s, "n": len(v), "median_pl_pct": med(v)} for s, v in sec.items() if len(v) >= 4), key=lambda r: -r["median_pl_pct"])
    cnt = sorted(((s, len(v)) for s, v in sec.items()), key=lambda x: -x[1])
    n = len(holds) or 1
    return {"market_cap": {"micro_below_cr": MICRO_CR, "open": bucket(holds, "o"), "open_top_quartile": bucket(srt[:k], "t"), "open_bottom_quartile": bucket(srt[-k:], "b"), "closed": bucket(closed, "c")},
            "sector_concentration": {"top_two": [{"sector": s, "n": c} for s, c in cnt[:2]], "top_two_share_pct": round(100 * sum(c for _, c in cnt[:2]) / n)},
            "sector_medians": rows, "hot_sectors": sig.get("hot_sectors")}


def layers(sig=None):
    sig = sig or json.loads(SIG.read_text())
    syms = sorted({x["symbol"] for k in ("holds", "entries", "exits", "closed_trades") for x in sig.get(k) or []})
    F = fundamentals(syms)
    Q = {s: fq(F, s) for s in syms if F.get(s)}
    out = {"as_of": sig["market_data_date"], "source_note": "Fundamentals: Yahoo trailing figures, current, cached up to 7 days; the stock trade data are this broker's own files."}
    for name, fn in (("book_shape", lambda: book_shape(sig, Q)), ("quality", lambda: quality(sig, Q)), ("entries", lambda: entries_layer(sig, Q)), ("batches", lambda: batches(sig)), ("tilt", lambda: tilt(sig, Q))):
        try:
            out[name] = fn()
        except Exception as e:  # noqa: BLE001
            out[name] = {"error": f"{type(e).__name__}: {e}"}
            print(f"WARNING strategy_layers {name}: {out[name]['error']}", file=sys.stderr)
    return out


if __name__ == "__main__":
    res = layers()
    p = DATA / "strategy_layers.json"
    p.write_text(json.dumps(res, indent=1, default=str))
    b, q = res.get("book_shape") or {}, res.get("quality") or {}
    print(f"strategy layers ND as of {res['as_of']}: closed {((b.get('closed') or {}).get('n'))}, open {((b.get('open') or {}).get('n'))} ({((b.get('open') or {}).get('green_pct'))}% green), "
          f"fundamentals coverage {q.get('coverage_n')}, quality gap {q.get('top_minus_bottom_quality_gap_pts')} pts")
