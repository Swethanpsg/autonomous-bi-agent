from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from agent.tools_db import run_sql_select


@dataclass
class ProbeResult:
    title: str
    sql: str
    rows: List[Dict[str, Any]]


def _q_top_anomaly(metric: str = "checkout_start") -> str:
    # pick the highest-impact anomaly from yesterday (UTC)
    return f"""
    SELECT hr_utc, platform, {metric},
           {metric}_baseline,
           {metric}_pct_change,
           impact_score,
           severity_v2
    FROM analytics.anomalies_hourly_scored
    WHERE hr_utc::date = (now() AT TIME ZONE 'utc')::date - 1
      AND {metric}_baseline IS NOT NULL
    ORDER BY impact_score DESC NULLS LAST
    LIMIT 1;
    """


def _q_metric_by_hour(event_name: str) -> str:
    return f"""
    SELECT date_trunc('hour', event_ts AT TIME ZONE 'utc') AS hr_utc,
           platform,
           COUNT(*) AS cnt
    FROM app.events
    WHERE (event_ts AT TIME ZONE 'utc')::date = (now() AT TIME ZONE 'utc')::date - 1
      AND event_name = '{event_name}'
    GROUP BY 1,2
    ORDER BY 1,2;
    """


def _q_orders_revenue_by_day() -> str:
    return """
    SELECT dt_utc, orders, revenue
    FROM analytics.revenue_daily
    WHERE dt_utc >= (now() AT TIME ZONE 'utc')::date - 7
    ORDER BY dt_utc;
    """


def _run_probe(title: str, sql: str) -> ProbeResult:
    res = run_sql_select(sql)
    if not res.ok:
        raise RuntimeError(f"Probe failed: {title}: {res.error}")
    return ProbeResult(title=title, sql=sql.strip(), rows=res.data)


def investigate_top_anomaly(metric: str = "checkout_start") -> Dict[str, Any]:
    """
    Rule-based commander (v1):
    - finds top anomaly (yesterday)
    - runs probes (checkout_start, purchase, revenue)
    - classifies: instrumentation gap vs business outage
    - returns structured report
    """
    evidence: List[ProbeResult] = []

    top = _run_probe("Top anomaly (yesterday)", _q_top_anomaly(metric))
    evidence.append(top)
    if not top.rows:
        return {
            "ok": True,
            "summary": "No anomalies found for yesterday.",
            "classification": "none",
            "findings": [],
            "evidence": [e.__dict__ for e in evidence],
            "next_checks": [],
        }

    anomaly = top.rows[0]
    platform = anomaly["platform"]
    hr_utc = anomaly["hr_utc"]

    # Probes
    cs = _run_probe("checkout_start by hour/platform (yesterday)", _q_metric_by_hour("checkout_start"))
    pu = _run_probe("purchase by hour/platform (yesterday)", _q_metric_by_hour("purchase"))
    rev = _run_probe("orders & revenue (last 7 days)", _q_orders_revenue_by_day())

    evidence.extend([cs, pu, rev])

    # Simple classification logic (v1)
    # If checkout_start is zero at that hour/platform but purchases exist around the same window => logging gap likely
    # We'll check purchases for same hour/platform
    purchases_same = [
        r for r in pu.rows
        if r["platform"] == platform and str(r["hr_utc"]) == str(hr_utc)
    ]
    purchase_cnt = purchases_same[0]["cnt"] if purchases_same else 0
    checkout_cnt = anomaly.get(metric, 0)

    if checkout_cnt == 0 and purchase_cnt > 0:
        classification = "instrumentation_gap"
        finding = (
            f"{platform} {metric} is missing at {hr_utc} UTC yesterday, "
            f"but purchase still occurred (purchase={purchase_cnt}). "
            "This suggests an event logging/instrumentation gap rather than a full checkout outage."
        )
    else:
        classification = "possible_business_outage"
        finding = (
            f"{platform} {metric} anomaly at {hr_utc} UTC yesterday. "
            "Purchases do not clearly offset this drop, so this may be a real funnel outage. "
            "Run deeper checks (traffic, errors, deploys)."
        )

    findings = [
        f"Top anomaly: {platform} {metric} at {hr_utc} UTC (impact_score={anomaly['impact_score']}, severity={anomaly['severity_v2']}).",
        finding,
    ]

    next_checks = [
        "Compare android/web vs ios in the same hour to localize blast radius.",
        "Check received_ts vs event_ts for late arriving events.",
        "Add app_version / event_schema_version to events.properties and re-run around incident window.",
        "Add a 'traffic' proxy metric (app_open) to confirm if traffic dropped or only one event disappeared.",
    ]

    return {
        "ok": True,
        "summary": f"AI Incident Commander: {platform} {metric} anomaly investigation",
        "classification": classification,
        "findings": findings,
        "evidence": [e.__dict__ for e in evidence],
        "next_checks": next_checks,
    }
