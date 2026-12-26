"""Exit notes for the swing-share exits (user, 2026-12-25: 'make the exit table good design with borders, add reason for exit and fundamental concerns; show it on every refresh', answer: both).

Writes data/exit_notes.json (read by the Swing Trading 'Exit now' table: Reason for exit and Fundamental concerns columns) and, with --html FILE,
a bordered exit-ticket page (the refresh and order skills publish it as a private artifact).

Per exit signal: the reason (Supertrend red since the flip date, the close against its Supertrend line) and the fundamental concerns from
Yahoo's CURRENT trailing figures (strategy_layers.fundamentals, cached 7 days; a Yahoo failure leaves 'no figures', never blocks).
Concern thresholds (assumptions, information only): profit growth below 0% = profit falling, 0 to under 10% = slow profit growth,
sales growth under 5% = sales nearly flat, return on equity under 15% = low ROE, debt to equity over 100% = high debt, P/E over 50 = rich P/E.
The exit rule never reads this file: fundamentals are context, not a reason to hold or sell.

Own copy for this broker (ND and AZ share no code); reads only this folder's files.
Also writes entry_rows (user, 2026-12-25): per entry signal the fundamentals that pass the entry-quality tests (profit growth >= 25%, sales growth >= 15%, ROE >= 15%) and the same concerns; the Entry signals table shows them as a 'Fundamentals' column. The entry rule never reads them.
Usage: python <broker>-live/scripts/exit_notes.py [--html out.html]
"""
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import strategy_layers as SL  # noqa: E402  (own copy: fundamentals() cache + fq() units)

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
LABEL = "AZ" if ROOT.name.startswith("zerodha") else "ND" if ROOT.name.startswith("dhan") else ROOT.name
SIG = next(ROOT.glob("*_live_signals.json"))
IST = timezone(timedelta(hours=5, minutes=30))
PENDING = {"PENDING", "TRANSIT", "AMO REQ RECEIVED", "OPEN", "TRIGGER PENDING"}


def load(p, default=None):
    try:
        return json.loads(Path(p).read_text())
    except Exception:  # noqa: BLE001
        return default


def concerns(q):
    """Plain-language concerns from a flat quality record (units: percent)."""
    out = []
    if q is None:
        return ["no fundamentals available"]
    e, s, r, d, p = q["eps_g"], q["rev_g"], q["roe"], q["de"], q["pe"]
    if e is not None:
        if e < 0:
            out.append(f"profit is falling ({e:.1f}%)")
        elif e < 10:
            out.append(f"slow profit growth ({e:.1f}%)")
    if s is not None and s < 5:
        out.append(f"sales nearly flat ({s:.1f}%)")
    if r is not None and r < 15:
        out.append(f"low return on equity ({r:.1f}%)")
    if d is not None and d > 100:
        out.append(f"high debt ({d:.0f}% of equity)")
    if p is not None and p > 50:
        out.append(f"rich P/E ({p:.0f}) for that growth")
    return out


def strengths(q):
    """What passes the entry-quality tests (profit growth >= 25%, sales growth >= 15%, ROE >= 15%), in plain words."""
    out = []
    if q is None:
        return out
    if q["eps_g"] is not None and q["eps_g"] >= 25:
        out.append(f"profit growing {q['eps_g']:.0f}%")
    if q["rev_g"] is not None and q["rev_g"] >= 15:
        out.append(f"sales growing {q['rev_g']:.0f}%")
    if q["roe"] is not None and q["roe"] >= 15:
        out.append(f"return on equity {q['roe']:.0f}%")
    return out


def figures(q):
    if q is None:
        return None
    f = lambda v, n=1: None if v is None else round(v, n)  # noqa: E731
    return {"eps_growth_pct": f(q["eps_g"]), "sales_growth_pct": f(q["rev_g"]), "roe_pct": f(q["roe"]), "debt_to_equity_pct": f(q["de"]), "pe": f(q["pe"])}


def st_line(chart, sym):
    try:
        b = (chart.get("bars") or {}).get(sym)
        return b["st"][-1] if b else None
    except Exception:  # noqa: BLE001
        return None


def build():
    sig = load(SIG, {})
    exits = sig.get("exits") or []
    chart = load(DATA / "swing_chart.json", {})
    entries = sig.get("entries") or []
    syms = [e["symbol"] for e in exits]
    esyms = [e["symbol"] for e in entries]
    F = SL.fundamentals(syms + esyms) if (syms or esyms) else {}
    hold = {h["symbol"]: h for h in (load(DATA / "holdings_snapshot.json", {}) or {}).get("holdings", [])}
    cc = load(ROOT / "covered_call_signals.json", {}) or {}
    shorts = {}
    for st in cc.get("stocks", []):
        for l in st.get("legs", []):
            if l.get("side") == "SHORT" and l.get("type") == "CE":   # only a short CALL is uncovered by selling the shares
                shorts.setdefault(st["symbol"], []).append(f"{int(l['strike']) if float(l['strike']).is_integer() else l['strike']}{l['type']} {l['expiry']} x{l['qty']}")
    orders = (load(DATA / "orders_snapshot.json", {}) or {}).get("orders", [])
    rows = {}
    for e in exits:
        s = e["symbol"]
        q = SL.fq(F, s) if F.get(s) else None
        line = st_line(chart, s)
        flip = e.get("flip_date")
        reason = f"Supertrend turned red on {flip}" if flip else "Supertrend is red"
        if line:
            reason += f"; the close {e['cmp']:g} is under its {line:g} line"
        reason += ". Rule: sell the whole position."
        ordered = any(o.get("symbol") == s and o.get("side") == "SELL" and str(o.get("status", "")).upper() in PENDING for o in orders)
        rows[s] = {
            "reason": reason, "concerns": concerns(q), "tests_passed": SL.passes(q) if q else None, "figures": figures(q),
            "qty": e.get("qty"), "cmp": e.get("cmp"), "pl_pct": e.get("pl_pct"), "est_value": round((e.get("qty") or 0) * (e.get("cmp") or 0)),
            "exchange": (hold.get(s) or {}).get("exchange"), "shorts_open": shorts.get(s, []), "sell_ordered": ordered,
        }
    # entry signals (user, 2026-12-25: 'add fundamental reason as well' on the Entry signals table): strengths and concerns, information only
    erows = {}
    for e in entries:
        s = e["symbol"]
        q = SL.fq(F, s) if F.get(s) else None
        erows[s] = {"strengths": strengths(q), "concerns": concerns(q), "tests_passed": SL.passes(q) if q else None, "figures": figures(q)}
    return {"label": LABEL, "as_of": sig.get("market_data_date"), "generated_at": datetime.now(IST).isoformat(timespec="seconds"),
            "fundamentals_note": "Yahoo trailing figures, current (not as of entry); thresholds are assumptions; the exit rule does not read this.", "rows": rows, "entry_rows": erows}


def esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def inr(v):
    return f"{v:,.0f}"


def html(res):
    rows = res["rows"]
    body, tot = [], 0
    for i, (s, r) in enumerate(rows.items(), 1):
        tot += r["est_value"] or 0
        pl = r["pl_pct"]
        cls = "pos" if pl is not None and pl >= 0 else "neg"
        cn = r["concerns"]
        fg = r["figures"]
        ctext = ("; ".join(cn).capitalize() + ". " if cn else "No serious concern. ") + (f"Passes {r['tests_passed']} of 3 quality tests." if r["tests_passed"] is not None else "")
        if fg:
            ctext += f"<small>Profit growth {fg['eps_growth_pct']}%, sales growth {fg['sales_growth_pct']}%, ROE {fg['roe_pct']}%, debt {fg['debt_to_equity_pct']}%, P/E {fg['pe']}</small>"
        order = "AMO pending" if r["sell_ordered"] else "Not placed"
        body.append(f"<tr><td>{i}</td><td class='stock'>{esc(s)}</td><td class='num'>{r['qty']}</td><td class='num'>{r['cmp']:,.2f}</td><td class='num'>Rs{inr(r['est_value'])}</td>"
                    f"<td class='num {cls}'>{pl:+.1f}%</td><td>{esc(r['reason'])}</td><td>{ctext}</td><td>{order}</td></tr>")
    warn = []
    for s, r in rows.items():
        if r["shorts_open"]:
            warn.append(f"<tr class='warn'><td>{esc(s)}</td><td>Selling the shares leaves these short calls uncovered: {esc(', '.join(r['shorts_open']))}.</td></tr>")
        if r["exchange"] and r["exchange"] != "NSE":
            warn.append(f"<tr class='warn'><td>{esc(s)}</td><td>Held on {esc(r['exchange'])}. Choose the exchange for the sell; Kite may decline an NSE sell of shares held elsewhere.</td></tr>")
    warn.append("<tr class='warn'><td>Fill price</td><td>A market order fills at whatever the next open gives. A gap down can widen the loss.</td></tr>")
    empty = "" if rows else "<tr><td colspan='9'>No exit signals in the latest signals file.</td></tr>"
    css = ("*{box-sizing:border-box}body{margin:0;padding:28px 20px 48px;font:15px/1.5 system-ui,-apple-system,'Segoe UI',sans-serif;color:#1b1f24;background:#fff}main{max-width:1180px;margin:0 auto}"
           "h1{font-size:22px;margin:0 0 4px}p.sub{margin:0 0 18px;color:#5b6470}h2{font-size:16px;margin:28px 0 8px}.wrap{overflow-x:auto}"
           "table{border-collapse:collapse;width:100%;min-width:900px;border:2px solid #1b1f24}th,td{border:1px solid #8a93a0;padding:9px 11px;vertical-align:top;text-align:left}"
           "thead th{background:#1b1f24;color:#fff;border-color:#1b1f24;font-weight:600;font-size:13px}tbody tr:nth-child(even) td{background:#eef1f5}"
           "td.num,th.num{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}td.stock{font-weight:700;white-space:nowrap}.neg{color:#a4262c;font-weight:600}.pos{color:#1f7a45;font-weight:600}"
           "tfoot td{border-top:2px solid #1b1f24;font-weight:700;background:#fff}td small{display:block;color:#5b6470;margin-top:3px}.warn td:first-child{font-weight:600;white-space:nowrap;color:#8a5a00}p.note{color:#5b6470;font-size:13px;margin-top:10px}")
    return (f"<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width, initial-scale=1'>"
            f"<title>{LABEL} swing exits</title><meta name='claude:search' content='A bordered table of the swing-share exit signals for the {LABEL} account with quantity, price, estimated value, profit or loss, "
            f"the reason for exit and fundamental concerns for each stock, plus a short warnings table. Reads like a trade ticket.'><style>{css}</style></head><body><main>"
            f"<h1>{LABEL} swing exits</h1><p class='sub'>Supertrend-red exits, sell the whole position. Signals dated {esc(res['as_of'])}. Built {esc(res['generated_at'])}. Nothing here places an order.</p>"
            f"<div class='wrap'><table><thead><tr><th>#</th><th>Stock</th><th class='num'>Qty</th><th class='num'>Ref price</th><th class='num'>Est. value</th><th class='num'>P&amp;L</th>"
            f"<th>Reason for exit</th><th>Fundamental concerns</th><th>Order</th></tr></thead><tbody>{''.join(body)}{empty}</tbody>"
            f"<tfoot><tr><td></td><td>Total</td><td></td><td></td><td class='num'>Rs{inr(tot)}</td><td colspan='4'></td></tr></tfoot></table></div>"
            f"<p class='note'>{esc(res['fundamentals_note'])} Quality tests: profit growth 25% or more, sales growth 15% or more, return on equity 15% or more.</p>"
            f"<h2>Warnings before you confirm</h2><div class='wrap'><table style='min-width:640px'><thead><tr><th>Item</th><th>Detail</th></tr></thead><tbody>{''.join(warn)}</tbody></table></div>"
            f"</main></body></html>")


def main():
    res = build()
    (DATA / "exit_notes.json").write_text(json.dumps(res, indent=1))
    print(f"exit_notes.json ({LABEL}): {len(res['rows'])} exits as of {res['as_of']}")
    if "--html" in sys.argv:
        out = Path(sys.argv[sys.argv.index("--html") + 1])
        out.write_text(html(res))
        print(f"wrote {out}")


if __name__ == "__main__":
    main()
