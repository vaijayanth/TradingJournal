---
name: zerodha-option-v2-signal
description: Read-only AZ options v3 signal list - clean daily-candle entries and adds (a close across the 50 EMA; colour flips are no longer a trigger), Hedge signals and Release signals. Signals only, no strike, size or score. Places nothing. Use when the user says "zerodha option v2 signal", "/zerodha-option-v2-signal", "option v3 signal", or wants the option entry / hedge signals.
---

# zerodha-option-v2-signal - AZ options v3 signals (read-only)

Rules: `OPTIONS_STRATEGY_V2.md` section 'User option strategy v3' (built 2026-12-05; replaces the V2 score list). This skill only READS and REPORTS: no order, GTT or file edit. Placing is the user's, in the Kite app (the order skill is ON HOLD, never suggest it). AZ shares no code or data with the other brokers. The file name keeps `v2` for compatibility.

## Steps
1. Read `zerodha-live/covered_call_signals.json` `market_data_date` and say it. If it is not the latest session, offer the refresh.
2. Run `python zerodha-live/scripts/option_v2_signal.py` (`--side CS|BPS`, `--all`, `--json`). It prints three lists from `stocks[].v3`:
   - **Entry / add rows:** a CLEAN candle (red: no upper wick, green: no lower wick, wick <= 5% of the HA range, not a doji) that closed below the 50 EMA on a cross down or a green-to-red flip = call sale (CS); the mirror = bull put spread (BPS). 'add' when that side is already open. Listed for 3 bars (a missed day is not lost); today's forming bar shows as provisional. Rows blocked by the F&O ban or the results window are hidden (`--all` shows them).
   - **Hedge signals:** a short call with no long call below it (or a short put with no long put above it) and a clean green candle above the EMA (put: clean red below) = buy the call one strike below / the put one strike above and open the opposite side.
   - **Release signals:** the hedge is held and a clean candle in the original direction is back = close the bought leg.
3. Show each list as one compact table (Stock | Side or open side | Kind | When); name blocked rows in one line. Never add a strike, delta, size, premium or score: the user decides those. Exits (70% decay target, 3x stop on naked shorts, spread 60% / 2x alerts, events, expiry, F&O ban) are unchanged and not part of this list.
4. One line of honesty: the 2026-12-03 backtest found no edge in the HA x 50 EMA cross over selling without a signal; v3 is the user's own rule set, shown as asked.

## Rules
- Read-only. Facts and the next command only; the user chooses.
- Only for an operational ask (a checklist or 'what is left') close with the "Your actions" block for AZ (Zerodha) and one `Next step:` line; a plain signal question ends with the list and, at most, one `Reply needed:` line.
