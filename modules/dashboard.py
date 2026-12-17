"""Overview Dashboard module with dynamic PostgreSQL KPIs and Plotly visualizations."""

from datetime import date, timedelta
import httpx
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from api.webhook_server import generate_simulated_webhook_events
from config import CAMPAIGN_STATUSES, WEBHOOK_API_URL
from database.db_connection import fetch_df
from utils.calculations import (
    calculate_connectivity_rate,
    calculate_conversion_rate,
    format_duration,
)
from utils.helpers import render_kpi_card, render_section_header


def render() -> None:
    """Render the main Voice AI Operations Overview Dashboard."""
    st.title("Operations Overview Dashboard")
    st.caption(
        "Real-time operational visibility across Voice AI calling campaigns, connectivity, conversions, and open tickets."
    )

    if "last_webhook_events" in st.session_state:
        events = st.session_state.pop("last_webhook_events")
        st.success(f"Live Webhook API ingested {len(events)} new call record(s) into PostgreSQL!")
        with st.expander("View Last Ingested Webhook Payloads", expanded=False):
            st.json(events)

    with st.expander("Live Post-Call Webhook Simulator (FastAPI -> PostgreSQL)", expanded=False):
        st.caption(
            "Simulates completed Voice AI calls hitting POST /api/webhooks/call-completed and updating PostgreSQL live."
        )
        s1, s2, s3 = st.columns([1.0, 1.4, 1.0])
        with s1:
            sim_count = st.number_input("Calls to Simulate", min_value=1, max_value=25, value=5, step=1)
        with s2:
            sim_campaign = st.selectbox(
                "Target Campaign (optional)",
                options=["Auto (Random Active)"] + fetch_df("SELECT campaign_id FROM campaigns WHERE campaign_status = 'Active' ORDER BY campaign_id")["campaign_id"].tolist(),
            )
        with s3:
            st.write("")
            st.write("")
            trigger_sim = st.button("Send Live Call Webhooks", type="primary")

        if trigger_sim:
            target_cid = None if sim_campaign.startswith("Auto") else sim_campaign
            try:
                params_wh = {"count": int(sim_count)}
                if target_cid:
                    params_wh["campaign_id"] = target_cid
                resp = httpx.post(f"{WEBHOOK_API_URL}/api/webhooks/simulate-calls", params=params_wh, timeout=5.0)
                resp.raise_for_status()
                records = resp.json().get("records", [])
            except Exception:
                records = generate_simulated_webhook_events(count=int(sim_count), campaign_id=target_cid)
            st.session_state["last_webhook_events"] = records
            st.rerun()

    campaigns_meta = fetch_df(
        """
        SELECT campaign_id, campaign_name, campaign_status
        FROM campaigns
        ORDER BY campaign_id
        """
    )

    if campaigns_meta.empty:
        st.warning("No campaigns found in PostgreSQL. Seed the database to populate the dashboard.")
        return

    # --- Global Filters ---
    with st.container():
        f1, f2, f3 = st.columns([1.2, 1.4, 1.0])
        with f1:
            default_start = date.today() - timedelta(days=30)
            date_range = st.date_input(
                "Date Range",
                value=(default_start, date.today()),
                key="dash_date_range",
            )
        with f2:
            campaign_options = campaigns_meta["campaign_id"].tolist()
            selected_campaigns = st.multiselect(
                "Filter Campaigns",
                options=campaign_options,
                default=[],
                placeholder="All Campaigns",
                format_func=lambda cid: f"{cid} — {campaigns_meta.loc[campaigns_meta['campaign_id'] == cid, 'campaign_name'].values[0]}",
                key="dash_campaigns",
            )
        with f3:
            selected_statuses = st.multiselect(
                "Campaign Status",
                options=list(CAMPAIGN_STATUSES),
                default=[],
                placeholder="All Statuses",
                key="dash_statuses",
            )

    if isinstance(date_range, tuple) and len(date_range) == 2:
        start_dt, end_dt = date_range
    else:
        start_dt = end_dt = date_range if not isinstance(date_range, tuple) else date_range[0]

    # Build filtered campaign list
    filtered_meta = campaigns_meta.copy()
    if selected_campaigns:
        filtered_meta = filtered_meta[filtered_meta["campaign_id"].isin(selected_campaigns)]
    if selected_statuses:
        filtered_meta = filtered_meta[filtered_meta["campaign_status"].isin(selected_statuses)]

    target_cids = filtered_meta["campaign_id"].tolist()
    if not target_cids:
        st.info("No campaigns match the selected filters.")
        return

    params = {
        "start_date": start_dt,
        "end_date": end_dt,
        "cids": target_cids,
    }

    calls_agg = fetch_df(
        """
        SELECT
            COUNT(*) AS total_calls,
            COUNT(*) FILTER (WHERE call_status = 'Connected') AS connected_calls,
            COUNT(*) FILTER (WHERE call_status = 'Failed') AS failed_calls,
            COUNT(*) FILTER (WHERE conversion_status = TRUE) AS conversions,
            COALESCE(AVG(call_duration_sec) FILTER (WHERE call_status = 'Connected'), 0) AS avg_duration_sec
        FROM call_records
        WHERE call_timestamp::DATE BETWEEN :start_date AND :end_date
          AND campaign_id = ANY(:cids)
        """,
        params=params,
    )

    active_campaigns_df = fetch_df(
        """
        SELECT COUNT(*) AS cnt
        FROM campaigns
        WHERE campaign_status = 'Active'
          AND campaign_id = ANY(:cids)
        """,
        params={"cids": target_cids},
    )

    pending_tickets_df = fetch_df(
        """
        SELECT COUNT(*) AS cnt
        FROM tickets
        WHERE ticket_status != 'Completed'
          AND campaign_id = ANY(:cids)
        """,
        params={"cids": target_cids},
    )

    row = calls_agg.iloc[0]
    total_calls = int(row["total_calls"])
    connected_calls = int(row["connected_calls"])
    failed_calls = int(row["failed_calls"])
    conversions = int(row["conversions"])
    avg_duration = float(row["avg_duration_sec"])
    connectivity_rate = calculate_connectivity_rate(connected_calls, total_calls)
    conversion_rate = calculate_conversion_rate(conversions, connected_calls)
    active_campaigns = int(active_campaigns_df.iloc[0]["cnt"])
    pending_tickets = int(pending_tickets_df.iloc[0]["cnt"])

    # --- 8 KPI Cards ---
    r1c1, r1c2, r1c3, r1c4 = st.columns(4)
    with r1c1:
        render_kpi_card("Total Calls", f"{total_calls:,}", "Filtered period attempts")
    with r1c2:
        render_kpi_card("Connected Calls", f"{connected_calls:,}", "Customer answered")
    with r1c3:
        render_kpi_card("Failed Calls", f"{failed_calls:,}", "Unconnected / dropped")
    with r1c4:
        render_kpi_card("Connectivity Rate", f"{connectivity_rate:.2f}%", "Connected / Total Calls")

    r2c1, r2c2, r2c3, r2c4 = st.columns(4)
    with r2c1:
        render_kpi_card("Conversion Rate", f"{conversion_rate:.2f}%", f"{conversions:,} conversions")
    with r2c2:
        render_kpi_card("Avg Call Duration", format_duration(avg_duration), "Connected calls average")
    with r2c3:
        render_kpi_card("Active Campaigns", f"{active_campaigns}", "Currently live")
    with r2c4:
        render_kpi_card("Pending Tickets", f"{pending_tickets}", "Not yet Completed")

    st.divider()

    # --- Trend & Connected vs Failed Charts ---
    daily_df = fetch_df(
        """
        SELECT
            call_timestamp::DATE AS call_date,
            COUNT(*) AS total_calls,
            COUNT(*) FILTER (WHERE call_status = 'Connected') AS connected_calls,
            COUNT(*) FILTER (WHERE call_status = 'Failed') AS failed_calls,
            COUNT(*) FILTER (WHERE conversion_status = TRUE) AS conversions
        FROM call_records
        WHERE call_timestamp::DATE BETWEEN :start_date AND :end_date
          AND campaign_id = ANY(:cids)
        GROUP BY call_timestamp::DATE
        ORDER BY call_date
        """,
        params=params,
    )

    col_left, col_right = st.columns(2)
    with col_left:
        render_section_header("Daily Call Volume Trends")
        if daily_df.empty:
            st.info("No daily call data for the selected filters.")
        else:
            fig_trend = px.line(
                daily_df,
                x="call_date",
                y=["total_calls", "connected_calls", "failed_calls"],
                markers=True,
                labels={"call_date": "Date", "value": "Call Count", "variable": "Metric"},
                color_discrete_map={
                    "total_calls": "#2563eb",
                    "connected_calls": "#16a34a",
                    "failed_calls": "#dc2626",
                },
            )
            fig_trend.update_layout(height=340, margin=dict(l=10, r=10, t=20, b=10), legend_title_text="")
            st.plotly_chart(fig_trend, use_container_width=True)

    with col_right:
        render_section_header("Connected vs Failed Calls")
        if total_calls == 0:
            st.info("No calls available.")
        else:
            fig_cvf = go.Figure(
                data=[
                    go.Pie(
                        labels=["Connected", "Failed"],
                        values=[connected_calls, failed_calls],
                        hole=0.55,
                        marker=dict(colors=["#16a34a", "#dc2626"]),
                    )
                ]
            )
            fig_cvf.update_layout(height=340, margin=dict(l=10, r=10, t=20, b=10))
            st.plotly_chart(fig_cvf, use_container_width=True)

    # --- Campaign Performance Comparison & Conversion Chart ---
    camp_perf = fetch_df(
        """
        SELECT
            c.campaign_id,
            c.campaign_name,
            c.campaign_status,
            COUNT(cr.call_id) AS total_calls,
            COUNT(cr.call_id) FILTER (WHERE cr.call_status = 'Connected') AS connected_calls,
            COUNT(cr.call_id) FILTER (WHERE cr.call_status = 'Failed') AS failed_calls,
            COUNT(cr.call_id) FILTER (WHERE cr.conversion_status = TRUE) AS conversions
        FROM campaigns c
        LEFT JOIN call_records cr
            ON c.campaign_id = cr.campaign_id
           AND cr.call_timestamp::DATE BETWEEN :start_date AND :end_date
        WHERE c.campaign_id = ANY(:cids)
        GROUP BY c.campaign_id, c.campaign_name, c.campaign_status
        ORDER BY total_calls DESC
        """,
        params=params,
    )

    if not camp_perf.empty:
        camp_perf["connectivity_rate"] = camp_perf.apply(
            lambda r: calculate_connectivity_rate(r["connected_calls"], r["total_calls"]), axis=1
        )
        camp_perf["conversion_rate"] = camp_perf.apply(
            lambda r: calculate_conversion_rate(r["conversions"], r["connected_calls"]), axis=1
        )

    c3, c4 = st.columns(2)
    with c3:
        render_section_header("Campaign-wise Connectivity Performance")
        if camp_perf.empty:
            st.info("No campaign performance rows.")
        else:
            fig_camp = px.bar(
                camp_perf.sort_values("connectivity_rate", ascending=True),
                x="connectivity_rate",
                y="campaign_id",
                orientation="h",
                color="connectivity_rate",
                color_continuous_scale=["#dc2626", "#f59e0b", "#16a34a"],
                range_color=[40, 85],
                hover_data=["campaign_name", "total_calls", "connected_calls"],
                labels={"connectivity_rate": "Connectivity (%)", "campaign_id": "Campaign"},
            )
            fig_camp.add_vline(x=60, line_dash="dash", line_color="#dc2626", annotation_text="60% Threshold")
            fig_camp.update_layout(height=420, margin=dict(l=10, r=10, t=20, b=10), coloraxis_showscale=False)
            st.plotly_chart(fig_camp, use_container_width=True)

    with c4:
        render_section_header("Conversion Performance by Campaign")
        if camp_perf.empty:
            st.info("No conversion data.")
        else:
            fig_conv = px.bar(
                camp_perf.sort_values("conversion_rate", ascending=False).head(12),
                x="campaign_id",
                y="conversion_rate",
                color="conversion_rate",
                color_continuous_scale="Blues",
                hover_data=["campaign_name", "conversions", "connected_calls"],
                labels={"conversion_rate": "Conversion Rate (%)", "campaign_id": "Campaign"},
            )
            fig_conv.update_layout(height=420, margin=dict(l=10, r=10, t=20, b=10), coloraxis_showscale=False)
            st.plotly_chart(fig_conv, use_container_width=True)

    # --- Failure Reason Distribution & Campaign Status Overview ---
    c5, c6 = st.columns(2)
    with c5:
        render_section_header("Failure Reason Distribution")
        fail_df = fetch_df(
            """
            SELECT
                COALESCE(failure_reason, 'Unknown') AS failure_reason,
                COUNT(*) AS failure_count
            FROM call_records
            WHERE call_status = 'Failed'
              AND call_timestamp::DATE BETWEEN :start_date AND :end_date
              AND campaign_id = ANY(:cids)
            GROUP BY failure_reason
            ORDER BY failure_count DESC
            """,
            params=params,
        )
        if fail_df.empty:
            st.info("No failed calls recorded in the selected window.")
        else:
            fig_fail = px.bar(
                fail_df,
                x="failure_count",
                y="failure_reason",
                orientation="h",
                color="failure_count",
                color_continuous_scale="Reds",
                labels={"failure_count": "Failed Calls", "failure_reason": "Failure Category"},
            )
            fig_fail.update_layout(height=340, margin=dict(l=10, r=10, t=20, b=10), coloraxis_showscale=False)
            st.plotly_chart(fig_fail, use_container_width=True)

    with c6:
        render_section_header("Campaign Status Overview")
        status_df = fetch_df(
            """
            SELECT campaign_status, COUNT(*) AS campaign_count
            FROM campaigns
            WHERE campaign_id = ANY(:cids)
            GROUP BY campaign_status
            ORDER BY campaign_count DESC
            """,
            params={"cids": target_cids},
        )
        if status_df.empty:
            st.info("No campaign status records.")
        else:
            fig_status = px.pie(
                status_df,
                names="campaign_status",
                values="campaign_count",
                color="campaign_status",
                color_discrete_map={
                    "Active": "#16a34a",
                    "Paused": "#f59e0b",
                    "Completed": "#2563eb",
                    "Scheduled": "#64748b",
                },
            )
            fig_status.update_layout(height=340, margin=dict(l=10, r=10, t=20, b=10))
            st.plotly_chart(fig_status, use_container_width=True)
