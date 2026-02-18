CREATE SCHEMA IF NOT EXISTS analytics;

CREATE OR REPLACE VIEW analytics.events_clean AS
SELECT *
FROM app.events
WHERE
  event_ts <= received_ts + interval '5 minutes'
  AND event_ts >= received_ts - interval '2 days';

CREATE OR REPLACE VIEW analytics.events_quarantine AS
SELECT *
FROM app.events
WHERE NOT (
  event_ts <= received_ts + interval '5 minutes'
  AND event_ts >= received_ts - interval '2 days'
);