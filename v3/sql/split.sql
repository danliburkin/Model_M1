SELECT act_symbol, ex_date, to_factor, for_factor
FROM split
WHERE ex_date >= '2019-09-01'
  AND ex_date < '2026-05-01'
