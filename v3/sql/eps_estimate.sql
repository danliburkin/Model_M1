SELECT date, act_symbol, period, period_end_date, consensus
FROM eps_estimate
WHERE date >= '2019-11-01'
  AND date < '2026-05-01'
