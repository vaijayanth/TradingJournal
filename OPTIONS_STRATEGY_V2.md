# Options Strategy V2: Heikin-Ashi direction-based premium selling (agreed 2026-12-02; NOT built; the spec is agreed, the engine and UX changes still need the user's permission)

Applies to ND, AZ and DI (each engine its own copy). Replaces the Supertrend-colour rule for options. The 2026-11-09 defined-risk / IVP plan is kept as `OPTIONS_STRATEGY_V2_DEFINED_RISK_2026-11-09.md` (reusable parts listed below).

## The user's rules (2026-12-02)
1. Nearest support and resistance per stock (already computed: `ha_sup` / `ha_res`, the immediate Heikin-Ashi flip pivots).
2. The chart for option decisions is the daily Heikin-Ashi chart.
3. **Call sell signals:** (1) HA flips green to red; (2) the flipped HA candle is near the resistance; (3) the chart makes a double top or a lower high; (4) the HA candle is red and not a doji. The sell decision is stronger with the aggregated weight of these.
4. **Put sell signals** are the mirror image: red to green flip, near support, double bottom or higher low, green and not a doji.
5. **GTT only for naked options.** An open spread gets no GTT (the user adjusts it manually) but an alert when it reaches 60% of its profit target.
6. When support / resistance breaks, the user closes the next day without waiting for 3x, so the engine must give an Exit alert. The level is the immediate pivot at the time the position was opened.
7. Event alerts stay the same. 8. Goal: direction-based option selling.

## Test result (2026-12-02, `swing-backtest/v2_score_study.py`, RESULTS.md)
The score as first drafted did not hold up: BPS direction flat across score buckets; CS modestly better with score; candle quality no information; the level-break exit lowers profit factor on both sides; naked calls have profit factor below 1 except score >= 60 below the 50-day average (0.97); put spreads earn without a signal; a 2x-credit stop on a spread halves the 1% tail. Market drift (about +1.8% per 16 sessions in the sample) dominates. Proxy-based (Black-Scholes); the real-NSE harness in `options-backtest/` has no data in this checkout.

## Agreed V2 (revised, user 2026-12-02: 'revised')
| Item | Decision |
|---|---|
| Score (0-100, sell side; put side mirrors) | Flip event 30 (age 0 / 1 / 2 = 30 / 20 / 10), location up to 25 (distance of the flip close from the immediate level in ATR(14): <= 0.5 -> 25, <= 1 -> 18, <= 2 -> 8), structure up to 25 (double top: two confirmed real-price 3-bar swing highs within 1% and 5-40 bars apart, the latest within 20 bars = 25; lower high: latest swing high >= 0.5% below the previous = 15). **Candle quality is dropped from the score** (no information in the test); a doji flip candle is still shown as a caution |
| Use of the score | Call side: score >= 70 full size, 50-69 half size, under 50 no trade. Put side: the signal does not improve results, so it only labels the setup; the put spread is gated by IVP and premium instead |
| Structures | Puts: bull put spread. Calls: naked only with score >= 60 AND the close below the 50-day average; otherwise a bear call spread (defined risk) |
| Strike / expiry | Short strike nearest 0.10-0.15 delta (target 0.12), never inside the level (call above resistance, put below support); open at 30-45 days to expiry, otherwise the next series; manage or exit at 21 days left |
| Gates carried over from the 2026-11-09 plan | IVP < 30 skip (70+ full size); credit at least Rs2 a share; thin open interest or stale price skipped; results / F&O ban / event rules as today |
| GTT | Naked options only (stop 3x sold with limit +1%, target 40% of sold). Spreads: no GTT |
| Spread alerts (new) | Profit alert at 60% of the credit captured (spread value <= 40% of credit); loss alert at 2x credit (spread value >= 2x credit); short strike tested (price within 1 ATR of the short strike); 21 and 7 days to expiry |
| Level-break exit | **Alert only, not an automatic exit:** close beyond the frozen level + 0.5 ATR (daily close basis) raises an Exit alert after the close; the user decides next morning. Ignored once 60% of the premium is captured. The level is frozen the first time the engine sees the leg and is shown on the page (overridable) |
| Supertrend | Stays as information only. Retire: Tier 1-5 entry list, 'structure against its colour' alerts and discipline check, the hedge-call exemption and hedge window, the Supertrend-flip Exit / Fix rows. The stop cool-off stays |
| Open positions at go-live | Legacy: frozen pivot at first sight; they keep their 3x GTT / existing stops and the new alerts apply |
| Journal | Every V2 entry records its score parts, exit reason and P&L so the weights can be recalibrated after about 50 trades |

## Still to validate (before real money)
- Rebuild the real-NSE data in `options-backtest/` and rerun the V2 study on real settlement prices (slippage, skew, margin).
- Calibrate the double-top / lower-high / pivot definitions against the user's annotated chart images (15-20 Heikin-Ashi screenshots with the user's lines and labels).
- Paper month before real money; weights recalibrated from the journal.

## To build (NOT yet permitted)
Engine (`compute_covered_call.py` x3): V2 score and frozen levels (new `data/option_trades_v2.json`), spread alerts (60% / 2x / strike tested / DTE), level-break Exit alert, naked-only GTT checks (guardrails P5 / C / discipline), retire the Supertrend structure alerts. Page: Entry tab ranked by V2 score, Score column, spread alert rows, frozen level on the Open positions tab. Skills: new V2 entry-signal skills per broker, scan / exit skills updated. Docs: CLAUDE.md note and the rules index.


**Status 2026-12-05:** Phase 2b (frozen levels, level-break alert, spread 21 / 7 DTE alerts, journal) built for AZ only in `zerodha-live/scripts/v2_phase2b.py`; ND and DI not built; not committed until the user says push.
**Status 2026-12-05 (later):** the same Phase 2b was built for ND and DI as separate copies; not committed until the user says push.

## User option strategy v3, 2026-12-05 (SPEC ONLY, supersedes the "User option rules" draft above; not built)
The engine only gives ENTRY / EXIT / HEDGE signals and tests which side is open (BPS, CS). No strike, delta, size or premium suggestions: the user picks those by hand. Applies to ND, AZ and DI.
- **Clean candle always:** the signal candle has no wick against the trend (red: no upper wick; green: no lower wick) and is not a doji.
- **Entry cross:** HA close crosses its 21 EMA from above to below with a clean red candle = call-sale (CS) signal; from below to above with a clean green candle = BPS signal. The signal stays on the Entry list for 3 bars (market-hours provisional and the confirmed close both shown) so a missed day is not lost.
- **Add signal:** an HA flip green to red while the stock is already below the EMA (mirror: red to green above the EMA) is listed even when that side is open ('downtrend strong, add another call sale').
- **Turnaround hedge (CS open):** HA turns clean green and closes above the EMA = hedge the short call (buy a call one strike below it) and open a BPS. **Mirror (BPS open):** clean red and a close below the EMA = hedge the short put and open a CS. A hedge counts once the EMA is breached, not on a colour flip alone.
- **Hedge release:** HA turns clean in the original direction (CS: clean red with no upper wick) = close the bought leg; no new hedge until the next clean candle in the hedge direction above / below the EMA.
- **Exits:** the 70% decay target (30% of sold) for naked shorts, spread 60% / 2x alerts, events, expiry, ban, 3x stop for naked shorts: unchanged. The Level break alert and the earlier 'rule 3 / rule 4' loss ladder do not apply.

**Status 2026-12-05 (latest):** strategy v3 is built on ND, AZ and DI (`v3_signals.py`); the V2 score, flip x EMA rule, HA exit and Level break alerts are retired; committed `ba09b70`; the option-v2-signal skills and option-scan were moved to v3 on 2026-12-05.
