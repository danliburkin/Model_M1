SELECT COALESCE(reason, 'have everything') AS name, COUNT(*) AS rows FROM report_state GROUP BY reason
UNION ALL
SELECT 'cells under 25 reports, ' || study, COUNT(*) FILTER (WHERE cell_rows < 25)
FROM (SELECT DISTINCT study, quarter, size_group, move_group, cell_rows FROM sorted) GROUP BY study
UNION ALL
SELECT 'reports in cells under 25, ' || study, COUNT(*) FILTER (WHERE cell_rows < 25) FROM sorted GROUP BY study
UNION ALL
SELECT 'any event: drawn dates', COUNT(*) FROM event WHERE study = 'any event'
UNION ALL
SELECT 'any event: drawn dates with everything', COUNT(*) FROM measured WHERE study = 'any event'
ORDER BY name;
