"""AZ sector-cap study (user, 2026-12-06: 'run the AZ sector-cap backtest').
Live AZ rules (flip-window 0, Rs30L, ladder every 50 trades, 6% idle cash) with and without a cap on one sector's share of invested cost.
A new entry is skipped when its sector would exceed the cap after it (only once 10+ positions are open). Run:
  python -I swing-backtest/sector_cap_study.py --data <checkpoints dir>   -> swing-backtest/results/sector_cap_az.csv
Uses the Yahoo-style sector map zerodha-live/data/equity_sectors.json (today's sectors, applied to all years)."""
import argparse, json, sys
from pathlib import Path
import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
import swing_backtest as sb
ROOT = Path(__file__).resolve().parent.parent
ap = argparse.ArgumentParser(); ap.add_argument("--data", required=True); a = ap.parse_args()
d = Path(a.data); man = pd.read_csv(d / "manifest.csv"); valid = man[man["status"] == "VALIDATED"]["symbol"].tolist()
uni = json.loads((ROOT / "zerodha-live/data/fno_universe.json").read_text())["symbols"]
ex = set(json.loads((ROOT / "zerodha-live/data/excluded_symbols.json").read_text())["symbols"])
want = {s + ".NS" for s in uni if s not in ex}; symbols = [s for s in valid if s in want]
secmap = json.loads((ROOT / "zerodha-live/data/equity_sectors.json").read_text())
sectors = {s: secmap.get(s.replace(".NS", "")) for s in symbols}
rows = []
for cap in (None, 0.40, 0.30, 0.25, 0.20):
    res = sb.run("az", d, symbols, pd.Timestamp("2016-11-07"), 0.001, cash_rate=0.06, flip_window=0, capital=3000000, every=50, sector_cap=cap, sectors=sectors)
    out, cv, tr = sb.summarise(res, f"cap={cap}")
    c, dd = out["cagr%"], out["max_dd%"]
    rows.append({"sector_cap": cap or "none", "cagr%": c, "max_dd%": dd, "calmar": round(c / -dd, 2), "pf": out["pf"], "win%": out["win%"], "closed": out["closed"], "skipped_sector": res["missed"].get("sector", 0)})
    print(rows[-1], flush=True)
pd.DataFrame(rows).to_csv(ROOT / "swing-backtest/results/sector_cap_az.csv", index=False)
