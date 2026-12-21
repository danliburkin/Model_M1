-- Member CIKs whose latest pull_sec row for that request is an HTTP 404.
-- filings and facts name the CIK in args. A document 404 uses sec_filing.

WITH member AS (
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
),
latest AS (
    SELECT
        args,
        status,
        note,
        ROW_NUMBER() OVER (
            PARTITION BY args
            ORDER BY finished_at DESC, started_at DESC
        ) AS n
    FROM job_log
    WHERE job = 'pull_sec'
),
gone AS (
    SELECT
        CASE
            WHEN args LIKE 'filings cik=%'
                THEN CAST(substr(args, length('filings cik=') + 1) AS BIGINT)
            WHEN args LIKE 'facts cik=%'
                THEN CAST(substr(args, length('facts cik=') + 1) AS BIGINT)
            WHEN args LIKE 'documents accession=%'
                THEN (
                    SELECT sec_filing.cik
                    FROM sec_filing
                    WHERE sec_filing.accession = substr(
                        args, length('documents accession=') + 1
                    )
                )
        END AS cik
    FROM latest
    WHERE n = 1
      AND note = '404 no data'
      AND status IN ('ok', 'empty')
)
SELECT DISTINCT gone.cik
FROM gone
JOIN member ON member.cik = gone.cik
WHERE gone.cik IS NOT NULL
ORDER BY gone.cik;
