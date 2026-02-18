from __future__ import annotations

import json
from typing import Any, Dict, Optional, Tuple

from agent.tools_db import run_sql_exec


def _infer_platform_hr(result: Dict[str, Any]) -> Tuple[Optional[str], Optional[str]]:
    # match your ai_agent inference logic (lightweight)
    platform = None
    hr = None
    for ev in (result.get("evidence") or []):
        if isinstance(ev, dict) and str(ev.get("check", "")).lower() == "top_anomaly_yesterday":
            s = str(ev.get("result", ""))
            # rough parse
            for p in ["ios", "android", "web"]:
                if f"platform={p}" in s.lower() or f"{p} @" in s.lower():
                    platform = p
                    break
            # datetime pattern
            import re
            m = re.search(r"(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})", s)
            if m:
                hr = m.group(1)
            break
    return platform, hr


def save_incident(
    *,
    question: str,
    model: str,
    parsed_result: Dict[str, Any],
    raw_model_text: str = "",
    anomaly_event: str = "checkout_start",
) -> Dict[str, Any]:
    platform, hr_utc = _infer_platform_hr(parsed_result)

    sql = """
    INSERT INTO analytics.incidents
      (question, model, anomaly_platform, anomaly_hr_utc, anomaly_event,
       classification, confidence, summary, result_json, raw_model_text)
    VALUES
      (%s, %s, %s, %s::timestamp, %s,
       %s, %s, %s, %s::jsonb, %s)
    RETURNING incident_id;
    """

    params = (
        question,
        model,
        platform,
        hr_utc,
        anomaly_event,
        parsed_result.get("classification", "unknown"),
        parsed_result.get("confidence", "low"),
        parsed_result.get("summary", ""),
        json.dumps(parsed_result),
        raw_model_text,
    )

    res = run_sql_exec(sql, params=params)
    if not res.ok:
        return {"ok": False, "error": res.error}

    # psycopg2 rowcount only; incident_id is returned but not fetched by run_sql_exec
    # If you want the id, change run_sql_exec to fetchone() when RETURNING is used.
    return {"ok": True}
