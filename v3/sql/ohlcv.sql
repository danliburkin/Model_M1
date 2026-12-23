SELECT date, act_symbol, close, volume
FROM ohlcv
WHERE date >= '2019-09-01'
  AND date < '2026-05-01'
