CREATE OR REPLACE TABLE reading AS  -- §4.3: each reading with its earlier reading
SELECT l.act_symbol, l.date AS last_date, e.date AS earlier_date
FROM lean AS l
JOIN lean AS e ON e.act_symbol = l.act_symbol AND e.date BETWEEN l.date - 9 AND l.date - 5
QUALIFY ROW_NUMBER() OVER (
    PARTITION BY l.act_symbol, l.date
    ORDER BY ABS(date_diff('day', e.date, l.date) - 7), e.date) = 1;
