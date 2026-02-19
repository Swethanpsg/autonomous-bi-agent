# Autonomous BI Agent (AI Incident Commander)

An AI-powered analytics reliability agent that investigates product-metric anomalies (ex: missing `checkout_start` events) and generates an incident-ready report with evidence.

## What it does
- Finds yesterday’s highest-impact anomaly (UTC)
- Runs deterministic checks (duplicates, timestamp skew, lag, funnel sanity, trend window)
- Uses an LLM to summarize + classify root cause:
  - logging_bug
  - ingestion_delay
  - real_business_spike
  - real_business_drop
  - unknown
- Saves a full JSON incident report to `out/last_incident.json`
- Provides a Streamlit UI for:
  - Incident investigation (demo)
  - Daily brief (metrics pack)

## Why this matters (real-world use case)
In real product analytics, dashboards break when instrumentation breaks.
This project simulates how analytics/engineering teams at high-scale companies detect and debug:
- missing events on one platform (iOS/Android/Web)
- duplicate event floods (retry loops)
- ingestion delays/backfills
- real traffic spikes vs logging bugs

## Tech Stack
- Python
- PostgreSQL
- OpenAI (tool calling via `responses.create`)
- Streamlit UI

## Project structure
- `agent/` : core agent logic + tools + CLI
- `ui/` : Streamlit app
- `sql/` : schema + setup SQL
- `out/` : generated incident reports (local output)

## Setup
1) Create `.env` from `.env.example` and fill:
- `DATABASE_URL`
- `OPENAI_API_KEY`

2) Start Postgres (Docker recommended)
```bash
docker compose up -d
