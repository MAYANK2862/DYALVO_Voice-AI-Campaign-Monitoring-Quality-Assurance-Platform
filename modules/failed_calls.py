"""Failed Call Analysis module for investigating call drops, agent errors, and trends."""

from datetime import date, timedelta
import plotly.express as px
import streamlit as st

from config import FAILURE_CATEGORIES
from database.db_connection import fetch_df
from utils.calculations import calculate_failed_call_rate, calculate_percentage
from utils.helpers import (
    df_to_csv_bytes,
    render_call_audio_and_transcript,
    render_kpi_card,
    render_section_header,
    timestamped_filename,
)


def render() -> None:
    """Render the Failed Call Analysis page."""
    st.title("Failed Call Analysis")
    st.caption(
        "Investigate failed calls across categories, identify root-cause trends, and inspect individual call logs."
    )

    campaigns_df = fetch_df("SELECT campaign_id, campaign_name FROM campaigns ORDER BY campaign_id")
    if campaigns_df.empty:
        st.warning("No campaigns found in database.")
        return

    # --- Filters ---
    f1, f2, f3 = st.columns([1.1, 1.3, 1.2])
    with f1:
        date_range = st.date_input(
            "Failure Date Window",
            value=(date.today() - timedelta(days=30), date.today()),
            key="fail_date_range",
        )
    with f2:
        selected_cids = st.multiselect(
            "Filter Campaigns",
            options=campaigns_df["campaign_id"].tolist(),
            default=[],
            placeholder="All Campaigns",
            key="fail_campaigns",
        )
    with f3:
        selected_reasons = st.multiselect(
            "Failure Categories",
            options=list(FAILURE_CATEGORIES),
            default=[],
            placeholder="All Failure Categories",
            key="fail_reasons",
        )

    if isinstance(date_range, tuple) and len(date_range) == 2:
        start_dt, end_dt = date_range
    else:
        start_dt = end_dt = date_range if not isinstance(date_range, tuple) else date_range[0]

    target_cids = selected_cids if selected_cids else campaigns_df["campaign_id"].tolist()
    target_reasons = selected_reasons if selected_reasons else list(FAILURE_CATEGORIES)

    base_params = {
        "start_date": start_dt,
        "end_date": end_dt,
        "cids": target_cids,
        "reasons": target_reasons,
    }

    summary_df = fetch_df(
        """
        SELECT
            COUNT(*) AS total_attempts,
            COUNT(*) FILTER (WHERE call_status = 'Failed') AS total_failed_all,
            COUNT(*) FILTER (
                WHERE call_status = 'Failed' AND failure_reason = ANY(:reasons)
            ) AS filtered_failed
        FROM call_records
        WHERE call_timestamp::DATE BETWEEN :start_date AND :end_date
          AND campaign_id = ANY(:cids)
        """,
        params=base_params,
    )

    srow = summary_df.iloc[0]
    total_attempts = int(srow["total_attempts"])
    total_failed_all = int(srow["total_failed_all"])
    filtered_failed = int(srow["filtered_failed"])
    failed_pct = calculate_failed_call_rate(filtered_failed, total_attempts)

    reason_df = fetch_df(
        """
        SELECT
            failure_reason,
            COUNT(*) AS failure_count
        FROM call_records
        WHERE call_status = 'Failed'
          AND call_timestamp::DATE BETWEEN :start_date AND :end_date
          AND campaign_id = ANY(:cids)
          AND failure_reason = ANY(:reasons)
        GROUP BY failure_reason
        ORDER BY failure_count DESC
        """,
        params=base_params,
    )

    top_reason = reason_df.iloc[0]["failure_reason"] if not reason_df.empty else "N/A"
    top_reason_cnt = int(reason_df.iloc[0]["failure_count"]) if not reason_df.empty else 0

    k1, k2, k3, k4 = st.columns(4)
    with k1:
        render_kpi_card("Total Failed Calls", f"{filtered_failed:,}", f"Out of {total_attempts:,} attempts")
    with k2:
        render_kpi_card("Failure Percentage", f"{failed_pct:.2f}%", f"All failures: {total_failed_all:,}")
    with k3:
        render_kpi_card("Top Failure Reason", top_reason, f"{top_reason_cnt:,} occurrences")
    with k4:
        top_share = calculate_percentage(top_reason_cnt, filtered_failed)
        render_kpi_card("Top Reason Share", f"{top_share:.1f}%", "Of filtered failures")

    st.divider()

    # --- Charts: Category Distribution & Campaign-wise Failures ---
    c1, c2 = st.columns(2)
    with c1:
        render_section_header("Failure Category Distribution")
        if reason_df.empty:
            st.info("No failed calls match the selected filters.")
        else:
            reason_df["share_pct"] = reason_df["failure_count"].apply(
                lambda x: calculate_percentage(x, filtered_failed)
            )
            fig_cat = px.bar(
                reason_df,
                x="failure_count",
                y="failure_reason",
                orientation="h",
                text="share_pct",
                color="failure_count",
                color_continuous_scale="Reds",
                labels={"failure_count": "Failed Calls", "failure_reason": "Category"},
            )
            fig_cat.update_traces(texttemplate="%{text:.1f}%", textposition="outside")
            fig_cat.update_layout(height=360, margin=dict(l=10, r=30, t=20, b=10), coloraxis_showscale=False)
            st.plotly_chart(fig_cat, use_container_width=True)

    with c2:
        render_section_header("Campaign-wise Failed Calls")
        camp_fail = fetch_df(
            """
            SELECT
                c.campaign_id,
                c.campaign_name,
                COUNT(cr.call_id) AS total_calls,
                COUNT(cr.call_id) FILTER (
                    WHERE cr.call_status = 'Failed' AND cr.failure_reason = ANY(:reasons)
                ) AS failed_calls
            FROM campaigns c
            JOIN call_records cr ON c.campaign_id = cr.campaign_id
            WHERE cr.call_timestamp::DATE BETWEEN :start_date AND :end_date
              AND c.campaign_id = ANY(:cids)
            GROUP BY c.campaign_id, c.campaign_name
            HAVING COUNT(cr.call_id) FILTER (
                WHERE cr.call_status = 'Failed' AND cr.failure_reason = ANY(:reasons)
            ) > 0
            ORDER BY failed_calls DESC
            """,
            params=base_params,
        )
        if camp_fail.empty:
            st.info("No campaign failures found.")
        else:
            camp_fail["failure_rate_pct"] = camp_fail.apply(
                lambda r: calculate_failed_call_rate(r["failed_calls"], r["total_calls"]), axis=1
            )
            fig_cf = px.bar(
                camp_fail.head(12),
                x="campaign_id",
                y="failed_calls",
                color="failure_rate_pct",
                color_continuous_scale="OrRd",
                hover_data=["campaign_name", "total_calls", "failure_rate_pct"],
                labels={"campaign_id": "Campaign", "failed_calls": "Failed Calls", "failure_rate_pct": "Fail %"},
            )
            fig_cf.update_layout(height=360, margin=dict(l=10, r=10, t=20, b=10))
            st.plotly_chart(fig_cf, use_container_width=True)

    # --- Daily Failure Trends ---
    render_section_header("Daily Failure Trends by Category")
    daily_fail = fetch_df(
        """
        SELECT
            call_timestamp::DATE AS call_date,
            failure_reason,
            COUNT(*) AS failed_calls
        FROM call_records
        WHERE call_status = 'Failed'
          AND call_timestamp::DATE BETWEEN :start_date AND :end_date
          AND campaign_id = ANY(:cids)
          AND failure_reason = ANY(:reasons)
        GROUP BY call_timestamp::DATE, failure_reason
        ORDER BY call_date
        """,
        params=base_params,
    )
    if not daily_fail.empty:
        fig_df = px.area(
            daily_fail,
            x="call_date",
            y="failed_calls",
            color="failure_reason",
            labels={"call_date": "Date", "failed_calls": "Failed Calls", "failure_reason": "Category"},
        )
        fig_df.update_layout(height=340, margin=dict(l=10, r=10, t=20, b=10))
        st.plotly_chart(fig_df, use_container_width=True)

    # --- Operational Failure Analysis Summary & Individual Record Inspector ---
    if not camp_fail.empty:
        render_section_header("Failure Root-Cause Report (Campaign Breakdown)")
        st.dataframe(camp_fail, use_container_width=True, hide_index=True)
        st.download_button(
            label="Download Failure Analysis Report (CSV)",
            data=df_to_csv_bytes(camp_fail),
            file_name=timestamped_filename("failure_analysis_report"),
            mime="text/csv",
        )

    render_section_header("Inspect Individual Failed Call Records")
    records_df = fetch_df(
        """
        SELECT
            cr.call_id,
            cr.campaign_id,
            c.campaign_name,
            cr.customer_name,
            cr.customer_phone,
            cr.call_timestamp,
            cr.call_duration_sec,
            cr.call_status,
            cr.failure_reason,
            cr.conversion_status,
            cr.ai_confidence_score,
            cr.recording_url,
            cr.transcript
        FROM call_records cr
        JOIN campaigns c ON cr.campaign_id = c.campaign_id
        WHERE cr.call_status = 'Failed'
          AND cr.call_timestamp::DATE BETWEEN :start_date AND :end_date
          AND cr.campaign_id = ANY(:cids)
          AND cr.failure_reason = ANY(:reasons)
        ORDER BY cr.call_timestamp DESC
        LIMIT 250
        """,
        params=base_params,
    )
    st.caption(f"Showing up to 250 most recent failed call records ({len(records_df)} shown).")
    table_cols = [
        "call_id",
        "campaign_id",
        "campaign_name",
        "customer_name",
        "customer_phone",
        "call_timestamp",
        "call_duration_sec",
        "failure_reason",
        "ai_confidence_score",
    ]
    st.dataframe(records_df[table_cols], use_container_width=True, hide_index=True)

    if not records_df.empty:
        render_section_header("Call Recording & Transcript Inspector")
        selected_call_id = st.selectbox(
            "Select a Failed Call to Listen & Read Transcript",
            options=records_df["call_id"].tolist(),
            format_func=lambda cid: (
                f"{cid} | {records_df.loc[records_df['call_id'] == cid, 'campaign_id'].values[0]} | "
                f"{records_df.loc[records_df['call_id'] == cid, 'failure_reason'].values[0]}"
            ),
            key="failed_call_inspector_select",
        )
        call_row = records_df[records_df["call_id"] == selected_call_id].iloc[0].to_dict()
        render_call_audio_and_transcript(call_row)
