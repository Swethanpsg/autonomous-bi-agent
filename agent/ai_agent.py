from __future__ import annotations
from agent.tools_incidents_store import save_incident


import json
import os
import re
from typing import Callable, Dict, List, Optional, Tuple

from openai import OpenAI

from agent.tools_db import run_sql_select
from agent.tools_incident import (
    top_anomaly_yesterday,
    funnel_by_hour,
    received_lag_stats,
    compare_platforms_same_hour,
    duplicates_check,
    future_ts_count,
    trend_window,
    top_users_for_event,
    baseline_funnel_7d,
)

# ============================================================
# Helpers
# ============================================================

ALLOWED_CLASSIFICATIONS = {
    "logging_bug",
    "ingestion_delay",
    "real_business_spike",
    "real_business_drop",
    "unknown",
}
ALLOWED_CONFIDENCE = {"low", "medium", "high"}


def sanitize_sql(sql: str) -> str:
    if not sql:
        return sql
    s = sql.strip()
    s = s.replace("FROM events", "FROM app.events")
    s = s.replace("FROM  events", "FROM app.events")
    s = s.replace("FROM analytics.events", "FROM app.events")
    return s


def _coerce_classification(label: Optional[str]) -> str:
    if not label:
        return "unknown"
    l = str(label).strip().lower()
    if "marketing" in l or "traffic" in l or "campaign" in l:
        return "real_business_spike"
    if "outage" in l:
        return "real_business_drop"
    if "spike" in l:
        return "real_business_spike"
    if "drop" in l:
        return "real_business_drop"
    if "delay" in l or "late" in l or "backlog" in l or "ingest" in l:
        return "ingestion_delay"
    if "log" in l or "instrument" in l or "dup" in l or "timestamp" in l or "skew" in l:
        return "logging_bug"
    return "unknown"


def _extract_first_json_object(text: str) -> str:
    """
    Extract the first top-level JSON object from text.
    String-aware: ignores braces inside quoted strings.
    """
    if not text:
        raise ValueError("Empty model output; expected JSON.")

    s = text.strip()
    start = s.find("{")
    if start == -1:
        raise ValueError("No JSON object found in output.")

    in_str = False
    escape = False
    depth = 0

    for i in range(start, len(s)):
        ch = s[i]
        if in_str:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                in_str = False
            continue

        if ch == '"':
            in_str = True
            continue

        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return s[start : i + 1]

    raise ValueError("Unbalanced JSON braces in output.")


def parse_and_validate_ai_json(text: str) -> dict:
    raw_json = _extract_first_json_object(text)
    obj = json.loads(raw_json)

    required = ["summary", "classification", "confidence", "why", "evidence", "next_actions"]
    for k in required:
        if k not in obj:
            raise ValueError(f"Missing key in AI output: {k}")

    obj["classification"] = _coerce_classification(obj.get("classification"))
    if obj["classification"] not in ALLOWED_CLASSIFICATIONS:
        obj["classification"] = "unknown"

    conf = str(obj.get("confidence", "low")).strip().lower()
    obj["confidence"] = conf if conf in ALLOWED_CONFIDENCE else "low"

    for k in ["why", "evidence", "next_actions"]:
        if not isinstance(obj.get(k), list):
            obj[k] = [obj.get(k)]

    # sanitize evidence.sql
    if isinstance(obj.get("evidence"), list):
        for ev in obj["evidence"]:
            if isinstance(ev, dict) and isinstance(ev.get("sql"), str):
                ev["sql"] = sanitize_sql(ev["sql"])

    return obj


def _safe_first(d: dict, key: str, default=None):
    try:
        return d.get(key, default)
    except Exception:
        return default


def _as_int(x, default=None):
    try:
        if x is None:
            return default
        return int(x)
    except Exception:
        return default


def _as_float(x, default=None):
    try:
        if x is None:
            return default
        return float(x)
    except Exception:
        return default


# ============================================================
# Tool wrappers (must return plain JSON-serializable dict)
# ============================================================

def tool_sql_select(sql: str) -> dict:
    sql = sanitize_sql(sql)
    res = run_sql_select(sql)
    out = res.__dict__

    # Normalize psycopg2 RealDictRow -> dict
    if out.get("ok") and isinstance(out.get("data"), list):
        out["data"] = [dict(r) if hasattr(r, "keys") else r for r in out["data"]]

    return out


def tool_top_anomaly_yesterday() -> dict:
    return top_anomaly_yesterday().__dict__


def tool_funnel_by_hour(platform: str, hr_utc: str) -> dict:
    return funnel_by_hour(platform=platform, hr_utc=hr_utc).__dict__


def tool_received_lag_stats(platform: str, hr_utc: str, event_name: str) -> dict:
    return received_lag_stats(platform=platform, hr_utc=hr_utc, event_name=event_name).__dict__


def tool_compare_platforms_same_hour(hr_utc: str, event_name: str) -> dict:
    return compare_platforms_same_hour(hr_utc=hr_utc, event_name=event_name).__dict__


def tool_duplicates_check(platform: str, hr_utc: str, event_name: str = "checkout_start") -> dict:
    return duplicates_check(platform=platform, hr_utc=hr_utc, event_name=event_name).__dict__


def tool_future_ts_count(platform: str, hr_utc: str, event_name: str = "checkout_start") -> dict:
    return future_ts_count(platform=platform, hr_utc=hr_utc, event_name=event_name).__dict__


def tool_trend_window(platform: str, event_name: str, hr_utc: str, hours_before: int = 3, hours_after: int = 3) -> dict:
    return trend_window(
        platform=platform,
        event_name=event_name,
        hr_utc=hr_utc,
        hours_before=hours_before,
        hours_after=hours_after,
    ).__dict__


def tool_top_users_for_event(platform: str, event_name: str, hr_utc: str, limit: int = 10) -> dict:
    return top_users_for_event(platform=platform, event_name=event_name, hr_utc=hr_utc, limit=limit).__dict__


def tool_baseline_funnel_7d(platform: str, hr_utc: str) -> dict:
    return baseline_funnel_7d(platform=platform, hr_utc=hr_utc).__dict__


TOOL_REGISTRY: Dict[str, Callable[..., dict]] = {
    "sql_select": tool_sql_select,
    "top_anomaly_yesterday": tool_top_anomaly_yesterday,
    "funnel_by_hour": tool_funnel_by_hour,
    "received_lag_stats": tool_received_lag_stats,
    "compare_platforms_same_hour": tool_compare_platforms_same_hour,
    "duplicates_check": tool_duplicates_check,
    "future_ts_count": tool_future_ts_count,
    "trend_window": tool_trend_window,
    "top_users_for_event": tool_top_users_for_event,
    "baseline_funnel_7d": tool_baseline_funnel_7d,
}

TOOLS = [
    {"type": "function", "name": "top_anomaly_yesterday", "description": "Get the single highest impact anomaly for yesterday (UTC).", "parameters": {"type": "object", "properties": {}, "required": []}},
    {"type": "function", "name": "funnel_by_hour", "description": "Get funnel counts + distinct users for a platform at a specific UTC hour.", "parameters": {"type": "object", "properties": {"platform": {"type": "string", "enum": ["ios", "android", "web"]}, "hr_utc": {"type": "string"}}, "required": ["platform", "hr_utc"]}},
    {"type": "function", "name": "compare_platforms_same_hour", "description": "Compare counts + distinct users across platforms for the same hour and event.", "parameters": {"type": "object", "properties": {"hr_utc": {"type": "string"}, "event_name": {"type": "string"}}, "required": ["hr_utc", "event_name"]}},
    {"type": "function", "name": "received_lag_stats", "description": "Check if events arrived late by comparing received_ts vs event_ts lag.", "parameters": {"type": "object", "properties": {"platform": {"type": "string", "enum": ["ios", "android", "web"]}, "hr_utc": {"type": "string"}, "event_name": {"type": "string"}}, "required": ["platform", "hr_utc", "event_name"]}},
    {"type": "function", "name": "duplicates_check", "description": "Compute cnt, distinct_users, and duplicates_ratio for an event in a given hour/platform.", "parameters": {"type": "object", "properties": {"platform": {"type": "string", "enum": ["ios", "android", "web"]}, "hr_utc": {"type": "string"}, "event_name": {"type": "string", "default": "checkout_start"}}, "required": ["platform", "hr_utc"]}},
    {"type": "function", "name": "future_ts_count", "description": "Count future timestamp skew events (event_ts > received_ts + 5 minutes).", "parameters": {"type": "object", "properties": {"platform": {"type": "string", "enum": ["ios", "android", "web"]}, "hr_utc": {"type": "string"}, "event_name": {"type": "string", "default": "checkout_start"}}, "required": ["platform", "hr_utc"]}},
    {"type": "function", "name": "trend_window", "description": "Get per-hour cnt/users for an event around the anomaly hour.", "parameters": {"type": "object", "properties": {"platform": {"type": "string", "enum": ["ios", "android", "web"]}, "event_name": {"type": "string"}, "hr_utc": {"type": "string"}, "hours_before": {"type": "integer", "default": 3}, "hours_after": {"type": "integer", "default": 3}}, "required": ["platform", "event_name", "hr_utc"]}},
    {"type": "function", "name": "top_users_for_event", "description": "Top users by event count for anomaly hour.", "parameters": {"type": "object", "properties": {"platform": {"type": "string", "enum": ["ios", "android", "web"]}, "event_name": {"type": "string"}, "hr_utc": {"type": "string"}, "limit": {"type": "integer", "default": 10}}, "required": ["platform", "event_name", "hr_utc"]}},
    {"type": "function", "name": "baseline_funnel_7d", "description": "7-day baseline for funnel events at the same hour-of-day.", "parameters": {"type": "object", "properties": {"platform": {"type": "string", "enum": ["ios", "android", "web"]}, "hr_utc": {"type": "string"}}, "required": ["platform", "hr_utc"]}},
    {"type": "function", "name": "sql_select", "description": "Run a SQL SELECT query against Postgres and return rows as JSON.", "parameters": {"type": "object", "properties": {"sql": {"type": "string"}}, "required": ["sql"]}},
]

# ============================================================
# SQL Verification (A/B/C) — deterministic and clean
# ============================================================

def _sql_A_duplicates(platform: str, hr_utc: str) -> str:
    return f"""
SELECT COUNT(*) AS cnt, COUNT(DISTINCT user_id) AS users
FROM app.events
WHERE platform = '{platform}'
  AND event_name = 'checkout_start'
  AND date_trunc('hour', event_ts AT TIME ZONE 'utc') = '{hr_utc}'::timestamp;
""".strip()

def _sql_B_future_ts(platform: str, hr_utc: str) -> str:
    return f"""
SELECT COUNT(*) AS future_ts_events
FROM app.events
WHERE platform = '{platform}'
  AND event_name = 'checkout_start'
  AND date_trunc('hour', event_ts AT TIME ZONE 'utc') = '{hr_utc}'::timestamp
  AND event_ts > received_ts + interval '5 minutes';
""".strip()

def _sql_C_top_users(platform: str, hr_utc: str) -> str:
    return f"""
SELECT user_id, COUNT(*) AS cnt
FROM app.events
WHERE platform = '{platform}'
  AND event_name = 'checkout_start'
  AND date_trunc('hour', event_ts AT TIME ZONE 'utc') = '{hr_utc}'::timestamp
GROUP BY 1
ORDER BY cnt DESC
LIMIT 10;
""".strip()


def enforce_sql_verification(parsed: dict) -> dict:
    """
    Always run A/B/C SQL checks based on anomaly (platform, hr_utc).
    Adds 3 compact evidence rows with clean results.
    """
    platform, hr_utc = _infer_platform_hr(parsed)
    if not platform or not hr_utc:
        return parsed

    # Remove any model-provided sql_* evidence to avoid duplication noise
    cleaned = []
    for ev in parsed.get("evidence", []):
        if not isinstance(ev, dict):
            continue
        name = str(ev.get("check", ""))
        if name.lower().startswith("sql_"):
            continue
        cleaned.append(ev)
    parsed["evidence"] = cleaned

    # A
    qA = _sql_A_duplicates(platform, hr_utc)
    outA = tool_sql_select(qA)
    rowsA = outA.get("data") or []
    cnt = _as_int(rowsA[0].get("cnt")) if rowsA else None
    users = _as_int(rowsA[0].get("users")) if rowsA else None
    parsed["evidence"].append({
        "check": "sql_A_duplicates",
        "result": f"cnt={cnt} users={users}",
        "sql": qA
    })

    # B
    qB = _sql_B_future_ts(platform, hr_utc)
    outB = tool_sql_select(qB)
    rowsB = outB.get("data") or []
    future_n = _as_int(rowsB[0].get("future_ts_events")) if rowsB else None
    parsed["evidence"].append({
        "check": "sql_B_future_ts",
        "result": f"future_ts_events={future_n}",
        "sql": qB
    })

    # C
    qC = _sql_C_top_users(platform, hr_utc)
    outC = tool_sql_select(qC)
    rowsC = outC.get("data") or []
    top = "; ".join([f"user_id={r.get('user_id')} cnt={r.get('cnt')}" for r in rowsC]) if rowsC else "no rows"
    parsed["evidence"].append({
        "check": "sql_C_top_users",
        "result": top,
        "sql": qC
    })

    return parsed


def _infer_platform_hr(parsed: dict) -> Tuple[Optional[str], Optional[str]]:
    """
    Best-effort extraction from evidence line "top_anomaly_yesterday".
    Falls back to scanning summary.
    """
    platform = None
    hr = None

    # try evidence first
    for ev in parsed.get("evidence", []):
        if isinstance(ev, dict) and str(ev.get("check", "")).lower() == "top_anomaly_yesterday":
            s = str(ev.get("result", ""))
            # look for platform=xxx
            m = re.search(r"platform\s*=\s*(ios|android|web)", s, flags=re.IGNORECASE)
            if m:
                platform = m.group(1).lower()
            # look for hr_utc=YYYY-MM-DD HH:MM:SS
            m = re.search(r"hr_utc\s*=\s*(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})", s)
            if m:
                hr = m.group(1)
            # alternate "web @ 2026-02-11 14:00:00"
            m = re.search(r"(ios|android|web)\s*@\s*(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})", s, flags=re.IGNORECASE)
            if m:
                platform = platform or m.group(1).lower()
                hr = hr or m.group(2)

    if platform and hr:
        return platform, hr

    # fallback: summary scan
    s = str(parsed.get("summary", ""))
    m = re.search(r"(ios|android|web)", s, flags=re.IGNORECASE)
    if m:
        platform = m.group(1).lower()
    m = re.search(r"(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})", s)
    if m:
        hr = m.group(1)

    return platform, hr


# ============================================================
# Rule overrides (last safety net)
# ============================================================

def apply_rule_overrides(parsed: dict) -> dict:
    """
    If evidence clearly indicates logging bug / ingestion delay, override classification.
    Uses clean sql_A/sql_B/sql_C outputs if present.
    """
    evidence = parsed.get("evidence") or []
    blob = " ".join(str(ev.get("result", "")) for ev in evidence if isinstance(ev, dict)).lower()

    # future_ts_events
    m = re.search(r"future_ts_events\s*=\s*(\d+)", blob)
    if m and int(m.group(1)) > 0:
        parsed["classification"] = "logging_bug"
        parsed["confidence"] = "high"
        parsed["why"] = ["Future timestamp skew detected (event_ts > received_ts + 5m)."] + (parsed.get("why") or [])
        return parsed

    # duplicates_ratio from cnt/users (prefer sql_A)
    m_cnt = re.search(r"cnt\s*=\s*(\d+)", blob)
    m_users = re.search(r"users\s*=\s*(\d+)", blob)
    if m_cnt and m_users:
        cnt = int(m_cnt.group(1))
        users = int(m_users.group(1))
        dup_ratio = (cnt / users) if users else None
        if dup_ratio is not None and dup_ratio >= 1.2:
            parsed["classification"] = "logging_bug"
            parsed["confidence"] = "high"
            parsed["why"] = [f"Duplicate inflation detected (duplicates_ratio={dup_ratio:.2f})."] + (parsed.get("why") or [])
            return parsed

    # top-user concentration from sql_C (if "cnt=" appears and total known later, this is best handled by model)
    return parsed


# ============================================================
# Prompt (keep it simple; avoid f-string brace hazards)
# ============================================================

SYSTEM_PROMPT = "\n".join([
    "You are an AI Incident Commander for product analytics reliability.",
    "",
    "Task:",
    "- Investigate yesterday’s highest impact anomaly.",
    "- Use the provided tools to gather evidence.",
    "- Return a STRICT JSON object only (no markdown, no extra text).",
    "",
    "Tool order you SHOULD follow:",
    "1) top_anomaly_yesterday",
    "2) funnel_by_hour(platform, hr_utc)",
    "3) compare_platforms_same_hour(hr_utc, 'checkout_start')",
    "4) received_lag_stats(platform, hr_utc, 'checkout_start')",
    "5) duplicates_check(platform, hr_utc, 'checkout_start')",
    "6) future_ts_count(platform, hr_utc, 'checkout_start')",
    "7) trend_window(platform, 'checkout_start', hr_utc, 3, 3)",
    "8) top_users_for_event(platform, 'checkout_start', hr_utc, 10)",
    "9) baseline_funnel_7d(platform, hr_utc)",
    "",
    "Allowed classifications (must be exactly one): " + ", ".join(sorted(ALLOWED_CLASSIFICATIONS)),
    "",
    "IMPORTANT: Do NOT include curly braces in any string values.",
    'If you need to list users, write: "user_id=135 cnt=1; user_id=222 cnt=1; ..."',
    "",
    "Output JSON schema (exact keys):",
    '{ "summary": "...", "classification": "...", "confidence": "low|medium|high", "why": ["..."], "evidence": [{"check":"...","result":"...","sql":"..."}], "next_actions": ["..."] }',
]).strip()


# ============================================================
# Runner
# ============================================================

def run_ai_incident_commander(question: str, model: str = "gpt-5-mini") -> dict:
    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        return {"ok": False, "error": "OPENAI_API_KEY is not set in environment."}

    client = OpenAI(api_key=api_key)

    context: List[dict] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": question},
    ]

    resp = client.responses.create(model=model, input=context, tools=TOOLS)

    while True:
        if getattr(resp, "output", None):
            context.extend(resp.output)

        tool_calls = []
        for item in (getattr(resp, "output", []) or []):
            if getattr(item, "type", None) == "function_call":
                tool_calls.append(item)

        if not tool_calls:
            final_text = getattr(resp, "output_text", None) or ""
            try:
                parsed = parse_and_validate_ai_json(final_text)

                # deterministic SQL checks (clean + stable)
                parsed = enforce_sql_verification(parsed)

                # hard overrides if obvious issues
                parsed = apply_rule_overrides(parsed)
                save_incident(
                                question=question,
                                model=model,
                                parsed_result=parsed,
                                raw_model_text=final_text,
                                anomaly_event="checkout_start",
                )

                return {"ok": True, "model": model, "result": parsed, "raw": final_text}
            except Exception as e:
                return {
                    "ok": True,
                    "model": model,
                    "result": {
                        "summary": "AI output could not be parsed; defaulting to unknown.",
                        "classification": "unknown",
                        "confidence": "low",
                        "why": [f"Parse/validation error: {str(e)}"],
                        "evidence": [],
                        "next_actions": [
                            "Re-run once.",
                            "If it repeats, print raw and inspect for invalid JSON (missing comma/quotes).",
                        ],
                    },
                    "raw": final_text,
                }

        tool_outputs: List[dict] = []
        for call in tool_calls:
            name = call.name
            raw_args = call.arguments or "{}"
            try:
                args = json.loads(raw_args) if isinstance(raw_args, str) else raw_args
            except Exception:
                args = {}

            fn = TOOL_REGISTRY.get(name)
            if fn is None:
                out = {"ok": False, "error": f"Unknown tool: {name}"}
            else:
                try:
                    out = fn(**args) if isinstance(args, dict) else fn()
                except Exception as e:
                    out = {"ok": False, "error": str(e)}

            tool_outputs.append({
                "type": "function_call_output",
                "call_id": call.call_id,
                "output": json.dumps(out, default=str),
            })

        resp = client.responses.create(
            model=model,
            previous_response_id=resp.id,
            input=tool_outputs,
            tools=TOOLS,
        )