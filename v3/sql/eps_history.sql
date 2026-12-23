SELECT h.act_symbol, h.period_end_date, h.reported, h.estimate
FROM eps_history AS h
WHERE EXISTS (
    SELECT 1
    FROM earnings_calendar AS c
    WHERE c.act_symbol = h.act_symbol
      AND c.date > h.period_end_date
      AND c.date <= DATE_ADD(h.period_end_date, INTERVAL 75 DAY)
      AND c.date < '2026-05-01'
)
