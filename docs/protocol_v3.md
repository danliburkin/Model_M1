# Protocol v3

Date: 2026-12-23. Status: **binding**, approved by Dan on 2026-12-23. No result is computed before this file is committed.

This protocol records the handover of 2026-12-23 and Dan's answers of the same day. Code base: branch `v2` at `183711e`. The rules in §§0 to 11, the labels in §13, and "Chosen by the builder" are the whole protocol. Git keeps the earlier answer tables.

v2 (`docs/protocol_v2.md`) stays as committed. No v2 study result has been computed. This protocol does not amend v2.

---

## 0. Scope, order, holdout

**Goal.** Flag situations where option prices say more than the public data does. Any event counts, including a weak company report. Personal use, free data only, not a trading strategy.

**One test.** When options lean to the downside before a report, does the stock then do worse than the market? The score is §6. The result labels are §8. Side reports in §9 never change that result.

**Why this replaces v2.** v2 has five tests, and only E2 asks this question. E2 would have about 60 usable reports (estimate). No v2 test has been run.

**Order of work.**
1. Dan commits this protocol.
2. On Dan's laptop: clone the three Dolt databases and print the full count. Counts only (§10).
3. If the count is at least 15,000, Dan runs the test once and logs it (§11).
4. After the run, write up and stop. Industry counts need their own protocol, whatever the result is.

**Holdout.**
- No query reads a row dated 2026-05-01 or later. `option_chain`, `ohlcv`, `earnings_calendar`, `eps_estimate`: `date < '2026-05-01'`. `split`, `dividend`: `ex_date < '2026-05-01'`. `eps_history` has no report date, so only rows with a matching report date before 2026-05-01 are read.
- A report whose score would use a close on 2026-05-01 or later is dropped.
- Disclosure: SPY option prices of 2026-12-18 were viewed on 2026-12-23, with no returns computed.
- Disclosure: on 2026-12-23 the weekly change of the lean was computed for 110 companies, for 2021-10-11 to 2021-10-18 and for 2024-07-08 to 2024-07-15. The standard deviations were 2.3 and 2.5 volatility points. No score was computed.
- Earlier disclosure, carried from v2 [S: `docs/protocol_v2.md` §0]: on 2026-11-16 one Stage 0 aggregate touched holdout dates. It was the median of `realized_vol_20d` over all dates to 2026-11-10, printed as 0.3227. No holdout close, return, label or score was printed.

**v2 stop.** Stop S4.3 and stages S5 to S7. Leave `v2` as it is and take no coverage decision there. `v2/bs.py` stays in the repo. v3 does not use it. Keep the SEC filings loader for later, and keep `research/ledger.jsonl`. At `183711e`, `docs/v2/checks/coverage.md` is already committed, and S4.3 stays unchecked.

**Runs.** One run, by Dan, after the protocol commit. No change to the lean, the groups, the score, the labels or the sample after results are seen. The 4-point label in §8 may be changed before the commit, never after. It switches nothing on or off.

---

## 1. Data

Free DoltHub databases, owner `post-no-preference`.

| Database | Tables | Used for |
|---|---|---|
| `options` | `option_chain`: bid, ask, delta, vol, strike, expiration | Lean. `vol` and `delta` are used as stored |
| `earnings` | `eps_history`: reported, estimate; `earnings_calendar`: report date, `when`; `eps_estimate`: date, period, period_end_date, consensus | Report date, side reports |
| `stocks` | `ohlcv`: daily prices, not split-adjusted; `split`: ex_date, to_factor, for_factor; `dividend`: ex_date, amount | Size, move, score |

The calendar is XNYS, v2's `session` table.

The handover says `option_chain` has about 1,500 companies a day since 2020, mostly Monday, Wednesday and Friday. That is a description of the source, not a count from this protocol.

**Known data flaws.** Nothing is filled in.
- `earnings_calendar` has no rows from 2022-01-24 to 2022-01-28.
- `option_chain` has none from 2024-07-31 to 2024-08-09. This was checked on AAPL.
- Expect about 3% fewer reports than 20,000. The gate stays at 15,000.
- `dividend.amount` can already be split-adjusted just before a split. AAPL on 2020-08-07 shows 0.205, and 0.82 was paid. This is accepted.

**Why stored `vol` and `delta` are used.** DoltHub's numbers allow for dividends and early exercise. `v2/bs.py` does not. AT&T, 2021-09-27, strike 27, expiry 2021-10-22, ex-dividend date 2021-10-07: DoltHub has 18.8 on the call and 19.0 on the put; `v2/bs.py` with the trailing yield gives 16.4 and 25.3.

**Not queried while this protocol was written.** No database was cloned for a count or a result.

---

## 2. Universe, dates, drops

1. **Symbols.** A symbol is in the universe on a lean date when `option_chain` has that symbol on that date. Both lean dates must qualify. Today's index list is not used. Every symbol counts. Renames and share classes are separate symbols. There is no share-class rule. `reported` and `estimate` do not identify a company: on 2021-11-04, 18 groups of symbols shared both, for example APTV and USM, which are unrelated.
2. **ETFs.** No ETF list is used. A symbol with no row in `eps_history` drops out. SPY is used only as the market.
3. **Report date.** The one `earnings_calendar` date within 75 calendar days after `period_end_date`. Day 75 counts. The date must be after `period_end_date`. None or several: drop.
4. **Time of day.** `Before market open` and `After market close` keep those windows. Empty, or any other `when` value, counts as unknown.
5. **Holidays and weekends.** Drop `option_chain` and `ohlcv` rows dated on a market holiday or a weekend. A report date on such a day is kept and follows §6.4.
6. **Window.** Calendar quarters 2020Q1 to 2026Q1, plus April 2026 as a short last quarter if it passes §7. Every query follows the holdout rule in §0.

---

## 3. Lean

**Lean** = stored `vol` of the chosen put, minus stored `vol` of the chosen call. Implied volatility is only the unit. Adapted from Xing, Zhang and Zhao (2010) [S]. The paper's skew is a put with strike-to-stock-price ratio closest to 0.95, minus a call with strike-to-stock-price ratio closest to 1. This protocol keeps the delta version, so calm and volatile stocks are comparable.

For each symbol and date, in this order:

1. **Copies.** When several strikes of one expiry and type have the same `vol`, only the strike whose `delta` is nearest 0.50, sign ignored, is real. The others are copies and are removed.
2. **Usable.** The quote passes §3.5, `vol` is above zero, and `delta` is inside its band. The put band is −0.45 to −0.15. The call band is 0.35 to 0.65. The stock price is not used.
3. **Expiry.** Days left are calendar days from the quote date. Keep expiries with 20 to 50 days left that have a usable put and a usable call. Take the one nearest 30 days. Tie: the earlier expiry. None: no reading.
4. **Strikes.** Take the put nearest −0.25 and the call nearest 0.50. Tie: the smaller bid-ask gap, then the lower strike.
5. **Quote.** Midpoint = `(bid + ask) / 2`. The bid-ask gap is at most half the midpoint: `ask − bid ≤ 0.5 × midpoint`. Bid zero or missing, ask missing, or ask below bid: not usable.

---

## 4. Change

**Change** = lean at the last reading, minus lean at the earlier reading.

1. **Last close.** The last close is the score's starting close in §6. A session is an XNYS session.
2. **Last reading.** The newest reading that is 1 or 2 sessions before the last close. The reading is never on the last close's own day. The close is an input of `vol` and also the start of the score. An error in it would raise the lean and lower the score's return at once. That would make a gap without information, and neither the interval nor the shuffle would detect it. The rule also protects against a report date that is one day late.
3. **Earlier reading.** Counted from the last reading. The reading 7 calendar days earlier. If none is usable, the nearest usable reading 5 to 9 calendar days earlier. If two are equally near, the earlier. None: drop.
4. **Expiry.** Each date uses its own nearest expiry. Companies with weekly options usually have no common expiry on both dates in this data.
5. **Missing reading.** If neither of the two sessions before the last close has a reading, drop the report and count the drop.

---

## 5. Groups and flags

1. **Quarter.** The calendar quarter of the report date, except April 2026, which §7 keeps separate.
2. **Who is sorted.** Only reports that have everything: one report date, both leans, size, move, and the closes of the stock and SPY at both ends of the score. `reported` and `estimate` aren't needed; a report without them is left out of side report 1 only. If two `period_end_date`s of a symbol match one report date, drop both.
3. **Size.** Raw close times volume, averaged over the 60 sessions up to the earlier reading. Fewer than 40 sessions: drop.
4. **Move.** The stock's return minus SPY's return between the two reading dates, using the return in §6.
5. **Cuts.** `NTILE`, in this order: 3 by size, 3 by move inside each size group, 5 by change inside each cell. Each cut sorts the value ascending, then symbol, then report date.
6. **Small cells.** A cell with fewer than 25 reports is left out and counted.
7. **Flags.** In each kept cell, flagged = top fifth of changes, opposite = bottom fifth. The top fifth is `NTILE` bucket 5. The bottom fifth is bucket 1.

---

## 6. Score

**Score.** Did the stock do worse than SPY, from the last close before the report to the first close after it?

1. **Before market open.** From the close of the session before the report date to the close of the report date.
2. **After market close.** From the close of the report date to the close of the next session.
3. **Time unknown.** From the close of the session before the report date to the close of the session after it.
4. **Report date not a trading day.** From the last session before it to the first session after it.
5. **Return.** From session a to session b: `(close_b × F + D) / close_a − 1`. Closes are raw `ohlcv.close`. `F` is the product of `to_factor / for_factor` over split ex-dates after a, up to and including b. `D` is the sum of dividend amounts over dividend ex-dates after a, up to and including b. A dividend that follows a split inside the window is multiplied by that split's factor, `to_factor / for_factor`. The same formula is used for the stock and for SPY. No split in the window: `F = 1`. No dividend in the window: `D = 0`.
6. **Worse.** The stock did worse when its return is below SPY's return.
7. **Tie.** A tie is "not worse".
8. **Missing close.** Drop the report and count the drop.

---

## 7. Gap

**Gap** = share of flagged reports that did worse, minus the same share of the opposite fifth. One gap per quarter, then the average. Quarters have equal weight.

A quarter enters only with at least 50 flagged reports and 50 opposite reports. A quarter left out is listed with its count. The quarters are 2020Q1 to 2026Q1, plus April 2026 as a short last quarter if it passes the 50-and-50 rule.

---

## 8. Result

**Interval.** A 95% Student interval across the quarterly gaps.

**Above zero.** The result is above zero only when both hold: the interval's lower end is above zero, and fewer than 2.5% of shuffles reach the real gap. If only one holds, the label is "no effect found", and both numbers are printed.

**Labels.** The 4-point figure is a label for the size. It switches nothing on or off.
- Interval entirely below zero: opposite direction. No claim.
- Otherwise, if the result is not above zero: no effect found.
- Above zero, average under 4 points: real, smaller than published.
- Above zero, average 4 points or more: at least as large as published.

**Published comparison** [S: Atilgan 2014, Table 3]. Print the full-sample abnormal-return differences in basis points: 81.5 for the level, 70.8 for the change from day −6 to day −1, and 166.3 for the double sort. The abstract's "more than 1.5%" is the double sort. The change is the closest to this test. The matching hit-rate gap is `2 × Φ(d / (2 × s)) − 1`, where `d` is the return difference, `s` is the standard deviation of report returns against the market, assumed 8%, and `Φ` is the standard normal distribution function. `d = 0.708%` gives 3.5 points. `d = 0.815%` gives 4.1 points.

**After the run.** Write up and stop. Industry counts need their own protocol, whatever the result is.

**Check.** 10,000 shuffles. One generator: `numpy.random.default_rng(0)`. One shuffle reorders the changes inside every kept cell and gives one average gap over the quarters that entered §7. Cells are taken in the order quarter, size group, move group. Inside a cell, rows are ordered by symbol, then report date. A shuffle reaches the real gap when its average gap is equal to or higher than the real average gap. If the mean of the 10,000 shuffled averages is more than 0.5 points from zero, the code is wrong and no result is reported.

---

## 9. Side reports

Reported beside the result, never used to change it.

Each side gap is one gap per quarter, then the plain average with its 95% Student interval. Side reports 1, 2 and 3 use the quarters of the main test; 1 and 2 also use its flags; a quarter needs at least one report on each side. Side reports 4 and 5 are sorted anew with all rules of §§5 and 7.

1. **Missed estimates.** Miss = `reported < estimate`. Equal is not a miss and is counted separately. Report both miss rates, and the same gap with miss as the outcome.
2. **Estimate revisions.** Use `consensus` from `eps_estimate` rows whose `period` is `Current Quarter` or `Next Quarter` and whose `period_end_date` is the report's `period_end_date`. The later snapshot is the last row with `date` before the last reading. The earlier snapshot is the last row with `date` at least 28 days before that later snapshot's `date`. Cut, unchanged, or raised: unchanged means the two `consensus` values are equal as stored. If either snapshot is missing, `consensus` is missing, or a split ex-date falls between the two snapshot dates: a fourth group, "no data", only counted. Report the gap inside cut, unchanged, and raised.
3. **Top 2%.** Inside the quarter, among reports that have everything. Sort by change ascending, then symbol, then report date. Each end is 2% of that count, rounded up. Compare the top end with the bottom end.
4. **Any event.** "Company" means symbol. Use only symbols with a row in `eps_history`, and only quarters in which `earnings_calendar` has a report of that symbol. The random date is the date of the last reading, and its quarter is the quarter used. A date is eligible when it has a lean, an earlier reading under §4, no `earnings_calendar` report of that symbol within 15 sessions either way, and a score window whose closes are all before 2026-05-01. Draw with one `numpy.random.default_rng(0)`, over quarters ascending, then symbols ascending. Eligible dates are ascending. The score runs from the close of the next session to the close 5 sessions after that next session. These dates are sorted anew with all rules of §§5 and 7. The 15 sessions on each side of the date must lie between 2020-01-02 and 2026-04-30, because the calendar is read only there.
5. **Last close's own day.** Take the reports that also have a reading on the last close's own day. Sort them twice: once with that reading as the last one, the earlier reading counted from it, and once with the main readings. Print both gaps. Print beside the first: "may contain the closing-price error (§4.2)".

---

## 10. Count gate

Later, on Dan's laptop, counts only. Every count query follows the holdout rule in §0.

The count is the number of reports that have everything in §5.2. Expected size in the handover: in a sample of 186 companies (October 2021 and July 2024), about 60% had both readings, about 20,000 reports from 2020 to April 2026. The known gaps in §1 imply about 3% fewer reports than 20,000. Minimum to go on: 15,000. Below 15,000: stop before the run. v2's `SKEW30` would leave about 10,000.

---

## 11. Ledger and amendments

**Ledger.** The one run appends one line to `research/ledger.jsonl` with: the protocol commit, the code commit, the data snapshot (Dolt commit of each database, row counts, last dates), every quarterly gap, the average, the interval, the shuffle share, and drop counts by reason.

**Binding.** This file is binding, approved by Dan on 2026-12-23. v2 is not amended by this protocol. Before any result, a rule changes only by a dated line in this section. After a result is seen, nothing changes.

- 2026-12-23, disclosure, no rule change. Earlier looks at dates from 2026-05-01 on that §0 does not list: (1) 2026-05-24: a few AAPL option prices of May 2026, in `api_report.md` on `main`. (2) 2026-11-06 to 2026-11-08: index prices, volatility and credit spreads to 2026-11-05, and NVDA stock and option prices to 2026-11-06. Claude tested whether options moved before the falls and found no sign of it. Credit spreads and Treasury yields had moved first. (3) 2026-11-16: live quote pages, and the date of a KLAC split in June 2026. (4) 2026-12-22: last listing dates in Tiingo's public list. (5) 2026-12-23: web pages with index returns to late May 2026 and 2026 shares of companies beating estimates. The v3 sample ends on 2026-04-30, so none of these dates is in it.
- 2026-12-23, details settled while coding, before any count or result: (1) §8: a shuffled average within 1e-12 of the real one counts as equal, because of rounding. (2) §9.1: each miss rate is the plain average of the quarterly rates. (3) §9.2: a split counts when its ex-date is after the earlier snapshot, up to and including the later one. (4) §9.4: "within 15 sessions" covers every calendar day from the 15th session before to the 15th session after. Size, closes, factors and amounts are checked after the draw. A drawn date that lacks one is dropped and counted, and nothing is drawn in its place. (5) §9.5: both sorts use the same reports, the ones that have everything with both sets of readings.
- 2026-12-23, detail settled while coding, before any count or result: §6.8: a close that is not above zero counts as a missing close.
- 2026-12-23, rule change before any count or result: a report with a `split` row in its move window or its score window is dropped and counted as "split in a window". The same holds for the dates in side reports 4 and 5. Reason: DoltHub's `split` table has false dates and wrong factors. AMZN is stored on 2022-05-26 and on 2022-06-06, and only the second is real. TSLA on 2020-08-31 has the factor 4, and 5 is right. Of 305 rows of 2022 with a price on both days, 37 do not match the price move. `F` in §6.5 is therefore always 1, and no dividend is multiplied by a factor. Builder's choice 3 and the split parts of choices 2 and 4 no longer apply.
- 2026-12-23, data check through DoltHub's web access, no lean and no score computed. Option quotes against stored closes, 27 companies on 2021-10-13 and 2023-05-10: after interest and dividends, the stock price implied by the options is within 0.2% of the close for 24 and within 0.6% for the other three. Report dates of 8 large companies: at least 2 of 199 are wrong. ORCL is stored on 2020-09-09 and reported on 2020-09-10. NFLX on 2024-10-17 is marked before the open and reported after the close. Such errors stay in the sample. They make a real gap look smaller.
- 2026-12-23, clarification of the split rule, the code is unchanged: "in a window" means after the window's first day, up to and including its last day, as in §6.5. A `split` row of SPY counts too; DoltHub stores none. In side reports 4 and 5 such a date is left out. It is not listed under "split in a window".
- 2026-12-23, rule change before any count or result, for §3.3 and §3.4: the volatility is read at the target itself, delta −0.25 for the put and 0.50 for the call. (1) Take the nearest strike on each side of the target and draw a straight line between the two, `vol` against `delta`. The leg's volatility is the value of the line at the target. A strike exactly on the target is used alone. (2) A strike counts for this when it passes §3.1 and §3.5, its `vol` is above zero, and its delta is from −0.55 to −0.05 for a put or from 0.20 to 0.70 for a call. (3) With no strike on one side, the usable strike nearest the target is used, as before. (4) Ties on one side are broken as in §3.4. (5) An expiry still needs a usable put and a usable call (§3.2). Expiries where both legs have a strike on each side, or on the target, come first; among them the one nearest 30 days; tie: the earlier expiry. The same dates have readings as before, so the count does not change. Reason: the nearest strike changes from week to week, and that alone moves the lean.
- 2026-12-23, data checks through DoltHub's web access, no score computed. (1) Weekly change of the lean under the old and the new rule, for 227 symbols on four pairs of dates: symbols starting with A (2020-09-09 to 2020-09-16), N (2022-08-10 to 2022-08-17), C (2024-03-06 to 2024-03-13) and S (2025-09-10 to 2025-09-17). The middle 80% of the changes spans 6.9 points under the old rule and 5.5 under the new one. For 21 symbols the two rules differ by more than 2 points. 10 of the 45 symbols in the top fifth leave it. Also seen: 78 chosen companies, 2023-05-10 to 2023-05-17 and 2025-09-10 to 2025-09-17. (2) Option dates: on 2020-03-11, 2025-10-14 and 2026-03-10, the stock price implied by the options of ten large companies is within 1% of the close of that day. In 28 of 30 cases it is nearer to that close than to the next day's. In the other two the closes differ by less than 0.5%.

---

## 13. What a result may claim

These labels apply after the run is done. The 4-point figure labels the size. It does not start another study.

| Result | May claim | May not claim |
|---|---|---|
| Interval entirely below zero | Opposite direction. No claim | That the lean predicts a worse score |
| Not above zero | No effect found, on this score, in this sample | That option prices never lead the stock |
| Above zero, average under 4 points | Real, smaller than published | That the gap is at least as large as published |
| Above zero, average 4 points or more | At least as large as published | A trading rule; informed trading in general |
| Side reports | The named descriptive numbers | A change to the result |
| Shuffle mean more than 0.5 points from zero | The code is wrong and no result is reported | Any label |

"Above zero" requires both the interval's lower end above zero and fewer than 2.5% of shuffles reaching the real gap. If only one holds, the label is "no effect found", and both numbers are printed.

---

## Chosen by the builder

These are the simplest readings of details the answers left open. They are part of the protocol.

1. **Copy tie.** If two copied strikes are equally near delta 0.50, sign ignored, the lower strike is the real one.
2. **Empty product.** No split in the return window means `F = 1`. No dividend means `D = 0`. A split's factor is `to_factor / for_factor`.
3. **Several splits before a dividend.** A dividend is multiplied by the factor of each split whose ex-date is after session a and on or before the dividend's ex-date.
4. **Missing factor or amount.** A split in the window with a missing factor, or a dividend in the window with a missing amount: drop the report and count the drop.
5. **Two estimate periods.** If both `Current Quarter` and `Next Quarter` match the report's `period_end_date` on the snapshot date, use `Current Quarter`.
6. **Snapshot choice.** Among matching rows, the later snapshot is the latest `date` before the last reading. The earlier snapshot is the latest `date` that is at least 28 days before that later date.
7. **Size window.** The 60 sessions run up to and including the earlier reading's date.
8. **Any-event draw.** One generator walks quarters ascending, then symbols ascending, and picks one eligible date by its index in the ascending date list.
9. **Any-event window.** "5 sessions after that" means 5 sessions after the next session, so the window is 5 sessions long.
10. **Label order.** An interval entirely below zero is labelled "opposite direction" before the "no effect found" label is considered.
11. **Any-event gap.** The any-event dates are sorted anew with all rules of §§5 and 7.

No two remaining rules were found to contradict each other.

---

## Sources

- Handover, 2026-12-23, "Model_M1 v3, one test"
- Answers approved by Dan, 2026-12-23
- `docs/protocol_v2.md`
- Xing, Zhang and Zhao (2010), "What Does the Individual Option Volatility Smirk Tell Us About Future Equity Returns?", Journal of Financial and Quantitative Analysis 45(3): https://doi.org/10.1017/s0022109010000220
- Atilgan (2014), "Volatility spreads and earnings announcement returns", Journal of Banking & Finance 38: https://doi.org/10.1016/j.jbankfin.2013.10.007
- DoltHub: https://www.dolthub.com/repositories/post-no-preference/options , https://www.dolthub.com/repositories/post-no-preference/earnings , https://www.dolthub.com/repositories/post-no-preference/stocks
