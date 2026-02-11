from __future__ import annotations

import random
import uuid
from datetime import datetime, timedelta, timezone

from faker import Faker
from psycopg2.extras import execute_values

from agent.db import get_conn

fake = Faker()

PLATFORMS = ["ios", "android", "web"]
COUNTRIES = ["US", "CA", "IN", "GB", "AU"]

SKUS = ["SKU-TSHIRT", "SKU-HOODIE", "SKU-SHOES", "SKU-HAT", "SKU-BAG"]


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def reset_all_data():
    """Wipes demo data so seeding is idempotent."""
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("TRUNCATE app.order_items RESTART IDENTITY CASCADE;")
            cur.execute("TRUNCATE app.orders RESTART IDENTITY CASCADE;")
            cur.execute("TRUNCATE app.events;")
            cur.execute("TRUNCATE app.users RESTART IDENTITY CASCADE;")
        conn.commit()


def seed_users(n_users: int = 1000) -> list[int]:
    """Insert users and return their user_ids."""
    with get_conn() as conn:
        with conn.cursor() as cur:
            rows = []
            for _ in range(n_users):
                email = fake.unique.email()
                created_at = _now_utc() - timedelta(days=random.randint(1, 60))
                country = random.choice(COUNTRIES)
                device = random.choice(PLATFORMS)
                rows.append((email, created_at, country, device))

            execute_values(
                cur,
                """
                INSERT INTO app.users(email, created_at, country, device_type)
                VALUES %s
                RETURNING user_id
                """,
                rows,
                page_size=5000,
            )
            user_ids = [r[0] for r in cur.fetchall()]
        conn.commit()
    return user_ids


def seed_events_and_orders(
    user_ids: list[int],
    days: int = 14,
    events_per_user_per_day: tuple[int, int] = (12, 40),
):
    """
    Seeds:
    - app.events: funnel-ish behavior
    - app.orders + app.order_items when purchase happens

    Includes an incident:
    - iOS checkout_start events drop for a 3-hour window yesterday (15–17 UTC).
    """
    incident_day = (_now_utc() - timedelta(days=1)).date()
    incident_start_hour = 15  # UTC
    incident_end_hour = 18    # UTC (15,16,17)

    def is_incident_window(ts: datetime, platform: str) -> bool:
        return (
            platform == "ios"
            and ts.date() == incident_day
            and incident_start_hour <= ts.hour < incident_end_hour
        )

    with get_conn() as conn:
        with conn.cursor() as cur:
            event_rows = []
            order_rows = []
            order_item_rows = []

            for user_id in user_ids:
                # Keep a stable platform per user to make analysis realistic
                platform = random.choice(PLATFORMS)

                for d in range(days):
                    day = (_now_utc() - timedelta(days=d)).date()

                    # create multiple "sessions" per day
                    n_events = random.randint(*events_per_user_per_day)
                    sessions = max(1, n_events // 6)

                    for _ in range(sessions):
                        base_ts = datetime(
                            day.year, day.month, day.day,
                            random.randint(0, 23), random.randint(0, 59),
                            tzinfo=timezone.utc
                        )

                        # ✅ Step A: Bias iOS sessions into the incident window so the dip is obvious
                        if platform == "ios" and random.random() < 0.55:
                            base_ts = base_ts.replace(hour=random.choice([15, 16, 17]))

                        # funnel probabilities (tuned to generate enough events/orders)
                        p_view = 0.85
                        p_cart = 0.40
                        p_checkout = 0.22
                        p_purchase = 0.25  # conditional on checkout_start being logged

                        # app_open always
                        ts_open = base_ts
                        event_rows.append((str(uuid.uuid4()), user_id, "app_open", ts_open, platform, "{}"))

                        # view_product
                        if random.random() < p_view:
                            ts_view = ts_open + timedelta(minutes=random.randint(1, 15))
                            event_rows.append(
                                (str(uuid.uuid4()), user_id, "view_product", ts_view, platform, '{"source":"home"}')
                            )

                            # add_to_cart
                            if random.random() < p_cart:
                                ts_cart = ts_view + timedelta(minutes=random.randint(1, 10))
                                event_rows.append(
                                    (str(uuid.uuid4()), user_id, "add_to_cart", ts_cart, platform, '{"cart_size":1}')
                                )

                                # checkout_start (incident removes these for iOS in window)
                                if random.random() < p_checkout:
                                    ts_checkout = ts_cart + timedelta(minutes=random.randint(1, 8))

                                    if not is_incident_window(ts_checkout, platform):
                                        event_rows.append(
                                            (str(uuid.uuid4()), user_id, "checkout_start", ts_checkout, platform, '{"step":"shipping"}')
                                        )

                                        # purchase (only if checkout_start logged)
                                        if random.random() < p_purchase:
                                            ts_purchase = ts_checkout + timedelta(minutes=random.randint(1, 6))
                                            event_rows.append(
                                                (str(uuid.uuid4()), user_id, "purchase", ts_purchase, platform, '{"payment":"card"}')
                                            )

                                            total = round(random.uniform(20, 200), 2)
                                            order_rows.append((user_id, ts_purchase, "completed", total, "USD"))

            # Insert events
            execute_values(
                cur,
                """
                INSERT INTO app.events(event_id, user_id, event_name, event_ts, platform, properties)
                VALUES %s
                """,
                event_rows,
                page_size=10000,
            )

            # Insert orders and order_items
            if order_rows:
                execute_values(
                    cur,
                    """
                    INSERT INTO app.orders(user_id, order_ts, status, total_amount, currency)
                    VALUES %s
                    RETURNING order_id, total_amount
                    """,
                    order_rows,
                    page_size=5000,
                )
                orders_inserted = cur.fetchall()

                for order_id, total_amount in orders_inserted:
                    n_items = random.randint(1, 3)
                    remaining = float(total_amount)
                    for i in range(n_items):
                        sku = random.choice(SKUS)
                        qty = 1
                        unit = round(max(5.0, remaining / (n_items - i)), 2)
                        remaining -= unit
                        order_item_rows.append((order_id, sku, qty, unit))

                execute_values(
                    cur,
                    """
                    INSERT INTO app.order_items(order_id, sku, quantity, unit_price)
                    VALUES %s
                    """,
                    order_item_rows,
                    page_size=10000,
                )

        conn.commit()


if __name__ == "__main__":
    print("Resetting tables...")
    reset_all_data()

    print("Seeding users...")
    user_ids = seed_users(n_users=1000)
    print(f"Seeded users: {len(user_ids)}")

    print("Users passed to event seeding:", len(user_ids))
    print("Seeding events + orders (with incident)...")
    seed_events_and_orders(user_ids=user_ids, days=14)

    print("Done.")
