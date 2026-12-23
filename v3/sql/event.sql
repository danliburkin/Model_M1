CREATE OR REPLACE TABLE event AS
WITH main AS (
    SELECT r.act_symbol, r.period_end_date, r.report_date AS event_date,
           r.earlier_date, r.last_date, a.date AS start_date, b.date AS end_date
    FROM report_state AS r
    JOIN session AS a ON a.n = r.start_n
    JOIN session AS b ON b.n = r.end_n
    WHERE r.reason IS NULL
)
SELECT 'main' AS study, * FROM main
UNION ALL
SELECT 'own day', m.act_symbol, m.period_end_date, m.event_date,  -- §9.5
       r.earlier_date, r.last_date, m.start_date, m.end_date
FROM main AS m
JOIN reading AS r ON r.act_symbol = m.act_symbol AND r.last_date = m.start_date
UNION ALL
SELECT 'any event', e.act_symbol, NULL, e.last_date,  -- §9.4
       e.earlier_date, e.last_date, e.start_date, e.end_date
FROM eligible AS e
JOIN pick AS p USING (quarter, act_symbol, place);
