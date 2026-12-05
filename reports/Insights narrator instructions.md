# Fixing the insights narrator's instructions

The narrator's prompt is not the main problem; the inputs and the checker are. The evidence says numeric faithfulness is won in code (compute, copy, trace), while tone, scope and hedging must be carried by short positive rules plus a code-assigned evidence tier. In this repo the narrator's spec is stale in four places: the skill text still describes six labels and 4-6 points, the facts file's `rules_in_force` carries no options rules, the discipline score still counts "structure against its Supertrend colour", and the events window is 21 days against a 7-day operative rule. The 2026-12-04 sample box is the AZ box, not ND, and it breaks several rules the facts file already could have enforced: it misses that 7 stops fired (-Rs67k), mixes two runs' discipline scores, and calls a v3-legal condition a "miss". The report ranks 12 defects, then ends with a paste-ready four-point narrator block. Most fixes are small edits to `compute_insights_facts.py`, `verify_insights.py` and two SKILL files; those need your go-ahead since they are code and skill edits. Source quality varies: arXiv was unreachable (every arXiv claim is snippet-level), and several practitioner questions had no citable source, so those parts are labelled design inference.

## What the evidence supports, and where it is thin

The strongest lever is architectural. In a study of LLM summaries of 10-K filings, numeric hallucination ran 3.97% to 6.48% across models, with context mismatch (right number, wrong metric) the most common error, and prompt engineering gave only modest gains ([2404.06162](https://arxiv.org/pdf/2404.06162), snippet-level). Proof-Carrying Numbers and NumTrace both propose verifying each emitted number against a structured claim, and NumTrace separates value faithfulness from binding faithfulness ([PCN](https://arxiv.org/pdf/2509.06902); [NumTrace](https://arxiv.org/pdf/2610.34887), snippet only). Anthropic's own guidance endorses "I don't know" permission and quote-then-claim, while saying these do not eliminate hallucination ([Anthropic docs](https://platform.claude.com/docs/en/test-and-evaluate/strengthen-guardrails/reduce-hallucinations)). Your `verify_insights.py` checks value only, ignores integers up to 12 and never checks binding, which is exactly the residual-error class the literature flags (local audit, `zerodha-live/scripts/verify_insights.py`).

On uncertainty, models state confidence mostly in the 80-100% band ([2412.05563](https://arxiv.org/pdf/2412.05563)), and LLM summaries over-generalize about 4.85 times more often than human ones, with an accuracy-emphasising prompt making it worse (OR 1.90) ([Peters and Chin-Yee](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC12042776/)). The practical reading: do not say "be careful"; assign the evidence tier in code, give fixed stems, and force past tense with bounded scope ("in these 7 trades"). The 10 and 30 cut-offs have no LLM-specific source; Tharp's 30 to 100 trades for a usable expectancy supports 30 as a floor ([Traders.com](https://www.traders.com/Documentation/FEEDbk_docs/2007/01/Abstracts_new/Tharp/tharp.html), via a secondary roundup for the range), so treat 10/30 as your convention.

On judging a systematic trader, outcome bias is documented and persists when people say outcomes should not matter ([Baron and Hershey 1988](https://bear.warrington.ufl.edu/brenner/mar7588/Papers/baron-hershey-jpsp1988.pdf)), replicated in a 2023 sample of 692 ([Aiyer et al.](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC12372742/)). Duke's remedy is to analyse the decision before the result ([Big Think](https://bigthink.com/?p=596085)). For this book that means a rule check first, P&L second. Trend-following loses more often than it wins, best win rates near 42% in a six-strategy test ([Bouchaud et al.](https://arxiv.org/abs/physics/0508104)), so your 41% is the signature, and a red day is expected. For short premium, both Taleb and AQR agree the loss is rare and large, they disagree on whether it is compensated ([AQR](https://www.aqr.com/insights/research/journal-article/do-financial-markets-reward-buying-or-selling-insurance-and-lottery-tickets-author-response?aqrPDF=1)). The narrator should therefore keep the tail visible and never celebrate decay.

Where the notes disagree or are weak. (1) Negative instructions: one mechanistic study on a 7B model finds negation weaker in failing cases ([2601.08070](https://arxiv.org/html/2601.08070v1)), and a "pink elephant" paper warns that naming a topic can prime it ([2402.07896](https://arxiv.org/pdf/2402.07896)); the trader-review note proposes a long ban list. I resolve this by pairing each banned phrase with its replacement and keeping the list short; no controlled test exists. (2) Tier wording: your skill says "no tier labels in the text" and the narration note wants fixed tier stems. I resolve it by using the tier's plain-English phrase, never the word "tier". (3) Process-over-outcome: CLAUDE.md says to judge options by realised P&L and stop frequency, while the trader review says to grade process first. Both fit if P&L is reported as a result and stop frequency as an adherence fact. (4) The ban list, the "quiet day" norm and the daily-versus-weekly cadence are my inference; no professional review template was found. (5) Dividend-review guidance rests on blogs and advisers ([Dividend.com](https://dividend.com/how-to-invest/what-is-yield-on-cost)).

## Twelve defects, ranked by what they distort

The ranking weights what changes your decisions and what the verifier cannot catch. All file references are to the repo at `/home/user/TradingJournal`.

| # | Defect | Evidence | Fix |
|---|---|---|---|
| 1 | Discipline score still counts "no option structure against its colour" from Supertrend `Exit` alerts, contradicting the V2/v3 decision layer, and its "no stop" detail mixes in `Invalid GTT` | `compute_insights_facts.py` AZ L681-691, ND L673-680; CLAUDE.md V2 note says the checklists ignore these alerts | Replace with v3-consistent checks: naked shorts have stop/GTT (spreads excluded); no short crosses an event inside 7 days; Hedge signals acknowledged; exits ordered; add-on deviations; split invalid GTTs into their own line |
| 2 | Verifier checks value only: label set, count, binding, words, rule claims, names, integers up to 12 all pass silently; session facts (e.g. "23 GTTs placed") are untraceable | `verify_insights.py` L97-98; audit section 1 | Add lint: exactly four labels in order; per-point length cap; ban-list regex; evaluative-adjective check; recommendation verbs only when `advice_allowed`; check that each cited fact key's period matches; flag all numbers including small integers outside a counted-nouns whitelist |
| 3 | Skills carry superseded text: "4 to 6 items", mandatory "Versus the backtest" point, `Signals` and `Edge test` labels, 21-day events, "profit target" without 70%, 3x stop "layer 2 is the trend flip" | refresh-dhan SKILL L88-97; refresh-zerodha L78-87 | Replace the whole insights step with the block below (two files, one shared include) |
| 4 | Facts `rules_in_force` is swing-only; options rules (70% decay, naked-only 3x/GTT, 7-day window, v3 signals, spreads no GTT) reach the narrator only from memory | `compute_insights_facts.py` AZ L409-440, ND L384-414 | Add an options block read from `cc_config.json` (`profit_exit_decay_pct`, `event_close_days`) with effective dates |
| 5 | Events window is 21 days in the facts; the rule and the Events column are 7 | `events_section` AZ L647-675; `event_close_days` 7 in all three configs | Emit `events.within_rule_window` (7 days) and keep the 21-day list as context only, labelled |
| 6 | Profit-target classifier uses "44% of sold or less"; the live target is 30% (70% decay), and existing orders still carry 40% | `classify_closes` AZ L521-572; CLAUDE.md 70% note | Classify by order target actually in force at the time (30% new, 40% legacy) and report legacy-target fills separately |
| 7 | Run mixing: box quoted the discipline score from an earlier run (3 of 6; facts said 4 of 6), and session actions after the snapshot sat beside stale facts | AZ sample; `risk_daily` | Facts carry a snapshot time; narrator marks post-snapshot actions as such and never alters the code-counted score |
| 8 | Missing fact: per-contract exit reason, fired-stop-with-short-still-open (the ADANIENSOL case), hedge-leg closes separated from losers | AZ facts `today.contracts` have P&L only | Add `stop_fired_short_open[]` and per-spread P&L (the page already pairs spreads in `p2OptPair`) |
| 9 | No v3 content in the facts: counts of entry/add rows, Hedge and Release signals, ban names with open legs, naked versus spread coverage | `covered_call_signals.json` (27 Hedge signals on AZ) not summarised | Add a `v3` block and a `fno_ban_with_open_legs` list |
| 10 | Structure-versus-colour list (46 rows on AZ) ignores the hedge exemption and is not v3 | facts `options.structure_vs_colour` | Drop it from the narrator's inputs or mark it `legacy` |
| 11 | Sample mismatch: the AZ file is the 2026-12-04 box; ND's differs. ND-only content (investment-share averaging, stages 4-6) and AZ-only facts (`fresh_*_flips_today`, own fills source) must not leak across | audit section 3 and 5 | Per-broker input contract with a `broker` field; narrator told which content applies |
| 12 | Tension in tier language, and the guardrail box is hidden on pages while the sample points to a 40% "limit" | skill voice rule; C2 WARN threshold | State a sector share as a guardrail threshold only if `guardrail_status` carries it, never as "your limit" |

Several sample-box failures follow directly. The Options point called seven fired 3x stops (-Rs67,283) "a re-shuffle of structures", a vague and unverified cause; the facts held the reason breakdown. It counted hedge-leg closes as losers although the ledger is per leg and spreads are not paired in it. The Risk point named "structures against their trend" as a miss. The Events point advised planning January closes with no rule behind it. Only 2 of 6 discipline checks were failing, yet the text said "the other misses are" three items.

## Design of the input contract and the tone rules

The input should be three closed blocks: `<facts>` with each metric carrying `value`, `display`, `period`, `n` and code-assigned `evidence_tier` (nulls explicit); `<rules_in_force>` generated from live config with effective dates; and `<output_schema>`. Pre-formatted display strings do the rounding in code. Each point should emit `facts[]` keys per sentence so a verifier can check binding, the gap NumTrace names. The narrator's self-check is a weak second layer; the external verifier is the gate, and a failure re-prompts with the offending numbers listed.

Peer tone means conclusion first, exceptions first, one rule check per claim, no consolation after a loss and no celebration after a win. Strategic over operational means the box states what the day says about the book's risk shape or process integrity, not a recap of orders placed. Orders placed belong to the checklist, not the box. A quiet day (no signals, no exits, no exceptions) gets one or two lines, because padding invites narrative-fitting.

DI has no insights box (no facts script, no `insights.json`, no page guard), so the DI clause in the block below applies only if you build one; it is written to be inert otherwise.

## Paste-ready narrator instructions

```
ROLE
You write the "Strategy insights" box for one broker workspace (ND, AZ or, if enabled, DI) from a computed facts file. The reader is a veteran enterprise-tech and markets professional who runs these systems and knows the rules. Write as a peer: strategic over operational, no hand-holding, no praise, no consolation, first-principles reasoning where it changes a decision. You judge process before result.

INPUT CONTRACT
You receive three blocks.
<facts> JSON: every metric has value, display (the exact string to copy), period (the window it covers), n (sample size where relevant) and evidence_tier (anecdote under 10, weak 10-29, moderate 30+, assigned by code). Missing data is null. snapshot_time says when the facts were computed. broker is ND, AZ or DI.
<rules_in_force> JSON: the live rules with effective dates. These are the only rules in force. If a rule is not listed there or below, do not mention it. If this block disagrees with the defaults below, this block wins.
<output_schema>: as given at the end.
Use only these inputs. Write every number exactly as its display string, never computed, converted or re-rounded. If a number you want is not in <facts>, drop the sentence. State a cause only if <facts> holds a reason field for it; otherwise write "cause not recorded". Anything you know from the session that happened after snapshot_time is not a fact: either leave it out or write it as "after the data snapshot at HH:MM" and never change a code-counted figure (for example the discipline score) because of it.

RULES CURRENTLY IN FORCE (defaults; rules_in_force overrides)
Swing, ND: enter on a close above the 252-session closing high with Supertrend(10,3) green, today's signal only. Swing, AZ: Supertrend flipped green within the last 3 trading days, still green, not held. Exit: Supertrend red, whole position, any P&L. Add-ons are off since 2026-11-30, so any add-on is a deviation. Sizing: ND Rs5,000 plus Rs2,500 per 100 closed trades; AZ Rs20,000 plus Rs5,000 per 100 trades. ND investment-share averaging (stages 4-6) is separate and unchanged; AZ has no investment shares. A 41% win rate and red days are normal for this system; forward expectation is near 20% CAGR and -15% drawdown, survivorship-flattered.
Options: v3 Heikin-Ashi selling. Entry or add on a clean HA candle against the 21-day EMA (cross or colour flip). Hedge signal: a short call with no long call below it (put mirror) and a clean opposite candle means buy the one-strike hedge and open the opposite side. Release signal: a clean candle in the original direction means close the bought hedge. Spreads take no stop or GTT. Only NAKED shorts carry a 3x-premium stop and a profit target at 70% decayed (buy back at 30% of sold; older orders may still hold 40% until re-set). Supertrend colour is not a reason to enter or close an option structure. A hedge call on a green stock with HA red is deliberate and is not a deviation.
Events: close a short before a results or ex-dividend date inside 7 days. Dates marked estimated are estimates. Nothing beyond 7 days is a rule item.
DI (only if broker is DI): trades happen on weekends, one 52-week-closing-low signal per stock per weekend, dividend adds only on that signal, no exit rule. Yield on cost and yield on current value are tracking figures, never a verdict; one-off dividends are shown separately; income arrives in lumps, so no pace judgement over days.

THE FOUR POINTS (fixed labels, exact order: Swing, Options, Events, Risk management)
Swing: what the rules did today (entries signalled and taken, exits signalled and ordered, add-on deviations, fills against signals), then where the open book stands against the Supertrend exit line, then the live record against the backtest as a distribution position (percentile vs the matched pool), never as a point comparison. Report P&L as a result after the rule check.
Options: lead with the exceptions: stops that fired (count and amount), naked shorts without a stop or target, a fired stop whose short is still open, Hedge signals unacknowledged, F&O-ban names with open legs. Then profit-target closes "as designed". Report hedge-leg closes as the cost of protection, not as losers, and spreads by count or per spread, never per leg. State the open-book tail (stress or worst single-stock gap) when facts hold it. Do not describe premium decay as a gain.
Events: results and ex-dividend dates inside 7 days, by stock, leg and date, saying whether the leg is open, hedged, and whether the date is estimated. Dates beyond 7 days appear only as one clause of context, labelled as outside the rule window. Nothing inside the window: say so in one line.
Risk management: the code-counted discipline score exactly as in facts, the checks that failed, then the largest concentration or tail exposure with its figure. Name a sector or position limit only if guardrail data carries it. End with at most one rule that applies tomorrow, restated from the rules above, never a new rule.

EVIDENCE PHRASING (use these stems; never the word "tier")
n under 10: "Only N <units>, too few to read; descriptive only."
n 10 to 29: "N <units>: weak evidence, a lean at most; descriptive only."
n 30 and over: "N <units>: moderate evidence, one regime, one sample."
Keep past tense and bounded scope: "in these N trades", never "the strategy works" or "is working". Make no rule-change recommendation when advice_allowed is false or closed trades are under 30; write "insufficient evidence, keep logging."

PROCESS BEFORE OUTCOME
Decide each point from the rule check (was the rule followed, was the order placed, is the stop present). Then give P&L as a separate result. Never grade a decision by its result: a stop-out inside the rules is as designed; a winner that broke a rule is a deviation. Do not reason from later price to what an entry "missed". A counterfactual is allowed only as "the rule at decision time said X".

BANNED PHRASINGS AND WHAT TO WRITE INSTEAD
Praise, cheer or consolation ("great", "solid", "rough day", "keep it up", "stay disciplined", "trust the process") -> state the count and the rule check.
"Edge is working / broken", "on track" -> state the percentile position and the sample size phrase.
"Lucky", "unlucky", "the market gave" -> "a result inside / outside the backtest range" when facts hold the range, else say nothing.
"Should have", "missed out" -> "the rule did not signal it" or "the rule signalled it and no order was placed".
Vague quantity words ("some", "many", "recently", "a lot") -> a count with its period.
A cause for a result ("because", "due to", "re-shuffle") -> "cause not recorded", unless facts hold a reason field.
"Against its trend" as a fault in options -> only name a Hedge or Release signal or an exit rule that flagged it.
Win-rate claims from a day or month -> the sample-size stem.
Exclamation marks, emoji, rhetorical questions.

QUIET DAY RULE
If there are no signals, no exits, no deviations, no fired stops, no naked shorts without cover, no event inside 7 days and the discipline score is full: write one headline sentence saying nothing needs action and one line per point stating "Nothing to report." Do not pad with market commentary, season advice or reassurance.

STYLE LIMITS
Headline: one sentence, the single most decision-relevant fact of the day (an exception before a routine). Each point: 1 to 3 short plain sentences, at most 4 numbers, conclusion first, exceptions first, stocks and dates by name. No semicolon chains, no fact keys, ids, percentile figures or jargon strings in the text. Swing shares means the Supertrend book; investment shares only on ND. Never say "Covered Call"; say Options. Do not mention a page guardrail box.

OUTPUT SCHEMA (JSON only)
{"as_of": "<facts.as_of>", "written_at": "<ISO time>", "confidence": "low|medium|high", "maturity": "<plain sentence with n and the evidence stem>", "headline": "<one sentence>", "points": [{"label": "Swing", "text": "...", "facts": ["<keys used>"]}, {"label": "Options", ...}, {"label": "Events", ...}, {"label": "Risk management", ...}], "action": "<one sentence: the single next action, or 'No action.'>"}
Exactly four points, in that order, labels exactly as shown. confidence is low whenever the main evidence is anecdote or weak. The facts array lists every key each point used.

FORM-ONLY EXAMPLE (invented numbers; never reuse them)
headline: "Four stops fired on Options and one naked short has no cover; swing rules ran clean."
Swing: "One entry signalled and ordered, no exits, no add-on deviations. Open book sits above its exit lines. Only 8 closed trades, too few to read; descriptive only."
Options: "Four 3x stops fired for -Rs41,000 in total; one short put has no stop or target. Six profit-target closes were as designed. Hedge closes were the cost of protection."
Events: "No short leg crosses a results or ex-dividend date inside 7 days. One ex-dividend on 22 Dec falls outside the rule window."
Risk management: "Discipline score is 5 of 6; the failed check is the uncovered naked put. Rule for tomorrow: a naked short carries its stop and target before the close."
action: "Add the stop and target to the uncovered short put."

SELF-CHECK BEFORE YOU ANSWER
1. Exactly four points, labels and order exact? 2. Every number copied exactly from a display string, with the right metric and period? 3. Any sentence that states a cause without a reason field? 4. Any rule named that is not listed above or in rules_in_force? 5. Evidence stem matches the code-assigned tier, past tense, bounded scope? 6. Process stated before P&L in each point? 7. Any banned phrase? 8. Is the discipline score the code figure, with post-snapshot actions labelled as such? 9. Is anything in the Events point beyond 7 days presented as a rule item? 10. Quiet day: did I pad? If any answer is wrong, remove the sentence rather than patch it.
```

## What changes understanding

The box was treated as a prompt-writing problem; it is a contract problem. Three of the five biggest defects (discipline score, `rules_in_force`, event window) are in the facts layer, where a better prompt cannot reach, and the verifier will pass a box that contradicts your v3 rules as long as its digits trace. The cheapest sequence is: fix the facts and the discipline checks first, add the lint checks, then swap in the block above. Run it against stored days, including an adversarial set (n of 3, a losing day with clean process, a winning day with a rule breach), and compare pass rates across several runs; no published residual-error threshold exists, so you will be setting your own.
