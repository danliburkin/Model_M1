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
quoted AS (  -- any option row on the two reading days
    SELECT r.act_symbol, r.period_end_date
    FROM report AS r
    JOIN session AS s ON s.n BETWEEN r.start_n - 2 AND r.start_n - 1
    JOIN option_day AS o ON o.act_symbol = r.act_symbol AND o.date = s.date
    GROUP BY r.act_symbol, r.period_end_date
),
last_reading AS (  -- §4.2
    SELECT r.act_symbol, r.period_end_date, MAX(l.date) AS last_date
    FROM report AS r
    JOIN session AS s ON s.n BETWEEN r.start_n - 2 AND r.start_n - 1
    JOIN lean AS l ON l.act_symbol = r.act_symbol AND l.date = s.date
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
size_days AS (  -- §5.3
    SELECT e.act_symbol, e.period_end_date, COUNT(p.close * p.volume) AS priced_sessions
    FROM earlier_reading AS e
    JOIN session AS last ON last.date = e.earlier_date
    JOIN session AS s ON s.n BETWEEN last.n - 59 AND last.n
    JOIN ohlcv AS p ON p.act_symbol = e.act_symbol AND p.date = s.date
    GROUP BY e.act_symbol, e.period_end_date
),
span AS (  -- the move window and the score window
    SELECT act_symbol, period_end_date, earlier_date AS from_date, last_date AS to_date
    FROM earlier_reading
    UNION ALL
    SELECT e.act_symbol, e.period_end_date, a.date, b.date
    FROM earlier_reading AS e
    JOIN report AS r ON r.act_symbol = e.act_symbol AND r.period_end_date = e.period_end_date
    JOIN session AS a ON a.n = r.start_n
    JOIN session AS b ON b.n = r.end_n
),
needed_close AS (  -- the stock and SPY at both ends of both windows: 8 closes
    SELECT act_symbol, period_end_date, price_symbol, UNNEST([from_date, to_date]) AS date
    FROM (SELECT *, UNNEST([act_symbol, 'SPY']) AS price_symbol FROM span)
),
found_close AS (
    SELECT c.act_symbol, c.period_end_date, COUNT(p.close) AS closes
    FROM needed_close AS c
    JOIN ohlcv AS p ON p.act_symbol = c.price_symbol AND p.date = c.date
    GROUP BY c.act_symbol, c.period_end_date
),
bad_event AS (  -- §11: the split table has false dates, so any split row in a window drops the report
    SELECT act_symbol, ex_date, TRUE AS is_split FROM split
    UNION ALL
    SELECT act_symbol, ex_date, FALSE FROM dividend WHERE amount IS NULL
),
bad AS (
    SELECT w.act_symbol, w.period_end_date, BOOL_OR(x.is_split) AS has_split
    FROM span AS w
    JOIN bad_event AS x
      ON x.act_symbol IN (w.act_symbol, 'SPY') AND x.ex_date > w.from_date AND x.ex_date <= w.to_date
    GROUP BY w.act_symbol, w.period_end_date
)
SELECT r.act_symbol, r.period_end_date, r.report_date, r.start_n, r.end_n, a.last_date, e.earlier_date,
       CASE
           WHEN r.calendar_dates > 1 THEN 'several calendar dates'
           WHEN r.period_ends > 1 THEN 'two period ends on one report date'
           WHEN r.start_n IS NULL OR r.end_n IS NULL THEN 'score window reaches 2026-05-01'
           WHEN q.act_symbol IS NULL THEN 'no option rows on the two reading days'
           WHEN a.act_symbol IS NULL THEN 'option rows but no last reading'
           WHEN e.act_symbol IS NULL THEN 'no earlier reading'
           WHEN COALESCE(z.priced_sessions, 0) < 40 THEN 'under 40 sessions for size'
           WHEN b.has_split THEN 'split in a window'
           WHEN COALESCE(f.closes, 0) < 8 OR b.act_symbol IS NOT NULL THEN 'missing close or amount'
       END AS reason
FROM report AS r
LEFT JOIN quoted AS q USING (act_symbol, period_end_date)
LEFT JOIN last_reading AS a USING (act_symbol, period_end_date)
LEFT JOIN earlier_reading AS e USING (act_symbol, period_end_date)
LEFT JOIN size_days AS z USING (act_symbol, period_end_date)
LEFT JOIN found_close AS f USING (act_symbol, period_end_date)
LEFT JOIN bad AS b USING (act_symbol, period_end_date);
