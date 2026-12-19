-- Usable and eligible counts per ticker and month.
-- Members: membership days in the option window.
-- QQQ and SPY: every session in that window.
-- A day with no coverage row, or a false flag, does not count as usable or eligible.

WITH days AS (
    SELECT ticker, date
    FROM member_day
    WHERE date >= DATE '__OPTION_START__'
      AND date <= DATE '__OPTION_END__'
    UNION
    SELECT refs.ticker, session.date
    FROM session
    CROSS JOIN (VALUES __REF_VALUES__) AS refs(ticker)
    WHERE session.date >= DATE '__OPTION_START__'
      AND session.date <= DATE '__OPTION_END__'
)
SELECT
    days.ticker,
    strftime(days.date, '%Y-%m') AS month,
    COUNT(*) AS sessions,
    CAST(SUM(CASE WHEN coverage.usable THEN 1 ELSE 0 END) AS INTEGER) AS usable,
    CAST(SUM(CASE WHEN coverage.eligible THEN 1 ELSE 0 END) AS INTEGER) AS eligible
FROM days
LEFT JOIN coverage
    ON coverage.underlying = days.ticker
   AND coverage.date = days.date
GROUP BY days.ticker, strftime(days.date, '%Y-%m')
ORDER BY days.ticker, month;
