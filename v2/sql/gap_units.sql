-- Latest empty or error unit of each download job.
-- An older ok row with 0 rows, or with note 404 no data, counts as empty.

WITH latest AS (
    SELECT
        job,
        args,
        status,
        note,
        rows_written,
        ROW_NUMBER() OVER (
            PARTITION BY job, args
            ORDER BY finished_at DESC, started_at DESC, rowid DESC
        ) AS n
    FROM job_log
    WHERE job IN (
        'pull_stocks',
        'pull_tiingo',
        'pull_options',
        'pull_rates',
        'pull_sec'
    )
),
marked AS (
    SELECT
        job,
        args,
        CASE
            WHEN status = 'error' THEN 'error'
            WHEN status = 'empty' THEN 'empty'
            WHEN status = 'ok'
             AND (
                    rows_written IS NULL
                    OR rows_written = 0
                    OR note = '404 no data'
                 )
                THEN 'empty'
        END AS unit_status,
        note
    FROM latest
    WHERE n = 1
)
SELECT job, args, unit_status, note
FROM marked
WHERE unit_status IS NOT NULL
ORDER BY job, args;
