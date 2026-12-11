"""/opr summary (user, 2026-12-11): what the option-only price refresh changed, read-only.

  python scripts/opr_summary.py --broker zerodha|dhan

Prints, for one broker: when positions and live prices were pulled, open legs (short / long), open option P&L, alert counts by type, and which alerts are NEW or CLEARED compared with
the committed copy of covered_call_signals.json (git HEAD). Information only; reads that broker's own folder.
"""
import argparse
import json
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
FOLDER = {"zerodha": "zerodha-live", "dhan": "dhan-live"}


def stocks_of(d):
    s = d.get("stocks", {})
    return list(s.values()) if isinstance(s, dict) else s


def key(a):
    return (a.get("symbol"), a.get("type"), a.get("opt_type"), a.get("strike"), a.get("expiry"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--broker", required=True, choices=list(FOLDER))
    f = FOLDER[ap.parse_args().broker]
    cur = json.loads((REPO / f / "covered_call_signals.json").read_text())
    try:
        old = json.loads(subprocess.run(["git", "-C", str(REPO), "show", f"HEAD:{f}/covered_call_signals.json"], capture_output=True, text=True, check=True).stdout)
    except Exception:  # noqa: BLE001
        old = {}
    legs = [l for s in stocks_of(cur) for l in (s.get("legs") or [])]
    sh = [l for l in legs if l.get("side") == "SHORT"]
    pnl = sum(l.get("pnl_rs") or 0 for l in legs)
    print(f"OPR {f}: market data {cur.get('market_data_date')}, live prices {cur.get('live_prices_at')}, generated {cur.get('generated_at')}")
    print(f"open legs {len(legs)} (short {len(sh)}, long {len(legs) - len(sh)}), open option P&L Rs{pnl:,.0f}")
    ca, oa = cur.get("alerts", []), old.get("alerts", [])
    cnt = {}
    for a in ca:
        cnt[a["type"]] = cnt.get(a["type"], 0) + 1
    print("alerts now:", ", ".join(f"{k} {v}" for k, v in sorted(cnt.items(), key=lambda kv: -kv[1])) or "none")
    ck, ok = {key(a): a for a in ca}, {key(a): a for a in oa}
    new = [ck[k] for k in ck if k not in ok]
    gone = [ok[k] for k in ok if k not in ck]
    print(f"NEW since last commit ({len(new)}):")
    for a in new[:15]:
        print("  +", a.get("level"), a.get("type"), a.get("symbol"), a.get("opt_type") or "", a.get("strike") or "", "-", a.get("concern") or a.get("text") or "")
    print(f"CLEARED since last commit ({len(gone)}):")
    for a in gone[:15]:
        print("  -", a.get("type"), a.get("symbol"), a.get("opt_type") or "", a.get("strike") or "")


if __name__ == "__main__":
    main()
