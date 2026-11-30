"""DI dividend income from the pasted share holdings (user, 2026-11-30: 'update the icici page with dividend stock holdings ... add a dividend yield column so I know how much dividend I am earning').

Usage: python icici-live/scripts/build_holdings_income.py
Reads  data/holdings_manual.json (pasted from ICICIdirect, see import_holdings.py), icici_live_signals.json (price, trailing 12-month dividend per share, ex-dividend dates for the 29 DI stocks),
       data/di_config.json (target_annual_dividend_rs, holdings_refresh_days).
Writes data/holdings_income.json: per holding the value, unrealised P&L, dividend per share, ANNUAL DIVIDEND IN RUPEES (quantity x trailing 12-month dividend per share), yield on cost and on
value, share of the income, the next (estimated) ex-dividend date; plus totals, the target progress and whether the holdings paste is older than holdings_refresh_days.
A holding outside the DI universe (POWERGRID, BEL, RELIANCE ...) gets its trailing dividend from Yahoo (cached in data/holdings_dividends.json); one with none known counts as 0.
Dividends are the LAST year's rates: a cut or a one-off (yield on price above 12%) changes the real income, so one-offs are flagged and shown separately.
Information only: no rule, signal or order reads it.
"""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
IST = timezone(timedelta(hours=5, minutes=30))
NO_DIVIDEND = {"GOLDBEES", "NIFTYIETF"}                 # ETFs that pay no dividend
ONE_OFF_YIELD_PCT = 12.0


def load(p, default=None):
    p = Path(p)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default


def yahoo_dividends(symbol, cache):
    """Trailing 12-month dividend per share and the last ex-date from Yahoo; falls back to the cache, then to nothing."""
    try:
        import yfinance as yf
        d = yf.Ticker(symbol + ".NS").dividends
        cut = datetime.now(timezone.utc) - timedelta(days=365)
        last12 = d[d.index >= cut] if len(d) else d
        rec = {"div_ttm": round(float(last12.sum()), 4) if len(last12) else 0.0, "div_count_12m": int(len(last12)),
               "last_exdiv": d.index[-1].strftime("%Y-%m-%d") if len(d) else None, "fetched": datetime.now(IST).strftime("%Y-%m-%d")}
        cache[symbol] = rec
        return rec
    except Exception:  # noqa: BLE001 - a failed fetch keeps the cached value
        return cache.get(symbol)


def main():
    h = load(DATA / "holdings_manual.json")
    if not h:
        raise SystemExit("data/holdings_manual.json missing: paste the ICICIdirect holdings (import_holdings.py)")
    sig = {s["symbol"]: s for s in load(ROOT / "icici_live_signals.json", {"stocks": []})["stocks"]}
    cfg = load(DATA / "di_config.json", {})
    target, refresh_days = cfg.get("target_annual_dividend_rs", 3000000), cfg.get("holdings_refresh_days", 14)
    per_stock = cfg.get("target_dividend_per_stock_rs", 100000)     # Rs of dividends a year wanted from EACH dividend stock (user, 2026-11-30)
    cache = load(DATA / "holdings_dividends.json", {})
    today = datetime.now(IST).date()
    excluded = set(cfg.get("excluded_holdings", []))          # not part of the DI dividend portfolio (user, 2026-11-30)
    rows = []
    for r in h["rows"]:
        if r["symbol"] in excluded:
            continue
        sym, qty, avg, cmp_ = r["symbol"], r["qty"], r["avg"], r["cmp"]
        s = sig.get(sym)
        price, src = (s["price"], "market") if s and s.get("price") else (cmp_, "paste")
        if sym in NO_DIVIDEND:
            dps, cnt, last_ex, known = 0.0, 0, None, True
        elif s is not None and s.get("div_ttm") is not None:
            dps, cnt, last_ex, known = float(s["div_ttm"]), s.get("div_count_12m") or 0, s.get("last_exdiv"), True
        else:
            y = yahoo_dividends(sym, cache)
            dps, cnt, last_ex, known = (float(y["div_ttm"]), y.get("div_count_12m") or 0, y.get("last_exdiv"), True) if y else (0.0, 0, None, False)
        value, cost = qty * price, qty * avg
        income = qty * dps
        yp = dps / price * 100 if price else 0
        rows.append({"symbol": sym, "code": r.get("code"), "qty": qty, "avg_cost": avg, "price": price, "price_source": src, "value": round(value, 2), "cost": round(cost, 2),
                     "unrealised": round(value - cost, 2), "unrealised_pct": round((value / cost - 1) * 100, 2) if cost else None,
                     "div_per_share": round(dps, 4), "div_count_12m": cnt, "annual_dividend": round(income, 2),
                     "yield_on_cost_pct": round(income / cost * 100, 2) if cost else None, "yield_on_value_pct": round(income / value * 100, 2) if value else None,
                     "dividend_known": known, "no_dividend": sym in NO_DIVIDEND, "one_off_suspect": yp > ONE_OFF_YIELD_PCT,
                     "last_exdiv": last_ex, "next_exdiv_est": s.get("next_exdiv_est") if s else None,
                     "target_shares": (int(-(-per_stock // dps)) if dps > 0 else None), "shares_to_add": (max(0, int(-(-per_stock // dps)) - qty) if dps > 0 else None),
                     "cost_to_add": (round(max(0, int(-(-per_stock // dps)) - qty) * price, 2) if dps > 0 else None),
                     "low_52w_close": s.get("low_52w_close") if s else None, "pct_above_low": s.get("pct_above_low") if s else None, "signal": (s.get("signal") or "") if s else "", "colour": s.get("colour") if s else None, "flip_date": s.get("flip_date") if s else None})
    tot_inc = sum(x["annual_dividend"] for x in rows)
    for x in rows:
        x["share_of_income_pct"] = round(x["annual_dividend"] / tot_inc * 100, 1) if tot_inc else 0.0
    rows.sort(key=lambda x: -x["annual_dividend"])
    tot_val, tot_cost = sum(x["value"] for x in rows), sum(x["cost"] for x in rows)
    one_off = sum(x["annual_dividend"] for x in rows if x["one_off_suspect"])
    paying = [x for x in rows if x["annual_dividend"] > 0]
    as_of = h.get("as_of")
    age = (today - datetime.strptime(as_of, "%Y-%m-%d").date()).days if as_of else None
    out = {"generated_at": datetime.now(IST).isoformat(timespec="seconds"), "market_data_date": (load(ROOT / "icici_live_signals.json") or {}).get("market_data_date"),
           "holdings_as_of": as_of, "holdings_age_days": age, "refresh_days": refresh_days, "holdings_due": age is None or age >= refresh_days,
           "source": "ICICIdirect holdings paste + trailing 12-month dividends (Yahoo)", "rows": rows,
           "totals": {"n": len(rows), "paying_n": len(paying), "value": round(tot_val, 2), "cost": round(tot_cost, 2), "unrealised": round(tot_val - tot_cost, 2),
                      "annual_dividend": round(tot_inc, 2), "annual_dividend_ex_one_off": round(tot_inc - one_off, 2), "one_off_dividend": round(one_off, 2),
                      "yield_on_cost_pct": round(tot_inc / tot_cost * 100, 2) if tot_cost else None, "yield_on_value_pct": round(tot_inc / tot_val * 100, 2) if tot_val else None,
                      "non_paying_value": round(sum(x["value"] for x in rows if x["annual_dividend"] <= 0), 2),
                      "target_dividend_per_stock": per_stock, "cost_to_reach_per_stock_target": round(sum(x["cost_to_add"] or 0 for x in rows if x["annual_dividend"] > 0 and not x["one_off_suspect"]), 2),
                      "target_annual_dividend": target, "target_pct": round(tot_inc / target * 100, 1) if target else None, "gap_to_target": round(max(0, target - tot_inc), 2)},
           "note": "Annual dividend = quantity x the last 12 months' dividend per share. A cut, a skipped payment or a one-off (yield on price above 12%) changes the real income: see the flagged rows."}
    (DATA / "holdings_income.json").write_text(json.dumps(out, indent=1))
    (DATA / "holdings_dividends.json").write_text(json.dumps(cache, indent=1))
    t = out["totals"]
    print(f"holdings_income.json: {t['n']} holdings, value Rs{t['value']:,.0f}, annual dividend Rs{t['annual_dividend']:,.0f} ({t['yield_on_cost_pct']}% on cost, {t['yield_on_value_pct']}% on value), "
          f"{t['target_pct']}% of the Rs{target:,.0f} target; holdings paste {age} day(s) old" + (" - DUE for a fresh paste" if out["holdings_due"] else ""))


if __name__ == "__main__":
    main()
