CREATE OR REPLACE TABLE flag AS  -- §5.6, §5.7
SELECT *, bucket = 5 AS flagged FROM sorted WHERE cell_rows >= 25 AND bucket IN (1, 5);

CREATE OR REPLACE TABLE revision AS  -- §9.2
WITH snapshot AS (  -- "Current Quarter" sorts before "Next Quarter"
    SELECT f.act_symbol, f.event_date, e.date, e.consensus
    FROM flag AS f
    JOIN eps_estimate AS e
      ON e.act_symbol = f.act_symbol AND e.period_end_date = f.period_end_date AND e.date < f.last_date
    WHERE f.study = 'main' AND e.period IN ('Current Quarter', 'Next Quarter')
    QUALIFY ROW_NUMBER() OVER (PARTITION BY f.act_symbol, f.event_date, e.date ORDER BY e.period) = 1
),
later AS (
    SELECT * FROM snapshot
    QUALIFY ROW_NUMBER() OVER (PARTITION BY act_symbol, event_date ORDER BY date DESC) = 1
),
earlier AS (
    SELECT s.*
    FROM snapshot AS s
    JOIN later AS l ON l.act_symbol = s.act_symbol AND l.event_date = s.event_date AND s.date <= l.date - 28
    QUALIFY ROW_NUMBER() OVER (PARTITION BY s.act_symbol, s.event_date ORDER BY s.date DESC) = 1
)
SELECT f.quarter, f.act_symbol, f.event_date, f.flagged, f.worse,
       CASE
           WHEN l.consensus IS NULL OR e.consensus IS NULL OR EXISTS (
               SELECT 1 FROM split AS x
               WHERE x.act_symbol = f.act_symbol AND x.ex_date > e.date AND x.ex_date <= l.date) THEN 'no data'
           WHEN l.consensus < e.consensus THEN 'cut'
           WHEN l.consensus > e.consensus THEN 'raised'
           ELSE 'unchanged'
       END AS revision
FROM flag AS f
LEFT JOIN later AS l ON l.act_symbol = f.act_symbol AND l.event_date = f.event_date
LEFT JOIN earlier AS e ON e.act_symbol = f.act_symbol AND e.event_date = f.event_date
WHERE f.study = 'main';

CREATE OR REPLACE TABLE gap_row AS
WITH ranked AS (  -- §9.3
    SELECT quarter, worse,
           ROW_NUMBER() OVER (PARTITION BY quarter ORDER BY change, act_symbol, event_date) AS place,
           COUNT(*) OVER (PARTITION BY quarter) AS reports,
           (COUNT(*) OVER (PARTITION BY quarter) + 49) // 50 AS two_percent
    FROM sorted
    WHERE study = 'main'
)
SELECT study AS name, quarter, flagged, worse AS outcome FROM flag
UNION ALL
SELECT UNNEST(['missed estimate', 'met estimate exactly']), f.quarter, f.flagged,  -- §9.1
       UNNEST([h.reported < h.estimate, h.reported = h.estimate])::INTEGER
FROM flag AS f
JOIN eps_history AS h ON h.act_symbol = f.act_symbol AND h.period_end_date = f.period_end_date
WHERE f.study = 'main' AND h.reported IS NOT NULL AND h.estimate IS NOT NULL
UNION ALL
SELECT 'estimate ' || revision, quarter, flagged, worse FROM revision
UNION ALL
SELECT 'top 2%', quarter, place > reports - two_percent, worse
FROM ranked
WHERE place <= two_percent OR place > reports - two_percent;
