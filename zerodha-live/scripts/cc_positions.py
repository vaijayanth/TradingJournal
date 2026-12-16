"""Compact the raw Zerodha MCP get_positions output into the covered call's open option legs.

Usage: python zerodha-live/scripts/cc_positions.py <raw get_positions json file>
Keeps only stock-option legs (NFO, non-index, non-zero net quantity) in F&O universe stocks whose expiry is on/after
`track_from` in data/cc_config.json (user, 2026-11-09: November 2026 onwards counts (changed from December on 2026-11-09); earlier ones are ignored. get_positions returns a day list then a net list: only the last row per contract is kept).
Writes data/cc_positions.json {fetched_at, track_from, legs[], ignored_legs}. Prices come from the positions call itself
(last_price, pnl); no option quotes are pulled.
"""
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
RX = re.compile(r"^(.+?)(\d\d)([A-Z]{3})(\d+(?:\.\d+)?)(CE|PE)$")
INDEX = ("NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCPNIFTY")
MON = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]


def open_lots(x):
    """FIFO split of a net row into the lots still open and the part already closed (user, 2026-12-16: LODHA 1120PE showed 251%).
    Kite blends a same-day buy-back and re-sale into one net average; this prices the OPEN lots only.
    Returns None (fall back to the blended figures) when the day fields do not reconcile."""
    try:
        net = x["quantity"]
        if not net:
            return None
        sell_q, buy_q = x.get("sell_quantity") or 0, x.get("buy_quantity") or 0
        d_sell_q, d_buy_q = x.get("day_sell_quantity") or 0, x.get("day_buy_quantity") or 0
        if not (d_sell_q or d_buy_q):
            return None  # nothing traded today: the net average is already the open price
        d_sell_p, d_buy_p = x.get("day_sell_price") or 0, x.get("day_buy_price") or 0
        short = net < 0
        if short:
            op_q, op_p = d_sell_q, d_sell_p
            cl_q = d_buy_q
            tot_q = sell_q
            tot_v = x["sell_value"] if x.get("sell_value") is not None else sell_q * (x.get("sell_price") or 0)
            ov_q = -(x.get("overnight_quantity") or 0)
        else:
            op_q, op_p = d_buy_q, d_buy_p
            cl_q = d_sell_q
            tot_q = buy_q
            tot_v = x["buy_value"] if x.get("buy_value") is not None else buy_q * (x.get("buy_price") or 0)
            ov_q = x.get("overnight_quantity") or 0
        if ov_q < 0 or abs((tot_q - op_q) - ov_q) > 1e-6:
            return None
        ov_p = (tot_v - op_q * op_p) / ov_q if ov_q > 0 else 0
        lots = [l for l in ([ov_q, ov_p], [op_q, op_p]) if l[0] > 0]
        closed_prem, rem = 0.0, cl_q
        for l in lots:
            t = min(l[0], rem)
            closed_prem += t * l[1]
            l[0] -= t
            rem -= t
        if rem > 1e-6:
            return None
        lots = [l for l in lots if l[0] > 1e-9]
        n = sum(l[0] for l in lots)
        if n <= 0 or abs(n - abs(net)) > 1e-6:
            return None
        o_avg = sum(l[0] * l[1] for l in lots) / n
        ltp = x["last_price"]
        o_pnl = (o_avg - ltp) * n if short else (ltp - o_avg) * n
        return {"open_avg": round(o_avg, 4), "open_pnl": round(o_pnl, 2), "booked_rs": round(x["pnl"] - o_pnl, 2), "booked_prem": round(closed_prem, 2)}
    except (KeyError, TypeError, ZeroDivisionError):
        return None


def main(path):
    cfg = json.loads((DATA / "cc_config.json").read_text())
    track_from = cfg["track_from"]
    uni = set(json.loads((DATA / "fno_universe.json").read_text())["symbols"])
    master = json.loads((DATA / "nfo_options.json").read_text())["symbols"]
    exp_by = {e[2:4] + MON[int(e[5:7]) - 1]: e for s in master.values() for e in s["lot"]}
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    raw = raw.get("data", raw) if isinstance(raw, dict) else raw
    # get_positions returns the day list followed by the net list; every symbol traded today is in both. The net row is the
    # real holding (it includes the overnight quantity), so keep the LAST row per contract and drop the day-only duplicate.
    last = {}
    for i, x in enumerate(raw):
        last[(x.get("tradingsymbol"), x.get("product"))] = i
    raw = [x for i, x in enumerate(raw) if last[(x.get("tradingsymbol"), x.get("product"))] == i]
    # Closed contracts (net quantity 0 with activity today) = today's realised option P&L; kept for the insights facts (user, 2026-11-26: the MCP's own `realised` field returns 0).
    closed = [{"tradingsymbol": x["tradingsymbol"], "pnl_rs": x.get("pnl"), "buy_qty": x.get("buy_quantity"), "buy_price": x.get("buy_price"), "sell_qty": x.get("sell_quantity"),
               "sell_price": x.get("sell_price"), "day_buy_qty": x.get("day_buy_quantity"), "day_sell_qty": x.get("day_sell_quantity")}
              for x in raw if x.get("exchange") == "NFO" and not x.get("quantity") and (x.get("day_buy_quantity") or 0) + (x.get("day_sell_quantity") or 0) > 0
              and re.search(r"(CE|PE)$", x.get("tradingsymbol", "")) and not x["tradingsymbol"].startswith(INDEX)]
    legs, ignored = [], 0
    for x in raw:
        if x.get("exchange") != "NFO" or not x.get("quantity"):
            continue
        m = RX.match(x["tradingsymbol"])
        if not m or m.group(1).startswith(INDEX) or m.group(1) not in uni:
            ignored += 1
            continue
        sym, yy, mon, strike, typ = m.groups()
        exp = exp_by.get(yy + mon)
        if not exp:  # an expiry the instrument list no longer has: the contract is past, not tracked
            ignored += 1
            continue
        if exp < track_from:
            ignored += 1
            continue
        legs.append({"symbol": sym, "expiry": exp, "strike": float(strike), "type": typ,
                     "side": "SHORT" if x["quantity"] < 0 else "LONG", "qty": abs(x["quantity"]),
                     "avg": x["average_price"], "ltp": x["last_price"], "pnl_rs": x["pnl"], "tradingsymbol": x["tradingsymbol"], **(open_lots(x) or {})})
    (DATA / "cc_positions.json").write_text(json.dumps({"fetched_at": datetime.now(timezone.utc).isoformat(), "track_from": track_from,
                                                        "legs": legs, "ignored_legs": ignored, "closed_today": closed}, indent=1))
    print(f"cc_positions.json: {len(legs)} option legs from {track_from} onwards tracked, {ignored} other option legs ignored, {len(closed)} contracts closed today")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
