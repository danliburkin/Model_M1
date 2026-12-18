-- Coverage from surface_feature. Rebuilt on every surface run.
-- usable: ATM30, SKEW30 and TERM are all present.
-- usable_count_60 counts usable sessions among the previous 60 S1 sessions.
-- The session itself is not counted. A day with no feature row is not usable.
-- S1 sessions are the XNYS dates in the option window.
-- eligible: that count is at least 36.

DELETE FROM coverage;

INSERT INTO coverage (underlying, date, usable, usable_count_60, eligible)
WITH s1 AS (
    SELECT
        date,
        ROW_NUMBER() OVER (ORDER BY date) AS n
    FROM session
    WHERE date >= DATE '__OPTION_START__'
      AND date <= DATE '__OPTION_END__'
),
marked AS (
    SELECT
        surface_feature.underlying,
        surface_feature.date,
        s1.n,
        (
            surface_feature.atm30 IS NOT NULL
            AND surface_feature.skew30 IS NOT NULL
            AND surface_feature.term IS NOT NULL
        ) AS usable
    FROM surface_feature
    JOIN s1 ON s1.date = surface_feature.date
),
counted AS (
    SELECT
        marked.underlying,
        marked.date,
        marked.usable,
        CAST(
            COALESCE(SUM(CASE WHEN older.usable THEN 1 ELSE 0 END), 0)
            AS INTEGER
        ) AS usable_count_60
    FROM marked
    LEFT JOIN marked AS older
        ON older.underlying = marked.underlying
       AND older.n BETWEEN marked.n - __COVERAGE_SESSIONS__ AND marked.n - 1
    GROUP BY marked.underlying, marked.date, marked.usable
)
SELECT
    underlying,
    date,
    usable,
    usable_count_60,
    usable_count_60 >= __ELIGIBLE_MIN__ AS eligible
FROM counted;
