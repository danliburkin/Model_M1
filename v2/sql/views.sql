-- Views over the research copy. Date literals are filled from v2.config first.

-- One row per ticker and session that has a raw or an adjusted bar.
-- log_return uses the previous session. A missing session is not filled.
CREATE VIEW stock_day AS
WITH raw_bar AS (
    SELECT ticker, date, close AS close_raw, vwap, volume
    FROM alpaca_stock_bar
    WHERE adjustment = 'raw'
),
adj_bar AS (
    SELECT ticker, date, close AS adj_close
    FROM alpaca_stock_bar
    WHERE adjustment = 'all'
),
days AS (
    SELECT ticker, date FROM raw_bar
    UNION
    SELECT ticker, date FROM adj_bar
)
SELECT
    days.ticker,
    days.date,
    raw_bar.close_raw,
    raw_bar.vwap,
    adj_bar.adj_close,
    raw_bar.volume,
    raw_bar.vwap * raw_bar.volume AS dollar_volume,
    CASE
        WHEN adj_bar.adj_close > 0 AND prev.adj_close > 0
        THEN ln(adj_bar.adj_close / prev.adj_close)
        ELSE NULL
    END AS log_return
FROM days
JOIN session ON session.date = days.date
LEFT JOIN raw_bar
    ON raw_bar.ticker = days.ticker AND raw_bar.date = days.date
LEFT JOIN adj_bar
    ON adj_bar.ticker = days.ticker AND adj_bar.date = days.date
LEFT JOIN adj_bar AS prev
    ON prev.ticker = days.ticker AND prev.date = session.prev_date;

-- q = trailing dividends / session VWAP (BUILD §5.7).
-- Window (t - 365 calendar days, t]. A later split puts an old dividend
-- on today's shares: divide by the product of split factors after the ex-date.
-- A factor of 1 is not a split. The split on the ex-date itself is not used.
-- No Tiingo row in that window: q is NULL, not 0. Tiingo rows with no
-- dividend still give q = 0.
CREATE VIEW dividend_yield AS
WITH spots AS (
    SELECT bars.ticker, bars.date, bars.vwap
    FROM alpaca_stock_bar AS bars
    JOIN session ON session.date = bars.date
    WHERE bars.adjustment = 'raw'
      AND bars.vwap IS NOT NULL
      AND bars.vwap > 0
),
split_log AS (
    SELECT
        ticker,
        date,
        SUM(
            CASE
                WHEN split_factor IS NOT NULL
                 AND split_factor > 0
                 AND split_factor <> 1
                THEN ln(split_factor)
                ELSE 0
            END
        ) OVER (PARTITION BY ticker ORDER BY date) AS cum_ln
    FROM tiingo_daily
),
spot_cum AS (
    SELECT
        spots.ticker,
        spots.date,
        spots.vwap,
        (
            SELECT split_log.cum_ln
            FROM split_log
            WHERE split_log.ticker = spots.ticker
              AND split_log.date <= spots.date
            ORDER BY split_log.date DESC
            LIMIT 1
        ) AS cum_ln
    FROM spots
),
divs AS (
    SELECT daily.ticker, daily.date AS ex_date, daily.div_cash, split_log.cum_ln
    FROM tiingo_daily AS daily
    JOIN split_log ON split_log.ticker = daily.ticker AND split_log.date = daily.date
    WHERE daily.div_cash IS NOT NULL
      AND daily.div_cash <> 0
),
history AS (
    SELECT DISTINCT spots.ticker, spots.date
    FROM spots
    JOIN tiingo_daily AS daily
        ON daily.ticker = spots.ticker
       AND daily.date > spots.date - __YEAR_DAYS__
       AND daily.date <= spots.date
)
SELECT
    spot_cum.ticker,
    spot_cum.date,
    CASE
        WHEN history.ticker IS NULL THEN NULL
        ELSE COALESCE(SUM(
            divs.div_cash / exp(
                COALESCE(spot_cum.cum_ln, 0) - COALESCE(divs.cum_ln, 0)
            )
        ), 0) / spot_cum.vwap
    END AS q
FROM spot_cum
LEFT JOIN history
    ON history.ticker = spot_cum.ticker
   AND history.date = spot_cum.date
LEFT JOIN divs
    ON divs.ticker = spot_cum.ticker
   AND divs.ex_date > spot_cum.date - __YEAR_DAYS__
   AND divs.ex_date <= spot_cum.date
GROUP BY spot_cum.ticker, spot_cum.date, spot_cum.vwap, spot_cum.cum_ln, history.ticker;

-- One member session in the option window. Features may be null until surface runs.
-- is_day0 is the earnings date only. It does not carry a return.
CREATE VIEW panel_day AS
SELECT
    member_day.ticker,
    member_day.date,
    surface_feature.atm30,
    surface_feature.skew30,
    surface_feature.term,
    surface_feature.atm60,
    surface_feature.status,
    coverage.usable,
    coverage.usable_count_60,
    coverage.eligible,
    TRUE AS member,
    EXISTS (
        SELECT 1
        FROM event
        WHERE event.ticker = member_day.ticker
          AND event.day0 = member_day.date
          AND event.keep = TRUE
    ) AS is_day0
FROM member_day
LEFT JOIN surface_feature
    ON surface_feature.underlying = member_day.ticker
   AND surface_feature.date = member_day.date
LEFT JOIN coverage
    ON coverage.underlying = member_day.ticker
   AND coverage.date = member_day.date
WHERE member_day.date >= DATE '__OPTION_START__'
  AND member_day.date <= DATE '__OPTION_END__';
