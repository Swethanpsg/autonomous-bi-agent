CREATE SCHEMA IF NOT EXISTS analytics;

CREATE TABLE IF NOT EXISTS analytics.incidents (
  incident_id       BIGSERIAL PRIMARY KEY,
  created_at_utc    TIMESTAMPTZ NOT NULL DEFAULT now(),
  question          TEXT NOT NULL,
  model             TEXT NOT NULL,

  anomaly_platform  TEXT,
  anomaly_hr_utc    TIMESTAMP,
  anomaly_event     TEXT NOT NULL DEFAULT 'checkout_start',

  classification    TEXT NOT NULL,
  confidence        TEXT NOT NULL,
  summary           TEXT NOT NULL,

  result_json       JSONB NOT NULL,
  raw_model_text    TEXT
);

CREATE INDEX IF NOT EXISTS idx_incidents_created_at ON analytics.incidents(created_at_utc DESC);
CREATE INDEX IF NOT EXISTS idx_incidents_anomaly ON analytics.incidents(anomaly_platform, anomaly_hr_utc);
