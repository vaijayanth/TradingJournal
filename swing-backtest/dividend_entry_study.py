"""DI dividend entry-signal study (user, 2026-12-05: 'test').
Compares entry rules on the DI universe, 10 years of Yahoo bars with dividends.
Outcome per buy (forward 1y yield on cost, 3y total return, worst 12m drawdown, cut in next 12m), measured against the
stock's own monthly-buy baseline so stock selection is controlled. Information only: no rule is changed by this file."""
import json, sys, warnings
from pathlib import Path
import numpy as np, pandas as pd, yfinance as yf
warnings.filterwarnings('ignore')
ROOT = Path(__file__).resolve().parent.parent
U = json.loads((ROOT / 'icici-live/data/icici_universe.json').read_text())['symbols']
CFG = json.loads((ROOT / 'icici-live/data/di_config.json').read_text())
OVER = CFG.get('yahoo_overrides', {})
SKIP = {'GOLDBEES', 'NIFTYIETF'}          # ETFs, no dividends
OUT = ROOT / 'swing-backtest/results'; OUT.mkdir(exist_ok=True)

def load(s):
    t = OVER.get(s, s + '.NS')
    d = yf.Ticker(t).history(period='max', auto_adjust=False, actions=True)
    if d.empty: return None
    d.index = d.index.tz_localize(None).normalize()
    d = d[d.index >= '2015-01-01']
    return d if len(d) > 800 else None

def prep(d):
    c = d['Close']; div = d['Dividends'].fillna(0)
    ttm = div.rolling('365D').sum()
    ttm_prev = ttm.shift(252)                      # TTM a year earlier (approx 252 sessions)
    adj = d['Adj Close']
    out = pd.DataFrame({'c': c, 'adj': adj, 'dv': div, 'ttm': ttm, 'ttm_prev': ttm_prev})
    out['yld'] = out.ttm / out.c * 100
    # percentile of own yield over the trailing 5 years (needs 2 years)
    out['ypct'] = out.yld.rolling(1260, min_periods=504).apply(lambda x: (x[:-1] < x[-1]).mean() * 100, raw=True)
    out['low_raw'] = c <= c.rolling(252).min()      # current rule: new 252-session closing low, unadjusted
    out['low_adj'] = adj <= adj.rolling(252).min()  # ex-date drop removed
    out['month_first'] = out.index.to_series().groupby([out.index.year, out.index.month]).transform('min') == out.index
    return out

def outcomes(p, i):
    px = p.c.iloc[i]
    if i + 252 >= len(p): return None
    f1 = p.iloc[i + 1:i + 253]
    r = {'fy': f1.dv.sum() / px * 100, 'dd12': (f1.c.min() / px - 1) * 100,
         'cut': float(f1.dv.sum() < 0.7 * p.ttm.iloc[i]) if p.ttm.iloc[i] > 0 else np.nan}
    if i + 756 < len(p):
        f3 = p.iloc[i + 1:i + 757]
        r['tr3'] = ((f3.c.iloc[-1] + f3.dv.sum()) / px - 1) * 100
    return r

def pick(p, mask, cool=7):
    idx, last = [], -999
    for i in np.flatnonzero(mask.values):
        if i - last >= cool: idx.append(i); last = i
    return idx

def rules(p):
    safe = (p.ttm > 0) & (p.ttm >= 0.9 * p.ttm_prev.fillna(p.ttm)) & (p.yld < 12)
    yp = (p.ypct >= 80) & (p.yld >= 4)
    return {
        'A current: new 252d closing low (unadjusted)': p.low_raw,
        "A' same, ex-date drop removed (adjusted)": p.low_adj,
        'A + safety gate': p.low_raw & safe,
        'B yield in own top quintile, >= 4%': yp,
        'C B + safety gate': yp & safe,
        'D C + new adjusted low (both)': yp & safe & p.low_adj,
    }

rows = []; base_rows = []
for s in U:
    if s in SKIP: continue
    d = load(s)
    if d is None: print('skip', s); continue
    p = prep(d); print(s, len(p), p.index[0].date(), 'ttm', round(p.ttm.iloc[-1], 2))
    # baseline: first trading day of each month
    for i in pick(p, p.month_first, 20):
        o = outcomes(p, i)
        if o: base_rows.append({'stock': s, 'date': p.index[i], **o})
    for name, m in rules(p).items():
        m = m & p.ypct.notna() if name.startswith(('B', 'C', 'D')) else m & p.ttm.gt(0)
        for i in pick(p, m):
            o = outcomes(p, i)
            if o: rows.append({'rule': name, 'stock': s, 'date': p.index[i], **o})
R, B = pd.DataFrame(rows), pd.DataFrame(base_rows)
R.to_csv(OUT / 'dividend_entry_buys.csv', index=False); B.to_csv(OUT / 'dividend_entry_baseline.csv', index=False)
bm = B.groupby('stock')[['fy', 'tr3', 'dd12', 'cut']].mean()
print('\nBASELINE monthly buy: n', len(B), 'stocks', B.stock.nunique(), bm.mean().round(2).to_dict())
tab = []
for name, g in R.groupby('rule'):
    ex = g.join(bm, on='stock', rsuffix='_b')
    row = {'rule': name, 'buys': len(g), 'stocks': g.stock.nunique(), 'yrs': g.date.dt.year.nunique(),
           'fwd_yield%': g.fy.mean(), 'vs_base': (ex.fy - ex.fy_b).mean(),
           'tr3%': g.tr3.mean(), 'tr3_vs_base': (ex.tr3 - ex.tr3_b).mean(),
           'dd12%': g.dd12.mean(), 'dd_vs_base': (ex.dd12 - ex.dd12_b).mean(),
           'cut%': g.cut.mean() * 100, 'cut_vs_base': (ex.cut - ex.cut_b).mean() * 100}
    # one number per stock (stops one stock with many buys from dominating)
    ps = ex.groupby('stock').apply(lambda x: pd.Series({'d_tr3': (x.tr3 - x.tr3_b).mean(), 'd_fy': (x.fy - x.fy_b).mean()}))
    row['stocks_tr3_better'] = f"{int((ps.d_tr3 > 0).sum())}/{ps.d_tr3.notna().sum()}"
    row['stocks_yield_better'] = f"{int((ps.d_fy > 0).sum())}/{ps.d_fy.notna().sum()}"
    tab.append(row)
T = pd.DataFrame(tab).round(2); print(T.to_string(index=False)); T.to_csv(OUT / 'dividend_entry_summary.csv', index=False)
# ex-date timing on the baseline buys: pre-ex (next expected ex within 10 days) vs post-ex (within 10 days after)
print('\nWHEN in the dividend cycle (baseline monthly buys, 1y forward yield on cost / 3y total return):')
E = []
for s in B.stock.unique():
    d = prep(load(s)); ex = d.index[d['dv'] > 0]
    for _, r in B[B.stock == s].iterrows():
        prev = ex[ex <= r.date]; 
        if len(prev) == 0: continue
        dd = (r.date - prev[-1]).days; E.append({'cyc': 'after ex (0-10d)' if dd <= 10 else ('before next ex (<=10d)' if 355 <= dd % 365 + 0 or dd >= 355 else 'other'), **r.to_dict()})
E = pd.DataFrame(E); print(E.groupby('cyc')[['fy', 'tr3']].agg(['mean', 'count']).round(2).to_string())
E.to_csv(OUT / 'dividend_entry_cycle.csv', index=False)
