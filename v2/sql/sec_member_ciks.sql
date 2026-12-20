-- CIKs that cik_map maps to a member ticker on at least one membership day.
-- The map row must cover that membership date.

SELECT DISTINCT cik_map.cik
FROM cik_map
JOIN member_day
  ON member_day.ticker = cik_map.ticker
 AND cik_map.valid_from <= member_day.date
 AND (
        cik_map.valid_to IS NULL
        OR member_day.date <= cik_map.valid_to
     )
WHERE cik_map.cik IS NOT NULL
ORDER BY cik_map.cik;
