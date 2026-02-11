-- sql/10_analytics/001_metrics_engine.sql
-- Metric Engine (Analytics Layer)

CREATE SCHEMA IF NOT EXISTS analytics;

-- 1) Funnel hourly (UTC) by platform
CREATE OR REPLACE VIEW analytics.funnel_hourly AS
SELECT
  date_trunc('hour', e.event_ts AT TIME ZONE 'utc') AS hr_utc,
  e.platform,
  COUNT(*) FILTER (WHERE e.event_name = 'app_open')       AS app_open,
  COUNT(*) FILTER (WHERE e.event_name = 'view_product')   AS view_product,
  COUNT(*) FILTER (WHERE e.event_name = 'add_to_cart')    AS add_to_cart,
  COUNT(*) FILTER (WHERE e.event_name = 'checkout_start') AS checkout_start,
  COUNT(*) FILTER (WHERE e.event_name = 'purchase')       AS purchase
FROM app.events e
GROUP BY 1,2;

-- 2) Funnel daily (UTC) by platform
CREATE OR REPLACE VIEW analytics.funnel_daily AS
SELECT
  (e.event_ts AT TIME ZONE 'utc')::date AS dt_utc,
  e.platform,
  COUNT(*) FILTER (WHERE e.event_name = 'app_open')       AS app_open,
  COUNT(*) FILTER (WHERE e.event_name = 'view_product')   AS view_product,
  COUNT(*) FILTER (WHERE e.event_name = 'add_to_cart')    AS add_to_cart,
  COUNT(*) FILTER (WHERE e.event_name = 'checkout_start') AS checkout_start,
  COUNT(*) FILTER (WHERE e.event_name = 'purchase')       AS purchase
FROM app.events e
GROUP BY 1,2;

-- 3) Revenue daily (UTC) + orders
CREATE OR REPLACE VIEW analytics.revenue_daily AS
SELECT
  (o.order_ts AT TIME ZONE 'utc')::date AS dt_utc,
  COUNT(*) FILTER (WHERE o.status='completed') AS orders,
  ROUND(SUM(o.total_amount) FILTER (WHERE o.status='completed')::numeric, 2) AS revenue
FROM app.orders o
GROUP BY 1;

-- 4) DAU daily (UTC)
CREATE OR REPLACE VIEW analytics.dau_daily AS
SELECT
  (e.event_ts AT TIME ZONE 'utc')::date AS dt_utc,
  COUNT(DISTINCT e.user_id) AS dau
FROM app.events e
GROUP BY 1;

-- 5) Conversion daily (UTC) by platform
-- conversion = purchases / checkout_start (guard divide by zero)
CREATE OR REPLACE VIEW analytics.conversion_daily AS
SELECT
  d.dt_utc,
  d.platform,
  d.checkout_start,
  d.purchase,
  CASE
    WHEN d.checkout_start = 0 THEN NULL
    ELSE ROUND((d.purchase::numeric / d.checkout_start::numeric), 4)
  END AS purchase_per_checkout
FROM analytics.funnel_daily d;

-- Helpful indexes (optional; views don't store data, but we index base tables)
-- These improve performance of these queries.
CREATE INDEX IF NOT EXISTS idx_events_ts_platform_name
  ON app.events (event_ts, platform, event_name);

CREATE INDEX IF NOT EXISTS idx_orders_ts_status
  ON app.orders (order_ts, status);
