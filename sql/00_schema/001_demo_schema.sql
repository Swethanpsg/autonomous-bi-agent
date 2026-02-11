CREATE SCHEMA IF NOT EXISTS app;

-- Users
CREATE TABLE IF NOT EXISTS app.users (
  user_id        BIGSERIAL PRIMARY KEY,
  email          TEXT UNIQUE NOT NULL,
  created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
  country        TEXT NOT NULL,
  device_type    TEXT NOT NULL  -- ios/android/web
);

-- Events (event logging table)
CREATE TABLE IF NOT EXISTS app.events (
  event_id       UUID PRIMARY KEY,
  user_id        BIGINT REFERENCES app.users(user_id),
  event_name     TEXT NOT NULL,          -- app_open, view_product, add_to_cart, checkout_start, purchase
  event_ts       TIMESTAMPTZ NOT NULL,
  received_ts    TIMESTAMPTZ NOT NULL DEFAULT now(),
  platform       TEXT NOT NULL,          -- ios/android/web
  properties     JSONB NOT NULL DEFAULT '{}'::jsonb
);

CREATE INDEX IF NOT EXISTS idx_events_ts ON app.events(event_ts);
CREATE INDEX IF NOT EXISTS idx_events_name_ts ON app.events(event_name, event_ts);
CREATE INDEX IF NOT EXISTS idx_events_user_ts ON app.events(user_id, event_ts);

-- Orders
CREATE TABLE IF NOT EXISTS app.orders (
  order_id       BIGSERIAL PRIMARY KEY,
  user_id        BIGINT NOT NULL REFERENCES app.users(user_id),
  order_ts       TIMESTAMPTZ NOT NULL,
  status         TEXT NOT NULL,          -- completed, cancelled, refunded
  total_amount   NUMERIC(12,2) NOT NULL,
  currency       TEXT NOT NULL DEFAULT 'USD'
);

CREATE INDEX IF NOT EXISTS idx_orders_ts ON app.orders(order_ts);
CREATE INDEX IF NOT EXISTS idx_orders_user_ts ON app.orders(user_id, order_ts);

-- Order items
CREATE TABLE IF NOT EXISTS app.order_items (
  order_item_id  BIGSERIAL PRIMARY KEY,
  order_id       BIGINT NOT NULL REFERENCES app.orders(order_id),
  sku            TEXT NOT NULL,
  quantity       INT NOT NULL,
  unit_price     NUMERIC(12,2) NOT NULL
);
