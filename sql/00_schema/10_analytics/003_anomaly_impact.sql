-- sql/00_schema/10_analytics/003_anomaly_impact.sql
-- Impact-weighted anomaly scoring to reduce noise

CREATE SCHEMA IF NOT EXISTS analytics;

CREATE OR REPLACE VIEW analytics.anomalies_hourly_scored AS
SELECT
  hr_utc,
  platform,
  hod_utc,
  checkout_start,
  checkout_start_baseline,
  checkout_start_pct_change,
  severity,

  -- Impact score: how many "expected" checkouts we likely lost
  -- baseline * absolute percent drop (e.g., 21 * 1.0 = 21 lost)
  CASE
    WHEN checkout_start_baseline IS NULL OR checkout_start_pct_change IS NULL THEN NULL
    ELSE ROUND((checkout_start_baseline * ABS(checkout_start_pct_change))::numeric, 2)
  END AS impact_score,

  -- Better severity: requires BOTH big % drop AND meaningful baseline volume
  CASE
    WHEN checkout_start_baseline IS NULL THEN 'unknown'

    -- Major impact: big baseline + big drop
    WHEN checkout_start_pct_change <= -0.70 AND checkout_start_baseline >= 10 THEN 'high'

    -- Medium impact: either moderate baseline or moderate drop
    WHEN checkout_start_pct_change <= -0.50 AND checkout_start_baseline >= 5 THEN 'medium'

    -- Otherwise low
    ELSE 'low'
  END AS severity_v2

FROM analytics.anomalies_hourly;
