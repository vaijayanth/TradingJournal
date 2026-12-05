---
name: option-scan
description: Read-only intraday Heikin-Ashi (HK) scan of every Nifty F&O stock plus Nifty and Bank Nifty - v3 entry / add signals (clean candle on a 21 EMA cross or flip), Hedge and Release signals - with a delta price cache so it can run many times a day, the F&O ban list called out, and one action table each for the user's AZ (Zerodha), ND (Dhan) and DI (ICICI) option positions. Places nothing. Use when the user says "option scan", "/option-scan", "scan the market", "any HK signals", "F&O ban check", or wants to know what to do with open option positions during the session.
---

# option-scan - HK signals, F&O ban and position actions (read-only)

Places, cancels and changes nothing. Information plus the option rules in `CLAUDE.md`: the v3 signals (clean-candle entry / add on a 21 EMA cross or colour flip, Hedge signal, Release signal) and the unchanged exits (spread 2x / 60%, naked 3x stop and 70% decay, strike, event, expiry, F&O ban). The old `HA exit` and level-break rules are retired. It writes only `option-scan/cache/` (git-ignored). Safe to run many times a day.

## Steps
1. **Live bars (one call, always) from Dhan (user, 2026-12-04).** Dhan `market_data_agent_tool` action `ohlc` with `{"NSE_EQ": [<security_id of every F&O stock>]}`; save the raw text to a scratch file. Ids come from `dhan-live/data/dhan_security_ids.json`, `cc_config.json` and `option-scan/data/dhan_ids.json`; a stock with no id is looked up once with Dhan `search_agent_tool` (`<SYMBOL>-EQ`, NSE_EQ id) and added to `option-scan/data/dhan_ids.json`. Stocks or indices with no Dhan bar fall back to Yahoo (and the header says how many lag). If Dhan is signed out, say so; a Zerodha `market ohlc` JSON file is accepted too (auto-detected).
2. **AZ positions (optional, when the user wants live P&L).** Zerodha `portfolio` mode `positions` (no limit) saved to a file, passed as `--az-positions`. Without it the AZ legs come from the last `/refresh-zerodha` and carry an as-of stamp.
3. **Run.** `python option-scan/scan.py --live-file <ohlc file> [--az-positions <positions file>] --json <scratch>/scan.json` (`--all` lists unclean and older signal rows too; `--limit N` caps the terminal signal table; `--no-net` uses only the cache).
4. **Publish the page (user, 2026-12-04: better tables).** `python option-scan/render_html.py <scratch>/scan.json <scratch>/option_scan.html`, then Artifact `publish` of that file with `url` = the address in `option-scan/data/page_url.txt` (it keeps the same link; a first-ever run without that file publishes a new artifact and stores its URL there). The page holds the F&O ban table, the ND / AZ / DI position tables (sortable, filter by urgency) and the HK signal table, in the TradeIQ design system (private; only the owner opens it).
5. **Reply short (no tables repeated).** One line with the page link and the scan time, then only: the F&O ban stocks with the broker holding them, the counts per broker (legs to close NOW / today), the top 3 to 5 NOW actions per broker by name, and the count of new signals. If the page could not be published, print the scan.py tables instead.
6. Close with `Your actions` (one table per broker that has work, max 4 rows each, ND then AZ then DI), then one `Next step:` line. Order skills and GTT skills are the user's to invoke; this skill never places anything.

## How the delta works
`cache/daily.json` holds completed daily bars per instrument. The first run seeds about 400 days; later runs download only bars after the last cached date and recheck at most every 30 minutes. The forming bar comes from the Dhan ohlc call (open / high / low / last), so no full history is pulled in the session. When the market is closed and Yahoo's last row has no close yet, the live feed's last price is used as that session's close.

## Rules and caveats
- Dhan's `ohlc` returns O/H/L = 0 outside market hours (last price only, checked 2026-12-04, LTPs equal Zerodha's closes). After the close the scan keeps the O/H/L of Yahoo's unfinished session row (cached as `partial`) and takes only the close from Dhan; during the session Dhan's O/H/L feed the forming bar (not yet seen live: confirm on the first in-session run).
- Signals mirror the engines (`_flip_pivots`, `_ha_setups`, v3 rules) in an own copy; `python option-scan/test_scan.py` is the self-test. Validated 2026-12-04: HA colour matches the AZ engine on 215 of 215 stocks.
- v3 entries need a CLEAN candle (wick against the trend <= 5% of the HA range, body >= 20%): clean red below the 21 EMA on a cross down or a flip to red = call sale (CS); mirror = BPS; 'Add' when that side is already open at any broker. Signals only: no strike, delta or size. Hedge signal (short without its hedge, clean candle against it) and Release signal (hedge held, original direction back) show in the broker position tables.
- Today's forming colour is PROVISIONAL (marked 'today so far'); the confirmed colour after 15:45 IST is the one that counts. Provisional hedge signals show as TODAY, not NOW.
- ND and DI legs come from their last refresh (as-of stamp in the table title); run `/refresh-dhan` or `/refresh-icici` for fresh positions. Their prices are not live.
- Spreads take no stop; only the 2x and 60% alerts on the short leg. Naked shorts keep the 3x stop and the 30%-of-sold target (70% decay).
- HK flips are frequent (about 140 of 215 stocks flip within 3 bars); the signal list is information, not an instruction. The backtests show no edge in the cross or the level filters.
- ND, AZ and DI stay separate: this tool reads each broker's own `covered_call_signals.json` and never mixes data between them.
