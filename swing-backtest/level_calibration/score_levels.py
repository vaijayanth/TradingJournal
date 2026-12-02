"""Calibration harness for support / resistance definitions against the user's hand-drawn lines (labels.json).
For every labelled chart it computes, from Yahoo daily bars up to the chart date, the levels each method proposes and reports whether the user's line is matched (within 0.6%).
Methods: M1 immediate HA flip pivots (the engines' ha_res / ha_sup); M2 major swing (engines' ha_maj_res / ha_maj_sup, prominence >= 4 ATR); M3 tight-band repeated-touch zones (+-0.35% band, 2+ visits, unbroken),
reported as 'in the zone list' (the user's line is within 0.6% of ANY of the six nearest zones per side) and as 'nearest' (the nearest zone beyond the immediate level). Add charts to labels.json and rerun.
Run: python swing-backtest/level_calibration/score_levels.py"""
import json
import sys
import warnings
from pathlib import Path

import numpy as np
import yfinance as yf

warnings.filterwarnings("ignore")
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "zerodha-live" / "scripts"))
import compute_covered_call as cc  # noqa: E402  (AZ engine copy: _flip_pivots, _major_levels)

BAND, GAP, TOL = 0.0035, 2, 0.006


def zones(arr, top, cl, a0):
    n, seen = len(arr), []
    for i in range(a0, n):
        c = arr[i]
        idx = [j for j in range(a0, n) if abs(arr[j] - c) <= BAND * c]
        groups, cur = [], []
        for j in idx:
            if cur and j - cur[-1] > GAP:
                groups.append(cur); cur = []
            cur.append(j)
        if cur:
            groups.append(cur)
        peaks = sorted((max if top else min)(arr[j] for j in g) for g in groups)
        m = len(peaks); med = peaks[m // 2] if m % 2 else (peaks[m // 2 - 1] + peaks[m // 2]) / 2
        last = groups[-1][-1]
        broken = (max(cl[last + 1:], default=-1e18) > med * (1 + BAND * 1.5)) if top else (min(cl[last + 1:], default=1e18) < med * (1 - BAND * 1.5))
        if len(groups) >= 2 and not broken:
            seen.append((round(float(med), 2), len(groups)))
    out = []
    for z in sorted(set(seen)):
        out = [o for o in out if abs(z[0] - o[0]) > BAND * z[0]] + [z] if all(abs(z[0] - o[0]) > BAND * z[0] or z[1] > o[1] for o in out) else out
    return out


def main():
    labels = json.load(open(HERE / "labels.json"))["charts"]
    tot = {"M1": 0, "M2": 0, "M3list": 0, "M3near": 0, "n": 0}
    for ch in labels:
        s = ch["symbol"]
        x = yf.download(s + ".NS", period="1y", interval="1d", auto_adjust=False, progress=False)
        x.columns = x.columns.get_level_values(0)
        x = x[x.index <= ch["asof"] + " 23:59"]
        op, hi, lo, cl = (x[k].astype(float).values for k in ("Open", "High", "Low", "Close")); n = len(cl); px = cl[-1]
        hc = (op + hi + lo + cl) / 4; ho = np.empty(n); ho[0] = (op[0] + cl[0]) / 2
        for i in range(1, n):
            ho[i] = (ho[i - 1] + hc[i - 1]) / 2
        col = ["green" if hc[i] > ho[i] else "red" for i in range(n)]
        imm = cc._flip_pivots(hi.tolist(), lo.tolist(), hc.tolist(), ho.tolist(), col, x.index)
        maj = cc._major_levels(hi.tolist(), lo.tolist(), cl.tolist(), x.index)
        zr = [z for z in zones(hi, True, cl, max(0, n - 252)) if z[0] >= px]
        zs = [z for z in zones(lo, False, cl, max(0, n - 252)) if z[0] <= px]
        zr6, zs6 = sorted(zr)[:6], sorted(zs, reverse=True)[:6]
        print(f"\n{s} close {px:.2f} (chart {ch['asof']}, {ch.get('note', '')})  M1 imm res/sup {imm[0]}/{imm[2]}  M2 major res/sup {maj[0]}/{maj[2]}  M3 res zones {zr6[:3]}  sup zones {zs6[:3]}")
        for ln in ch["lines"]:
            p, side = ln["price"], ln["side"]
            m1 = imm[0] if side == "res" else imm[2]; m2 = maj[0] if side == "res" else maj[2]
            z6 = zr6 if side == "res" else zs6
            hit = lambda v: v is not None and abs(v - p) / p <= TOL
            h1, h2 = hit(m1), hit(m2)
            h3l = any(abs(z[0] - p) / p <= TOL for z in z6)
            nearest_beyond = None
            if z6:
                beyond = [z for z in z6 if (m1 is None or (z[0] > m1 if side == "res" else z[0] < m1))] or z6
                nearest_beyond = (min(beyond) if side == "res" else max(beyond))[0]
            h3n = hit(nearest_beyond)
            print(f"   line {p} ({side}, {ln['kind']}): M1 {'HIT' if h1 else 'miss'} {m1} | M2 {'HIT' if h2 else 'miss'} {m2} | M3 in list {'HIT' if h3l else 'miss'} | M3 nearest-beyond {'HIT' if h3n else 'miss'} {nearest_beyond}")
            tot["n"] += 1; tot["M1"] += h1; tot["M2"] += h2; tot["M3list"] += h3l; tot["M3near"] += h3n
    print("\nMatches of", tot["n"], "lines (within 0.6%):", {k: v for k, v in tot.items() if k != "n"})


if __name__ == "__main__":
    main()
