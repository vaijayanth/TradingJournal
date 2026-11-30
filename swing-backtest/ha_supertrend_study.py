"""Supertrend on normal candles vs on Heikin-Ashi candles as the option-structure driver (user question, 2026-11-30). Run: python swing-backtest/ha_supertrend_study.py
F&O universe, 6 years of Yahoo daily candles, bull put spread (1 sigma below, hedge 5% lower) on green and a call 1 sigma above on red, 30 days to expiry, held until the flip or 20 days, 0.15% cost,
Black-Scholes with 1.1x 20-day realised volatility (a proxy: no real IV or skew). Result in RESULTS.md. Information only.
"""
import json, math, warnings, sys
import numpy as np, yfinance as yf
warnings.filterwarnings("ignore")
sys.path.insert(0, "/home/user/TradingJournal/swing-backtest")
from indicators import compute_supertrend
uni = json.load(open("/home/user/TradingJournal/zerodha-live/data/fno_universe.json"))["symbols"]
N = lambda x: 0.5 * (1 + math.erf(x / math.sqrt(2)))
def bs(S, K, T, v, kind, r=0.07):
    if T <= 0: return max(S - K, 0) if kind == "c" else max(K - S, 0)
    d1 = (math.log(S / K) + (r + v * v / 2) * T) / (v * math.sqrt(T)); d2 = d1 - v * math.sqrt(T)
    return S * N(d1) - K * math.exp(-r * T) * N(d2) if kind == "c" else K * math.exp(-r * T) * N(-d2) - S * N(-d1)
data = yf.download([s + ".NS" for s in uni], period="6y", interval="1d", group_by="ticker", auto_adjust=False, threads=True, progress=False)
DTE, CAP, COST = 30, 20, 0.15
agg = {"normal": [], "heikin": []}; flips = {"normal": [], "heikin": []}; runs = {"normal": [], "heikin": []}
for s in uni:
    try: d = data[s + ".NS"].dropna()
    except Exception: continue
    if len(d) < 400: continue
    o, h, l, c = [d[k].values.astype(float) for k in ("Open", "High", "Low", "Close")]
    hc = (o + h + l + c) / 4; ho = np.empty(len(c)); ho[0] = (o[0] + c[0]) / 2
    for i in range(1, len(c)): ho[i] = (ho[i-1] + hc[i-1]) / 2
    hh = np.maximum.reduce([h, ho, hc]); hl = np.minimum.reduce([l, ho, hc])
    ret = np.diff(np.log(c), prepend=np.log(c[0])); yrs = len(c) / 252
    for name, (H, L, C) in (("normal", (h, l, c)), ("heikin", (hh, hl, hc))):
        dirs, _, _ = compute_supertrend(list(H), list(L), list(C), 10, 3.0)
        st = np.array([1 if x == "up" else -1 for x in dirs])
        fl = [i for i in range(12, len(st)) if st[i] != st[i-1]]
        flips[name].append(len(fl) / yrs)
        bounds = fl + [len(st) - 1]
        for a, b in zip(bounds[:-1], bounds[1:]):
            runs[name].append(b - a)
            if a + 1 >= len(c) - 1: continue
            e = min(b, a + CAP)
            if e <= a: continue
            vol = ret[max(0, a-19):a+1].std() * math.sqrt(252) * 1.1
            if vol <= 0.05: continue
            T0 = DTE / 365; Te = (DTE - (e - a)) / 365; S0 = c[a]; sg = vol * math.sqrt(T0)
            if st[a] == 1:        # green: bull put spread, short 1 sigma below, hedge 5% lower
                K1 = S0 * (1 - sg); K2 = K1 * 0.95
                prem = bs(S0, K1, T0, vol, "p") - bs(S0, K2, T0, vol, "p"); cost = bs(c[e], K1, Te, vol, "p") - bs(c[e], K2, Te, vol, "p")
                touched = l[a+1:e+1].min() < K1 if e > a else False
            else:                 # red: sell a call 1 sigma above
                K = S0 * (1 + sg); prem = bs(S0, K, T0, vol, "c"); cost = bs(c[e], K, Te, vol, "c")
                touched = h[a+1:e+1].max() > K if e > a else False
            agg[name].append(((prem - cost) / S0 * 100 - COST, st[a], touched, e - a))
for n in ("normal", "heikin"):
    a = np.array(agg[n], dtype=float)
    print(f"{n:7} flips/yr/stock {np.mean(flips[n]):4.1f} | median run {int(np.median(runs[n]))}d | structures {len(a):6d} | avg P&L {a[:,0].mean():+.3f}% of price (after {COST}% cost) | win {np.mean(a[:,0]>0)*100:.0f}% | strike touched {a[:,2].mean()*100:.0f}% | per year per stock {a[:,0].sum()/len(flips[n])/6:+.2f}%")
    for col, lab in ((1, "green (put spread)"), (-1, "red (call)")):
        x = a[a[:,1] == col]; print(f"        {lab:19} n={len(x):5d} avg {x[:,0].mean():+.3f}% win {np.mean(x[:,0]>0)*100:.0f}% touched {x[:,2].mean()*100:.0f}% avg hold {x[:,3].mean():.1f}d")
