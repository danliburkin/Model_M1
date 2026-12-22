-- Accessions whose latest pull_sec documents row is empty with note holdout.

WITH latest AS (
    SELECT
        args,
        status,
        note,
        ROW_NUMBER() OVER (
            PARTITION BY args
            ORDER BY finished_at DESC, started_at DESC, rowid DESC
        ) AS n
    FROM job_log
    WHERE job = 'pull_sec'
      AND args LIKE 'documents accession=%'
)
SELECT substr(args, length('documents accession=') + 1) AS accession
FROM latest
WHERE n = 1
  AND status = 'empty'
  AND note = 'holdout'
ORDER BY accession;
