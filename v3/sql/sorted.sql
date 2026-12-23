CREATE OR REPLACE TABLE sorted AS  -- §5.5
WITH by_size AS (
    SELECT *, NTILE(3) OVER (PARTITION BY study, quarter ORDER BY size, act_symbol, event_date) AS size_group
    FROM measured
),
by_move AS (
    SELECT *, NTILE(3) OVER (
        PARTITION BY study, quarter, size_group ORDER BY move, act_symbol, event_date) AS move_group
    FROM by_size
)
SELECT *,
       COUNT(*) OVER (PARTITION BY study, quarter, size_group, move_group) AS cell_rows,
       NTILE(5) OVER (
           PARTITION BY study, quarter, size_group, move_group ORDER BY change, act_symbol, event_date) AS bucket
FROM by_move;
