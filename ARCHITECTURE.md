# AI Product Metrics Reliability Copilot

## Goal
Build an AI-powered system that detects, scores, investigates, and explains product metric anomalies with business impact awareness.

---

## System Architecture

### 1. Raw Data Layer (app schema)
Tables:
- app.users
- app.events
- app.orders
- app.order_items

Purpose:
Store product exhaust exactly as logged.
No business logic.
Write-optimized.

---

### 2. Semantic Metrics Layer (analytics schema)

Core Views:
- analytics.funnel_daily
- analytics.conversion_daily
- analytics.revenue_daily
- analytics.dau_daily

Purpose:
Define stable business metrics.
Single source of truth.
Prevents metric drift.

---

### 3. Baseline & Anomaly Engine

Views:
- analytics.hourly_baselines
- analytics.anomalies_hourly_scored

Logic:
- Baseline = rolling historical same-hour average
- pct_change = (actual - baseline) / baseline
- impact_score = baseline * abs(pct_change)
- severity_v2 = threshold-based categorization

Purpose:
Detect meaningful anomalies and rank by business impact.

---

### 4. Operator UI (Streamlit)

Modes:
- Investigate Incident
- Daily Brief (Metrics Pack)

Features:
- Visual charts
- SQL transparency
- Ranked anomaly list
- Funnel & revenue reporting

Purpose:
Control plane for metric reliability.

---

## Next Phase

AI Incident Commander:
- LLM planner
- Tool-based SQL execution
- Hypothesis generation
- Evidence collection
- Executive + Engineering report separation
