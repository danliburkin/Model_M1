-- Missing stock and option bars during membership.
-- Members: membership days in the source window.
-- QQQ and SPY: every session in that window.
-- Alpaca needs both raw and all. Tiingo needs a daily row.
-- An option name is listed when any expected session has no option bar.
-- longest_run is the longest stretch of consecutive missing expected sessions.
-- Placeholders are filled by gap_report before the script runs.

WITH refs AS (
    SELECT ticker FROM (VALUES __REF_VALUES__) AS r(ticker)
),
alpaca_days AS (
    SELECT ticker, date
    FROM member_day
    WHERE date >= DATE '__STOCK_START__'
      AND date <= DATE '__LAST__'
    UNION
    SELECT refs.ticker, session.date
    FROM session
    CROSS JOIN refs
    WHERE session.date >= DATE '__STOCK_START__'
      AND session.date <= DATE '__LAST__'
),
alpaca_present AS (
    SELECT ticker, date
    FROM alpaca_stock_bar
    WHERE adjustment = 'raw'
    INTERSECT
    SELECT ticker, date
    FROM alpaca_stock_bar
    WHERE adjustment = 'all'
),
s2 AS (
    SELECT DISTINCT ticker
    FROM member_day
    WHERE date >= DATE '__S2_START__'
      AND date <= DATE '__LAST__'
    UNION
    SELECT ticker FROM refs
),
tiingo_days AS (
    SELECT member_day.ticker, member_day.date
    FROM member_day
    JOIN s2 ON s2.ticker = member_day.ticker
    WHERE member_day.date >= DATE '__PRICE_START__'
      AND member_day.date <= DATE '__LAST__'
    UNION
    SELECT refs.ticker, session.date
    FROM session
    CROSS JOIN refs
    WHERE session.date >= DATE '__PRICE_START__'
      AND session.date <= DATE '__LAST__'
),
option_names AS (
    SELECT DISTINCT ticker
    FROM member_day
    WHERE date >= DATE '__OPTION_START__'
      AND date <= DATE '__OPTION_END__'
    UNION
    SELECT ticker FROM refs
),
option_days AS (
    SELECT member_day.ticker, member_day.date
    FROM member_day
    JOIN option_names ON option_names.ticker = member_day.ticker
    WHERE member_day.date >= DATE '__OPTION_START__'
      AND member_day.date <= DATE '__OPTION_END__'
    UNION
    SELECT refs.ticker, session.date
    FROM session
    CROSS JOIN refs
    WHERE session.date >= DATE '__OPTION_START__'
      AND session.date <= DATE '__OPTION_END__'
),
option_present AS (
    SELECT DISTINCT option_contract.underlying AS ticker, option_bar.date
    FROM option_bar
    JOIN option_contract ON option_contract.contract = option_bar.contract
),
option_flag AS (
    SELECT
        option_days.ticker,
        option_days.date,
        CASE WHEN option_present.date IS NULL THEN 1 ELSE 0 END AS missing
    FROM option_days
    LEFT JOIN option_present
        ON option_present.ticker = option_days.ticker
       AND option_present.date = option_days.date
),
option_seq AS (
    SELECT
        ticker,
        date,
        missing,
        ROW_NUMBER() OVER (PARTITION BY ticker ORDER BY date) AS day_n,
        ROW_NUMBER() OVER (PARTITION BY ticker, missing ORDER BY date) AS kind_n
    FROM option_flag
),
option_run AS (
    SELECT ticker, MAX(run_len) AS longest_run
    FROM (
        SELECT ticker, COUNT(*) AS run_len
        FROM option_seq
        WHERE missing = 1
        GROUP BY ticker, day_n - kind_n
    ) runs
    GROUP BY ticker
),
alpaca_gap AS (
    SELECT
        'alpaca' AS source,
        alpaca_days.ticker,
        COUNT(*) AS expected,
        COUNT(alpaca_present.date) AS present,
        COUNT(*) - COUNT(alpaca_present.date) AS missing,
        MIN(CASE WHEN alpaca_present.date IS NULL THEN alpaca_days.date END) AS first_missing,
        MAX(CASE WHEN alpaca_present.date IS NULL THEN alpaca_days.date END) AS last_missing
    FROM alpaca_days
    LEFT JOIN alpaca_present
        ON alpaca_present.ticker = alpaca_days.ticker
       AND alpaca_present.date = alpaca_days.date
    GROUP BY alpaca_days.ticker
    HAVING COUNT(*) > COUNT(alpaca_present.date)
),
tiingo_gap AS (
    SELECT
        'tiingo' AS source,
        tiingo_days.ticker,
        COUNT(*) AS expected,
        COUNT(tiingo_daily.date) AS present,
        COUNT(*) - COUNT(tiingo_daily.date) AS missing,
        MIN(CASE WHEN tiingo_daily.date IS NULL THEN tiingo_days.date END) AS first_missing,
        MAX(CASE WHEN tiingo_daily.date IS NULL THEN tiingo_days.date END) AS last_missing
    FROM tiingo_days
    LEFT JOIN tiingo_daily
        ON tiingo_daily.ticker = tiingo_days.ticker
       AND tiingo_daily.date = tiingo_days.date
    GROUP BY tiingo_days.ticker
    HAVING COUNT(*) > COUNT(tiingo_daily.date)
),
option_gap AS (
    SELECT
        'option' AS source,
        option_days.ticker,
        COUNT(*) AS expected,
        COUNT(option_present.date) AS present,
        COUNT(*) - COUNT(option_present.date) AS missing,
        MIN(CASE WHEN option_present.date IS NULL THEN option_days.date END) AS first_missing,
        MAX(CASE WHEN option_present.date IS NULL THEN option_days.date END) AS last_missing,
        MAX(option_run.longest_run) AS longest_run
    FROM option_days
    LEFT JOIN option_present
        ON option_present.ticker = option_days.ticker
       AND option_present.date = option_days.date
    JOIN option_run ON option_run.ticker = option_days.ticker
    GROUP BY option_days.ticker
    HAVING COUNT(*) > COUNT(option_present.date)
)
SELECT source, ticker, expected, present, missing, first_missing, last_missing, NULL AS longest_run
FROM alpaca_gap
UNION ALL
SELECT source, ticker, expected, present, missing, first_missing, last_missing, NULL AS longest_run
FROM tiingo_gap
UNION ALL
SELECT source, ticker, expected, present, missing, first_missing, last_missing, longest_run
FROM option_gap
ORDER BY source, ticker;
