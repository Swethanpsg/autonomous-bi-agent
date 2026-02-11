-- sql/00_schema/10_analytics/002_baselines_anomalies.sql
-- Baselines + anomaly scoring (Hourly, UTC)

CREATE SCHEMA IF NOT EXISTS analytics;

-- 1) baseline: for each platform + hour-of-day, compute a rolling baseline from prior days
-- We use the last 7 days BEFORE the hour (not including the current hour).
CREATE OR REPLACE VIEW analytics.baseline_hourly AS
WITH h AS (
  SELECT
    date_trunc('hour', event_ts AT TIME ZONE 'utc') AS hr_utc,
    platform,
    COUNT(*) FILTER (WHERE event_name='checkout_start') AS checkout_start,
    COUNT(*) FILTER (WHERE event_name='purchase') AS purchase
  FROM app.events
  GROUP BY 1,2
),
features AS (
  SELECT
    hr_utc,
    platform,
    EXTRACT(HOUR FROM hr_utc) AS hod_utc,
    checkout_start,
    purchase
  FROM h
),
baseline AS (
  SELECT
    f.*,

    -- rolling baseline of checkout_start for same hour-of-day
    AVG(f.checkout_start) OVER (
      PARTITION BY f.platform, f.hod_utc
      ORDER BY f.hr_utc
      ROWS BETWEEN 7 PRECEDING AND 1 PRECEDING
    ) AS checkout_start_baseline,

    -- rolling baseline of purchase for same hour-of-day
    AVG(f.purchase) OVER (
      PARTITION BY f.platform, f.hod_utc
      ORDER BY f.hr_utc
      ROWS BETWEEN 7 PRECEDING AND 1 PRECEDING
    ) AS purchase_baseline

  FROM features f
)
SELECT *
FROM baseline;

-- 2) anomaly scoring: compare actual vs baseline
CREATE OR REPLACE VIEW analytics.anomalies_hourly AS
SELECT
  hr_utc,
  platform,
  hod_utc,
  checkout_start,
  checkout_start_baseline,
  purchase,
  purchase_baseline,

  CASE
    WHEN checkout_start_baseline IS NULL OR checkout_start_baseline = 0 THEN NULL
    ELSE ROUND(((checkout_start - checkout_start_baseline) / checkout_start_baseline)::numeric, 4)
  END AS checkout_start_pct_change,

  CASE
    WHEN purchase_baseline IS NULL OR purchase_baseline = 0 THEN NULL
    ELSE ROUND(((purchase - purchase_baseline) / purchase_baseline)::numeric, 4)
  END AS purchase_pct_change,

  -- Simple severity scoring (you can tune later)
  CASE
    WHEN checkout_start_baseline IS NULL THEN 'unknown'
    WHEN checkout_start < 0.4 * checkout_start_baseline THEN 'high'
    WHEN checkout_start < 0.7 * checkout_start_baseline THEN 'medium'
    ELSE 'low'
  END AS severity

FROM analytics.baseline_hourly;
