SELECT 'option_chain' AS table_name, COUNT(*) AS rows, MAX(date) AS last_date FROM option_chain
UNION ALL
SELECT 'ohlcv', COUNT(*), MAX(date) FROM ohlcv
UNION ALL
SELECT 'split', COUNT(*), MAX(ex_date) FROM split
UNION ALL
SELECT 'dividend', COUNT(*), MAX(ex_date) FROM dividend
UNION ALL
SELECT 'earnings_calendar', COUNT(*), MAX(date) FROM earnings_calendar
UNION ALL
SELECT 'eps_history', COUNT(*), MAX(period_end_date) FROM eps_history
UNION ALL
SELECT 'eps_estimate', COUNT(*), MAX(date) FROM eps_estimate
