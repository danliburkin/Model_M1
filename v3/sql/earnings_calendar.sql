SELECT act_symbol, date, `when`
FROM earnings_calendar
WHERE date >= '2020-01-01'
  AND date < '2026-05-01'
