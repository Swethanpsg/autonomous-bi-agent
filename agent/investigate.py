from __future__ import annotations

from dataclasses import dataclass
from typing import List, Dict, Any

from agent.tools_db import list_tables, describe_table, run_sql_select


@dataclass
class Evidence:
    title: str
    sql: str
    rows: List[Dict[str, Any]]


def investigate_ios_checkout_drop() -> Dict[str, Any]:
    """
    Deterministic investigator (v1):
    - Confirms schema
    - Measures funnel counts by hour (UTC) yesterday
    - Checks if checkout_start is missing while purchase continues
    """
    findings: List[str] = []
    evidence: List[Evidence] = []

    # 1) Sanity: tables exist
    t = list_tables()
    if not t.ok:
        return {"ok": False, "error": t.error}

    # 2) Look at events table schema (so report is self-contained)
    d = describe_table("app", "events")
    if d.ok:
        evidence.append(Evidence(
            title="Schema: app.events columns",
            sql="-- information_schema.columns(app.events)",
            rows=d.data
        ))

    # 3) Checkout_start by hour (UTC) yesterday for iOS
    q_checkout = """
    SELECT date_trunc('hour', event_ts AT TIME ZONE 'utc') AS hr_utc,
           COUNT(*) AS checkout_start
    FROM app.events
    WHERE event_name='checkout_start'
      AND platform='ios'
      AND (event_ts AT TIME ZONE 'utc')::date = (now() AT TIME ZONE 'utc')::date - 1
    GROUP BY 1
    ORDER BY 1;
    """
    r1 = run_sql_select(q_checkout)
    if r1.ok:
        evidence.append(Evidence("iOS checkout_start by hour (UTC) yesterday", q_checkout, r1.data))
    else:
        return {"ok": False, "error": r1.error}

    # 4) Purchases by hour (UTC) yesterday for iOS
    q_purchase = """
    SELECT date_trunc('hour', event_ts AT TIME ZONE 'utc') AS hr_utc,
           COUNT(*) AS purchase
    FROM app.events
    WHERE event_name='purchase'
      AND platform='ios'
      AND (event_ts AT TIME ZONE 'utc')::date = (now() AT TIME ZONE 'utc')::date - 1
    GROUP BY 1
    ORDER BY 1;
    """
    r2 = run_sql_select(q_purchase)
    if r2.ok:
        evidence.append(Evidence("iOS purchase by hour (UTC) yesterday", q_purchase, r2.data))
    else:
        return {"ok": False, "error": r2.error}

    # 5) Interpret: if checkout_start has a gap but purchase exists, likely logging/instrumentation issue
    hrs_checkout = {row["hr_utc"] for row in r1.data}
    hrs_purchase = {row["hr_utc"] for row in r2.data}

    # Look for 15,16,17 UTC in yesterday date
    # We'll infer the date from any returned row; if none, just skip.
    missing = []
    for h in ["15:00:00", "16:00:00", "17:00:00"]:
        # We'll match by string contains to avoid timezone object complexity.
        if not any(str(x).endswith(h) for x in hrs_checkout):
            missing.append(h)

    if missing:
        findings.append(f"checkout_start is missing at {', '.join(missing)} UTC yesterday for iOS.")
        if hrs_purchase:
            findings.append("purchase events still exist yesterday on iOS, which suggests a logging/instrumentation gap more than a full checkout outage.")
        else:
            findings.append("purchase events are also absent; could be a real conversion drop or broader outage.")
    else:
        findings.append("No obvious missing-hour gap in checkout_start; investigate funnel rates and traffic shifts.")

    return {
        "ok": True,
        "summary": "iOS checkout_start logging gap investigation",
        "findings": findings,
        "evidence": [
            {"title": e.title, "sql": e.sql.strip(), "rows": e.rows[:50]}  # cap display
            for e in evidence
        ],
        "next_checks": [
            "Compare ios vs android/web checkout_start counts for the same window.",
            "Check received_ts vs event_ts to detect late-arriving events.",
            "Validate event schema version in properties (if present) around the incident window.",
        ],
    }
