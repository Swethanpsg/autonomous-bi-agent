import sys
import os

# Add project root to Python path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pandas as pd
import streamlit as st

from agent.investigate import investigate_ios_checkout_drop
from agent.tools_db import run_sql_select

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]          # project root
INCIDENT_PATH = ROOT / "out" / "last_incident.json" # <— stable path

st.set_page_config(page_title="Autonomous BI Agent", layout="wide")

st.title("Autonomous BI Agent")
st.caption("Ask. Investigate. Explain. (Data + Systems-first)")

# ---------- Helpers ----------
def run_query(title: str, sql: str):
    res = run_sql_select(sql)
    if not res.ok:
        st.error(f"{title} failed: {res.error}")
        return None
    return pd.DataFrame(res.data)

def show_sql(sql: str):
    st.code(sql.strip(), language="sql")

# ---------- Sidebar ----------
mode = st.sidebar.radio(
    "Mode",
    ["Investigate Incident (Demo)", "Daily Brief (Metrics Pack)"]
)

st.sidebar.markdown("---")
st.sidebar.markdown("**DB:** Postgres via `DATABASE_URL` in `.env`")
st.sidebar.markdown("**Agent core:** Python tools + SQL + investigation templates")

# ---------- Mode: Investigate ----------
if mode == "Investigate Incident (Demo)":
    st.subheader("Incident Investigation: iOS checkout_start missing 15–17 UTC")

    colA, colB = st.columns([1, 1])

    with colA:
        if st.button("Run investigation", type="primary"):
            out = investigate_ios_checkout_drop()
            st.session_state["investigation"] = out

    inv = st.session_state.get("investigation")

    if inv:
        # Findings
        st.markdown("## Findings")
        for f in inv["findings"]:
            st.success(f)

        st.markdown("## Evidence (SQL + output)")
        for ev in inv["evidence"]:
            with st.expander(ev["title"], expanded=False):
                show_sql(ev["sql"])
                df = pd.DataFrame(ev["rows"])
                st.dataframe(df, use_container_width=True)

        # Visual chart (hourly checkout_start vs purchase)
        st.markdown("## Chart: iOS funnel signals by hour (UTC) — yesterday")

        q = """
        WITH base AS (
          SELECT
            date_trunc('hour', event_ts AT TIME ZONE 'utc') AS hr_utc,
            event_name,
            COUNT(*) AS cnt
          FROM app.events
          WHERE platform='ios'
            AND (event_ts AT TIME ZONE 'utc')::date = (now() AT TIME ZONE 'utc')::date - 1
            AND event_name IN ('checkout_start','purchase')
          GROUP BY 1,2
        )
        SELECT hr_utc,
               SUM(CASE WHEN event_name='checkout_start' THEN cnt ELSE 0 END) AS checkout_start,
               SUM(CASE WHEN event_name='purchase' THEN cnt ELSE 0 END) AS purchase
        FROM base
        GROUP BY 1
        ORDER BY 1;
        """
        df = run_query("chart query", q)
        if df is not None and not df.empty:
            df["hr_utc"] = pd.to_datetime(df["hr_utc"])
            df = df.set_index("hr_utc")
            st.line_chart(df[["checkout_start", "purchase"]], height=320)

        st.markdown("## Next checks")
        for n in inv["next_checks"]:
            st.info(n)

    else:
        st.info("Click **Run investigation** to generate the full report + evidence.")

# ---------- Mode: Daily Brief ----------
if mode == "Daily Brief (Metrics Pack)":
    st.subheader("Daily Brief (auto-generated metrics you’d normally check in dashboards)")

    # --- Top anomalies ---
    st.markdown("### 🚨 Top anomalies (yesterday, UTC)")

    q_top_anoms = """
    SELECT
      hr_utc,
      platform,
      checkout_start,
      ROUND(checkout_start_baseline::numeric, 2) AS baseline,
      checkout_start_pct_change,
      impact_score,
      severity_v2
    FROM analytics.anomalies_hourly_scored
    WHERE hr_utc::date = (now() AT TIME ZONE 'utc')::date - 1
      AND checkout_start_baseline IS NOT NULL
    ORDER BY impact_score DESC NULLS LAST
    """

    df_anoms = run_query("top anomalies", q_top_anoms)
    if df_anoms is not None and not df_anoms.empty:
        df_anoms = df_anoms.rename(columns={
            "checkout_start_pct_change": "pct_change",
            "severity_v2": "severity"
        })
        st.dataframe(df_anoms, use_container_width=True)
    else:
        st.info("No anomalies found for yesterday.")

    st.markdown("---")

    col1, col2, col3 = st.columns(3)

    # --- Queries ---
    q_revenue = """
    SELECT *
    FROM analytics.revenue_daily
    WHERE dt_utc >= (now() AT TIME ZONE 'utc')::date - 7
    ORDER BY dt_utc;
    """

    q_dau = """
    SELECT *
    FROM analytics.dau_daily
    WHERE dt_utc >= (now() AT TIME ZONE 'utc')::date - 7
    ORDER BY dt_utc;
    """

    q_funnel = """
    SELECT *
    FROM analytics.funnel_daily
    WHERE dt_utc = (now() AT TIME ZONE 'utc')::date - 1
    ORDER BY platform;
    """

    if st.button("Generate brief", type="primary"):
        st.session_state["brief_rev"] = run_query("revenue", q_revenue)
        st.session_state["brief_dau"] = run_query("dau", q_dau)
        st.session_state["brief_funnel"] = run_query("funnel", q_funnel)

    df_rev = st.session_state.get("brief_rev")
    df_dau = st.session_state.get("brief_dau")
    df_fun = st.session_state.get("brief_funnel")

    if df_rev is not None and not df_rev.empty:
        with col1:
            st.markdown("### Orders & Revenue (last 7 days)")
            st.dataframe(df_rev, use_container_width=True)
            tmp = df_rev.copy()
            tmp["dt_utc"] = pd.to_datetime(tmp["dt_utc"])
            tmp = tmp.set_index("dt_utc")
            st.line_chart(tmp[["orders", "revenue"]], height=240)

    if df_dau is not None and not df_dau.empty:
        with col2:
            st.markdown("### DAU (last 7 days)")
            st.dataframe(df_dau, use_container_width=True)
            tmp = df_dau.copy()
            tmp["dt_utc"] = pd.to_datetime(tmp["dt_utc"])
            tmp = tmp.set_index("dt_utc")
            st.line_chart(tmp[["dau"]], height=240)

    if df_fun is not None and not df_fun.empty:
        with col3:
            st.markdown("### Funnel (yesterday by platform)")
            st.dataframe(df_fun, use_container_width=True)

    st.markdown("---")
    st.markdown("### SQL (for credibility)")
    with st.expander("Top Anomalies SQL"):
        show_sql(q_top_anoms)
    with st.expander("Revenue SQL"):
        show_sql(q_revenue)
    with st.expander("DAU SQL"):
        show_sql(q_dau)
    with st.expander("Funnel SQL"):
        show_sql(q_funnel)

    if df_fun is None:
        st.info("Click **Generate brief**. This mimics what dashboards show — but auto-generated.")
