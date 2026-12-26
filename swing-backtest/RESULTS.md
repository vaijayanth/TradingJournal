# Swing strategy backtests - last 10 years (2016-11-07 to 2026-11-09)

Engine: `swing_backtest.py` (daily closes, next-open fills, Supertrend(10,3), cash-limited, equity = cash + holdings). Data: the backtester's `checkpoints/raw` history (starts 2016-11-07). Costs: Indian delivery charges + 0.1% slippage per fill. Run: `python -I swing-backtest/swing_backtest.py --data <checkpoints dir> --strategy az|dhan --start 2016-11-07 --out swing-backtest/results/<name>`.

| | ND (Dhan, dh252) | AZ (Zerodha, Nifty F&O) |
|---|---|---|
| Universe | 1,480 stocks | 214 stocks |
| Start capital | Rs20,00,000 | Rs30,00,000 |
| Entry | close above the 252-session closing high + Supertrend green | Supertrend turned green within 3 sessions, freshest flip day only |
| Size | Rs1,000 + Rs1,000 per 100 closed trades (uncapped) | Rs20,000 + Rs5,000 per 100 trades (uncapped) |
| Final equity | Rs2.04 Cr | Rs1.68 Cr |
| CAGR | 26.1% (29.4% after the 1-year warm-up) | 18.8% |
| Max drawdown | -17.8% | -23.8% (both bottomed 2022-06-20) |
| Closed trades / win rate | 7,602 / 41.4% | 3,572 / 40.3% |
| Avg win / avg loss | +33.1% / -9.0% | +21.3% / -6.8% |
| Profit factor | 2.01 | 1.72 |
| Avg hold winners / losers | 103 d / 39 d | 107 d / 36 d |
| Fees paid | Rs8.1 L | Rs9.6 L |

Caveats: survivorship bias (today's listings and today's F&O list), dividend-adjusted prices, no liquidity limits, no tax, uncapped sizing compounds the result, the AZ sizing cap is an assumption (none stated), and ND's first year has no signals (needs 252 sessions of history).

## With idle cash in a liquid ETF (LIQUIDBEES), user request 2026-11-09
Idle cash accrues daily at a flat annual yield (`--cash-rate`). LIQUIDBEES pays its return as dividends (price stays Rs1,000), so Yahoo has no usable return series; LIQUIDCASE's price-only return was about 5.5% a year in 2025-26, so 5%, 6% and 7% are shown. No charges on the ETF are modelled.

| Yield on idle cash | ND CAGR / max DD / final | AZ CAGR / max DD / final |
|---|---|---|
| 0% (base above) | 26.1% / -17.8% / Rs2.04 Cr | 18.8% / -23.8% / Rs1.68 Cr |
| 5% | 27.7% / -15.9% / Rs2.30 Cr | 19.6% / -22.9% / Rs1.79 Cr |
| **6%** | **28.1% / -15.5% / Rs2.37 Cr** | **19.6% / -22.8% / Rs1.80 Cr** |
| 7% | 28.4% / -15.2% / Rs2.43 Cr | 19.9% / -22.5% / Rs1.85 Cr |

## Position-size cap test (idle cash at 6%, user request 2026-11-09)
`--tier-cap` stops the per-position size growing at a maximum. Uncapped = the 6% row above.

| Cap per new position | ND CAGR / max DD / win rate / profit factor / final | AZ CAGR / max DD / win rate / profit factor / final |
|---|---|---|
| None (uncapped) | 28.1% / -15.5% / 41.4% / 2.01 / Rs2.37 Cr | 19.6% / -22.8% / 40.3% / 1.72 / Rs1.80 Cr |
| Rs1,00,000 | not run | 19.1% / -22.4% / 40.1% / 1.76 / Rs1.72 Cr |
| Rs50,000 | 27.8% / -15.5% / 41.2% / 2.11 / Rs2.32 Cr | 18.6% / -17.2% / 42.0% / 2.03 / Rs1.65 Cr |
| Rs25,000 | 26.4% / -13.1% / 42.0% / 2.42 / Rs2.08 Cr | not run |
| Rs10,000 | 20.9% / -11.8% / 42.7% / 2.63 / Rs1.34 Cr | not run |

## AZ entry window test (2026-11-18, user request)
`--flip-window N` = sessions since the green flip (freshest flip day only, ₹30L, ₹20k + ₹5k/100 trades uncapped, slippage 0.1%, 2016-11-07 to 2026-11-17, 214 stocks). Files: `results/az_win<N>_*`.

| Window | CAGR | Max DD | Closed | Win % | Avg win / loss | PF | Final equity | Missed entries (no cash) |
|---|---|---|---|---|---|---|---|---|
| 0 (flipped today, live rule) | 19.19% | -22.99% | 3,556 | 41.1 | +21.3 / -6.9 | 1.76 | Rs1.74 Cr | 2,465 |
| 1 | 18.92% | -24.23% | 3,528 | 40.7 | +21.4 / -6.9 | 1.75 | Rs1.70 Cr | 2,768 |
| 3 (earlier published setup) | 18.71% | -23.92% | 3,563 | 40.3 | +21.3 / -6.8 | 1.72 | Rs1.67 Cr | 2,938 |
| 5 | 18.87% | -24.53% | 3,618 | 40.2 | +21.3 / -6.8 | 1.71 | Rs1.70 Cr | 3,009 |

Reading: the spread is under 0.5 CAGR points, i.e. noise; flip-today is marginally best on CAGR, drawdown and profit factor, so the stricter rule costs nothing. Because only the freshest flip day is ordered, a wider window rarely adds trades. Same caveats as above (survivorship, dividend-adjusted prices, uncapped sizing).

## AZ capital-linked sizing test (2026-11-18, user request)
Flip window 0, 2016-11-07 to 2026-11-17, 214 stocks, idle cash earns 0%, slippage 0.1%. `--size-pct P --size-base realised|equity`: every new position = P% of (start capital + realised P&L) or of total equity (cash + holdings at the last close), replacing the trade-count ladder. Files: `results/az_size_*`.

| Start capital | Sizing | CAGR | Max DD | Closed | Win % | PF | Final | Missed (no cash) | Max pos |
|---|---|---|---|---|---|---|---|---|---|
| Rs30L | ladder (Rs20k + Rs5k/100) | 19.19% | -22.99% | 3,556 | 41.1 | 1.76 | Rs1.74 Cr | 2,465 | 134 |
| Rs30L | 0.5% realised | 12.61% | -16.28% | 5,919 | 41.5 | 1.83 | Rs0.99 Cr | 0 | 192 |
| Rs30L | 0.67% realised | 14.97% | -19.46% | 5,588 | 41.2 | 1.74 | Rs1.21 Cr | 369 | 157 |
| Rs30L | 1.0% realised | 18.81% | -20.96% | 4,210 | 42.0 | 1.80 | Rs1.69 Cr | 1,796 | 108 |
| Rs30L | 0.67% equity | 15.54% | -19.93% | 5,425 | 41.1 | 1.74 | Rs1.28 Cr | 532 | 147 |
| Rs1 Cr | ladder (Rs20k + Rs5k/100) | 14.92% | -19.07% | 5,322 | 40.5 | 1.77 | Rs4.03 Cr | 649 | 164 |
| Rs1 Cr | 0.5% realised | 12.84% | -16.30% | 5,919 | 41.7 | 1.84 | Rs3.36 Cr | 0 | 192 |
| Rs1 Cr | 0.67% realised | 15.04% | -19.42% | 5,569 | 41.2 | 1.74 | Rs4.08 Cr | 390 | 155 |
| Rs1 Cr | 1.0% realised | 18.53% | -21.11% | 4,187 | 41.8 | 1.77 | Rs5.50 Cr | 1,820 | 108 |
| Rs1 Cr | 0.67% equity | 15.76% | -19.88% | 5,400 | 41.3 | 1.75 | Rs4.34 Cr | 559 | 145 |

Reading: the ladder is capital-specific (Rs20k is 0.67% of Rs30L but 0.2% of Rs1 Cr, so the Rs1 Cr ladder run under-deploys: 14.9% vs 19.2%). A percentage rule gives near-identical results at both capitals (1.0%: 18.8% vs 18.5%). Low percentages leave cash idle (0% yield here), so CAGR falls as deployment falls; 1.0% matches the ladder's return (-0.4 pt at Rs30L) with a shallower drawdown (-21.0% vs -23.0%) and a higher profit factor. Equity base vs realised base: same within noise. Not yet tested: idle cash at 6%, and 1.25-1.5%.

### Same test with 6% on idle cash (liquid-fund yield), flip window 0
Files: `results/az_size6_*`. Percentages are of (start capital + realised P&L).

| Start capital | Sizing | CAGR | Max DD | Closed | Win % | PF | Final | Missed (no cash) | Max pos |
|---|---|---|---|---|---|---|---|---|---|
| Rs30L | ladder | 20.21% | -21.32% | 3,656 | 41.2 | 1.75 | Rs1.90 Cr | 2,360 | 136 |
| Rs30L | 0.67% | 16.77% | -17.51% | 5,751 | 41.4 | 1.75 | Rs1.42 Cr | 189 | 170 |
| Rs30L | 1.0% | 19.87% | -19.42% | 4,363 | 42.0 | 1.78 | Rs1.85 Cr | 1,637 | 113 |
| Rs30L | 1.25% | 20.40% | -21.94% | 3,597 | 42.0 | 1.75 | Rs1.93 Cr | 2,425 | 91 |
| Rs30L | 1.5% | 20.79% | -22.66% | 3,083 | 41.7 | 1.75 | Rs1.99 Cr | 2,953 | 76 |
| Rs1 Cr | ladder | 17.37% | -16.71% | 5,526 | 40.9 | 1.83 | Rs4.98 Cr | 419 | 170 |
| Rs1 Cr | 0.67% | 16.75% | -17.64% | 5,736 | 41.5 | 1.74 | Rs4.72 Cr | 206 | 168 |
| Rs1 Cr | 1.0% | 20.25% | -19.62% | 4,333 | 42.1 | 1.79 | Rs6.35 Cr | 1,667 | 112 |
| Rs1 Cr | 1.25% | 20.44% | -21.12% | 3,591 | 42.0 | 1.76 | Rs6.45 Cr | 2,431 | 90 |
| Rs1 Cr | 1.5% | 20.64% | -22.90% | 3,072 | 41.7 | 1.75 | Rs6.56 Cr | 2,965 | 75 |

Reading: with idle cash earning 6%, CAGR rises with the percentage (16.8% at 0.67% to 20.8% at 1.5%) and so does the drawdown (-17.5% to -22.7%): a smooth return/risk trade-off, not a free lunch. 1.0% gives about the ladder's CAGR (19.9% vs 20.2% at Rs30L) with a shallower drawdown (-19.4% vs -21.3%). The percentage rule is scale-free (1.0%: 19.9% at Rs30L, 20.3% at Rs1 Cr) while the ladder is not (20.2% vs 17.4%).

### Rs1 Cr start with a Rs50,000 ladder base (user request 2026-11-18)
Flip window 0, Rs1 Cr start, 6% idle cash, ladder `--base 50000 --step S` (S per 100 trades opened). Files: `results/az_1cr_*`.

| Sizing at Rs1 Cr | CAGR | Max DD | Closed | Win % | PF | Final | Missed (no cash) | Max pos |
|---|---|---|---|---|---|---|---|---|
| Ladder Rs20k + Rs5k (old base, reference) | 17.37% | -16.71% | 5,526 | 40.9 | 1.83 | Rs4.98 Cr | 419 | 170 |
| Ladder Rs50k + Rs5k | 18.35% | -17.19% | 5,322 | 41.1 | 1.84 | Rs5.41 Cr | 620 | 171 |
| Ladder Rs50k + Rs10k | 19.20% | -18.85% | 4,413 | 41.1 | 1.77 | Rs5.82 Cr | 1,580 | 137 |
| Ladder Rs50k + Rs12.5k (old ladder scaled 2.5x) | 19.82% | -19.42% | 4,138 | 41.3 | 1.77 | Rs6.13 Cr | 1,865 | 137 |
| 0.5% of base (realised) | 14.80% | -12.80% | 5,919 | 41.7 | 1.84 | Rs3.99 Cr | 0 | 192 |
| 1.0% of base (realised, reference) | 20.25% | -19.62% | 4,333 | 42.1 | 1.79 | Rs6.35 Cr | 1,667 | 112 |

Reading: a Rs50k start fixes the under-deployment of the Rs20k ladder at Rs1 Cr (+1.0 pt CAGR for +0.5 pt drawdown with the same Rs5k step). All the variants lie on one return/risk line (CAGR / |max DD| about 1.0-1.1): the step size, not the start size, sets where on the line you sit.

### Rs20,000 base with a Rs10,000 step (user request 2026-11-18)
Flip window 0, 6% idle cash, 2016-11-07 to 2026-11-17. Files: `results/az_ladder_*_b20k_s10k_*`.

| Start capital | Ladder | CAGR | Max DD | Closed | Win % | PF | Final | Missed (no cash) | Max pos |
|---|---|---|---|---|---|---|---|---|---|
| Rs30L | Rs20k + Rs5k (current) | 20.21% | -21.32% | 3,656 | 41.2 | 1.75 | Rs1.90 Cr | 2,360 | 136 |
| Rs30L | Rs20k + Rs10k | 20.91% | -22.48% | 2,761 | 41.7 | 1.76 | Rs2.01 Cr | 3,279 | 129 |
| Rs1 Cr | Rs20k + Rs5k | 17.37% | -16.71% | 5,526 | 40.9 | 1.83 | Rs4.98 Cr | 419 | 170 |
| Rs1 Cr | Rs20k + Rs10k | 18.24% | -18.88% | 4,497 | 40.6 | 1.75 | Rs5.36 Cr | 1,500 | 146 |

Reading: doubling the step adds about 0.7-0.9 pt CAGR and 1.2-2.2 pt drawdown, the same return/risk line as the other variants.

## ND (Dhan dh252) sizing test (2026-11-18, user request)
Strategy: close above the 252-session closing high + Supertrend green, whole-position Supertrend-red exit, add-on at -6%; universe = every validated symbol (1,495) or the live ND universe (`--live-universe`: 1,483, ETFs and InvITs removed). 2016-11-07 to 2026-11-17, 6% idle cash, 0.1% slippage. Ladder = Rs1,000 + Rs1,000 per 100 closed trades, uncapped (the live position-size-doubling milestone is NOT modelled). `--size-pct` = each new position is that % of (start capital + realised P&L). Files: `results/nd_*`.

| Start capital | Sizing | CAGR | Max DD | Closed | Win % | Avg win / loss | PF | Final | Missed (no cash) | Max pos |
|---|---|---|---|---|---|---|---|---|---|---|
| Rs20L | ladder, all symbols | 28.08% | -15.46% | 7,927 | 41.4 | +33.0 / -9.0 | 2.02 | Rs2.39 Cr | 21,253 | 469 |
| Rs20L | ladder, live universe | 28.01% | -15.42% | 7,898 | 41.3 | +33.1 / -9.0 | 2.01 | Rs2.38 Cr | 20,957 | 469 |
| Rs20L | 0.1% | 11.63% | -5.40% | 9,986 | 42.2 | +35.4 / -8.4 | 2.11 | Rs0.60 Cr | 0 | 650 |
| Rs20L | 0.25% | 19.82% | -11.69% | 9,518 | 43.0 | +34.8 / -8.9 | 2.05 | Rs1.23 Cr | 3,998 | 504 |
| Rs20L | 0.5% | 26.20% | -19.46% | 7,140 | 42.6 | +35.5 / -9.1 | 1.85 | Rs2.06 Cr | 26,029 | 288 |
| Rs20L | 1.0% | 31.58% | -22.48% | 4,350 | 42.7 | +36.5 / -9.2 | 1.81 | Rs3.13 Cr | 51,218 | 162 |
| Rs1 Cr | ladder (live universe) | 18.28% | -10.04% | 9,903 | 42.8 | +34.8 / -8.8 | 2.19 | Rs5.38 Cr | 655 | 650 |
| Rs1 Cr | 0.1% | 12.10% | -4.97% | 9,986 | 43.0 | +34.6 / -8.9 | 2.32 | Rs3.14 Cr | 0 | 650 |
| Rs1 Cr | 0.25% | 20.28% | -11.50% | 9,518 | 43.2 | +34.7 / -8.9 | 2.07 | Rs6.37 Cr | 4,001 | 505 |
| Rs1 Cr | 0.5% | 26.18% | -19.36% | 7,113 | 42.5 | +35.4 / -9.2 | 1.84 | Rs10.29 Cr | 26,429 | 286 |
| Rs1 Cr | 1.0% | 31.84% | -22.41% | 4,314 | 43.0 | +36.3 / -9.3 | 1.84 | Rs15.98 Cr | 51,421 | 162 |

Reading: at Rs20L the Rs1,000 ladder (28.0% / -15.4%, return per drawdown 1.8) sits on a better frontier than any fixed percentage (1.0%: 31.6% / -22.5%, 1.4; 0.25%: 19.8% / -11.7%, 1.7) because it starts at 0.05% of capital and ramps with experience. The ladder is capital-specific: at Rs1 Cr it under-deploys (18.3%). Percentage rules are scale-free (1.0%: 31.6% at Rs20L, 31.8% at Rs1 Cr). Up to 469-650 simultaneous positions: far above the live book (about 50), so liquidity and execution limits would bind in practice.

### ND doubling ladder: size doubles every 100 trades (user request 2026-11-18)
`--double` = base x 2^(closed trades / 100) (Rs1,000, 2,000, 4,000 ... Rs1,00,000 after 7 doublings = 700 trades); `--tier-cap` limits it. Live ND universe, 6% idle cash, 2016-11-07 to 2026-11-17. Files: `results/nd_*_dbl_*`.

| Start capital | Sizing | CAGR | Max DD | Closed | Win % | PF | Final | Missed (no cash) |
|---|---|---|---|---|---|---|---|---|
| Rs20L | ladder Rs1k + Rs1k (live, ref) | 28.01% | -15.42% | 7,898 | 41.3 | 2.01 | Rs2.38 Cr | 20,957 |
| Rs20L | double, cap Rs5k | 15.84% | -6.71% | 9,953 | 42.4 | 2.54 | Rs0.87 Cr | 132 |
| Rs20L | double, cap Rs10k | 20.77% | -12.04% | 9,564 | 42.5 | 2.60 | Rs1.33 Cr | 3,874 |
| Rs20L | double, cap Rs25k | 27.55% | -20.29% | 8,528 | 42.2 | 2.48 | Rs2.29 Cr | 13,813 |
| Rs20L | double, cap Rs50k | 31.56% | -26.10% | 7,321 | 40.8 | 2.23 | Rs3.13 Cr | 26,377 |
| Rs20L | double, cap Rs1L | 37.19% | -27.92% | 6,293 | 40.2 | 2.14 | Rs4.76 Cr | 36,447 |
| Rs20L | double, no cap | 23.54% | -35.52% | 1,176 | 36.4 | 1.53 | Rs1.67 Cr | 83,052 |
| Rs1 Cr | ladder Rs1k + Rs1k (ref) | 18.28% | -10.04% | 9,903 | 42.8 | 2.19 | Rs5.38 Cr | 655 |
| Rs1 Cr | double, cap Rs10k | 11.03% | -3.61% | 9,986 | 42.7 | 2.65 | Rs2.86 Cr | 0 |
| Rs1 Cr | double, cap Rs25k | 16.19% | -6.51% | 9,984 | 42.8 | 2.72 | Rs4.50 Cr | 14 |
| Rs1 Cr | double, cap Rs50k | 21.10% | -11.56% | 9,581 | 42.7 | 2.70 | Rs6.82 Cr | 3,663 |
| Rs1 Cr | double, cap Rs1L | 25.90% | -16.39% | 8,862 | 42.2 | 2.54 | Rs10.07 Cr | 10,709 |
| Rs1 Cr | double, no cap | 23.97% | -33.64% | 1,415 | 35.7 | 1.56 | Rs8.62 Cr | 81,207 |

Reading: uncapped doubling fails (about 1,200-1,400 closed trades in 10 years, win rate 36%, drawdown -34 to -36%): after about 1,000 trades one position is more than the whole account, so cash runs out and almost every entry is missed. With a cap it is a return/risk trade-off on a line slightly below the linear ladder at Rs20L (return per drawdown 1.4 for the doubling with cap Rs25k-1L vs 1.8 for the ladder), but with higher profit factors (2.1-2.6).

### Dhan entry on the AZ (Nifty F&O) universe (user request 2026-11-18)
`--strategy dhan --fno-universe`: close above the 252-session closing high + Supertrend green, whole-position Supertrend-red exit, add-on at -6%, on the 214 current Nifty F&O stocks (BSE, BEL, RECLTD excluded). 2016-11-07 to 2026-11-17, 6% idle cash. Files: `results/fno_*`. AZ rows are the flip-today strategy (window 0) from the sizing tests, for comparison.

| Strategy / sizing | Start | CAGR | Max DD | Closed | Win % | Avg win / loss | PF | Final | Missed | Max pos |
|---|---|---|---|---|---|---|---|---|---|---|
| Dhan entry, ladder Rs1k + Rs1k | Rs20L | 8.96% | -4.48% | 2,267 | 41.7 | +23.2 / -6.4 | 2.13 | Rs0.47 Cr | 0 | 151 |
| Dhan entry, ladder Rs1k + Rs1k | Rs30L | 8.05% | -3.26% | 2,267 | 41.7 | +23.2 / -6.4 | 2.13 | Rs0.65 Cr | 0 | 151 |
| Dhan entry, ladder Rs20k + Rs5k | Rs30L | 15.56% | -12.75% | 2,155 | 42.6 | +22.6 / -6.7 | 2.22 | Rs1.28 Cr | 1,138 | 107 |
| Dhan entry, 0.25% of capital | Rs30L | 7.74% | -1.96% | 2,267 | 42.2 | +23.0 / -6.5 | 2.18 | Rs0.63 Cr | 0 | 151 |
| Dhan entry, 0.5% | Rs30L | 9.67% | -4.20% | 2,267 | 42.4 | +22.8 / -6.6 | 2.20 | Rs0.76 Cr | 0 | 151 |
| Dhan entry, 1.0% | Rs30L | 13.32% | -10.08% | 2,256 | 42.6 | +22.7 / -6.7 | 2.10 | Rs1.05 Cr | 138 | 123 |
| AZ flip-today, ladder Rs20k + Rs5k (ref) | Rs30L | 20.21% | -21.32% | 3,656 | 41.2 | +21.0 / -6.8 | 1.75 | Rs1.90 Cr | 2,360 | 136 |
| AZ flip-today, 1.0% (ref) | Rs30L | 19.87% | -19.42% | 4,363 | 42.0 | +22.1 / -6.8 | 1.78 | Rs1.85 Cr | 1,637 | 113 |

Reading: on the 214-stock F&O universe the 252-day-high entry produces far fewer trades (2,267 vs 3,556-4,363 in 10 years), so the Rs1,000 ladder barely deploys capital (CAGR 8-9%, drawdown -3 to -4%, no missed entries). At equal sizing (Rs20k + Rs5k) it earns 15.6% with a shallower drawdown (-12.8% vs -21.3%) and higher PF (2.22 vs 1.75) than the AZ flip-today entry, but less return. The Dhan entry's big average win (+33%) comes from the small/mid-cap names of the full 1,483-stock universe; on F&O stocks it is +23%.

### Dhan entry on the F&O universe: sizing up to 3% (user request 2026-11-18)
Same setup as the table above (Rs30L, 6% idle cash, each position = that % of start capital + realised P&L). Files: `results/fno_30L_d_p*`.

| Sizing | CAGR | Max DD | Return / DD | Closed | Win % | PF | Final | Missed | Max pos |
|---|---|---|---|---|---|---|---|---|---|
| 0.5% | 9.67% | -4.20% | 2.30 | 2,267 | 42.4 | 2.20 | Rs0.76 Cr | 0 | 151 |
| 1.0% | 13.32% | -10.08% | 1.32 | 2,256 | 42.6 | 2.10 | Rs1.05 Cr | 138 | 123 |
| 1.5% | 16.25% | -15.98% | 1.02 | 2,001 | 42.8 | 2.09 | Rs1.36 Cr | 2,374 | 84 |
| 2.0% | 18.29% | -19.48% | 0.94 | 1,765 | 42.7 | 2.05 | Rs1.62 Cr | 4,812 | 63 |
| 2.5% | 19.39% | -22.63% | 0.86 | 1,558 | 43.2 | 2.01 | Rs1.77 Cr | 6,900 | 50 |
| 3.0% | 20.78% | -23.15% | 0.90 | 1,341 | 44.1 | 2.09 | Rs1.99 Cr | 8,882 | 41 |
| Ladder Rs20k + Rs5k | 15.56% | -12.75% | 1.22 | 2,155 | 42.6 | 2.22 | Rs1.28 Cr | 1,138 | 107 |
| AZ flip-today, ladder Rs20k + Rs5k (ref) | 20.21% | -21.32% | 0.95 | 3,656 | 41.2 | 1.75 | Rs1.90 Cr | 2,360 | 136 |

Reading: sized up, the Dhan entry on F&O stocks reaches AZ-like returns only at 3% (20.8% vs 20.2%) with a similar drawdown (-23.2% vs -21.3%), so its return per drawdown (0.90) falls to the AZ level (0.95); its edge is lower risk at low sizing, not more return. Cash becomes the limit: at 3% it holds at most 41 positions and misses 8,882 entries.

### ND at Rs1 Cr: scaled ladder base (user request 2026-11-18)
Live ND universe, 6% idle cash, 2016-11-07 to 2026-11-17. Files: `results/nd_1Cr_b*`.

| Start capital | Ladder | CAGR | Max DD | Return / DD | Closed | Win % | PF | Final | Missed | Max pos |
|---|---|---|---|---|---|---|---|---|---|---|
| Rs20L | Rs1k + Rs1k (live) | 28.01% | -15.42% | 1.82 | 7,898 | 41.3 | 2.01 | Rs2.38 Cr | 20,957 | 469 |
| Rs1 Cr | Rs1k + Rs1k (old size) | 18.28% | -10.04% | 1.82 | 9,903 | 42.8 | 2.19 | Rs5.38 Cr | 655 | 650 |
| Rs1 Cr | Rs5k + Rs1k | 19.18% | -9.86% | 1.95 | 9,896 | 43.1 | 2.22 | Rs5.81 Cr | 730 | 598 |
| Rs1 Cr | Rs5k + Rs2.5k | 24.68% | -12.19% | 2.02 | 8,944 | 42.4 | 2.13 | Rs9.13 Cr | 10,140 | 469 |
| Rs1 Cr | **Rs5k + Rs5k** | **28.08%** | **-15.37%** | 1.83 | 7,897 | 41.5 | 2.01 | Rs11.95 Cr | 21,033 | 469 |
| Rs1 Cr | Rs10k + Rs5k | 28.08% | -15.67% | 1.79 | 7,840 | 41.5 | 2.00 | Rs11.95 Cr | 21,691 | 469 |

Reading: scaling the ladder 5x with capital (Rs5k + Rs5k at Rs1 Cr) reproduces the Rs20L result almost exactly (28.1% vs 28.0%, -15.4% vs -15.4%). A smaller step trades return for a shallower drawdown (Rs5k + Rs2.5k: 24.7%, -12.2%).

### AZ at Rs1 Cr: scaled ladder (user request 2026-11-18)
Flip window 0, 6% idle cash, 2016-11-07 to 2026-11-17. Scaled = both base and step multiplied by 1 Cr / Rs30L = 3.33 (Rs20k -> Rs66.7k, Rs5k -> Rs16.7k). Files: `results/az_1Cr_b66700_s16700*`.

| Start capital | Ladder | CAGR | Max DD | Return / DD | Closed | Win % | PF | Final | Missed | Max pos |
|---|---|---|---|---|---|---|---|---|---|---|
| Rs30L | Rs20k + Rs5k (live) | 20.21% | -21.32% | 0.95 | 3,656 | 41.2 | 1.75 | Rs1.90 Cr | 2,360 | 136 |
| Rs1 Cr | Rs20k + Rs5k (old size) | 17.37% | -16.71% | 1.04 | 5,526 | 40.9 | 1.83 | Rs4.98 Cr | 419 | 170 |
| Rs1 Cr | Rs50k + Rs5k | 18.35% | -17.19% | 1.07 | 5,322 | 41.1 | 1.84 | Rs5.41 Cr | 620 | 171 |
| Rs1 Cr | Rs50k + Rs12.5k | 19.82% | -19.42% | 1.02 | 4,138 | 41.3 | 1.77 | Rs6.13 Cr | 1,865 | 137 |
| Rs1 Cr | **Rs66.7k + Rs16.7k (scaled)** | **20.22%** | **-21.65%** | 0.93 | 3,648 | 41.1 | 1.75 | Rs6.34 Cr | 2,368 | 135 |

Reading: the scaled ladder reproduces the Rs30L result (20.2% vs 20.2%, -21.7% vs -21.3%). Both strategies scale cleanly when base and step grow with capital.

### Ladder step every 50 trades instead of 100 (user request 2026-11-18)
`--every 50`. Same period and costs as above (6% idle cash). Files: `results/nd_20L_e50_*`, `results/az_30L_e50_*`.

| Strategy | Ladder | CAGR | Max DD | Return / DD | Closed | Win % | PF | Final | Missed |
|---|---|---|---|---|---|---|---|---|---|
| ND Rs20L | Rs1k per 100 trades (live) | 28.01% | -15.42% | 1.82 | 7,898 | 41.3 | 2.01 | Rs2.38 Cr | 20,957 |
| ND Rs20L | Rs1k per 50 trades (faster) | 31.63% | -19.32% | 1.64 | 6,769 | 40.7 | 1.93 | Rs3.14 Cr | 31,729 |
| ND Rs20L | Rs500 per 50 trades (same ramp) | 27.92% | -15.56% | 1.79 | 7,891 | 41.2 | 2.00 | Rs2.36 Cr | 21,170 |
| AZ Rs30L | Rs5k per 100 trades (live) | 20.21% | -21.32% | 0.95 | 3,656 | 41.2 | 1.75 | Rs1.90 Cr | 2,360 |
| AZ Rs30L | Rs5k per 50 trades (faster) | 21.13% | -22.61% | 0.93 | 2,770 | 41.4 | 1.75 | Rs2.05 Cr | 3,270 |
| AZ Rs30L | Rs2.5k per 50 trades (same ramp) | 20.65% | -21.06% | 0.98 | 3,701 | 41.3 | 1.76 | Rs1.97 Cr | 2,313 |

Reading: stepping every 50 trades with the same step is just a faster ramp (more return, more drawdown, same return per drawdown or worse). With half the step it is the same ramp in smaller increments and changes almost nothing.

### Exit rules and partial profit on ND (user request 2026-11-26)
Question: does a moving-average trail or a partial sale give back less profit than the live Supertrend-red exit? Same ND universe, 252-day-high entry, ladder, costs, 0.1% slippage, 6% idle cash, 2016-11-07 to the last bar. Only the exit changes (entries, add-ons, sizing untouched). Code: `swing_backtest_exits.py` (engine copy with `EXIT_MODE` and `TRIM` switches) and `exit_variants_test.py`; table: `results/exit_variants.csv`. Baseline reproduces the live result (27.9% / -15.4%).

Giveback: 2,010 of 7,894 trades (25%) reached +30% open profit; they peaked at +79% on average and exited at +50%, so the live exit gives back **46% of the peak** on them.

| Exit rule | CAGR | Max DD | CAGR 2022+ | DD 2022+ | PF | Avg win | Hold (wins) | Giveback of peak |
|---|---|---|---|---|---|---|---|---|
| **Supertrend red (live)** | 27.9% | -15.4% | 19.8% | -15.4% | 2.00 | +33% | 102d | 46% |
| Close below 50-day MA | 28.0% | -19.9% | 22.5% | -19.9% | 2.01 | +32% | 96d | 47% |
| Close below 20-day MA | 26.5% | -16.9% | 16.7% | -14.0% | 1.49 | +18% | 40d | 37% |
| Supertrend red and below 50-day MA | 27.1% | -20.9% | 22.3% | -20.9% | 2.15 | +37% | 120d | 50% |
| Supertrend, or 20-day MA once +30% | 27.4% | -16.6% | 19.4% | -16.6% | 1.85 | +30% | 87d | 38% |
| Supertrend, or 20-day MA once +50% | 28.0% | -16.1% | 20.3% | -16.1% | 1.95 | +32% | 95d | 43% |
| Supertrend, or 15% off the peak once +30% | 27.4% | -15.4% | 19.3% | -15.4% | 1.94 | +32% | 98d | 44% |
| Supertrend, or 20% off the peak once +30% | 28.0% | -15.3% | 19.9% | -15.3% | 2.00 | +33% | 102d | 46% |

Partial profit: sell a fraction of the position ONCE at the first close with open gain >= the threshold (filled at the next open); the rest keeps the Supertrend exit; the cash goes back into the normal ladder.

| Trim rule | CAGR | Max DD | CAGR 2022+ | DD 2022+ | PF |
|---|---|---|---|---|---|
| **No trim (live)** | 27.9% | -15.4% | 19.8% | -15.4% | 2.00 |
| Sell 1/3 at +30% | 26.1% | -17.0% | 20.1% | -16.9% | 1.85 |
| Sell 1/2 at +30% | 26.4% | -16.1% | 19.8% | -16.1% | 1.83 |
| Sell 1/3 at +50% | 26.1% | -17.2% | 19.9% | -17.2% | 1.88 |
| Sell 1/2 at +50% | 25.2% | -17.7% | 19.7% | -17.7% | 1.83 |
| Sell 1/3 at +100% | 26.4% | -17.0% | 20.1% | -17.0% | 1.92 |
| Sell 1/2 at +100% | 25.7% | -17.6% | 20.1% | -17.6% | 1.88 |

Reading: **no variant beats the live Supertrend exit on return and drawdown together; keep it.** A tighter trail (20-day MA) cuts the giveback (37%) but halves the average win and drops PF to 1.49. The 50-day MA matches the CAGR with a 4.5-point deeper drawdown. The hybrids sit within about 0.1 point of the live CAGR with a drawdown no better. Partial profit costs 1.5 to 2.7 CAGR points over the full 10 years, is neutral from 2022, and makes the drawdown 0.7 to 2.3 points WORSE in every variant (winners pay for the losers; selling a slice leaves less running through the big trends). The giveback is the price of the trend-following edge. Caveats: one in-sample run, survivorship bias, no tax (a trim also brings the tax forward). In the trim rows the giveback column is not comparable (it measures the remaining position only); use the CAGR / drawdown columns.

## ND add-on (averaging) tests (2026-11-26)
Question: is the live add-on (1/10 of the open quantity when the open P&L is -6% or worse, green Supertrend, once per 7 days) worth having? Same ND universe, 252-day-high entry, ladder, costs, 0.1% slippage, 6% idle cash, 2016-11-07 to the last bar; only the add-on changes. Code: `addon_variants_test.py` (engine copy `swing_backtest_exits.py`, new `ADD_FRAC` switch); table: `results/addon_variants.csv` (the last run).

| Variant | CAGR % | Max DD % | CAGR % since 2022 | DD % since 2022 | PF | Win % | Avg loss % |
|---|---|---|---|---|---|---|---|
| no add-ons (`trig:off`) | 27.66 | -14.99 | 19.9 | -15.0 | 2.01 | 40.6 | -9.6 |
| live (`trig:-6`, 1/10) | 27.88 | -15.43 | 19.8 | -15.4 | 2.00 | 41.2 | -9.0 |
| trigger -10 | 27.80 | -15.16 | 19.8 | -15.2 | 2.01 | 40.8 | -9.2 |
| trigger -15 | 27.71 | -14.97 | 19.8 | -15.0 | 2.01 | 40.7 | -9.5 |
| cooldown 14 days | 27.85 | -15.21 | 19.9 | -15.2 | 2.01 | 40.9 | -9.2 |
| size 1/4 | 27.70 | -16.61 | 19.5 | -16.6 | 1.95 | 41.2 | -8.5 |
| size 1/2 | 27.86 | -17.96 | 19.3 | -18.0 | 1.91 | 41.8 | -8.1 |
| size 1/1 (double down) | 27.94 | -19.58 | 18.8 | -19.6 | 1.84 | 42.2 | -7.6 |

Reading: **averaging has no edge.** CAGR is flat (27.7 to 27.9) across every trigger, cooldown and size; what changes is risk: the drawdown deepens steadily with add-on size (-15.0 off, -15.4 at 1/10, -16.6, -18.0, -19.6 doubling down), the profit factor falls (2.01 to 1.84) and the CAGR since 2022 falls (19.9 to 18.8). The live 1/10 is harmless but does nothing measurable (+0.2 CAGR points for 0.4 points of drawdown, inside the noise). The raw trade split is misleading: trades with add-ons show a 20% win rate and PF 0.5, and 74% of the worst-5% trades have add-ons, but that is selection (an add-on only happens on a trade that already fell 6%), not damage. Caveats: one in-sample run, survivorship bias, ND universe only (AZ and the 10 investment-share stocks, which use a weekly 1/10 averaging rule, are not tested here).



## Stop re-entry and spike flips (2026-11-27, `stop_reentry_study.py`)
216 F&O stocks, 6 years of daily candles (Jan 2021 to Oct 2026), Supertrend(10,3), 20-trading-day windows. Proxy: the stock's move, not the option stop or premium.

**1. A 6% adverse 3-day move with the Supertrend still intact (one episode per stock and side per 10 days)**

| | Flips against the position in 20d | Touches 8% | Touches 12% | n |
|---|---|---|---|---|
| Call side, spike | 66.3% | 51.2% | 32.1% | 2,589 |
| Call side, every ordinary red day | 50.0% | 40.3% | 22.9% | 128,637 |
| Call side, spike, entered 5 days later | 55.0% | 50.7% | 32.3% | 1,630 |
| Put side, spike | 58.7% | 41.6% | 22.7% | 1,995 |
| Put side, every ordinary green day | 42.4% | 31.5% | 14.2% | 160,439 |
| Put side, spike, entered 5 days later | 46.3% | 41.8% | 23.1% | 1,310 |

By the distance to the Supertrend line after the spike (call / put): 3% or less 81% / 70% flip; 3 to 6% 65% / 52%; 6 to 10% 52% / 47%; over 10% 34% / 30%. The 12% tail stays above the ordinary rate in every band.

**2. A fresh flip that followed a 6% 3-day move in the flip direction, new structure's adverse move (entered on the flip day)**

| | Flips back in 20d | Adverse 8% | Adverse 12% | n |
|---|---|---|---|---|
| Put after a green flip, spike flip | 31.2% | 39.4% | 21.6% | 1,582 |
| Put after a green flip, ordinary flip | 33.7% | 27.2% | 11.5% | 2,296 |
| Call after a red flip, spike flip | 34.4% | 53.5% | 36.0% | 1,502 |
| Call after a red flip, ordinary flip | 37.0% | 36.4% | 19.6% | 2,513 |

Entering one day later changes nothing (put 12% tail 21.5%). To match the ordinary 12% risk the short put needs to sit about 15% below the price after a spike flip (14.5% at 14% out, 9.5% at 16%), a short call about 18 to 20% above.

**Rules taken (CLAUDE.md, 2026-11-27):** 5-day and 6%-from-the-line cool-off for the stopped direction; a spike-flip strike buffer. Limits: 2021 to 2026 was mostly a rising market (hurts call sellers), episodes cluster around market-wide shocks, and the richer premium after a spike is not tested.

## ND at Rs50L start: position-size choice (2026-11-29, user request)
`swing_backtest.py --strategy dhan --live-universe --capital 5000000 --cash-rate 0.06`, 2016-11-07 to 2026-11-27, 0.1% slippage, live doubling milestone NOT modelled. Files: `results/nd_50L_*`. Chosen: Rs5k + Rs2.5k per 100 closed trades (live: stored base Rs2,500 + Rs1,250, doubled by the milestone).

| Sizing | CAGR | Max DD | PF | Return / DD | Final |
|---|---|---|---|---|---|
| Ladder Rs1k + Rs1k | 22.7% | -11.7% | 2.13 | 1.95 | Rs3.9 Cr |
| **Ladder Rs5k + Rs2.5k** | **28.0%** | **-15.6%** | **2.00** | **1.80** | **Rs6.0 Cr** |
| Ladder Rs10k + Rs5k | 31.8% | -22.1% | 1.94 | 1.44 | Rs8.0 Cr |
| Flat 0.25% | 20.1% | -11.5% | 2.07 | 1.76 | Rs3.2 Cr |
| Flat 0.4% | 24.2% | -16.7% | 1.91 | 1.45 | Rs4.4 Cr |
| Flat 0.5% | 26.3% | -19.4% | 1.84 | 1.35 | Rs5.2 Cr |
| Flat 0.75% | 28.9% | -20.2% | 1.82 | 1.43 | Rs6.4 Cr |
| Flat 1.0% | 32.0% | -21.9% | 1.84 | 1.46 | Rs8.1 Cr |

Reading: the Rs5k ladder sits on the same return-per-drawdown frontier (1.8) as the Rs20L live ladder, at 2.5x the money; the Rs1k ladder under-deploys at Rs50L; higher rungs buy CAGR with drawdown (Rs10k: +3.8 CAGR points for -6.5 points of drawdown). Survivorship bias, no tax.

## Option structure driven by a Supertrend on Heikin-Ashi candles (2026-11-30, user question)
`ha_supertrend_study.py`: 216 F&O stocks, 6 years, bull put spread on green / call on red, 30 days to expiry, up to 20 days held, 0.15% cost, Black-Scholes proxy (1.1x realised volatility; the absolute P&L is negative because the proxy has no volatility premium, so read the difference).

| | Normal Supertrend (live) | Supertrend on Heikin-Ashi |
|---|---|---|
| Flips per stock per year | 6.7 | 4.6 |
| Median run | 28 days | 39 days |
| Structures | 8,223 | 5,670 |
| Average P&L per structure | -0.39% of price | -0.38% |
| Win rate | 63% | 69% |
| Short strike touched | 22% | 27% |

Reading: the HA Supertrend is a slower Supertrend (fewer flips, later exits, more strike touches) with the same edge per structure, so the live rule keeps NORMAL candles. A TradingView chart set to Heikin-Ashi draws the Supertrend on HA candles (SHRIRAMFIN 27 Nov: line 897.8 there, 910.8 on normal candles in this repo): switch the chart to regular candles to compare. Related tests (same day): HA colour flips about 64 times a year; HA red within 2% of the Supertrend line makes a flip within 10 days 63% likely (29% with HA green); selling a 0.1-delta call on that signal lost about 0.2% of price per trade.


## HA flip option rule (2026-12-01, `ha_flip_rule_study.py`, `results/ha_flip_rule_summary.csv`)
Clean Heikin-Ashi flip (no wick on the flip side, no doji) within 3% of the HA support (BPS) / resistance (CS); 218 F&O stocks, 3 years, Black-Scholes proxy (0.10-delta short, BPS long 4% lower, 21 sessions, 0.04% costs), P&L in % of spot.
| Entries | Exits | BPS mean / PF | CS mean / PF |
|---|---|---|---|
| clean + near (the rule) | level stop + 60% target + 3x | -0.031% / 0.71 | -0.007% / 0.95 |
| clean + near | 60% target + 3x | -0.019% / 0.86 | +0.021% / 1.11 |
| every flip | 60% target + 3x | +0.028% / 1.26 | +0.065% / 1.32 |
| no signal (every 10 sessions) | 60% target + 3x | +0.013% / 1.11 | +0.033% / 1.15 |
The level stop fires on 42-45% of rule trades. No edge from the filters; shown as an information tag only (CLAUDE.md, 2026-12-01).

## Options Strategy V2 score study (2026-12-02, `v2_score_study.py`, `results/v2_score_summary.csv`, `results/v2_score_trend_summary.csv`)
V2 score (flip 30 + location in ATR 25 + structure 25 + candle quality 20) at a clean HA flip, 218 F&O stocks, 4 years, Black-Scholes proxy (31 sessions to expiry, exit at 16 bars, 0.12 delta, call side naked, put side a 4%-wide spread), P&L in % of spot.
- Direction (16-session move in the structure's favour): BPS flat across score buckets (+1.72 / +1.78 / +1.67 / +1.47% against a +1.78% baseline, i.e. market drift); CS improves with score (stock rose 2.29 / 2.04 / 1.45 / 1.48% against 1.78% baseline). Candle quality shows no information; double top / lower high helps the call side only.
- Option P&L, exits 60% target + 3x backstop (X3): BPS profit factor 1.39 / 1.47 / 1.39 / 1.06 by bucket (baseline 1.28); naked CS 0.81 / 0.89 / 0.99 / 0.92 (baseline 0.88), p1 loss about -3.5% of spot.
- Level-break exit (close beyond the frozen level + 0.5 ATR, exit next close) lowers profit factor on both sides (BPS 1.47 -> 1.16, CS 0.89 -> 0.83); no buffer is worse still. A 2x-credit stop on the spread halves the 1% tail (-2.05% -> -0.96% of spot) and costs about 0.03% of spot per trade (PF 1.47 -> 1.17).
- Trend split: naked CS with score >= 60 and the close below its SMA50 reaches profit factor 0.97 (baseline below SMA50: 0.80); BPS signals add nothing over always selling (baseline PF 1.2-1.35).
Reading: the market drift (about +1.8% per 16 sessions in this sample) decides most outcomes; V2 as a score helps the call side modestly and the put side not at all.

## HA x 21 EMA cross entries (2026-12-03, `ha_ema21_cross_study.py`, `results/ha_ema21_cross_summary.csv`)
Signal: the Heikin-Ashi close crosses the 21-day EMA of the HA close (up = bull put spread, down = call sale). 218 F&O stocks, 3 years, Black-Scholes proxy, 21-session expiry, 0.10-delta short, BPS long 4% lower, exits 60% target + 3x + expiry, costs in.

| Side | Entries | n | Mean P&L (% of spot) | Win % | Profit factor | 1st percentile | Worst |
|---|---|---|---|---|---|---|---|
| BPS | baseline (every 10 sessions) | 14,616 | 0.00 | 84.8 | 1.01 | -1.40% | -3.50% |
| BPS | every cross | 7,466 | 0.00 | 84.8 | 1.01 | -1.43% | -3.08% |
| BPS | cross + 50-day trend agrees | 4,576 | 0.01 | 85.4 | 1.07 | -1.39% | -3.08% |
| CS | baseline (every 10 sessions) | 14,616 | 0.04 | 85.1 | 1.17 | -2.79% | -9.09% |
| CS | every cross | 7,428 | 0.02 | 84.2 | 1.09 | -2.80% | -6.90% |
| CS | cross + 50-day trend agrees | 3,996 | 0.04 | 84.7 | 1.17 | -2.48% | -6.90% |

Reading: the cross adds no edge over selling with no signal at all; the only visible gain is a slightly better BPS profit factor (1.07) when the 50-day trend agrees. The call side is no better than the baseline. Shown on the Entry tab as information only.

## Heikin-Ashi x 21 EMA swing variant (user request 2026-12-03; `ha_ema21_swing_study.py`, `results/ha_ema21_swing.csv`)
Entry: HA close crosses above its 21-day EMA on the bar AND the HA candle is green with no lower wick (wick 0; 5% tolerance and no-filter shown). Exit: HA close below the EMA AND candle red (state form; a cross-day-only form and a Supertrend-green entry overlay also tested). Same universe, costs, 0.1% slippage, 6% idle cash, add-ons off, same ladders as live (ND Rs50L, Rs5,000 + Rs2,500 per 100 closed trades; AZ Rs30L, Rs20,000 + Rs5,000). Baselines run in the same harness.

| Book | Variant | CAGR | Max DD | PF | Win | Avg win / loss | 2022+ CAGR / DD |
|---|---|---|---|---|---|---|---|
| ND | **live (252-high + Supertrend exit)** | 28.0% | -15.0% | 2.02 | 41% | +32.8 / -9.6 | 19.9% / -15.0% |
| ND | HA21 wick 0, exit state | 16.4% | -57.5% | 1.19 | 28% | +13.9 / -3.7 | 12.0% / -34.7% |
| ND | HA21 wick <= 5% | 16.0% | -59.1% | 1.19 | 28% | +13.8 / -3.7 | 13.2% / -33.5% |
| ND | HA21 no wick filter | 10.1% | -69.5% | 1.11 | 28% | +13.0 / -3.5 | 8.6% / -39.9% |
| ND | HA21 wick 0, exit on cross day only | 16.7% | -62.4% | 1.22 | 29% | +13.9 / -3.9 | 13.3% / -32.4% |
| ND | HA21 wick 0 + Supertrend green | 16.6% | -54.9% | 1.24 | 29% | +14.5 / -4.1 | 16.7% / -33.8% |
| AZ | **live (flip-today)** | 19.9% | -21.8% | 1.72 | 40% | +21.4 / -7.1 | 15.2% / -18.8% |
| AZ | HA21 wick 0, exit state | 14.4% | -32.7% | 1.28 | 31% | +9.9 / -2.9 | 9.4% / -23.8% |
| AZ | HA21 wick <= 5% | 13.5% | -30.1% | 1.26 | 31% | +9.7 / -2.9 | 9.1% / -25.7% |
| AZ | HA21 no wick filter | 15.4% | -34.9% | 1.27 | 30% | +10.0 / -2.8 | 10.8% / -22.1% |

**Verdict:** every HA21 version is worse than the live rule on return AND drawdown (ND drawdown 3-4x deeper, CAGR 10-17% against 28%). The exit on a 21-EMA cross closes winners after about 38 days (live: about 102) and the 14,000 trades (against 8,000) pay more costs and slippage; the win rate falls to 28-31%. The no-lower-wick filter helps a little on ND and not on AZ. The Supertrend-green overlay is the best HA variant after 2022 on ND (16.7%) but still trails the live 19.9%. Not adopted; the live Supertrend exit stays. Survivorship bias and the other caveats above apply to all rows.

## Short-call exit study: HA exit vs 3x stop (2026-12-03, `ha_exit_vs_stop_study.py`, `results/ha_exit_vs_stop.csv`)
User question: with a tight HA / 21 EMA exit, are stops needed on naked calls? 217 F&O stocks, up to 10 years of daily bars, 9,527 clean red Heikin-Ashi flips (one open call per stock at a time, windows with a single-day move above 35% dropped), Black-Scholes proxy with CONSTANT vol (real vol rises on a rally, so real stops fire earlier), 0.10-delta short call, 21 sessions, 60% target in every variant, costs in. HA exit fills at the next open; the 3x stop is intraday on the day's high and fills at the open if it gapped through.

| Exit rule | Mean % of spot | Win % | PF | 5th pct | 1st pct | Worst |
|---|---|---|---|---|---|---|
| A 3x stop only | +0.039 | 82 | 1.20 | -1.15 | -1.76 | -3.5 |
| B HA exit only (no stop) | +0.012 | 64 | 1.08 | -0.74 | -1.68 | -10.9 |
| C HA exit + 3x stop | +0.014 | 64 | 1.10 | -0.81 | -1.36 | -3.5 |
| D no stop, no exit (target + expiry) | -0.038 | 97 | 0.88 | +0.14 | -10.52 | -61.8 |
| E EMA exit only (no stop) | +0.006 | 63 | 1.05 | -0.67 | -1.60 | -10.9 |
| F EMA exit + 3x stop | +0.008 | 63 | 1.06 | -0.75 | -1.34 | -3.5 |

Reading: the HA exit fires on 46% of trades (HA flips often) and gives up the winners the 60% target would have taken, so it costs about 0.025% of spot per trade against the stop alone and does not remove the tail (worst -10.9% without a stop, -3.5% with one). No exit at all loses money (PF 0.88, 1% tail -10.5%). The stop is the better exit in this proxy and the HA exit does not replace it; adding the HA exit on top of the stop trims the 1% tail by 0.4 points of spot and costs mean return. Limits: constant-vol proxy, trades are clustered in time, stop-limit gap non-fills not modelled, 10-year survivorship bias. Information only: no rule changed.

## HA x 21 EMA cash swing + call income, tested for AZ (user, 2026-12-05; `ha21_user_strategy_study.py`, `ha_call_income_study.py`; decision: AZ stays on the Supertrend strategy, no rule changed)
Spec tested: entry = HA close crosses above its 21 EMA; exit = HA close crosses below AND the position is profitable; no stop; optional 1/10 averaging when in loss on a cross-down; optional 0.2 / 0.1-delta call-spread hedge while in loss and below the EMA; AZ ladder (Rs20,000 + Rs5,000 per 100 trades). 214 F&O stocks, 2016-11 to 2026-11, 0.1% slippage, 6% idle cash. Own harness: the earlier HA21 AZ rule reads 19.3% / -30.7% here against 15.4% / -34.9% in the reference engine, so absolute levels are about 4 CAGR points generous; compare rows inside one table only.

| Rs1 Cr, Rs20k start | CAGR | Max DD | 2022+ CAGR / DD | Closed win | Open at end (underwater) | Worst open |
|---|---|---|---|---|---|---|
| Supertrend (live AZ rule) | 18.2% | -15.9% | 15.6% / -13.2% | 42% | 164 (34) | -7.5% |
| HA21, profit-gated exit, no stop (A) | 17.2% | -22.0% | 17.3% / -11.5% | 95% | 210 (159) | -95.2% |
| A + averaging | 20.9% | -36.1% | 21.0% / -17.1% | 94% | 188 (137) | -63% |
| A + call-spread hedge | 16.8% | -22.0% | 17.0% / -11.4% | 95% | 210 (159) | -95.2% |
| HA21, exit on any cross-down | 20.7% | -23.4% | 16.7% / -19.3% | 32% | 69 (4) | -1.5% |

At Rs30L the same order holds (Supertrend 22.5% / -20.9%, A 23.1% / -37.6%, any-P&L exit 22.5% / -29.0%): A was cash-starved there (97% invested, 5,077 entries skipped). Reading: return is a tie; Supertrend wins on drawdown and tail (A parks capital in losers, 159 of 210 open positions underwater, worst -95%, March 2020 drawdown), and survivorship bias flatters a no-stop rule more. The hedge changes nothing (a short call spread earns at most its credit); averaging raises CAGR only by redeploying idle cash and deepens the drawdown.

Standalone call sale on the live V2 trigger (clean HA red flip, next open, 21-session expiry, 70% target + 3x stop naked / live spread alerts, margin capped at 70% of capital, Black-Scholes proxy, costs 0.04% of spot a naked trade, 0.06% a spread):

| Rs1 Cr | Net P&L 10y | % of capital a year | PF | Max DD | Worst month | Avg / max open |
|---|---|---|---|---|---|---|
| Naked 1 lot | +Rs10.0L | 1.0% | 1.05 | -12.5% | -3.2% | 29 / 54 |
| Naked 2 lots | +Rs3.0L | 0.3% | 1.01 | -11.3% | -4.2% | 19 / 29 |
| Spread 0.10 / 0.05 delta, 1 lot | +Rs28.6L | 2.8% | 1.44 | -1.7% | -1.0% | 21 / 74 |
| Spread, 2 lots | +Rs55.8L | 5.6% | 1.43 | -3.3% | -2.0% | 20 / 74 |

Decomposition (naked, 1 lot, unlimited margin): held to expiry 92% expire worthless but the mean is -0.095% of spot (PF 0.75, worst -85%); with the live exits +0.058% (HA signal) against +0.040% (random entries), so the HA trigger adds about 0.02% of spot, about the cost. The spread edge turns negative at 2x cost (Rs30L: -Rs25.6L, PF 0.68) and its 0.05-delta wings are the illiquid strikes. The proxy sigma (max(30d realised x 1.15, 22%)) ran about 9% ABOVE real ATM IV (median 31.2% against 29.2%, bhavcopy Sep 2025 to Dec 2026), so real premiums are thinner, not richer. Open check: rerun on NSE bhavcopy settlement prices of the real 0.10-delta strikes. Information only; no rule, engine or order changed. The results CSVs in `results/` hold the Rs30L runs; the Rs1 Cr runs are in this section only.

## AZ sector cap (2026-12-06, `sector_cap_study.py`, `results/sector_cap_az.csv`)
Live AZ rules (flip-window 0, Rs30L, ladder every 50 trades, 6% idle cash). An entry is skipped when its sector would exceed the cap of invested cost (10+ positions open). Today's sector map applied to all years.

| Cap | CAGR | Max DD | Calmar | PF | Entries skipped |
|---|---|---|---|---|---|
| none | 20.9% | -21.8% | 0.96 | 1.76 | 0 |
| 40% | 21.4% | -21.8% | 0.98 | 1.77 | 6 |
| 30% | 21.9% | -21.5% | 1.02 | 1.78 | 120 |
| 25% | 20.9% | -20.5% | 1.02 | 1.73 | 268 |
| 20% | 20.8% | -20.4% | 1.02 | 1.75 | 725 |

Reading: a cap moves Calmar from 0.96 to about 1.02 and the drawdown by 0.3 to 1.4 points. That is inside single-path noise (random fill order, one history), so no edge is claimed and no rule changed. The live 45% Financial Services share is a risk in a financials sell-off, not something this 10-year path penalised.


## Higher-low exit vs Supertrend red (2026-12-26, user question; `exit_variants_test.py exit:hlN`, `results/exit_higher_low.csv`)
Exit = close below the highest CONFIRMED swing low since entry (pivot low = lowest low of N bars either side, confirmed N bars later, ratchets up only; first reference = last pivot before entry), next-open fill. Same universe, 252-day-high entry, ladder, costs, 0.1% slippage and 6% idle cash as above (data to 2026-12-24). `_st` = also exit on Supertrend red.

| Exit | CAGR % | Max DD % | CAGR 2022+ | DD 2022+ | PF | Win % | Avg win % | Avg loss % | Hold (win, d) | Trades | Giveback of peak % |
|---|---|---|---|---|---|---|---|---|---|---|---|
| st | 27.51 | -15.38 | 19.5 | -15.4 | 1.97 | 40.3 | 33.7 | -9.1 | 103 | 7926 | 46 |
| hl3 | 26.36 | -18.22 | 19.1 | -17.4 | 1.75 | 40.7 | 25.0 | -8.2 | 71 | 9292 | 43 |
| hl5 | 26.97 | -19.56 | 22.1 | -19.6 | 2.04 | 41.5 | 33.3 | -9.8 | 108 | 7430 | 49 |
| hl8 | 27.2 | -23.49 | 23.8 | -21.6 | 2.35 | 41.3 | 45.5 | -11.7 | 160 | 5952 | 55 |
| hl10 | 25.63 | -24.25 | 26.0 | -23.4 | 2.44 | 41.1 | 50.1 | -12.9 | 197 | 4976 | 58 |
| hl5_st | 27.38 | -15.18 | 19.0 | -15.2 | 1.81 | 39.7 | 29.1 | -8.4 | 83 | 8961 | 43 |
| hl10_st | 27.42 | -15.94 | 19.6 | -15.9 | 1.92 | 39.8 | 33.2 | -9.0 | 99 | 8119 | 46 |

Reading: no variant beats the live Supertrend exit on return per unit of drawdown (CAGR / max DD: st 1.79, hl5 1.38, hl8 1.16, hl10 1.06). Wider swing windows lift the profit factor (1.97 to 2.44) and the 2022+ CAGR (19.5 to 26.0%) but run deeper drawdowns (-15.4 to -24.3%) because the stop sits further below the price (average loss -9.1 to -12.9%). hl3 is worse on both. The `_st` hybrids (swing low OR Supertrend red) are no better than Supertrend alone (PF 1.81 / 1.92). Close-basis exits only; an intraday-low breach is not modelled; entry unchanged; no rule changed.

## AZ entry window: flip day only vs 3-day window (2026-12-26, user question: why is AZ flat)

`swing_backtest_exits.py --strategy az --start 2016-01-01 --cash-rate 0.06` (215 F&O stocks, 2016-11 to 2026-12, slippage 0.1%, adds on as in the published runs); variants `--flip-window 0`, default 3 (freshest flip cohort each day) and `--all-days` (every flip within 3 days, closest to live).

| Variant | CAGR % | Max DD % | PF | Win % | Trades |
|---|---|---|---|---|---|
| Flip day only | 20.24 | -20.92 | 1.74 | 41.2 | 3710 |
| 3-day, freshest cohort | 19.40 | -22.86 | 1.69 | 40.2 | 3649 |
| 3-day, all flips | 19.74 | -22.46 | 1.68 | 39.9 | 3770 |

Late entries (flip 1 to 3 days old, 551 trades in the all-flips run, matched on symbol and entry date against the flip-day run): win 37.6% vs 41.4%, mean +4.9% vs +4.3%, PF 1.95 vs 1.64. They are not worse per trade; the 0.5 to 0.8 CAGR points and 1.5 to 2 drawdown points come from displacing flip-day entries (path and crowding). Calendar years of the flip-day run: 2018 -4.1%, 2022 +6.3%, 2025 +1.7%, 2026 +3.2%, so a flat stretch is inside the system's history. No rule changed. Output files were in the session scratchpad, not committed.
