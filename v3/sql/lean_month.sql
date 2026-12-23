INSERT INTO lean
WITH real_strike AS (  -- §3.1
    SELECT o.*, date_diff('day', o.date, o.expiration) AS days_left
    FROM option_chain AS o
    JOIN session AS s ON s.date = o.date
    WHERE o.date >= DATE '__START__' AND o.date < DATE '__END__'
    QUALIFY ROW_NUMBER() OVER (
        PARTITION BY o.act_symbol, o.date, o.expiration, o.call_put, o.vol
        ORDER BY ABS(ABS(o.delta) - 0.50) NULLS LAST, o.strike) = 1
),
leg AS (  -- §3.2, §3.4, §3.5
    SELECT *
    FROM real_strike
    WHERE bid > 0 AND ask >= bid AND ask - bid <= 0.5 * (bid + ask) / 2 AND vol > 0
      AND days_left BETWEEN 20 AND 50
      AND ((call_put = 'Put' AND delta BETWEEN -0.45 AND -0.15)
        OR (call_put = 'Call' AND delta BETWEEN 0.35 AND 0.65))
    QUALIFY ROW_NUMBER() OVER (
        PARTITION BY act_symbol, date, expiration, call_put
        ORDER BY ABS(delta - IF(call_put = 'Put', -0.25, 0.50)), ask - bid, strike) = 1
),
pair AS (
    SELECT act_symbol, date, expiration, MIN(days_left) AS days_left,
           SUM(IF(call_put = 'Put', vol, -vol)) AS lean
    FROM leg
    GROUP BY act_symbol, date, expiration
    HAVING COUNT(*) = 2
)
SELECT act_symbol, date, lean
FROM pair
QUALIFY ROW_NUMBER() OVER (  -- §3.3
    PARTITION BY act_symbol, date ORDER BY ABS(days_left - 30), expiration) = 1;
