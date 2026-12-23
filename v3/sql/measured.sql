CREATE OR REPLACE TABLE measured AS
WITH span AS (  -- the move window and the score window, for the stock and for SPY
    SELECT DISTINCT UNNEST([act_symbol, 'SPY']) AS act_symbol, from_date, to_date
    FROM (SELECT act_symbol, earlier_date AS from_date, last_date AS to_date FROM event
          UNION ALL
          SELECT act_symbol, start_date, end_date FROM event)
),
factor AS (
    SELECT act_symbol, ex_date, to_factor / NULLIF(for_factor, 0) AS factor FROM split
),
split_part AS (  -- F in §6.5
    SELECT w.act_symbol, w.from_date, w.to_date,
           PRODUCT(f.factor) AS factor, COUNT(*) > COUNT(f.factor) AS broken
    FROM span AS w
    JOIN factor AS f ON f.act_symbol = w.act_symbol AND f.ex_date > w.from_date AND f.ex_date <= w.to_date
    GROUP BY w.act_symbol, w.from_date, w.to_date
),
paid AS (  -- each dividend with the splits before it
    SELECT w.act_symbol, w.from_date, w.to_date, d.ex_date, d.amount, COALESCE(PRODUCT(f.factor), 1) AS factor
    FROM span AS w
    JOIN dividend AS d ON d.act_symbol = w.act_symbol AND d.ex_date > w.from_date AND d.ex_date <= w.to_date
    LEFT JOIN factor AS f ON f.act_symbol = w.act_symbol AND f.ex_date > w.from_date AND f.ex_date <= d.ex_date
    GROUP BY w.act_symbol, w.from_date, w.to_date, d.ex_date, d.amount
),
dividend_part AS (  -- D in §6.5
    SELECT act_symbol, from_date, to_date,
           SUM(amount * factor) AS amount, COUNT(*) > COUNT(amount) AS broken
    FROM paid
    GROUP BY act_symbol, from_date, to_date
),
span_return AS (
    SELECT w.act_symbol, w.from_date, w.to_date,
           (b.close * COALESCE(s.factor, 1) + COALESCE(d.amount, 0)) / a.close - 1 AS value
    FROM span AS w
    JOIN ohlcv AS a ON a.act_symbol = w.act_symbol AND a.date = w.from_date AND a.close > 0
    JOIN ohlcv AS b ON b.act_symbol = w.act_symbol AND b.date = w.to_date AND b.close > 0
    LEFT JOIN split_part AS s
      ON s.act_symbol = w.act_symbol AND s.from_date = w.from_date AND s.to_date = w.to_date
    LEFT JOIN dividend_part AS d
      ON d.act_symbol = w.act_symbol AND d.from_date = w.from_date AND d.to_date = w.to_date
    WHERE NOT COALESCE(s.broken, FALSE) AND NOT COALESCE(d.broken, FALSE)
),
size AS (  -- §5.3
    SELECT k.act_symbol, k.earlier_date, AVG(p.close * p.volume) AS size
    FROM (SELECT DISTINCT act_symbol, earlier_date FROM event) AS k
    JOIN session AS last ON last.date = k.earlier_date
    JOIN session AS s ON s.n BETWEEN last.n - 59 AND last.n
    JOIN ohlcv AS p ON p.act_symbol = k.act_symbol AND p.date = s.date
    GROUP BY k.act_symbol, k.earlier_date
    HAVING COUNT(p.close * p.volume) >= 40
),
complete AS (
    SELECT e.study, date_trunc('quarter', e.event_date)::DATE AS quarter,
           e.act_symbol, e.period_end_date, e.event_date, e.last_date,
           z.size, move.value - spy_move.value AS move, l.lean - f.lean AS change,
           (score.value < spy_score.value)::INTEGER AS worse
    FROM event AS e
    JOIN lean AS f ON f.act_symbol = e.act_symbol AND f.date = e.earlier_date
    JOIN lean AS l ON l.act_symbol = e.act_symbol AND l.date = e.last_date
    JOIN size AS z ON z.act_symbol = e.act_symbol AND z.earlier_date = e.earlier_date
    JOIN span_return AS move
      ON move.act_symbol = e.act_symbol AND move.from_date = e.earlier_date AND move.to_date = e.last_date
    JOIN span_return AS spy_move
      ON spy_move.act_symbol = 'SPY' AND spy_move.from_date = e.earlier_date AND spy_move.to_date = e.last_date
    JOIN span_return AS score
      ON score.act_symbol = e.act_symbol AND score.from_date = e.start_date AND score.to_date = e.end_date
    JOIN span_return AS spy_score
      ON spy_score.act_symbol = 'SPY' AND spy_score.from_date = e.start_date AND spy_score.to_date = e.end_date
)
SELECT * FROM complete
UNION ALL
SELECT 'own day, main readings', m.* EXCLUDE (study)  -- §9.5: the same reports, sorted by the main readings
FROM complete AS m
JOIN complete AS o ON o.act_symbol = m.act_symbol AND o.event_date = m.event_date
WHERE m.study = 'main' AND o.study = 'own day';
