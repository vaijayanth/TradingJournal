"""AZ Options v3 signal list (read-only; places nothing). Spec: OPTIONS_STRATEGY_V2.md 'User option strategy v3'.
Reads covered_call_signals.json (stocks[].v3, written by compute_covered_call.py): entry / add rows (clean Heikin-Ashi candle on a 21 EMA cross or a colour flip),
Hedge signals (short without its hedge) and Release signals (hedge held, original direction is back). Signals only: no strike, delta, size or score.
Usage: python zerodha-live/scripts/option_v2_signal.py [--side CS|BPS] [--all] [--json]"""
import argparse, json
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
ap = argparse.ArgumentParser()
ap.add_argument("--side")
ap.add_argument("--all", action="store_true", help="also list rows blocked by the F&O ban or the results window")
ap.add_argument("--json", action="store_true")
a = ap.parse_args()
d = json.loads((ROOT / "covered_call_signals.json").read_text(encoding="utf-8"))
ent, hed, rel = [], [], []
for s in d["stocks"]:
    v = s.get("v3")
    if not v:
        continue
    for e in v["entries"]:
        if a.side and e["side"] != a.side.upper():
            continue
        if e["blocks"] and not a.all:
            continue
        if e.get("valid") is False and not a.all:   # old setup that a later bar has already cancelled (2026-12-07)
            continue
        ent.append(dict(symbol=s["symbol"], ivp=s.get("ivp"), **e))
    for key, bucket in (("hedge", hed), ("release", rel)):
        if v.get(key):
            bucket.append(dict(symbol=s["symbol"], **v[key]))
ent.sort(key=lambda r: (r["age"], r["symbol"]))
when = lambda r: "today so far (provisional)" if r.get("prov") else ("last completed bar" if r["age"] == 0 else f"{r['age']} bar(s) before it")
if a.json:
    print(json.dumps({"entries": ent, "hedge": hed, "release": rel}, indent=1))
    raise SystemExit
print(f"AZ v3 signals | engine {str(d.get('generated_at', ''))[:16]} | market data {d.get('market_data_date') or d.get('as_of') or '?'}")
print(f"\n## Entry / add rows ({len(ent)}{'' if a.all else ', blocked rows hidden: --all shows them'})")
print("| Stock | IVP | Kind | Side | Trigger | When | Blocks |\n|---|---|---|---|---|---|---|")
for r in ent:
    print(f"| {r['symbol']} | {r['ivp'] if r['ivp'] is not None else ''} | {r['kind']} | {r['side']} | clean candle {r['how']} | {when(r)} | {', '.join(r['blocks'])} |")
print(f"\n## Hedge signals ({len(hed)}): short without its hedge, clean candle against it")
print("| Stock | Open side | Hedge by | When |\n|---|---|---|---|")
for r in sorted(hed, key=lambda r: (r["age"], r["symbol"])):
    print(f"| {r['symbol']} | {'CS' if r['side'] == 'BPS' else 'BPS'} short | buy {'call below + open BPS' if r['side'] == 'BPS' else 'put above + open CS'} | {when(r)} |")
print(f"\n## Release signals ({len(rel)}): hedge held, original direction is back")
print("| Stock | Action | When |\n|---|---|---|")
for r in sorted(rel, key=lambda r: (r["age"], r["symbol"])):
    print(f"| {r['symbol']} | close the bought hedge leg | {when(r)} |")
