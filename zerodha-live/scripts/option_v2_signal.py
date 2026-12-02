"""AZ Options Strategy V2 entry list (read-only; places nothing). Spec: OPTIONS_STRATEGY_V2.md.
Reads covered_call_signals.json (stocks[].v2, written by compute_covered_call.py). Ranked by score; blocked rows listed separately.
Usage: python zerodha-live/scripts/option_v2_signal.py [--min-score 50] [--side CS|BPS] [--all] [--json]"""
import argparse, json
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
ap = argparse.ArgumentParser()
ap.add_argument("--min-score", type=int, default=50)
ap.add_argument("--side")
ap.add_argument("--all", action="store_true")
ap.add_argument("--json", action="store_true")
ap.add_argument("--ema", action="store_true", help="only the Heikin-Ashi x 21 EMA crosses")
a = ap.parse_args()
d = json.loads((ROOT / "covered_call_signals.json").read_text(encoding="utf-8"))
rows = [dict(symbol=s["symbol"], ivp=s.get("ivp"), **s["v2"]) for s in d["stocks"] if s.get("v2")]
if a.side:
    rows = [r for r in rows if r["side"] == a.side.upper()]
ok = sorted([r for r in rows if not r["blocks"] and (a.all or r["score"] >= a.min_score)], key=lambda r: -r["score"])
bl = sorted([r for r in rows if r["blocks"] and r["score"] >= a.min_score], key=lambda r: -r["score"])
ema = sorted([dict(symbol=s["symbol"], ivp=s.get("ivp"), score=s["v2"]["score"], **s["v2"]["ema_x"]) for s in d["stocks"] if s.get("v2") and s["v2"].get("ema_x")
              and not any("same side" in x for x in s["v2"]["ema_x"]["blocks"])], key=lambda r: (bool(r["blocks"]), r["age"], -r["score"]))
if a.side:
    ema = [r for r in ema if r["side"] == a.side.upper()]
if a.ema:
    ok, bl = [], []
if a.json:
    print(json.dumps({"as_of": d.get("market_data_date"), "entries": ok, "blocked": bl, "ema21_crosses": ema}, indent=1)); raise SystemExit
print(f"V2 entry list, market data {d.get('market_data_date')}: {len(ok)} entries, {len(bl)} blocked (score >= {a.min_score})")
print("Stock | Side | Score | Size | IVP | Structure | Strike | Expiry (dte) | Level (ATR) | Flags")
for r in ok:
    print(f"{r['symbol']} | {r['side']} | {r['score']} | {r['size']} | {r['ivp']} | {r['structure']} | {r['strike']} | {r['expiry']} ({r['dte']}) | {r['level']} ({r['dist_atr']}) | {'; '.join(r['cautions'])}")
if bl:
    print("\nBlocked:")
    for r in bl:
        print(f"{r['symbol']} | {r['side']} | {r['score']} | {'; '.join(r['blocks'])}")
print(f"\nHA x 21 EMA crosses (Heikin-Ashi close crossed its 21-day EMA in the last 3 bars; up = BPS, down = call sale; information only, the 2026-12-03 backtest found no edge over selling without a signal): {len(ema)}")
print("Stock | Side | Bars ago | Score | IVP | EMA21 | Price vs EMA | Blocks")
for r in ema:
    print(f"{r['symbol']} | {r['side']} | {r['age']} | {r['score']} | {r['ivp']} | {r['ema']} | {r['dist_pct']:+.1f}% | {'; '.join(r['blocks'])}")
