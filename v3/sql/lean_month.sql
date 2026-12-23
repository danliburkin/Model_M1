INSERT INTO lean
WITH real_strike AS (  -- §3.1
    SELECT o.*, date_diff('day', o.date, o.expiration) AS days_left,
           ABS(o.delta) - IF(o.call_put = 'Put', 0.25, 0.50) AS off_target
    FROM option_chain AS o
    JOIN session AS s ON s.date = o.date
    WHERE o.date >= DATE '__START__' AND o.date < DATE '__END__'
    QUALIFY ROW_NUMBER() OVER (
        PARTITION BY o.act_symbol, o.date, o.expiration, o.call_put, o.vol
        ORDER BY ABS(ABS(o.delta) - 0.50) NULLS LAST, o.strike) = 1
),
quote AS (  -- §3.5 and the wider bands of §11
    SELECT *,
           (call_put = 'Put' AND delta BETWEEN -0.45 AND -0.15)
             OR (call_put = 'Call' AND delta BETWEEN 0.35 AND 0.65) AS usable
    FROM real_strike
    WHERE bid > 0 AND ask >= bid AND ask - bid <= 0.5 * (bid + ask) / 2 AND vol > 0
      AND days_left BETWEEN 20 AND 50
      AND ((call_put = 'Put' AND delta BETWEEN -0.55 AND -0.05)
        OR (call_put = 'Call' AND delta BETWEEN 0.20 AND 0.70))
),
ranked AS (
    SELECT *,
           ROW_NUMBER() OVER (
               PARTITION BY act_symbol, date, expiration, call_put, off_target > 0
               ORDER BY ABS(off_target), ask - bid, strike) AS side_place,
           ROW_NUMBER() OVER (
               PARTITION BY act_symbol, date, expiration, call_put, usable
               ORDER BY ABS(off_target), ask - bid, strike) AS usable_place
    FROM quote
),
leg AS (
    SELECT act_symbol, date, expiration, call_put, days_left,
           MAX(vol) FILTER (WHERE side_place = 1 AND off_target <= 0) AS low_vol,
           MAX(off_target) FILTER (WHERE side_place = 1 AND off_target <= 0) AS low_off,
           MAX(vol) FILTER (WHERE side_place = 1 AND off_target > 0) AS high_vol,
           MAX(off_target) FILTER (WHERE side_place = 1 AND off_target > 0) AS high_off,
           MAX(vol) FILTER (WHERE usable_place = 1 AND usable) AS nearest_vol
    FROM ranked
    GROUP BY ALL
),
target AS (  -- §11: a straight line between the two strikes around the target
    SELECT *,
           COALESCE(low_off = 0 OR low_off < high_off, FALSE) AS both_sides,
           COALESCE(low_vol + (high_vol - low_vol) * -low_off / (high_off - low_off), nearest_vol) AS target_vol
    FROM leg
    WHERE nearest_vol IS NOT NULL
),
pair AS (
    SELECT act_symbol, date, expiration, days_left,
           BOOL_AND(both_sides) AS both_sides,
           SUM(IF(call_put = 'Put', target_vol, -target_vol)) AS lean
    FROM target
    GROUP BY ALL
    HAVING COUNT(*) = 2
)
SELECT act_symbol, date, lean
FROM pair
QUALIFY ROW_NUMBER() OVER (  -- §3.3, §11
    PARTITION BY act_symbol, date ORDER BY NOT both_sides, ABS(days_left - 30), expiration) = 1;
