# Daily review of a rules-based systematic trader (for an automated narrator)

Method note: about 12 web searches. Most hits were secondary (blogs, summaries); primary texts (Tharp, Douglas, Carver, Clenow books) were not opened. Where a claim rests on a secondary source it says so. Several questions (daily vs weekly vs monthly cadence, options-spread-specific practice, sector concentration, 'do nothing' days, banned clichés) had no citable source found: they are in Gaps, and anything labelled Inferences is my reasoning, not research. IB/Robot Wealth full page could not be fetched (host not allowed); only the search snippet was used.

## 1. Process adherence vs outcome (avoiding outcome and hindsight bias)

### Takeaway
Judge the day by whether rules were followed and orders executed as the system specified; treat P&L as noise to be reported but not graded. Outcome bias is documented and persists even when people say outcomes should not matter, so the narrator must be built so it cannot grade a decision by its result.

### Cited Findings
- Baron and Hershey (1988): subjects rated decisions with good outcomes as better and the decision maker as more competent, although outcome did not change decision quality; the bias appeared even when subjects said outcome should not matter — [Baron & Hershey 1988 PDF](https://bear.warrington.ufl.edu/brenner/mar7588/Papers/baron-hershey-jpsp1988.pdf); summary via [Penn page](https://www.sas.upenn.edu/%7Ebaron/papers.htm/judg.html)
- A 2023 pre-registered replication (N = 692) reproduced the direction of the bias; the original sample was too small to estimate effect size; original scenarios were limited to medical and gambling decisions — [Aiyer et al. replication](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC12372742/)
- Annie Duke's "resulting": using outcome quality as a perfect signal for decision quality; she says the correlation is "not even close" to one — [Wharton summary](https://global.wharton.upenn.edu/story/how-to-learn-from-wins-and-losses-and-other-lessons-from-poker/); [Big Think](https://bigthink.com/?p=597233)
- Four-way framing: good decision/bad result = "bad beat"; bad decision/good result = "dumb luck" that can teach repeat mistakes — [ASA Amstat column](https://magazine.amstat.org/blog/2026/06/01/processoutcome/)
- Duke's remedy: analyse the decision process before the outcome is known, or get a review from someone not told the result — [Big Think outcome-blind analysis](https://bigthink.com/?p=596085)
- Mark Douglas (secondary summaries only): consistent traders think in terms of process (execute the edge, manage risk, stay disciplined, let probabilities play out); the less you need any one trade to work, the better you perform — [TraderLion review](https://traderlion.com/trading-books/trading-in-the-zone/); [Trade That Swing takeaways](https://tradethatswing.com/key-takeaways-from-trading-in-the-zone-by-mark-douglas/)
- Munger: checklists redirect wandering attention systematically and are best used at the end to backstop yourself; each investor should build one from their own mistakes — [Jason Zweig](https://jasonzweig.com/make-a-list-check-it-twice/). Gawande distinction: READ-DO (follow step by step) vs DO-CONFIRM (act, then verify) — [DEV summary](https://dev.to/william_geo/the-checklist-manifesto-applied-to-personal-finance-51p3) (a blogger's reading, not Gawande directly)
- Disposition effect (hold losers, sell winners) is a documented retail bias; sophistication and experience reduce loss-reluctance — [Odean 1998](https://faculty.haas.berkeley.edu/odean/papers/disposition/disposition.html); [Feng & Seasholes 2005](https://www.cis.upenn.edu/~mkearns/finread/feng_seasholes_RoF_2005.pdf)

### Inferences
- Use a 2x2 in the narrator's head, never print it as a lesson: rules followed / not followed x P&L up / down. Only the "rules not followed" row gets a finding; "followed, lost" and "followed, won" both read "as designed".
- Score adherence as a count from code (signals generated vs orders placed vs fills, stops/GTTs present, exits taken when the exit rule fired), as the project already does, and have the model narrate the count, not invent it. This is a DO-CONFIRM style check run after the fact.
- Hindsight guard: the narrator should not write "should have", "would have", or reason from the close backwards to what the entry "missed". Any counterfactual must be stated as a rule check (what the rule said at decision time), not what price did later.
- For this system specifically, a Supertrend-red exit on a position that then recovers is a correct exit, and a skipped entry that then rallies is a leak only if the rule had signalled it.
- Disposition effect is the exact failure a trend system with "exit whole position, any P&L" guards against: flag any held-through-red or trimmed-winner deviation as an adherence breach, neutrally.

### Gaps
- No primary Mark Douglas text or Van Tharp text on adherence scoring was retrieved; no published adherence-score formula found. The code-counted score is a design choice, not a cited standard.
- Duke's own book not opened; Munger checklist quotes are via Zweig's column.

## 2. Expected vs actual, sample-size humility, expectancy and drawdown context (trend following, ~41% win rate)

### Takeaway
One day, one week or a few trades say almost nothing about edge. Compare against the backtest distribution (expectancy, win rate, drawdown, holding profile) and label the evidence tier; a 41% win rate and a flat or red day are expected features, not warnings.

### Cited Findings
- Van Tharp: expectancy = average R-multiple; a sample of roughly 30 to 100 trades is needed for expectancy to be a usable guide, and 10 is too few — via [Traders.com Tharp article](https://www.traders.com/Documentation/FEEDbk_docs/2007/01/Abstracts_new/Tharp/tharp.html) and a secondary roundup [LuxAlgo SQN](https://www.luxalgo.com/library/concept/sqn/)
- SQN = sqrt(n) x mean R / SD of R; sqrt(n) inflates it for high trade counts, some cap n at 100; bands (2.5-3 good, 3-5 excellent) are attributed to Tharp by a secondary source and I could not confirm them against Tharp; values far above 5 more often signal overfitting — [LuxAlgo SQN](https://www.luxalgo.com/library/concept/sqn/)
- One blog argues R-multiple distributions need hundreds to thousands of trades — [TradingView post](https://fr.tradingview.com/chart/ESU2022/2BTfafRw-R-Multiple-Distributions-The-Mathematics-of-Successful-Trading) (a stricter, unreferenced view)
- Robot Wealth (via IBKR Campus), as summarised by search: a five-year window may not diagnose current performance and a three-month window tells you almost nothing; the right decision rule is probabilistic, not binary — [IBKR Campus](https://www.interactivebrokers.com/campus/ibkr-quant-news/why-you-cant-tell-if-your-strategy-stopped-working-statistically-speaking/) (snippet only; page not fetched)
- Carver (book summary): restrict the number of rules/variants unless you have many years of data; fit only where differences are statistically significant; do not judge on Sharpe alone because negative-skew rules look better than they are — [CXO Advisory notes on Systematic Trading](https://www.cxoadvisory.com/big-ideas/a-few-notes-on-systematic-trading)
- Trend-following profit per trade has an option-like asymmetric shape and "trend followers lose more often than they gain"; a six-strategy test saw a best win rate of about 42% — [Bouchaud et al. arXiv](https://arxiv.org/abs/physics/0508104); [AAO Research](https://aaoresearch.substack.com/p/the-brutal-truth-about-trend-following); CFM paper on right tails [CFM](https://cfm.com/wp-content/uploads/2022/12/188-2018-Making-fat-right-tails-fatter-with-trend-following-most-of-the-time.pdf)
- Man Group places a drawdown in the history of rolling 12-month trend returns to judge whether it is unusual (rolling 12m at -18.6% to Apr 2025 in its data); trend returns are positively skewed, equities negatively — [Man Group "Is this time different"](https://www.man.com/insights/is-this-time-different); [Man on skew](https://www.man.com/insights/trend-following-different-point-skew)
- Deterministic rules let you set semi-reasonable expectations; time to recover is a separate metric from depth — [Newfound "speed limit of trend"](https://blog.thinknewfound.com/2019/04/the-speed-limit-of-trend/); [O'Reilly Clenow-series chapter](https://www.oreilly.com/library/view/trend-following-with/9781118890974/OEBPS/c08.xhtml)
- Greyserman (via Advisor Perspectives): investors misjudge performance because of a bias for frequent small wins over rare large gains — [Advisor Perspectives](https://www.advisorperspectives.com/commentaries/2025/05/07/trend-followings-tricky-tradeoffs)

### Inferences
- Frame a day's realised P&L as "one draw from a distribution whose mean is carried by a few large winners": report closed trades today, number of winners/losers, and whether a loss was a normal-sized stop-out vs outside the backtest loss range. Do not state a win rate from a day or month; at 41% a 10-trade run of 2 wins is ordinary.
- Quote the backtest as a range, not a target (project notes: ~20% CAGR, ~-15% drawdown forward; 10y 28%/-15.4% is survivorship-flattered). Compare live drawdown to the backtest drawdown and its duration, and say "inside" or "outside" the range.
- Use the code evidence tiers (under 10 anecdote, 10-29 weak, 30+ moderate) in a fixed phrase and ban rule-change advice below 30 closed trades. Tharp's 30-100 supports the 30 floor; the stricter blog view supports saying even 30+ is "moderate", never "proven".
- Expected-vs-actual should be about distribution position (percentile vs matched backtest pool), not a point comparison.
- What goes in a daily note: adherence count, today's closed trades vs normal range, open-risk and event items, drawdown vs backtest band. Left out: win rate, Sharpe/SQN, rule-change ideas, month-to-date narratives, 'edge is working/broken' verdicts (these are weekly/monthly or 30+ trade items).

### Gaps
- Could not find a source giving expected max drawdown or duration for a 41% win-rate, PF ~2 system; this needs the project's own backtest simulation.
- No published description of a professional (Man AHL / Winton / AQR) daily review template was found; the daily/weekly/monthly split is not sourced. The tiering above is inference.
- Clenow's own win-rate / skew passages were not retrieved.

## 3. Options selling: tail-risk framing, spreads vs naked, stop/GTT discipline

### Takeaway
Short premium has many small wins and rare large losses; a good day proves little, a bad day is the system's real shape. Review should focus on structure (hedged or naked), stop/target presence, distance to strikes and events, not on the day's premium collected.

### Cited Findings
- Taleb: a payoff of small regular gains with a small chance of catastrophic loss looks reliable for a long time while risk of ruin approaches certainty over time ("Taleb distribution"); option sellers are "nickels in front of a steamroller"; Niederhoffer's naked-option fund was wiped out by a single event — [Wikipedia: Taleb distribution](https://en.wikipedia.com/wiki/Taleb_distribution); [Mauldin](https://www.mauldineconomics.com/the-10th-man/odds-on-my-d.c)
- Counterpoint: AQR finds volatility selling and carry have earned higher average returns consistent with a compensated risk, and argues Taleb's 1987/2008 examples are selective — [AQR author response](https://www.aqr.com/insights/research/journal-article/do-financial-markets-reward-buying-or-selling-insurance-and-lottery-tickets-author-response?aqrPDF=1)
- Carver: negatively skewed rules look better on Sharpe than they are — [CXO Advisory](https://www.cxoadvisory.com/big-ideas/a-few-notes-on-systematic-trading)

### Inferences
- Both camps agree the loss is rare and large; the review's job is to keep the distribution visible: say what the worst case is for the open book (stress grid in project facts), not what premium decayed today.
- Spreads cap loss at width minus credit; naked shorts do not. The narrator should list naked/unhedged shorts and any short without its stop or target as findings, spreads by count only. A day in which a stop fired is a process success if the stop was the rule, even at a loss; a day with no losses and a naked short without a stop is a process failure.
- Never celebrate premium decay or "theta collected"; it is expected behaviour and invites exactly the complacency Taleb describes. Mention a win only as "target hit as designed".
- Report open-book risk against capital with the event calendar (results, ex-dividend) by stock, leg, date.

### Gaps
- No source found on spread-vs-naked review metrics, GTT/stop discipline practice, or ex-dividend early-assignment/ex-date handling in review notes; these rest on project rules, not research.
- No source on India F&O-specific review practice.

## 4. Concentration, event risk, and 'do nothing' days

### Takeaway
No citable practitioner source was found for these; treat as design inference.

### Cited Findings
- None retrieved with reliable support (searches focused on other questions). Checklist literature supports a short, fixed pre-set list of risk items checked every day — [Zweig on Munger](https://jasonzweig.com/make-a-list-check-it-twice/)

### Inferences
- A fixed daily risk block: top sector share of open exposure, number of positions in one sector, open shorts with an event inside the window, naked shorts. Say "no change" explicitly when none.
- 'Do nothing' days are the expected state of a long-horizon trend system: the correct note is one or two lines ("no signals, no exits, nothing to do, all rules followed"). Padding a quiet day with commentary invites over-trading and narrative-fitting. Douglas-style process framing supports valuing not acting when the rules say not to.
- An event risk line names stock, leg, date and the rule that applies (e.g. close inside 7 days); it states the rule, not a prediction of the result.

### Gaps
- No sourced evidence on sector concentration thresholds, event-risk review practice, or 'do nothing' days; not found in this research.

## 5. Dividend-accumulation review (yield on cost, income vs target, weekly rule adds)

### Takeaway
Yield on cost is a tracking figure, not a measure of how well the holding is doing; pair it with yield on current value and report income against the target as progress, with the weekly rule-based add judged by whether the rule fired and was executed.

### Cited Findings
- YOC = annual dividend / original cost; yield = annual dividend / current price; sources agree YOC is useful for tracking dividend growth but misleading as a measure of current income or performance, ignores total return and assumes the dividend is maintained; two investors with different cost bases have identical future returns — [MoneySense](https://www.moneysense.ca/?p=10629); [Dividend.com](https://dividend.com/how-to-invest/what-is-yield-on-cost); [Freedom Isn't Free](https://freedomisntfree.co.uk/articles/is-yield-on-cost-useful); [FourWeekMBA](https://fourweekmba.com/yield-on-cost/)
- Dividend.com advises not mixing YOC and current yield; current yield on market value is the guide for current income and valuation — [Dividend.com](https://dividend.com/how-to-invest/using-yield-on-cost-to-evaluate-your-dividend-stocks)

### Inferences
- Daily DI note (weekends only in this project): signal fired or not, shares for the weekly add executed or not, income run-rate vs the annual target as percent, change in run-rate caused by adds, one-off dividends flagged separately, dividend-cut risk named by stock. Both YOC and value-yield shown, labelled; no verdict from YOC alone.
- A new 52-week low entry that loses money after buying is not a rule failure; a missed weekly signal or an add beyond the rule is.
- Do not compare progress to the target as a pace judgement over days; income arrives in lumps at ex-dates.

### Gaps
- Sources are blogs and advisers, not research; no source on weekly rule-based accumulation reviews.

## 6. Tone and wording

### Takeaway
No source on narrator style was found; the guidance below is inferred from the outcome-bias and checklist literature plus the project's own rules.

### Cited Findings
- Duke recommends outcome-blind analysis, which implies describing decisions in rule terms before mentioning results — [Big Think](https://bigthink.com/?p=596085)
- Douglas-style process language (execute the edge, let probabilities play out) is common in the trading-psychology literature — [TraderLion](https://traderlion.com/trading-books/trading-in-the-zone/)

### Inferences
- Patterns to use: "Rule fired, order placed, fill at X." "N of N signals executed." "Loss within the normal range of the backtest." "Evidence tier: anecdote (n=6); no rule change warranted." "Nothing to do today."
- Quotable principles to embed: A good decision can lose; a bad decision can win. One day is one draw. Judge the rule check before the P&L. No advice to change a rule on fewer than 30 closed trades. Naked shorts and missing stops outrank everything else.
- Ban list: "great day/rough day", "keep it up", "stay disciplined/patient" as exhortation, "trust the process", "the market gave", "luck/unlucky" as explanation, "should have", "missed out", "edge is working/broken", "on track", exclamation marks, emoji, praise or consolation, any numbers not in the computed facts, win-rate claims from a short window, and rule-change suggestions below 30 trades.
- Peer tone: state the fact, state the rule, flag the single exception, stop. No reassurance after a loss; no celebration after a win.

### Gaps
- No sourced style guide for automated trading reviews; the ban list is my own and unvalidated.
