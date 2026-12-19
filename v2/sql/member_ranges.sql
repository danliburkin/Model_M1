-- Membership ranges for one ticker. A range is a run of sessions with no gap.
-- Bind the ticker as the only parameter.

WITH sess AS (
    SELECT date, ROW_NUMBER() OVER (ORDER BY date) AS n
    FROM session
),
mem AS (
    SELECT member_day.date, sess.n
    FROM member_day
    JOIN sess ON sess.date = member_day.date
    WHERE member_day.ticker = ?
),
islands AS (
    SELECT
        date,
        n - ROW_NUMBER() OVER (ORDER BY date) AS island
    FROM mem
)
SELECT MIN(date) AS start_date, MAX(date) AS end_date
FROM islands
GROUP BY island
ORDER BY start_date
