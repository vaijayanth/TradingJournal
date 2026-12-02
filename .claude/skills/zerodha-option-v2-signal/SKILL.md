---
name: zerodha-option-v2-signal
description: Read-only AZ Options Strategy V2 entry list - Heikin-Ashi direction-based premium selling ranked by score (flip event + location in ATR + structure), with side, size, strike, expiry, blocks and cautions. Places nothing. Use when the user says "zerodha option v2 signal", "/zerodha-option-v2-signal", or wants the V2 entry list. Phase 1, paper month first.
---

# zerodha-option-v2-signal - AZ V2 entry list (read-only)

Spec: `OPTIONS_STRATEGY_V2.md` (agreed 2026-12-02; Phase 1 approved the same day: score, entry list and tabs, read-only, paper month first). This skill only READS and REPORTS: no order, GTT or file edit. Placing is the user's, in the Kite app (the order skill is ON HOLD, never suggest it). AZ shares no code or data with the other brokers.

## Steps
1. Read `zerodha-live/covered_call_signals.json` `market_data_date` and say it. If it is not the latest session, offer the refresh.
2. Run `python zerodha-live/scripts/option_v2_signal.py` (`--min-score N`, `--side CS|BPS`, `--all`, `--json`). It prints the ranked entries (score, size, IVP, structure, strike, expiry and days, level and ATR distance, cautions) and the blocked rows with the reason (same side open, F&O ban, event window, IVP under 30 for puts, price floor).
3. Show the top rows as one compact table (Stock | Side | Score | Size | Strike | Expiry); calls 70+ full size, 50-69 half; naked call only with score 60+ AND close below SMA50, else bear call spread (the structure column already says which). Name blocked rows in one line.
4. Say what is not known: premium, credit and margin (no option quotes are pulled). Never invent a number. The Supertrend is information only for V2; the old tier list stays in `/zerodha-option-entry-signal` until a later phase.

## Rules
- Read-only. Facts and the next command only; the user chooses. Paper month first: no real-money change follows from this list without the user's word.
- Close with the "Your actions" block for AZ (Zerodha) and one `Next step:` line.
