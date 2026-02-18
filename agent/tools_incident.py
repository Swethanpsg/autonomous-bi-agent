from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from agent.tools_db import run_sql_select


@dataclass
class ToolResult:
    ok: bool
    data: Optional[List[Dict[str, Any]]] = None
    error: Optional[str] = None


# ----------------------------
# Core anomaly picker
# ----------------------------
def top_anomaly_yesterday() -> ToolResult:
    q = """
    SELECT hr_utc, platform, checkout_start,
           checkout_start_baseline,
           checkout_start_pct_change,
           impact_score,
           severity_v2
    FROM analytics.anomalies_hourly_scored
    WHERE hr_utc::date = (now() AT TIME ZONE 'utc')::date - 1
      AND checkout_start_baseline IS NOT NULL
    ORDER BY impact_score DESC NULLS LAST
    LIMIT 1;
    """
    res = run_sql_select(q)
    return ToolResult(ok=res.ok, data=res.data, error=res.error)


# ----------------------------
# Funnel & platform comparisons
# ----------------------------
def funnel_by_hour(platform: str, hr_utc: str) -> ToolResult:
    q = f"""
    SELECT
      '{platform}'::text AS platform,
      '{hr_utc}'::timestamp AS hr_utc,
      SUM(CASE WHEN event_name='app_open' THEN 1 ELSE 0 END) AS app_open,
      SUM(CASE WHEN event_name='view_product' THEN 1 ELSE 0 END) AS view_product,
      SUM(CASE WHEN event_name='add_to_cart' THEN 1 ELSE 0 END) AS add_to_cart,
      SUM(CASE WHEN event_name='checkout_start' THEN 1 ELSE 0 END) AS checkout_start,
      SUM(CASE WHEN event_name='purchase' THEN 1 ELSE 0 END) AS purchase,
      COUNT(DISTINCT user_id) AS users
    FROM analytics.events_clean
    WHERE platform = '{platform}'
      AND date_trunc('hour', event_ts AT TIME ZONE 'utc') = '{hr_utc}'::timestamp
      AND event_name IN ('app_open','view_product','add_to_cart','checkout_start','purchase');
    """
    res = run_sql_select(q)
    return ToolResult(ok=res.ok, data=res.data, error=res.error)


def compare_platforms_same_hour(hr_utc: str, event_name: str) -> ToolResult:
    q = f"""
    SELECT
      '{hr_utc}'::timestamp AS hr_utc,
      platform,
      COUNT(*) AS cnt,
      COUNT(DISTINCT user_id) AS users
    FROM analytics.events_clean
    WHERE event_name = '{event_name}'
      AND date_trunc('hour', event_ts AT TIME ZONE 'utc') = '{hr_utc}'::timestamp
    GROUP BY 1,2
    ORDER BY platform;
    """
    res = run_sql_select(q)
    return ToolResult(ok=res.ok, data=res.data, error=res.error)


# ----------------------------
# Ingestion timing stats
# ----------------------------
def received_lag_stats(platform: str, hr_utc: str, event_name: str) -> ToolResult:
    q = f"""
    SELECT
      '{platform}'::text AS platform,
      '{event_name}'::text AS event_name,
      '{hr_utc}'::timestamp AS hr_utc,
      COUNT(*) AS n,
      ROUND(PERCENTILE_CONT(0.50) WITHIN GROUP (ORDER BY EXTRACT(EPOCH FROM (received_ts - event_ts)))::numeric, 2) AS p50_lag_sec,
      ROUND(PERCENTILE_CONT(0.90) WITHIN GROUP (ORDER BY EXTRACT(EPOCH FROM (received_ts - event_ts)))::numeric, 2) AS p90_lag_sec
    FROM analytics.events_clean
    WHERE platform = '{platform}'
      AND event_name = '{event_name}'
      AND date_trunc('hour', event_ts AT TIME ZONE 'utc') = '{hr_utc}'::timestamp;
    """
    res = run_sql_select(q)
    return ToolResult(ok=res.ok, data=res.data, error=res.error)


# ----------------------------
# NEW: duplicates + timestamp-skew checks (for upgraded classification)
# ----------------------------
def duplicates_check(platform: str, hr_utc: str, event_name: str = "checkout_start") -> ToolResult:
    """
    Returns cnt, distinct_users, and duplicates_ratio for the hour/platform/event.
    duplicates_ratio = cnt / distinct_users (NULL-safe)
    """
    q = f"""
    SELECT
      '{platform}'::text AS platform,
      '{event_name}'::text AS event_name,
      '{hr_utc}'::timestamp AS hr_utc,
      COUNT(*) AS cnt,
      COUNT(DISTINCT user_id) AS distinct_users,
      ROUND(
        (COUNT(*)::numeric / NULLIF(COUNT(DISTINCT user_id), 0))::numeric,
        4
      ) AS duplicates_ratio
    FROM analytics.events_clean
    WHERE platform = '{platform}'
      AND event_name = '{event_name}'
      AND date_trunc('hour', event_ts AT TIME ZONE 'utc') = '{hr_utc}'::timestamp;
    """
    res = run_sql_select(q)
    return ToolResult(ok=res.ok, data=res.data, error=res.error)


def future_ts_count(platform: str, hr_utc: str, event_name: str = "checkout_start") -> ToolResult:
    """
    Counts events where event_ts is > received_ts + 5 minutes for the hour/platform/event.
    """
    q = f"""
    SELECT
      '{platform}'::text AS platform,
      '{event_name}'::text AS event_name,
      '{hr_utc}'::timestamp AS hr_utc,
      COUNT(*) AS future_ts_events
    FROM analytics.events_clean
    WHERE platform = '{platform}'
      AND event_name = '{event_name}'
      AND date_trunc('hour', event_ts AT TIME ZONE 'utc') = '{hr_utc}'::timestamp
      AND event_ts > received_ts + interval '5 minutes';
    """
    res = run_sql_select(q)
    return ToolResult(ok=res.ok, data=res.data, error=res.error)


def sample_future_ts_events(platform: Optional[str] = None, hr_utc: Optional[str] = None, limit: int = 10) -> ToolResult:
    """
    Optional helper: returns sample rows with future timestamps.
    Can filter by platform and hr_utc if provided.
    """
    limit = max(1, min(int(limit), 50))

    platform_filter = f"AND platform = '{platform}'" if platform else ""
    hour_filter = f"AND date_trunc('hour', event_ts AT TIME ZONE 'utc') = '{hr_utc}'::timestamp" if hr_utc else ""

    q = f"""
    SELECT
      event_id, platform, event_name,
      event_ts AT TIME ZONE 'utc' AS event_ts_utc,
      received_ts AT TIME ZONE 'utc' AS received_ts_utc,
      ROUND(EXTRACT(EPOCH FROM (event_ts - received_ts))::numeric, 2) AS lag_sec
    FROM analytics.events_clean
    WHERE event_ts > received_ts + interval '5 minutes'
      {platform_filter}
      {hour_filter}
    ORDER BY (event_ts - received_ts) DESC
    LIMIT {limit};
    """
    res = run_sql_select(q)
    return ToolResult(ok=res.ok, data=res.data, error=res.error)
def trend_window(platform: str, event_name: str, hr_utc: str, hours_before: int = 3, hours_after: int = 3) -> ToolResult:
    hours_before = max(0, min(int(hours_before), 24))
    hours_after = max(0, min(int(hours_after), 24))
    q = f"""
    SELECT
      date_trunc('hour', event_ts AT TIME ZONE 'utc') AS hr_utc,
      COUNT(*) AS cnt,
      COUNT(DISTINCT user_id) AS users
    FROM analytics.events_clean
    WHERE platform = '{platform}'
      AND event_name = '{event_name}'
      AND date_trunc('hour', event_ts AT TIME ZONE 'utc')
          BETWEEN ('{hr_utc}'::timestamp - interval '{hours_before} hours')
          AND ('{hr_utc}'::timestamp + interval '{hours_after} hours')
    GROUP BY 1
    ORDER BY 1;
    """
    res = run_sql_select(q)
    return ToolResult(ok=res.ok, data=res.data, error=res.error)


def top_users_for_event(platform: str, event_name: str, hr_utc: str, limit: int = 10) -> ToolResult:
    limit = max(1, min(int(limit), 50))
    q = f"""
    SELECT
      user_id,
      COUNT(*) AS cnt
    FROM analytics.events_clean
    WHERE platform = '{platform}'
      AND event_name = '{event_name}'
      AND date_trunc('hour', event_ts AT TIME ZONE 'utc') = '{hr_utc}'::timestamp
    GROUP BY 1
    ORDER BY cnt DESC
    LIMIT {limit};
    """
    res = run_sql_select(q)
    return ToolResult(ok=res.ok, data=res.data, error=res.error)


def baseline_funnel_7d(platform: str, hr_utc: str) -> ToolResult:
    q = f"""
    WITH hour_events AS (
      SELECT
        (event_ts AT TIME ZONE 'utc')::date AS dt_utc,
        date_trunc('hour', event_ts AT TIME ZONE 'utc') AS hr_utc,
        event_name,
        COUNT(*) AS cnt
      FROM analytics.events_clean
      WHERE platform = '{platform}'
        AND event_name IN ('app_open','view_product','add_to_cart','checkout_start','purchase')
        AND (event_ts AT TIME ZONE 'utc')::date BETWEEN ('{hr_utc}'::timestamp::date - 7) AND ('{hr_utc}'::timestamp::date - 1)
        AND EXTRACT(HOUR FROM (event_ts AT TIME ZONE 'utc')) = EXTRACT(HOUR FROM '{hr_utc}'::timestamp)
      GROUP BY 1,2,3
    )
    SELECT
      event_name,
      ROUND(AVG(cnt)::numeric, 2) AS avg_cnt,
      ROUND(PERCENTILE_CONT(0.50) WITHIN GROUP (ORDER BY cnt)::numeric, 2) AS p50_cnt,
      ROUND(PERCENTILE_CONT(0.90) WITHIN GROUP (ORDER BY cnt)::numeric, 2) AS p90_cnt
    FROM hour_events
    GROUP BY 1
    ORDER BY 1;
    """
    res = run_sql_select(q)
    return ToolResult(ok=res.ok, data=res.data, error=res.error)