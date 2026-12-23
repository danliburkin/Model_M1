# Protocol v3 (draft)

Date: 2026-12-23. Status: **draft**. It is not binding until Dan commits it. No result is computed before that commit.

This draft records the handover of 2026-12-23 and Dan's answers of the same day to the 40 questions. Code base at drafting: branch `v2` at `183711e`. Labels: [D] answered by Dan; [S] taken from a source named in the line. §12 is the answer table. §14 lists places where an answer contradicts another rule or cannot be computed. Those places are not resolved here.

v2 (`docs/protocol_v2.md`) stays as committed. No v2 study result has been computed. This draft does not amend v2.

---

## 0. Scope, order, holdout

**Goal [D].** Flag situations where option prices say more than the public data does. Any event counts, including a weak company report. Personal use, free data only, not a trading strategy.

**One test [D].** When options lean to the downside before a report, does the stock then do worse than the market? The score is §6. The result labels are §8. Side reports in §9 never change that result.

**Why this replaces v2 [D].** v2 has five tests, and only E2 asks this question. E2 would have about 60 usable reports (estimate). No v2 test has been run.

**Order of work [D].**
1. Dan commits this protocol.
2. On Dan's laptop: clone the three Dolt databases and print the full count. Counts only (§10).
3. If the count is at least 15,000, Dan runs the test once and logs it (§11).
4. After the run, write up and stop. Industry counts need their own protocol, whatever the result is.

**Holdout [D].**
- Every query, counts included, has `date < '2026-05-01'`.
- A report whose score would use a close on 2026-05-01 or later is dropped.
- Disclosure: SPY option prices of 2026-12-18 were viewed on 2026-12-23, with no returns computed.
- Earlier disclosure, carried from v2 [S: `docs/protocol_v2.md` §0]: on 2026-11-16 one Stage 0 aggregate touched holdout dates. It was the median of `realized_vol_20d` over all dates to 2026-11-10, printed as 0.3227. No holdout close, return, label or score was printed.

**v2 stop [D].** Stop S4.3 and stages S5 to S7. Leave `v2` as it is and take no coverage decision there. Keep `v2/bs.py`, the SEC filings loader (for later), and `research/ledger.jsonl`. At `183711e`, `docs/v2/checks/coverage.md` is already committed, and S4.3 stays unchecked.

**Runs [D].** One run, by Dan, after the protocol commit. No change to the lean, the groups, the score, the labels or the sample after results are seen. The 4-point label in §8 may be changed before the commit, never after. It switches nothing on or off.

---

## 1. Data

Free DoltHub databases, owner `post-no-preference` [D]. This draft does not download them.

| Database | Tables | Used for |
|---|---|---|
| `options` | `option_chain`: bid, ask, delta, vol, strike, expiration | Quotes for the lean. `vol` is a check only |
| `earnings` | `eps_history`: reported, estimate; `earnings_calendar`: report date, `when`; `eps_estimate`: weekly | Report date, side reports |
| `stocks` | `ohlcv`: daily prices, not split-adjusted; `split`; `dividend` | Stock price, size, move, score |

Also used: v2's Treasury 3-month rate, pulled for 2020 to 2026 [D], and the XNYS calendar in v2's `session` table [D].

The handover says `option_chain` has about 1,500 companies a day since 2020, mostly Monday, Wednesday and Friday. That is a description of the source, not a count from this draft.

**Not queried in this draft.** No database was cloned, and no row was read to write this file.

---

## 2. Universe, dates, drops

1. **Symbols [D].** A symbol is in the universe on a lean date when `option_chain` has that symbol on that date. Both lean dates must qualify. Today's index list is not used. Renames and share classes are separate symbols. Renames need no link, because no rule uses a company's older reports.
2. **Share classes [D].** Two share classes of one company, with the same report date, `reported` and `estimate`: keep the one with the larger trading value.
3. **ETFs [D].** No ETF list is used. ETFs have no rows in `eps_history`, so they drop out of the earnings test. SPY is used only as the market.
4. **Report date [D].** The one `earnings_calendar` date within 75 calendar days after `period_end_date`. Day 75 counts. The date must be after `period_end_date`. None or several: drop.
5. **Time of day [D].** The only `when` values are `Before market open` and `After market close`. Empty means unknown.
6. **Holidays and weekends [D].** Drop rows dated on a market holiday or a weekend. The calendar is XNYS, v2's `session` table.
7. **Window [D].** Calendar quarters 2020Q1 to 2026Q1, plus April 2026 as a short last quarter if it passes §7. Every query still has `date < '2026-05-01'`.

---

## 3. Lean

**Lean [D]** = recomputed implied volatility of a put below the stock price, minus recomputed implied volatility of an at-the-money call. Implied volatility is only the unit. Adapted from Xing, Zhang and Zhao (2010) [S]. The paper's skew is a put with strike-to-stock-price ratio closest to 0.95, minus a call with strike-to-stock-price ratio closest to 1. This protocol keeps the delta version, so calm and volatile stocks are comparable.

1. **Stock price [D].** Raw `ohlcv.close` on the quote date. The put's strike is below that close.
2. **Quote [D].** Midpoint = `(bid + ask) / 2`. The bid-ask gap is at most half the midpoint: `ask − bid ≤ 0.5 × midpoint`. Bid zero or missing, ask missing, or ask below bid: not usable.
3. **Volatility and delta [D].** Recompute both with `v2/bs.py` from the option's own midpoint, the stock's close, v2's Treasury rate, and dividends. DoltHub `vol` is only a check. Dan's note: it repeats a neighbour's value where quotes are bad (GPC, 2021-10-18, expiry 2021-11-19: 0.2612 on the calls from 90 to 115). Drop an option that differs from DoltHub by more than 5 volatility points. Stop before the run if the median difference is above 1 point.
4. **Expiry [D].** Calendar days from the quote date. Keep expiries with 20 to 50 days left on which both options are usable. Take the expiry nearest 30 days. Tie: the earlier expiry. None in range: no reading.
5. **Put [D].** Delta nearest −0.25. Only deltas from −0.45 to −0.15 count.
6. **Call [D].** Delta nearest 0.50. Only deltas from 0.35 to 0.65 count.
7. **Delta tie [D].** The smaller bid-ask gap, then the strike nearer the stock price.
8. **Both legs [D].** Both options must be usable on the chosen expiry. One leg only: no reading.

---

## 4. Change

**Change [D]** = lean at the last reading before the report, minus lean at the earlier reading.

1. **Last close [D].** The last close is the score's starting close in §6. A trading day is an XNYS session.
2. **Last reading [D].** The last reading before the report, at most 1 trading day older than that last close.
3. **Earlier reading [D].** The reading 7 calendar days earlier. If none is usable, the nearest usable reading 5 to 9 calendar days earlier. If two are equally near, the earlier. None: drop.
4. **Expiry [D].** Each date uses its own nearest expiry. Companies with weekly options usually have no common expiry on both dates in this data.

---

## 5. Groups and flags

1. **Quarter [D].** The calendar quarter of the report date, except April 2026, which §7 keeps separate.
2. **Who is sorted [D].** Only reports that have everything, including the score.
3. **Size [D].** Raw close times volume, averaged over the 60 sessions up to the earlier reading. Fewer than 40 sessions: drop.
4. **Move [D].** The stock's return minus SPY's return between the two reading dates, split-adjusted, with dividends added back, as in §6.
5. **Cuts [D].** `NTILE`, in this order: 3 by size, 3 by move inside each size group, 5 by change inside each cell. Ties are ordered by symbol.
6. **Small cells [D].** A cell with fewer than 25 reports is left out and counted.
7. **Flags [D].** In each kept cell, flagged = top fifth of changes, opposite = bottom fifth.

---

## 6. Score

**Score [D].** Did the stock do worse than SPY, from the last close before the report to the first close after it?

1. **Before market open [D].** From the close of the session before the report date to the close of the report date.
2. **After market close [D].** From the close of the report date to the close of the next session.
3. **Time unknown [D].** From the close of the session before the report date to the close of the session after it.
4. **Report date not a trading day [D].** From the last session before it to the first session after it.
5. **Returns [D].** Split-adjusted, with dividends added back, for the stock and for SPY, using `stocks.split` and `stocks.dividend`.
6. **Tie [D].** A tie is "not worse".
7. **Missing close [D].** Drop the report and count the drop.

---

## 7. Gap

**Gap [D]** = share of flagged reports that did worse, minus the same share of the opposite fifth. One gap per quarter, then the average. Quarters have equal weight.

A quarter enters only with at least 50 flagged reports and 50 opposite reports. A quarter left out is listed with its count. The quarters are 2020Q1 to 2026Q1, plus April 2026 as a short last quarter if it passes the 50-and-50 rule.

---

## 8. Result

**Interval [D].** A 95% Student interval across the quarterly gaps.

**Labels [D].** The 4-point figure is a label for the size. It switches nothing on or off.
- Interval includes zero: no effect found.
- Interval above zero, average under 4 points: real, smaller than published.
- Interval above zero, average 4 points or more: at least as large as published.

**Published comparison [D] [S: Atilgan 2014, Table 3].** 0.82% between the outer fifths for the level, 0.71% for the change from day −6 to day −1, and 1.66% for the double sort. The abstract's "more than 1.5%" is the double sort. The change is the closest to this test. With a typical report move of about 8% (assumption), 0.71% to 0.82% is a gap of about 3.5 to 4 points.

**After the run [D].** Write up and stop. Industry counts need their own protocol, whatever the result is.

**Check [D].** 10,000 shuffles, seed 0, inside each cell. If the average shuffled gap is more than 0.5 points from zero, the code is wrong and no result is reported. The result counts as above zero only if fewer than 2.5% of shuffles also reach the real gap.

---

## 9. Side reports

Reported beside the result, never used to change it [D].

1. **Missed estimates [D].** Miss = `reported < estimate`. Equal is not a miss and is counted separately. Report both miss rates, and the same gap with miss as the outcome.
2. **Estimate revisions [D].** The estimate for the quarter being reported: the last weekly snapshot before the last reading, against the last one at least 28 days earlier. Three groups: cut, unchanged, raised. Report the gap inside each.
3. **Top 2% [D].** Inside the quarter. Compare the top 2% of changes with the bottom 2%.
4. **Any event [D].** No report of that company within 15 sessions either way. One random date per company and quarter, seed 0, among dates with both readings. Score window: the 5 sessions after that close.

---

## 10. Count gate

Later, on Dan's laptop, counts only [D]. Every count query has `date < '2026-05-01'`.

The count requires a report date, both leans, a change, both score closes, and SPY closes. Expected size in the handover: in a sample of 186 companies (October 2021 and July 2024), about 60% had both readings, about 20,000 reports from 2020 to April 2026. Minimum to go on: 15,000. Below 15,000: stop before the run. v2's `SKEW30` would leave about 10,000.

This draft does not run that count.

---

## 11. Ledger and amendments

**Ledger [D].** The one run appends one line to `research/ledger.jsonl` with: the protocol commit, the code commit, the data snapshot (Dolt commit of each database, row counts, last dates), every quarterly gap, the average, the interval, the shuffle share, and drop counts by reason.

**Binding [D].** This file binds only after Dan commits it. v2 is not amended by this draft. After results are seen, the rules do not change.

---

## 12. Answers

Approved by Dan, 2026-12-23.

| No. | Topic | Answer |
|---|---|---|
| 1 | Score window | Yes to both. Time unknown: from the close of the session before the report date to the close of the session after it. Report date not a trading day: from the last session before it to the first one after it. |
| 2 | Score prices | Split-adjusted, with dividends added back, for the stock and for SPY (`stocks.split`, `stocks.dividend`). |
| 3 | Tie | A tie is "not worse". |
| 4 | Missing close | Drop the report and count the drop. |
| 5 | `when` | `Before market open` and `After market close` are the only values in the table. Empty means unknown. |
| 6 | Trading day | Yes, XNYS sessions. Yes, the same close. |
| 7 | Earlier reading | The reading 7 calendar days earlier. If none is usable, the nearest one 5 to 9 calendar days earlier; if two are equally near, the earlier. None: drop. |
| 8 | Volatility and delta | Recompute volatility and delta with `v2/bs.py` from the option's own midpoint, the stock's close, v2's Treasury rate (pull 2020 to 2026) and dividends. DoltHub's `vol` is only a check, because it repeats a neighbour's value where quotes are bad (GPC, 2021-10-18, expiry 2021-11-19: 0.2612 on the calls from 90 to 115). Drop an option that differs from DoltHub by more than 5 volatility points. Stop before the run if the median difference is above 1 point. |
| 9 | Quote filter | Yes to both formulas. Bid zero or missing, ask missing, or ask below bid: not usable. |
| 10 | Put price | Raw `ohlcv.close` on the quote date. |
| 11 | Expiry | Calendar days. Take the expiry nearest 30 days among those where both options are usable. Tie: the earlier expiry. None between 20 and 50 days: no reading. |
| 12 | Delta band and ties | Only deltas inside the band count. Tie: the smaller bid-ask gap, then the strike nearer the stock price. |
| 13 | Both legs | Yes. |
| 14 | Xing definition | Keep the delta version, so calm and volatile stocks are comparable. Write "adapted from Xing, Zhang and Zhao (2010)". |
| 15 | Expiry on the two dates | Each date uses its own nearest expiry. Companies with weekly options usually have no common expiry on both dates in this data. |
| 16 | Quarter | Yes. |
| 17 | Size | Raw close times volume, averaged over the 60 sessions up to the earlier reading. Fewer than 40 sessions: drop. |
| 18 | Move | The stock's return minus SPY's between the two reading dates, with splits and dividends as in answer 2. |
| 19 | Cuts | `NTILE` in this order: 3 by size, 3 by move inside each size group, 5 by change inside each cell. Ties are ordered by symbol. A cell with fewer than 25 reports is left out and counted. |
| 20 | Who is sorted | Yes, only reports that have everything, including the score. |
| 21 | Interval | Yes, Student interval, equal weights. |
| 22 | Quarter size | At least 50 flagged and 50 opposite reports. |
| 23 | Quarters | Calendar quarters 2020Q1 to 2026Q1, plus April 2026 as a short last quarter if it passes answer 22. A quarter left out is listed with its count. |
| 24 | 4 points | Keep 4, but only as a label for the size. It switches nothing on or off. |
| 25 | After the result | After the run, write up and stop. Industry counts need their own protocol, whatever the result is. |
| 26 | Shuffle | 10,000 shuffles, seed 0, inside each cell. If the average shuffled gap is more than 0.5 points from zero, the code is wrong and no result is reported. The result counts as above zero only if fewer than 2.5% of shuffles also reach the real gap. |
| 27 | Miss | Miss = `reported < estimate`. Equal is not a miss and is counted separately. Report both miss rates, and the same gap with miss as the outcome. |
| 28 | Estimate revisions | The estimate for the quarter being reported: the last weekly snapshot before the last reading, against the last one at least 28 days earlier. Three groups: cut, unchanged, raised. Report the gap inside each. |
| 29 | Top 2% | Inside the quarter. Compare the top 2% with the bottom 2%. |
| 30 | Any event | No report of that company within 15 sessions either way. One random date per company and quarter, seed 0, among dates with both readings. Score window: the 5 sessions after that close. |
| 31 | 75-day match | Day 75 counts. Calendar days. The date must be after `period_end_date`, otherwise drop. |
| 32 | Universe date | Both lean dates. |
| 33 | ETFs | No list needed. ETFs have no rows in `eps_history`, so they drop out. SPY is used only as the market. |
| 34 | Holidays | The XNYS calendar (v2's `session` table). Weekend rows are dropped too. |
| 35 | Holdout | Yes, drop it. Every query, counts included, has `date < '2026-05-01'`. |
| 36 | 15,000 | Yes to all of it. Below 15,000: stop before the run. |
| 37 | Identity | Separate symbols. Renames need no link, because no rule uses a company's older reports. Two share classes of one company (same report date, `reported` and `estimate`): keep the one with the larger trading value. |
| 38 | Binding | Yes to both. |
| 39 | Ledger | Protocol commit, code commit, data snapshot (Dolt commit of each database, row counts, last dates), every quarterly gap, the average, the interval, the shuffle share, and drop counts by reason. |
| 40 | S4.3 | Yes. Leave `v2` as it is and take no coverage decision there. |

Corrections applied in this draft: §0 no longer sends the study on to industry counts; §8 and §13 use the three result labels; §8 records Atilgan (2014) Table 3 as answered.

---

## 13. What a result may claim

These labels apply only after this draft is committed and the run is done. The 4-point figure labels the size. It does not start another study.

| Result | May claim | May not claim |
|---|---|---|
| Interval includes zero | No effect found, on this score, in this sample | That option prices never lead the stock |
| Interval above zero, average under 4 points | Real, smaller than published | That the gap is at least as large as published |
| Interval above zero, average 4 points or more | At least as large as published | A trading rule; informed trading in general |
| Side reports | The named descriptive numbers | A change to the result |
| Shuffle check fails | The code is wrong and no result is reported | Any of the three labels |

Answer 26 also says the result counts as above zero only if fewer than 2.5% of shuffles reach the real gap. §14 records that this can disagree with the interval.

---

## 14. Contradictions and rules that cannot be computed

No fix is chosen here.

1. **Two tests for "above zero".** §8 and answer 21 call the result by the 95% Student interval. Answer 26 says the result counts as above zero only if fewer than 2.5% of shuffles also reach the real gap. One rule can pass while the other fails.
2. **Shuffle details.** Answer 26 does not say whether "reach the real gap" is one-sided or two-sided, or whether the 0.5-point check uses the mean of the 10,000 shuffled average gaps. It does not say which generator seed 0 starts.
3. **`v2/bs.py` has no delta.** Answer 8 says to recompute volatility and delta with `v2/bs.py`. That file prices a European option and inverts volatility. It has no delta function.
4. **Dividend yield for the inversion.** `v2/bs.py` needs `q`. Answer 8 says "dividends" and does not give the window, the price that scales the dividend, or the drop when dividend data are missing. v2's `dividend_yield` uses Tiingo and Alpaca VWAP, which this protocol does not use.
5. **Rate, day count, and a missing Treasury day.** Answer 8 says "v2's Treasury rate" and does not say whether v2's conversion `r = 2 · ln(1 + y/200)` applies, whether time is calendar days over 365, or what happens when that date has no rate.
6. **Treasury years and the holdout.** Answer 8 says pull 2020 to 2026. Answer 35 says every query has `date < '2026-05-01'`. v2's rate pull starts in 2023 and already drops dates after 2026-04-30. A January 2020 report can also need a lean reading in December 2019, before the 2020 pull.
7. **Volatility-point units.** Answer 8 drops an option more than 5 volatility points from DoltHub and stops if the median difference is above 1 point. DoltHub `vol` is stored as a decimal, for example 0.2612. The answers do not say whether 5 points means 5 or 0.05. They also do not say which options enter the median.
8. **A failed volatility check and the reading.** Answer 8 drops the option. Answer 13 requires both legs. The answers do not say whether the reading is then missing, which the change and the count would need.
9. **"Usable" when the expiry is chosen.** Answer 11 picks the expiry among those where both options are usable. Usable in answer 9 is the quote filter. Delta bands and the volatility check come after a delta exists. The answers do not say whether an expiry with quotes but no in-band delta is still a candidate.
10. **Delta tie left over.** Answer 12 stops at the strike nearer the stock price. If the gap and that distance both tie, no strike is chosen.
11. **Dividend add-back.** Answer 2 says split-adjusted, with dividends added back, and names the tables. It does not give the return formula, including a dividend on the first close of the window or on the last close.
12. **Share-class key and size.** Answer 37 keeps the share class with the larger trading value. `eps_history` has no company key in the fields named here, and the answer does not say on which date the trading value is measured, or what happens when the two values tie.
13. **Symbol ties inside `NTILE`.** Answer 19 orders ties by symbol. The same symbol can have two reports in one quarter. Symbol then does not break the tie.
14. **`when` outside the named values.** Answer 5 says the two strings and empty are the only cases. Any other value has no score window.
15. **Estimate-revision groups.** Answer 28 does not say what happens when either snapshot is missing, or how a tiny change is told from "unchanged".
16. **Top 2% cut.** Answer 29 does not say how the top 2% and bottom 2% are cut when the quarter's count is not divisible, or when changes tie.
17. **Any-event sample.** Answer 30 says one random date per company and quarter. Answer 37 says symbols stay separate and renames are not linked. "Company" is then not defined. Answer 33 drops ETFs because they have no `eps_history` rows. The any-event side report does not use `eps_history`, so that drop does not remove an ETF from answer 30. Answer 30 also does not name the random draw, or whether the 5-session window starts at that date's close or at the next session.
18. **The 4-point conversion.** The correction says that, with a typical report move of about 8%, a 0.71% to 0.82% return spread is a gap of about 3.5 to 4 points. The arithmetic that turns that return spread into a hit-rate gap is not stated, so the label's comparison cannot be recomputed from the text. The 4-point figure itself stays a label, as answer 24 says.
19. **Atilgan's printed level spread.** The correction says Table 3 shows 0.82% for the level. The full-sample abnormal-return difference printed for the level sort is 81.5 basis points. 0.82% is the later-subperiod figure in the paper's text. This draft keeps the answered 0.82% and does not replace it.

---

## Sources

- Handover, 2026-12-23, "Model_M1 v3, one test"
- Answers to the 40 questions, approved by Dan, 2026-12-23
- `docs/protocol_v2.md`
- `v2/bs.py`
- Xing, Zhang and Zhao (2010), "What Does the Individual Option Volatility Smirk Tell Us About Future Equity Returns?", Journal of Financial and Quantitative Analysis 45(3): https://doi.org/10.1017/s0022109010000220
- Atilgan (2014), "Volatility spreads and earnings announcement returns", Journal of Banking & Finance 38: https://doi.org/10.1016/j.jbankfin.2013.10.007
- DoltHub: https://www.dolthub.com/repositories/post-no-preference/options , https://www.dolthub.com/repositories/post-no-preference/earnings , https://www.dolthub.com/repositories/post-no-preference/stocks
