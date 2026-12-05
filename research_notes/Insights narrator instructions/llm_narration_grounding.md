# LLM narration of pre-computed analytics (facts JSON to short summary) without hallucinated numbers or advice

Method note: web search snippets plus one full fetch (Anthropic docs). arxiv.org was not reachable from this session (DNS failure), so every arXiv-based claim below rests on search-result snippets only, not full-paper reads. Some very recent arXiv IDs (26xx) could not be verified. Treat specific numbers from those as unconfirmed. Few results targeted the exact "small sample size verbal hedging" question; see Gaps.

## What instruction patterns most reduce numeric hallucination in data-to-text / financial narration?

### Takeaway
The strongest lever is architectural, not wording: compute every number in code, let the model only copy them verbatim, and reject any output number that does not trace to the facts. Prompt wording (allow "I don't know", only use supplied data, quote-then-claim) helps but never eliminates errors.

### Cited Findings
- Numeric hallucination in LLM summaries of 10-K filings measured at 6.48% (Claude 2.0), 3.97% (Claude 2.1), 5.74% (GPT-4). Four error types: fabricated numbers, rounding errors, arithmetic errors, context mismatches. Context mismatch was the most common. Prompt engineering gave only modest gains for GPT-4. — [Characterizing Multimodal Long-form Summarization: Financial Reports (2404.06162)](https://arxiv.org/pdf/2404.06162) (snippet-level; 2024-era models)
- Authors suggest GPT-4's largely extractive style (copying numbers from the source) helped keep its error rate down. — same source
- A 2026 preprint on financial-news summarization reports that computing figures in code and having the LLM copy them verbatim removed arithmetic hallucination in its setup (small study, unverified, not read in full). — [2608.19526](https://arxiv.org/pdf/2608.19526)
- FAITH (2025) benchmark: even 10-20% hallucination in complex financial table reasoning is costly at scale; targets intrinsic (contradicts supplied table) numeric errors. — [FAITH 2508.05201](https://arxiv.org/html/2508.05201)
- Proof-Carrying Numbers (PCN): output numbers are emitted as claim-bound tokens tied to structured claims; a verifier checks each under a declared policy (exact match, rounding, aliases, tolerance); each number is Verified, Bare (unclaimed) or Flagged. — [PCN 2509.06902](https://arxiv.org/pdf/2509.06902)
- NumTrace (financial analyst agents) separates "value" faithfulness from "binding" faithfulness: a number can exist in the source yet be attached to the wrong metric. — [NumTrace 2610.34887](https://arxiv.org/pdf/2610.34887) (snippet only)
- Anthropic: "Allow Claude to say 'I don't know'", example wording: "If you're unsure about any aspect or if the report lacks necessary information, say 'I don't have enough information to confidently assess this.'" Claims this "can drastically reduce false information". — [Anthropic, Reduce hallucinations](https://platform.claude.com/docs/en/test-and-evaluate/strengthen-guardrails/reduce-hallucinations)
- Anthropic quote-first pattern: "Extract exact quotes ... If you can't find relevant quotes, state 'No relevant quotes found.' Use the quotes ... referencing the quotes by number. Only base your analysis on the extracted quotes." (docs target long documents over 20k tokens). — same source
- Anthropic verify-with-citations: after drafting, "find a direct quote ... If you can't find a supporting quote for a claim, remove that claim ... and mark where it was removed with empty [] brackets." — same source
- Anthropic also lists best-of-N consistency checks, iterative refinement and "only use information from provided documents and not its general knowledge"; says these "don't eliminate" hallucination, "always validate critical information". — same source
- Sibling-pattern from data-to-text work: have the LLM emit symbolic references into the data structure and let a parser fill values, which avoids number copying altogether (snippet, source paper not identified). — [search result 2410.12878 area, unverified](https://www.arxiv.org/pdf/2410.12878)

### Inferences
- Instruction patterns that follow from the above, usable verbatim in a narrator prompt:
  - "Every number you write must appear in FACTS exactly as given (same digits, same units, same sign). Copy, never compute, convert or re-round. If a figure you want is not in FACTS, omit the sentence."
  - "If the facts do not support a point, write 'Not enough data' for that point rather than filling it."
  - Ask the model to emit, per sentence, the fact keys it used (e.g. `[closed_trades_mtd, win_rate_mtd]`); the verifier then checks both value and binding (NumTrace's point).
  - Pre-format numbers in the facts (e.g. a `display` string "41%" next to the raw value) so rounding is done in code and the model copies the display string.
- Expect "context mismatch" (right number, wrong metric/period) to be the residual error after a number-traceability check passes; the verifier should check the label/period binding as well as the value.

### Gaps
- No paper found that directly measures "rules-in-force block + facts JSON" narrators; the best evidence is Anthropic guidance and 2024-2026 financial-summary studies.
- Could not read the arXiv papers in full (network).

## How should uncertainty and evidence strength be expressed with small samples (under 10, 10-29, 30+)?

### Takeaway
Do not leave the hedge to the model's judgement: models are overconfident in verbal confidence, so assign the evidence tier in code and have the model use fixed phrasing per tier. No literature fixes the 10 / 30 thresholds for LLM narration; they are a conventional rule of thumb (30+ for approximate normality) and should be labelled as a project convention.

### Cited Findings
- LLMs often state confidence mostly in the 80-100% band; overconfidence shrinks with model size but persists. — [Survey on UQ of LLMs 2412.05563](https://arxiv.org/pdf/2412.05563)
- A 2026 mechanistic study argues verbalized overconfidence comes from a confidence-writing component insensitive to correctness, possibly strengthened by post-training (snippet). — [2604.01457](https://arxiv.org/pdf/2604.01457)
- Verbal uncertainty is driven by a linear feature only moderately correlated with semantic uncertainty; a mismatch between them predicts hallucination. — [Calibrating Verbal Uncertainty 2503.14477](https://arxiv.org/pdf/2503.14477)
- Carefully designed prompts can yield decent linguistic-confidence calibration, but human readers also interpret hedge words inconsistently. — [Can LLMs Express Uncertainty Like Human? 2509.24202](https://arxiv.org/html/2509.24202v1); [2605.28778](https://arxiv.org/pdf/2605.28778v1)
- Scientific-summary studies show models drop hedges and tense: "The treatment was effective in this study" becomes "The treatment is effective"; LLM summaries were about 4.85x more likely than human ones to over-generalize (OR 4.85, 95% CI 3.06-7.70); newer models did worse; an accuracy-emphasizing prompt made it worse (OR 1.90). — [Peters & Chin-Yee, Generalization bias (PMC)](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC12042776/); [press summary](https://www.uu.nl/en/news/most-leading-chatbots-routinely-exaggerate-science-findings)

### Inferences
- Tier mapping by code, passed in the facts as `evidence_tier` and `n`, with fixed sentence stems the model must use, for example:
  - n < 10 (anecdote): "Only N trades, an anecdote, not a pattern. No conclusion."
  - n 10-29 (weak): "N trades: weak evidence, a lean at most; do not act on it."
  - n >= 30 (moderate): "N trades: moderate evidence; still one regime / one sample."
- Instruct "keep past tense and scope: say 'in these N trades', never 'this strategy works / is effective'" to counter the generalization-bias finding (past tense, bounded scope).
- Do not tell the model to "be accurate/careful" as a substitute; the accuracy-prompt result suggests generic accuracy exhortations can backfire. Use concrete scope rules instead.
- Ban rule-change advice below a code-set threshold (project already uses 30 closed trades); enforce by only including `advice_allowed: false` in facts and having the verifier flag recommendation verbs when false.

### Gaps
- No source found testing verbal hedging keyed to explicit sample-size bands in LLM narration.
- The 10 / 30 cutoffs have no LLM-specific citation.

## Few-shot examples vs rules, negative instructions ("never say X"), and self-check steps

### Takeaway
Evidence is thin and mixed. Positive, scoped instructions are generally safer than bare prohibitions; few-shot examples help but risk the model copying example numbers; self-check/retract steps are endorsed by Anthropic but are weaker than a code verifier.

### Cited Findings
- Negative instructions: mechanistic study on one 7B model finds negation lowers the forbidden output's probability but the effect is about 4.4x weaker in failing cases; authors say the "models don't understand negation" story is incomplete and results should not be generalized. — [Semantic Gravity Wells 2601.08070](https://arxiv.org/html/2601.08070v1)
- "Pink elephant" effect: naming an unwanted topic can make the model more likely to produce it. — [Direct Principle Feedback 2402.07896](https://arxiv.org/pdf/2402.07896)
- Negated prompts: performance reported to worsen with scale, including instruction-tuned models (older work). — [Jang et al. 2209.12711](https://arxiv.org/pdf/2209.12711v1.pdf)
- Practitioner advice to rewrite "don't use mock data" as "only use real-world data" rests mainly on anecdote, not controlled tests. — [16x Eval](https://eval.16x.engineer/blog/the-pink-elephant-negative-instructions-llms-effectiveness-analysis); [DEV Community](https://dev.to/smkulkarni/the-pink-elephant-problem-in-ai-why-dont-do-this-makes-llms-do-exactly-that-31lo)
- Few-shot in table-to-text: example choice affects hallucination and output quality; careful example selection can reduce hallucination. — [snippet, 2410.12878 / 2401.10186 area, not individually verified](https://www.arxiv.org/pdf/2410.12878)
- Copy rules given as explicit rules were not reliably learned by models in a compositional data-to-text benchmark (training-based, not prompting). — [SPOR 2405.10650](https://arxiv.org/pdf/2405.10650)
- Anthropic's self-check: after generation, find a supporting quote per claim, retract if none; best-of-N and iterative refinement for catching inconsistencies. — [Anthropic docs](https://platform.claude.com/docs/en/test-and-evaluate/strengthen-guardrails/reduce-hallucinations)

### Inferences
- Phrase rules positively and with the allowed alternative: "Describe a result only with a number from FACTS and the label it carries" rather than only "never invent numbers"; keep a short hard-ban list for specific terms (e.g. "great", "excellent", "unlucky") paired with the permitted replacement ("state the number and the tier").
- Few-shot examples: use them for FORM (labelled points, length, tier phrasing) but use placeholders or a different facts set than production, and tell the model "the numbers in the example are illustrative; never reuse them". Evidence for the leakage risk is not directly found; this is reasoned from the copy behaviour.
- Self-check inside the same call is a weak second layer (model checks its own output); rely on the external verifier as the gate and, on failure, re-prompt with the specific flagged numbers ("these numbers are not in FACTS: ...; rewrite without them").

### Gaps
- No controlled study found of negative vs positive instructions specifically for numeric faithfulness, nor of few-shot number leakage in narration.

## Structuring input (facts JSON + rules-in-force) and output (fixed labelled points)

### Takeaway
Give the model a closed, labelled facts object, state the rules in force as dated data (not remembered prose), and constrain output to a fixed schema; but schema enforcement guarantees shape, not truth, so pair it with the verifier.

### Cited Findings
- Constrained decoding / schema enforcement guarantees valid structure but does not reliably reduce hallucination; schema checks miss semantic errors (valid enum with wrong meaning, fabricated array entries). — [Towards Data Science](https://towardsdatascience.com/your-json-is-valid-but-your-data-is-wrong-five-failure-modes-llm-structured-outputs-wont-catch/)
- Benchmarks: schema enforcement changed value accuracy only slightly (about -0.007 to +0.033 across three models in one 2026 benchmark; one write-up reports 93.6% unconstrained vs 91.4% constrained on function calling); reasoning-heavy tasks can lose accuracy under constraint. — [Structured Output Benchmark 2604.25359](https://arxiv.org/pdf/2604.25359); [Hidden Cost of Structured Generation 2603.03305](https://arxiv.org/pdf/2603.03305)
- Anthropic: wrap documents in tags, restrict to provided documents, quote-first and claim-with-quote structure. — [Anthropic docs](https://platform.claude.com/docs/en/test-and-evaluate/strengthen-guardrails/reduce-hallucinations)

### Inferences
- Input layout that follows from the evidence:
  - `<facts>` JSON: every number pre-rounded with a display string, a `period`/`scope` field per metric (guards context-mismatch), `n` and code-assigned `evidence_tier`, and explicit `null`/"not_available" for missing data (so absence is visible, not guessed).
  - `<rules_in_force>` block generated from the live config with its effective date, so the model never cites a rule from memory (stale-rule failure). Tell it: "These are the only rules in force. If a rule is not listed, do not mention it."
  - `<output_schema>`: exactly N labelled points (project uses Swing, Options, Events, Risk management), each with a lead conclusion sentence, then 1-2 evidence sentences, max length; "If nothing to report for a point, write 'Nothing to report today.'"
- Conclusion-first brevity: require the first sentence of each point to be the verdict in plain words ("2 of 5 closed trades won; evidence weak"), followed by supporting numbers; cap word count per point and enforce in code.
- Free-text-in-JSON-fields keeps the verifier simple (extract numerics from the narration strings).

### Gaps
- No empirical comparison found for "conclusion-first" vs other orderings on faithfulness; this is a readability convention.

## Recurring failure modes and counters (causal over-claiming, outcome bias, praise, stale rules, vague terms)

### Takeaway
The documented failure with the most direct evidence is over-generalization and causal over-reach; flattery, outcome bias and stale rules are plausible but I found no narration-specific measurements. Counters are mostly structural (code-assigned labels, closed vocab, rules block, verifier).

### Cited Findings
- LLM science summaries over-generalize (tense shift, dropped scope), more so in newer models and with accuracy prompts. — [Peters & Chin-Yee](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC12042776/)
- A 2026 ACL paper examines causal overreach, rhetorical confidence and sycophancy across six models in scholarly-article summaries (only a garbled snippet retrieved; findings not verified). — [ACL 2026 long.746](https://aclanthology.org/2026.acl-long.746.pdf)
- A Dec 2024 study tests whether LLMs convert spurious correlations in abstracts into causal headlines and whether a "correlation does not imply causation" cue helps (results not retrieved). — [2412.10509](https://arxiv.org/pdf/2412.10509)
- Pink-elephant evidence above cautions that listing banned words can prime them (see section 3). — [2402.07896](https://arxiv.org/pdf/2402.07896)

### Inferences
- Causal over-claiming: give the narrator only observed facts and forbid mechanism unless a `cause` field is in FACTS (code-computed attribution). Wording: "You may state what happened and when. State a cause only if FACTS has a `reason` field for it; otherwise write 'cause not determined'."
- Outcome bias (judging a decision by its result): include decision-quality facts separately (adherence to rules, signal followed or not) and require the narrator to assess process first, P&L second; ban "good/bad trade" from P&L alone. Wording: "Judge process by the adherence facts; report P&L as a result, never as evidence the decision was right or wrong."
- Praise/flattery: restrict to neutral descriptive vocabulary and require every evaluative word to be backed by a number; add the verifier rule "evaluative adjectives (great, strong, excellent, disciplined) without an adjacent fact reference are flagged".
- Stale rules: never rely on rules in the model's context or training; inject the current rules with dates each run and verify rule numbers (thresholds, sizes) like any other number.
- Vague terms ("recently", "some", "many", "a lot"): require counts with a period ("3 of 5 trades this month") and flag the vague list in the verifier.
- Advice: closed list of permitted action phrases drawn from the rules block (e.g. restate the rule that applies tomorrow); everything else "no change suggested".
- All of the above are reasoned recommendations; no narration-specific study was found testing them.

### Gaps
- No measurement found of sycophancy / flattery in data narration, or outcome bias in LLM trade reviews.
- No retrieved results from the ACL 2026 causal-overreach paper beyond its title/scope.

## Evaluation approaches (automated verification)

### Takeaway
A deterministic number-traceability verifier (value + label/period binding + tolerance policy) is the most defensible gate; supplement with sample-based audits and consistency runs.

### Cited Findings
- PCN verifies each numeric token against structured claims under a declared policy; classes Verified / Bare / Flagged. — [PCN](https://arxiv.org/pdf/2509.06902)
- NumTrace distinguishes value vs binding errors in financial analyst outputs. — [NumTrace](https://arxiv.org/pdf/2610.34887)
- A patent describes checking numeric comparisons in LLM responses without a reference text (comparisons are phrased too variously for reference matching). — [USPTO publication 12670149](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/12670149)
- One CLEF-related system used a masked-number prediction model compared with source figures. — [CEUR Vol-4038 paper 55](https://ceur-ws.org/Vol-4038/paper_55.pdf)
- Anthropic: best-of-N consistency across runs flags likely hallucinations. — [Anthropic docs](https://platform.claude.com/docs/en/test-and-evaluate/strengthen-guardrails/reduce-hallucinations)
- No standard benchmark for post-hoc numeric faithfulness was found. — search results

### Inferences
- Verifier design: extract all numerals from the narration (including percents, ranges, ordinals, spelled-out numbers, dates); each must match a facts value after a declared normalization (same rounding, sign, unit, or allowed derived forms such as "2 of 5"); also check the surrounding label maps to the fact's key; reject or re-prompt on failure with the list of offending numbers.
- Additional deterministic checks: forbidden-phrase list and evaluative-adjective check; recommendation verbs only when `advice_allowed`; tier phrase present and matches `evidence_tier`; no rule named that is absent from the rules block; length caps per point.
- Evaluation set: replay stored days (facts + human-approved narration), include adversarial facts (n=3, nulls, a losing day with good process, a winning day with rule breach) and measure verifier pass rate, residual human-found errors, and agreement across N runs.

### Gaps
- No published thresholds for acceptable residual numeric-error rates in narration.
