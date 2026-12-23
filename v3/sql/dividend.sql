SELECT act_symbol, ex_date, amount
FROM dividend
WHERE ex_date >= '2019-09-01'
  AND ex_date < '2026-05-01'
