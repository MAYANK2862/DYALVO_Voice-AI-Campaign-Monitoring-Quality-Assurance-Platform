"""Campaign Monitoring module for tracking campaign-level KPIs and underperformers."""

from datetime import date, timedelta
import pandas as pd
import plotly.express as px
import streamlit as st

from config import ALERT_THRESHOLDS, CAMPAIGN_STATUSES
from database.db_connection import fetch_df
from utils.calculations import (
    calculate_connectivity_rate,
    calculate_conversion_rate,
    calculate_failed_call_rate,
    classify_campaign_health,
    format_duration,
)
from utils.helpers import (
    df_to_csv_bytes,
    render_kpi_card,
    render_section_header,
    timestamped_filename,
)


def render() -> None:
    """Render the Campaign Monitoring page."""
    st.title("Campaign Monitoring")
    st.caption(
        "Track campaign-level call volume, connectivity, conversion efficiency, and identify underperforming campaigns."
    )

    # --- Filters ---
    f1, f2, f3 = st.columns([1.4, 1.2, 1.0])
    with f1:
        search_term = st.text_input(
            "Search Campaign (ID, Name, or Client)",
            placeholder="e.g. CMP-102 or FinVista",
            key="camp_search",
        ).strip().lower()
    with f2:
        date_range = st.date_input(
            "Call Date Window",
            value=(date.today() - timedelta(days=30), date.today()),
            key="camp_date_range",
        )
    with f3:
        status_filter = st.multiselect(
            "Campaign Status",
            options=list(CAMPAIGN_STATUSES),
            default=[],
            placeholder="All Statuses",
            key="camp_status_filter",
        )

    if isinstance(date_range, tuple) and len(date_range) == 2:
        start_dt, end_dt = date_range
    else:
        start_dt = end_dt = date_range if not isinstance(date_range, tuple) else date_range[0]

    df = fetch_df(
        """
        SELECT
            c.campaign_id,
            c.campaign_name,
            cl.client_name,
            c.campaign_type,
            c.start_date,
            c.end_date,
            c.target_calls,
            c.campaign_status,
            c.ai_agent_version,
            COUNT(cr.call_id) AS total_calls,
            COUNT(cr.call_id) FILTER (WHERE cr.call_status = 'Connected') AS connected_calls,
            COUNT(cr.call_id) FILTER (WHERE cr.call_status = 'Failed') AS failed_calls,
            COUNT(cr.call_id) FILTER (WHERE cr.conversion_status = TRUE) AS successful_conversions,
            COALESCE(AVG(cr.call_duration_sec) FILTER (WHERE cr.call_status = 'Connected'), 0) AS avg_duration_sec
        FROM campaigns c
        JOIN clients cl ON c.client_id = cl.client_id
        LEFT JOIN call_records cr
            ON c.campaign_id = cr.campaign_id
           AND cr.call_timestamp::DATE BETWEEN :start_date AND :end_date
        GROUP BY
            c.campaign_id, c.campaign_name, cl.client_name, c.campaign_type,
            c.start_date, c.end_date, c.target_calls, c.campaign_status, c.ai_agent_version
        ORDER BY c.campaign_id
        """,
        params={"start_date": start_dt, "end_date": end_dt},
    )

    if df.empty:
        st.warning("No campaigns available in the database.")
        return

    if status_filter:
        df = df[df["campaign_status"].isin(status_filter)]

    if search_term:
        mask = (
            df["campaign_id"].str.lower().str.contains(search_term, na=False)
            | df["campaign_name"].str.lower().str.contains(search_term, na=False)
            | df["client_name"].str.lower().str.contains(search_term, na=False)
        )
        df = df[mask]

    if df.empty:
        st.info("No campaigns matched your search/filter criteria.")
        return

    # Dynamic safe rate calculations
    df["connectivity_rate"] = df.apply(
        lambda r: calculate_connectivity_rate(r["connected_calls"], r["total_calls"]), axis=1
    )
    df["conversion_rate"] = df.apply(
        lambda r: calculate_conversion_rate(r["successful_conversions"], r["connected_calls"]), axis=1
    )
    df["failed_call_rate"] = df.apply(
        lambda r: calculate_failed_call_rate(r["failed_calls"], r["total_calls"]), axis=1
    )
    df["health_status"] = df.apply(
        lambda r: "No Calls"
        if r["total_calls"] == 0
        else classify_campaign_health(
            r["connectivity_rate"],
            r["failed_call_rate"],
            ALERT_THRESHOLDS.min_connectivity_rate,
            ALERT_THRESHOLDS.max_failed_call_rate,
        ),
        axis=1,
    )

    underperforming = df[df["health_status"].isin(["Critical", "Warning"]) & (df["total_calls"] > 0)]

    k1, k2, k3, k4 = st.columns(4)
    with k1:
        render_kpi_card("Matching Campaigns", f"{len(df)}", "Across selected filters")
    with k2:
        render_kpi_card("Total Filtered Calls", f"{int(df['total_calls'].sum()):,}", "Selected date window")
    with k3:
        avg_conn = calculate_connectivity_rate(int(df["connected_calls"].sum()), int(df["total_calls"].sum()))
        render_kpi_card("Overall Connectivity", f"{avg_conn:.2f}%", "Target >= 60.0%")
    with k4:
        render_kpi_card("Underperforming", f"{len(underperforming)}", "Warning or Critical health")

    # --- Underperforming Flag Panel ---
    if not underperforming.empty:
        render_section_header("Underperforming Campaigns Requiring Attention")
        st.dataframe(
            underperforming[
                [
                    "campaign_id",
                    "campaign_name",
                    "client_name",
                    "campaign_status",
                    "total_calls",
                    "connectivity_rate",
                    "failed_call_rate",
                    "conversion_rate",
                    "health_status",
                ]
            ].sort_values("connectivity_rate"),
            use_container_width=True,
            hide_index=True,
        )

    # --- Full Campaign Performance Table + Export ---
    render_section_header("All Campaigns Performance Summary")
    display_cols = [
        "campaign_id",
        "campaign_name",
        "client_name",
        "start_date",
        "end_date",
        "total_calls",
        "connected_calls",
        "failed_calls",
        "successful_conversions",
        "connectivity_rate",
        "conversion_rate",
        "failed_call_rate",
        "campaign_status",
        "health_status",
    ]
    st.dataframe(df[display_cols], use_container_width=True, hide_index=True)

    st.download_button(
        label="Download Campaign Report (CSV)",
        data=df_to_csv_bytes(df[display_cols]),
        file_name=timestamped_filename("campaign_performance_report"),
        mime="text/csv",
    )

    # --- Campaign Comparison Chart ---
    render_section_header("Campaign Performance Comparison")
    active_rows = df[df["total_calls"] > 0]
    if not active_rows.empty:
        fig = px.scatter(
            active_rows,
            x="connectivity_rate",
            y="conversion_rate",
            size="total_calls",
            color="health_status",
            hover_name="campaign_name",
            hover_data=["campaign_id", "client_name", "failed_call_rate"],
            color_discrete_map={"Healthy": "#16a34a", "Warning": "#f59e0b", "Critical": "#dc2626"},
            labels={
                "connectivity_rate": "Connectivity Rate (%)",
                "conversion_rate": "Conversion Rate (%)",
            },
        )
        fig.add_vline(x=ALERT_THRESHOLDS.min_connectivity_rate, line_dash="dash", line_color="#dc2626")
        fig.update_layout(height=380, margin=dict(l=10, r=10, t=20, b=10))
        st.plotly_chart(fig, use_container_width=True)

    # --- Campaign-Level Drilldown ---
    render_section_header("Campaign Detail Inspector")
    selected_cid = st.selectbox(
        "Select a Campaign to Inspect",
        options=df["campaign_id"].tolist(),
        format_func=lambda cid: f"{cid} — {df.loc[df['campaign_id'] == cid, 'campaign_name'].values[0]}",
    )

    detail_row = df[df["campaign_id"] == selected_cid].iloc[0]
    d1, d2, d3, d4 = st.columns(4)
    d1.metric("Client", detail_row["client_name"])
    d2.metric("AI Agent Version", detail_row["ai_agent_version"])
    d3.metric("Avg Connected Duration", format_duration(float(detail_row["avg_duration_sec"])))
    d4.metric("Target Calls", f"{int(detail_row['target_calls']):,}")

    camp_daily = fetch_df(
        """
        SELECT
            call_timestamp::DATE AS call_date,
            COUNT(*) AS total_calls,
            COUNT(*) FILTER (WHERE call_status = 'Connected') AS connected_calls,
            COUNT(*) FILTER (WHERE call_status = 'Failed') AS failed_calls,
            COUNT(*) FILTER (WHERE conversion_status = TRUE) AS conversions
        FROM call_records
        WHERE campaign_id = :cid
          AND call_timestamp::DATE BETWEEN :start_date AND :end_date
        GROUP BY call_timestamp::DATE
        ORDER BY call_date
        """,
        params={"cid": selected_cid, "start_date": start_dt, "end_date": end_dt},
    )

    if not camp_daily.empty:
        fig_d = px.bar(
            camp_daily,
            x="call_date",
            y=["connected_calls", "failed_calls"],
            barmode="stack",
            color_discrete_map={"connected_calls": "#16a34a", "failed_calls": "#dc2626"},
            labels={"call_date": "Date", "value": "Calls", "variable": "Outcome"},
        )
        fig_d.update_layout(height=300, margin=dict(l=10, r=10, t=20, b=10))
        st.plotly_chart(fig_d, use_container_width=True)
    else:
        st.info("No call records logged for this campaign in the selected date window.")
