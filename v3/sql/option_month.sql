SELECT date, act_symbol, expiration, strike, call_put, bid, ask, vol, delta
FROM option_chain
WHERE date >= '__START__'
  AND date < '__END__'
  AND date < '2026-05-01'
  AND DATEDIFF(expiration, date) BETWEEN 20 AND 50
