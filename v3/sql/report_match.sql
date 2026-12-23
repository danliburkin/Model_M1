SELECT
    h.act_symbol,
    h.period_end_date,
    c.date AS report_date,
    c."when" AS report_when,
    COUNT(*) OVER (
        PARTITION BY h.act_symbol, h.period_end_date
    ) AS calendar_dates
FROM eps_history AS h
JOIN earnings_calendar AS c
  ON c.act_symbol = h.act_symbol
 AND c.date > h.period_end_date
 AND c.date <= h.period_end_date + INTERVAL 75 DAY
 AND c.date < DATE '2026-05-01'
