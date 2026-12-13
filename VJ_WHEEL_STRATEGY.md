# VJ WHEEL strategy (spec agreed 2026-12-13, not built)

Written from the user's own rules, confirmed rule by rule in the 2026-12-13 session. No engine, page or order skill implements it yet. **AZ (Zerodha) only** (user, 2026-12-13: 'only for zerodha, for Dhan I already have my universe, I will stick to that'); ND and DI are not touched. Wheel positions live in their own **Wheel tab** and are exempt from the v3 options alerts, GTT / stop rules and tabs.

## Idea
An equity swing strategy with a defined-risk options accumulation overlay. Equity appreciation is the primary engine; bull put spreads accumulate shares systematically; covered calls monetise a full lot.

## Rules
| # | Rule | Detail |
|---|---|---|
| 1 | Discovery | Universe: NSE F&O stocks. Screen: RSI(14), Wilder, daily close, below 30. Quality, news and sector spread are the user's judgement (the system filters none of it). **The limit of 5 applies only to stocks at a full lot** (covered-call phase). Stocks still under 1 lot have no cap: a new Rs1 lakh wheel opens on every RSI < 30 pick the user makes (user, 2026-12-13: 'I will keep opening 1L positions as long as RSI < 30 signals come in, so that I am earning money of sold puts'). F&O ban blocks entry; a results date inside 7 days is flagged. |
| 2 | Entry | Buy Rs1 lakh of shares (whole shares). Sell 2 lots of the monthly put at 0.15 delta; buy the put one strike below. Bull put credit spread, monthly expiry. |
| 3 | Add | When a daily close is below the short put strike: close the whole spread (book the result), buy another Rs1 lakh of shares, open a fresh 2-lot spread in the next monthly expiry at 0.15 delta with protection one strike below. Fires even if the Supertrend is red and the shares are at a loss. No cap on adds until the shares reach 1 lot. Orders go in the next session. |
| 4 | Equity exit | Supertrend(10,3) on daily closes. Shares in profit and Supertrend turns red: sell the shares and close any open put spread. A short call that is open is left running to its expiry (user's choice, see risks). Shares in loss and Supertrend red: no automatic action. Equity exit and option management are independent otherwise. |
| 5 | Covered calls | When shares held >= 1 F&O lot: no new put spreads (a spread already open runs to expiry). Sell monthly calls at 0.15 delta on 100% of the shares. Assignment is accepted, below cost too (above cost preferred; the rule is the delta). After a call-away, capital is released and discovery restarts. |
| 6 | Capital | Rs50 lakh total, Rs25 lakh guide deployment, 5 full-lot stocks. Not enforced by the system (user: 'dont worry about capital, i will add more'). A tracker should show spread max loss (width x lots) plus share cost per stock, without double-counting. |
| 7 | Target | 0.5% to 2% a month on Rs50 lakh. Aspirational. |
| 8 | Engines | Cash equity primary; put spreads and covered calls secondary. |

Stocks still building toward a lot keep adding even when 5 stocks are already at a full lot (user, 2026-12-13). A broad selloff that puts many stocks under RSI 30 at once is accepted by design: the user accumulates quality stocks when fear is everywhere and picks them himself. The tab shows the open-wheel count and total exposure as information only; nothing blocks.

## State per wheel stock (for the tab)
Symbol, broker, shares and average cost, number of Rs1 lakh adds, open spread (strikes, expiry, credit), open call, realised spread P&L, Supertrend colour, RSI, lots held vs 1 lot. Identified by `zerodha-live/data/wheel.json`, a list of symbols the user adds (everything on that symbol belongs to the wheel).

## Known risks (flagged in design, not blockers)
- A lot is usually Rs4-15 lakh, so reaching 1 lot takes many Rs1 lakh adds; each add follows a realised spread loss while the stock is still falling. No cap until the lot.
- 2 lots of spread is far larger notional than Rs1 lakh of shares; the put side drives early risk.
- Supertrend exit on profit while a call is open leaves a naked short call until expiry (user's explicit choice).
- Averaging down: the swing books dropped averaging (no edge in the backtest); the wheel's edge is untested.
- A 0.15-delta call sits above spot, not above average cost.

## Not decided / to build
- Backtest of the mechanical rules (RSI < 30 entry, daily-close ITM add, Supertrend exit, one-lot switch) with the Black-Scholes proxy: adds per fall, realised spread losses, worst path, how often a lot is reached.
- Wheel tab, `wheel.json`, screen (`RSI < 30` list), alerts (ITM close, add ticket, Supertrend exit, lot reached, call roll). Information first; no orders placed by the system.
