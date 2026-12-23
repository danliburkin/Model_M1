CREATE OR REPLACE TABLE eligible AS  -- §9.4: dates that the any-event draw may pick
SELECT date_trunc('quarter', r.last_date)::DATE AS quarter, r.act_symbol,
       ROW_NUMBER() OVER (
           PARTITION BY date_trunc('quarter', r.last_date), r.act_symbol ORDER BY r.last_date) AS place,
       r.earlier_date, r.last_date, a.date AS start_date, b.date AS end_date
FROM reading AS r
JOIN session AS s ON s.date = r.last_date
JOIN session AS low ON low.n = s.n - 15 AND low.date >= DATE '2020-01-02'
JOIN session AS high ON high.n = s.n + 15
JOIN session AS a ON a.n = s.n + 1
JOIN session AS b ON b.n = s.n + 6
WHERE r.act_symbol IN (SELECT act_symbol FROM eps_history)
  AND EXISTS (
      SELECT 1 FROM earnings_calendar AS c
      WHERE c.act_symbol = r.act_symbol
        AND date_trunc('quarter', c.date) = date_trunc('quarter', r.last_date))
  AND NOT EXISTS (
      SELECT 1 FROM earnings_calendar AS c
      WHERE c.act_symbol = r.act_symbol AND c.date BETWEEN low.date AND high.date);
