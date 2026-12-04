---
name: option-scan
description: Read-only intraday Heikin-Ashi (HK) scan of every Nifty F&O stock plus Nifty and Bank Nifty - HK flips, HK crossing the 21 EMA, HK breaching or rejecting support / resistance - with a delta price cache so it can run many times a day, the F&O ban list called out, and one action table each for the user's AZ (Zerodha), ND (Dhan) and DI (ICICI) option positions. Places nothing. Use when the user says "option scan", "/option-scan", "scan the market", "any HK signals", "F&O ban check", or wants to know what to do with open option positions during the session.
---

# option-scan - HK signals, F&O ban and position actions (read-only)

Places, cancels and changes nothing. Information plus the V2 decision rules already in `CLAUDE.md` (HA flip x 21 EMA, `HA exit`, spread 2x / 60%, naked 3x stop, strike, event, expiry, F&O ban). It writes only `option-scan/cache/` (git-ignored). Safe to run many times a day.

## Steps
1. **Live bars (one call, always) from Dhan (user, 2026-12-04).** Dhan `market_data_agent_tool` action `ohlc` with `{"NSE_EQ": [<security_id of every F&O stock>]}`; save the raw text to a scratch file. Ids come from `dhan-live/data/dhan_security_ids.json`, `cc_config.json` and `option-scan/data/dhan_ids.json`; a stock with no id is looked up once with Dhan `search_agent_tool` (`<SYMBOL>-EQ`, NSE_EQ id) and added to `option-scan/data/dhan_ids.json`. Stocks or indices with no Dhan bar fall back to Yahoo (and the header says how many lag). If Dhan is signed out, say so; a Zerodha `market ohlc` JSON file is accepted too (auto-detected).
2. **AZ positions (optional, when the user wants live P&L).** Zerodha `portfolio` mode `positions` (no limit) saved to a file, passed as `--az-positions`. Without it the AZ legs come from the last `/refresh-zerodha` and carry an as-of stamp.
3. **Run.** `python option-scan/scan.py --live-file <ohlc file> [--az-positions <positions file>]` (`--all` lists unclean and older signal rows too; `--limit N` caps the signal table; `--no-net` uses only the cache).
4. **Report** the script's tables, short (no extra prose):
   - Header line: time, market open or closed, delta stats (new bars downloaded, seeded, patched, lagging).
   - **1 HK signals**: NEW since the last run first. Types: HK flip (clean candle, side and size), HK x 21 EMA, HK level (broke / rejected resistance, broke / held support).
   - **2 F&O ban**: stock x ND / AZ / DI with the action (close, only reducing trades are allowed). `ok: false` = the list could not be fetched, never say 'none'.
   - **3 / 4 / 5 position actions**: ND, AZ, DI in separate tables, NOW first.
5. Close with `Your actions` (one table per broker that has work, max 4 rows each, ND then AZ then DI), then one `Next step:` line. Order skills and GTT skills are the user's to invoke; this skill never places anything.

## How the delta works
`cache/daily.json` holds completed daily bars per instrument. The first run seeds about 400 days; later runs download only bars after the last cached date and recheck at most every 30 minutes. The forming bar comes from the Dhan ohlc call (open / high / low / last), so no full history is pulled in the session. When the market is closed and Yahoo's last row has no close yet, the live feed's last price is used as that session's close.

## Rules and caveats
- Dhan's `ohlc` returns O/H/L = 0 outside market hours (last price only, checked 2026-12-04, LTPs equal Zerodha's closes). After the close the scan keeps the O/H/L of Yahoo's unfinished session row (cached as `partial`) and takes only the close from Dhan; during the session Dhan's O/H/L feed the forming bar (not yet seen live: confirm on the first in-session run).
- Signals mirror the engines (`_flip_pivots`, `_ha_setups`, V2 rules) in an own copy; `python option-scan/test_scan.py` is the self-test. Validated 2026-12-04: HA colour matches the AZ engine on 215 of 215 stocks.
- A flip needs a clean candle (wick <= 5% of the HA range, body >= 20%) to count as a clean signal. Sizing: red flip = call sale, half above the 21 EMA, full below; green flip = BPS, half below, full above.
- Today's forming colour is PROVISIONAL (marked 'today so far'); the confirmed colour after 15:45 IST is the one that counts. Provisional exits show as TODAY, not NOW.
- ND and DI legs come from their last refresh (as-of stamp in the table title); run `/refresh-dhan` or `/refresh-icici` for fresh positions. Their prices are not live.
- Spreads take no stop; only the 2x and 60% alerts on the short leg. Naked shorts keep the 3x stop and the 40% target.
- HK flips are frequent (about 140 of 215 stocks flip within 3 bars); the signal list is information, not an instruction. The backtests show no edge in the cross or the level filters.
- ND, AZ and DI stay separate: this tool reads each broker's own `covered_call_signals.json` and never mixes data between them.
