-- Member symbol, calendar year and mapped CIK with no periodic filing that year.
-- The CIK is the cik_map row that covers the membership date.
-- A year with one 10-K, 10-Q, 20-F or 40-F is not listed.
-- Unmapped membership days are left out; checks sec lists those symbols.

WITH mapped AS (
    SELECT
        member_day.ticker,
        year(member_day.date) AS year,
        cik_map.cik,
        COUNT(*) AS days
    FROM member_day
    JOIN cik_map
      ON cik_map.ticker = member_day.ticker
     AND cik_map.valid_from <= member_day.date
     AND (
            cik_map.valid_to IS NULL
            OR member_day.date <= cik_map.valid_to
         )
    GROUP BY member_day.ticker, year(member_day.date), cik_map.cik
),
filed AS (
    SELECT DISTINCT cik, year(filing_date) AS year
    FROM sec_periodic
    WHERE filing_date IS NOT NULL
)
SELECT mapped.ticker, mapped.year, mapped.cik, mapped.days
FROM mapped
LEFT JOIN filed
  ON filed.cik = mapped.cik
 AND filed.year = mapped.year
WHERE filed.cik IS NULL
ORDER BY mapped.ticker, mapped.year, mapped.cik;
