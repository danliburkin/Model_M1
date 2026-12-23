CREATE OR REPLACE TABLE report_state AS
WITH matched AS (  -- §2.3
    SELECT h.act_symbol, h.period_end_date, MIN(c.date) AS report_date,
           ANY_VALUE(c."when") AS report_when, COUNT(*) AS calendar_dates
    FROM eps_history AS h
    JOIN earnings_calendar AS c
      ON c.act_symbol = h.act_symbol
     AND c.date > h.period_end_date AND c.date <= h.period_end_date + 75
    GROUP BY h.act_symbol, h.period_end_date
),
report AS (  -- §6: first and last session of the score
    SELECT *,
           COUNT(*) FILTER (WHERE calendar_dates = 1)
               OVER (PARTITION BY act_symbol, report_date) AS period_ends,
           (SELECT MAX(n) FROM session WHERE date < report_date
               OR (date = report_date AND report_when = 'After market close')) AS start_n,
           (SELECT MIN(n) FROM session WHERE date > report_date
               OR (date = report_date AND report_when = 'Before market open')) AS end_n
    FROM matched
),
last_reading AS (  -- §4.2
    SELECT r.act_symbol, r.period_end_date,
           COUNT(o.date) AS days_with_rows, MAX(l.date) AS last_date
    FROM report AS r
    JOIN session AS s ON s.n BETWEEN r.start_n - 2 AND r.start_n - 1
    LEFT JOIN option_day AS o ON o.act_symbol = r.act_symbol AND o.date = s.date
    LEFT JOIN lean AS l ON l.act_symbol = r.act_symbol AND l.date = s.date
    GROUP BY r.act_symbol, r.period_end_date
),
earlier_reading AS (  -- §4.3
    SELECT a.act_symbol, a.period_end_date, a.last_date, l.date AS earlier_date
    FROM last_reading AS a
    JOIN lean AS l
      ON l.act_symbol = a.act_symbol
     AND l.date BETWEEN a.last_date - 9 AND a.last_date - 5
    QUALIFY ROW_NUMBER() OVER (
        PARTITION BY a.act_symbol, a.period_end_date
        ORDER BY ABS(date_diff('day', l.date, a.last_date) - 7), l.date) = 1
),
price AS (
    SELECT p.act_symbol, p.date, s.n, p.volume
    FROM ohlcv AS p
    JOIN session AS s ON s.date = p.date
    WHERE p.close IS NOT NULL
      AND (p.act_symbol = 'SPY' OR p.act_symbol IN (SELECT act_symbol FROM option_day))
),
size_days AS (  -- §5.3
    SELECT e.act_symbol, e.period_end_date, COUNT(p.volume) AS priced_sessions
    FROM earlier_reading AS e
    JOIN session AS s ON s.date = e.earlier_date
    JOIN price AS p ON p.act_symbol = e.act_symbol AND p.n BETWEEN s.n - 59 AND s.n
    GROUP BY e.act_symbol, e.period_end_date
),
span AS (  -- the move window and the score window
    SELECT act_symbol, period_end_date, earlier_date AS from_date, last_date AS to_date
    FROM earlier_reading
    UNION ALL
    SELECT r.act_symbol, r.period_end_date, f.date, t.date
    FROM report AS r
    JOIN session AS f ON f.n = r.start_n
    JOIN session AS t ON t.n = r.end_n
),
broken_event AS (  -- a split or dividend without its number
    SELECT act_symbol, ex_date FROM split WHERE to_factor IS NULL OR COALESCE(for_factor, 0) = 0
    UNION ALL
    SELECT act_symbol, ex_date FROM dividend WHERE amount IS NULL
),
ready AS (  -- both windows have all closes and no broken event
    SELECT w.act_symbol, w.period_end_date
    FROM span AS w
    JOIN price AS a ON a.act_symbol = w.act_symbol AND a.date = w.from_date
    JOIN price AS b ON b.act_symbol = w.act_symbol AND b.date = w.to_date
    JOIN price AS c ON c.act_symbol = 'SPY' AND c.date = w.from_date
    JOIN price AS d ON d.act_symbol = 'SPY' AND d.date = w.to_date
    WHERE NOT EXISTS (
        SELECT 1 FROM broken_event AS x
        WHERE x.act_symbol IN (w.act_symbol, 'SPY')
          AND x.ex_date > w.from_date AND x.ex_date <= w.to_date)
    GROUP BY w.act_symbol, w.period_end_date
    HAVING COUNT(*) = 2
)
SELECT r.act_symbol, r.period_end_date, r.report_date, r.start_n, r.end_n, a.last_date, e.earlier_date,
       CASE
           WHEN r.calendar_dates > 1 THEN 'several calendar dates'
           WHEN r.period_ends > 1 THEN 'two period ends on one report date'
           WHEN r.start_n IS NULL OR r.end_n IS NULL THEN 'score window reaches 2026-05-01'
           WHEN COALESCE(a.days_with_rows, 0) = 0 THEN 'no option rows on the two reading days'
           WHEN a.last_date IS NULL THEN 'option rows but no last reading'
           WHEN e.earlier_date IS NULL THEN 'no earlier reading'
           WHEN COALESCE(z.priced_sessions, 0) < 40 THEN 'under 40 sessions for size'
           WHEN g.act_symbol IS NULL THEN 'missing close, factor or amount'
       END AS reason
FROM report AS r
LEFT JOIN last_reading AS a USING (act_symbol, period_end_date)
LEFT JOIN earlier_reading AS e USING (act_symbol, period_end_date)
LEFT JOIN size_days AS z USING (act_symbol, period_end_date)
LEFT JOIN ready AS g USING (act_symbol, period_end_date);
