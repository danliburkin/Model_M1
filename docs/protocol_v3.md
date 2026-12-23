# Protocol v3 (draft)

Date: 2026-12-23. Status: **draft**. It is not binding. Dan decides every open question in §12, then commits this file. No result is computed before that commit.

This draft is written from the handover of 2026-12-23. Code base at drafting: branch `v2` at `183711e`. The only owner decision recorded here is the score in §6. Every other rule is a proposal until Dan accepts it.

Labels: [D] decided by Dan; [P] proposed in the handover, not yet decided; [S] taken from a source named in the line; [Q] still undefined, listed in §12. A [Q] item is not a rule. It is not filled in here.

v2 (`docs/protocol_v2.md`) stays as committed. No v2 study result has been computed. This draft does not amend v2. Stopping v2 is a separate owner decision (§0).

---

## 0. Scope, order, holdout

**Goal [P].** Flag situations where option prices say more than the public data does. Any event counts, including a weak company report. Personal use, free data only, not a trading strategy.

**One test [P].** When options lean to the downside before a report, does the stock then do worse than the market? The decision uses the score in §6 and the result rule in §8. Side reports in §9 never change that result.

**Why this replaces v2 [P].** v2 has five tests, and only E2 asks this question. E2 would have about 60 usable reports (estimate). No v2 test has been run.

**Order of work [P].**
1. Dan answers §12 and commits this protocol.
2. On Dan's laptop: clone the three Dolt databases and print the full count. Counts only (§10).
3. If the count is at least 15,000, Dan runs the test once and logs it (§11).
4. Industry counts only if §8 says to go on.

**Holdout [P].**
- Never query anything dated 2026-05-01 or later.
- v2 already required that outcomes end on or before 2026-04-30. Whether a v3 score may use a close on 2026-05-01 is [Q35].
- Disclosure, from the handover: SPY option prices of 2026-12-18 were viewed on 2026-12-23, with no returns computed.
- Earlier disclosure, carried from v2 [S: `docs/protocol_v2.md` §0]: on 2026-11-16 one Stage 0 aggregate touched holdout dates. It was the median of `realized_vol_20d` over all dates to 2026-11-10, printed as 0.3227. No holdout close, return, label or score was printed.

**v2 stop [P].** Stop S4.3 and stages S5 to S7. Keep `v2/bs.py` (to check DoltHub's `vol`), the SEC filings loader (for later), and `research/ledger.jsonl`. At `183711e`, `docs/v2/checks/coverage.md` is already committed, while `docs/v2/PLAN.md` still leaves S4.3 unchecked. What "stop S4.3" means for that report is [Q40].

**Runs [P].** One run, by Dan, after the protocol commit. No change to the lean, the groups, the score, the threshold or the sample after results are seen. The 4-point bar in §8 may be changed before the commit, never after.

---

## 1. Data

Free DoltHub databases, owner `post-no-preference` [P]. No account is required by the handover. This draft does not download them.

| Database | Tables named in the handover | Used for |
|---|---|---|
| `options` | `option_chain`: bid, ask, delta, vol, strike, expiration | Lean |
| `earnings` | `eps_history`: reported, estimate; `earnings_calendar`: report date, `when`; `eps_estimate`: weekly | Report date, side reports |
| `stocks` | `ohlcv`: daily prices, not split-adjusted; splits in a separate table | Stock price, size, move, score |

The handover also says `option_chain` has about 1,500 companies a day since 2020, mostly Monday, Wednesday and Friday. That is a description of the source, not a count from this draft.

**Not queried in this draft.** No database was cloned, and no row was read to write this file.

---

## 2. Universe, dates, drops

1. **Companies [P].** Those in `option_chain` on that date, not today's index list. No ETFs. Which date "that date" is, and how an ETF is identified, are [Q32] and [Q33].
2. **Report date [P].** The one `earnings_calendar` date within 75 days after `period_end_date`. None or several: drop. Whether day 75 is included, and whether the 75 days are calendar days, is [Q31].
3. **Time of day [P].** `earnings_calendar.when` gives the time when it is known. If the time of day is unknown: the last reading is from the day before, and the score runs through the day after. Which `when` values count as known is [Q5].
4. **Holidays [P].** Drop rows dated on market holidays. Which calendar defines a holiday is [Q34].
5. **Window [P].** The expected-size note covers 2020 to April 2026. The first date in 2020, and the last report date whose score stays inside the holdout, are [Q23] and [Q35].
6. **Symbols [Q37].** The handover does not say whether a rename or a second share class is one company or one symbol.

---

## 3. Lean

**Lean [P]** = implied volatility of a put below the stock price, minus implied volatility of an at-the-money call. Implied volatility is only the unit.

Source named in the handover: Xing, Zhang and Zhao (2010) [S]. That paper's skew is the implied volatility of an out-of-the-money put with strike-to-stock-price ratio closest to 0.95, minus the implied volatility of an at-the-money call with strike-to-stock-price ratio closest to 1. The handover's lean is delta-based. Which definition binds is [Q14].

Proposed construction, as far as the handover states it:

1. Same expiry for both options. The expiry nearest 30 days, with 20 to 50 days left.
2. Put: strike below the stock price, delta nearest −0.25, allowed −0.45 to −0.15.
3. Call: delta nearest 0.50, allowed 0.35 to 0.65.
4. Both options need a bid above zero and a bid-ask gap of at most half the midpoint.

Still undefined, so not rules yet: the stock price used for "below" [Q10]; calendar or trading days, and a tie between expiries [Q11]; a tie between deltas [Q12]; whether DoltHub `vol` and `delta` are used, or values recomputed with `v2/bs.py` [Q8]; the midpoint and gap formula, and a missing or crossed quote [Q9].

If either leg is missing, the handover does not say whether the reading is dropped. That is part of [Q8]–[Q12]: a reading exists only when both legs can be chosen under the rule Dan accepts.

---

## 4. Change

**Change [P]** = lean at the last reading before the report, minus lean one week earlier.

The last reading is at most 1 trading day older than the last close [P].

Undefined: the trading-day calendar [Q6]; what "one week earlier" means when quotes are often Monday, Wednesday and Friday [Q7]; whether both readings must use the same expiry [Q15]; whether a missing earlier reading drops the report [Q7].

---

## 5. Groups and flags

**Groups [P].** Each quarter, 3 groups by size (average daily trading value) × 3 groups by the stock's split-adjusted move between the two readings.

**Flags [P].** In each group, flagged = top fifth of changes, opposite = bottom fifth.

Undefined: the quarter definition [Q16]; the dates and price basis of average daily trading value [Q17]; the two prices in the split-adjusted move [Q18]; tercile and fifth cuts, ties, and a minimum cell size [Q19]; which reports enter the sort [Q20].

---

## 6. Score

**Score [D].** Did the stock do worse than SPY, from the last close before the report to the first close after it?

This is the only rule Dan has decided. The comparison is a yes or no for each report: the stock did worse than SPY over that window, or it did not.

The decided sentence does not yet fix the edges. Those stay open:
- before-open and after-close windows, given §2.3 [Q1];
- split adjustment, and whether dividends enter the return [Q2];
- a tie with SPY [Q3];
- a missing stock or SPY close [Q4].

Until those are answered, the score is decided in words and not yet computable.

---

## 7. Gap

**Gap [P]** = share of flagged companies that did worse, minus the same share of the opposite fifth. One gap per quarter, then the average.

The share uses the score in §6. "Did worse" means the score is yes.

Undefined: whether quarters are equal-weighted, as the handover's "then the average" suggests, or weighted by report count [Q21]; the minimum quarter size [Q22].

---

## 8. Result

**Interval [P].** A 95% interval across quarters. The method is [Q21].

**Rule [P],** using that interval:
- includes zero: no effect found, stop;
- above zero, average under 4 points: real, but too small to use;
- above zero, average 4 points or more: go on to industry counts.

The handover says 4 is about the size published for a related measure, Atilgan (2014) [S]. Atilgan's published announcement result is a two-day abnormal-return spread of more than 1.5% between the quintile with relatively expensive calls and the quintile with relatively expensive puts. It is not a 4-point difference in the share of stocks that underperform. Whether the bar stays at 4 points is [Q24]. Dan can change the bar before the commit, never after [P].

"Stop" and "go on to industry counts" are not specified further [Q25].

**Check [P].** Shuffle the flags within each quarter. The gap must vanish. The number of shuffles, the seed, and the number that counts as vanished are [Q26]. The handover does not say whether a failed check overturns §8.

---

## 9. Side reports

Reported beside the result, never used to change it [P]:
- missed estimates;
- the gap after removing recent changes in analysts' estimates;
- the top 2% of changes;
- the same gap on dates with no report nearby ("any event").

Each of those needs a definition before it can be computed: [Q27], [Q28], [Q29], [Q30]. A side report is not computed by filling those gaps in the code.

---

## 10. Count gate

Later, on Dan's laptop, counts only [P]:
- Clone `options`, `earnings` and `stocks`.
- Count reports that have the inputs the test needs.
- Expected size in the handover: in a sample of 186 companies (October 2021 and July 2024), about 60% had both readings, about 20,000 reports from 2020 to April 2026. Minimum to go on: 15,000. v2's `SKEW30` would leave about 10,000.

This draft does not run that count. Which reports enter the 15,000 is [Q36]. If the count is below 15,000, the handover says the minimum to go on is 15,000; the stop sentence itself is [Q36].

---

## 11. Ledger and amendments

**Ledger [P].** Keep `research/ledger.jsonl`. The one run is logged there. The fields of a v3 line are [Q39]. v2's ledger rule asked for the protocol commit, the code commit, the data snapshot, the results, and the drop counts by reason [S: `docs/protocol_v2.md` §10].

**Amendments [P].** After the commit, no change to the rules once results are seen. An amendment before any result is [Q38].

---

## 12. Open questions for Dan

None of these is answered in this draft. The protocol is not ready to commit until each one that the run needs has an answer.

### Score
1. **[Q1] Score window when the time of day is known.** For a report before the open, is the last close the previous session and the first close after the report the report-day close? For a report after the close, is the last close the report-day close and the first close after it the next session?
2. **[Q2] Price basis of the score.** Does "worse than SPY" use split-adjusted closes? Do dividends enter the stock return and the SPY return?
3. **[Q3] Ties.** If the stock and SPY have the same return over the window, is the score "did worse" false?
4. **[Q4] Missing close.** If the stock close or the SPY close is missing on either end of the window, is the report dropped?

### Timing
5. **[Q5] `when` values.** Which values count as before the open, after the close, and unknown? The unknown case in the handover uses the day before and the day after. Does a known time use [Q1] instead?
6. **[Q6] Trading day.** Is a trading day an XNYS session? Is the "last close" in §4 the same close as the start of the score window?
7. **[Q7] One week earlier.** Is that 5 trading days, 7 calendar days, or the available reading nearest one week earlier? If that reading is missing, is the report dropped?

### Lean
8. **[Q8] Whose implied volatility and delta.** Does the lean use DoltHub `vol` and `delta`, or values recomputed from bid, ask and the stock price with `v2/bs.py`? The handover keeps `v2/bs.py` to check DoltHub `vol`. What disagreement is reported, and does any disagreement drop the row or stop the run?
9. **[Q9] Quote filter.** Is the midpoint `(bid + ask) / 2`, and is the gap rule `ask − bid ≤ 0.5 × midpoint`? What happens if `ask` is missing, or `ask` is below `bid`?
10. **[Q10] Stock price for the put.** "Put below the stock price": which price, and on which date? Raw `ohlcv.close` on the quote date?
11. **[Q11] Expiry.** Are 20, 30 and 50 calendar days from the quote date? If two expiries are equally near 30 days, which one? If none has 20 to 50 days left, is the reading dropped?
12. **[Q12] Delta ties and bands.** If two puts are equally near delta −0.25, or two calls equally near 0.50, which strike? Must the chosen delta lie inside the allowed band, or is the nearest delta kept only when it falls inside the band?
13. **[Q13] Both legs.** Confirm that both legs must exist on the chosen expiry, and that a reading with only one leg is missing.
14. **[Q14] Xing definition.** Keep the handover's 25-delta put minus 50-delta call, or match Xing, Zhang and Zhao (2010): put strike/spot nearest 0.95 minus call strike/spot nearest 1?
15. **[Q15] Expiry across the two readings.** Does the change use each date's own nearest-30-day expiry, or the same expiry on both dates?

### Groups
16. **[Q16] Quarter.** Is the quarter the calendar quarter of the report date?
17. **[Q17] Size.** Average daily trading value over which dates? Is trading value raw close times volume, or a split-adjusted value?
18. **[Q18] Move.** Is the split-adjusted move the close-to-close return between the two lean-reading dates? Which split factors, and are dividends included?
19. **[Q19] Cuts.** How are terciles and fifths cut when the count is not divisible by 3 or 5, and when values tie? Is there a minimum number of reports in a cell?
20. **[Q20] Who is sorted.** Are the nine cells formed from reports that already have both leans, a change, and a score?

### Gap, result, check
21. **[Q21] Interval and average.** Is the 95% interval a Student interval on the quarterly gaps? Are quarters averaged with equal weight?
22. **[Q22] Quarter size.** Does a quarter enter only if both the flagged fifth and the opposite fifth are non-empty? Is there a higher minimum?
23. **[Q23] Quarters in the average.** Which quarters from 2020 through 2026Q1 enter, and is a quarter with no usable report omitted and counted?
24. **[Q24] The 4-point bar.** Keep 4 points, given that Atilgan (2014) reports a return spread of more than 1.5% rather than a 4-point hit-rate gap? Dan can change this before the commit.
25. **[Q25] After the result.** If the interval includes zero, does the study stop with no industry counts and no side-report rewrite of the rule? If the average is above zero and under 4 points, are industry counts still forbidden?
26. **[Q26] Shuffle.** How many shuffles, which seed, and what result means the gap "vanished"? If the check fails, is the §8 result discarded?

### Side reports
27. **[Q27] Missed estimate.** Is a miss `reported < estimate` from `eps_history`? How is `reported = estimate` counted? Is the side report a miss rate, or the same gap using miss as the outcome?
28. **[Q28] Estimate revisions.** "Recent changes in analysts' estimates": which `eps_estimate` dates, and what change is removed?
29. **[Q29] Top 2%.** Is the top 2% taken inside each of the nine cells, or inside the quarter?
30. **[Q30] Any event.** How many days from a report count as "nearby"? On a date with no report nearby, what are the two lean dates and the score window?

### Sample and holdout
31. **[Q31] 75-day match.** Is day 75 included? Are the 75 days calendar days? If the only calendar date is on or before `period_end_date`, is the report dropped?
32. **[Q32] Universe date.** "In `option_chain` on that date": the report date, the last lean date, or both?
33. **[Q33] ETFs.** How is an ETF identified? From `stocks.symbol`, from a name list, or by another rule?
34. **[Q34] Holidays.** Which calendar marks market holidays? Are weekend-dated rows dropped as well?
35. **[Q35] Holdout edge.** A report whose first close after the report falls on 2026-05-01 or later: drop the report, because the score would query a holdout close? Confirm that no query, including a count, reads a row dated 2026-05-01 or later.
36. **[Q36] The 15,000.** Does the count require a report date, both leans, a change, both score closes, and SPY closes? If the count is below 15,000, does the study stop before the protocol run?
37. **[Q37] Identity.** Are renamed tickers and share classes one company or separate symbols?

### Process
38. **[Q38] Binding.** Confirm that this file binds only after Dan answers these questions, sets the bar in [Q24], and commits it. Confirm that v2 is not amended by this draft.
39. **[Q39] Ledger line.** What does the one v3 ledger line contain?
40. **[Q40] S4.3.** The coverage report is already on `v2` at `183711e`, and S4.3 is still unchecked. Does "stop S4.3" leave that report unchanged and skip the coverage decision?

---

## 13. What a result may claim

This table is a proposal [P]. It applies only after §12 is closed and the protocol is committed.

| Result | May claim | May not claim |
|---|---|---|
| Interval includes zero | No effect found, on this score, in this sample | That option prices never lead the stock |
| Interval above zero, average under 4 points | A real gap, too small to use under this bar | A usable flag |
| Interval above zero, average 4 points or more | The pre-report lean gap is large enough, under this bar, to go on to industry counts | A trading rule; informed trading in general |
| Side reports | The named descriptive numbers | A change to the result |

---

## Sources

- Handover, 2026-12-23, "Model_M1 v3, one test"
- `docs/protocol_v2.md`
- Xing, Zhang and Zhao (2010), "What Does the Individual Option Volatility Smirk Tell Us About Future Equity Returns?", Journal of Financial and Quantitative Analysis 45(3): https://doi.org/10.1017/s0022109010000220
- Atilgan (2014), "Volatility spreads and earnings announcement returns", Journal of Banking & Finance 38: https://doi.org/10.1016/j.jbankfin.2013.10.007
- DoltHub: https://www.dolthub.com/repositories/post-no-preference/options , https://www.dolthub.com/repositories/post-no-preference/earnings , https://www.dolthub.com/repositories/post-no-preference/stocks
