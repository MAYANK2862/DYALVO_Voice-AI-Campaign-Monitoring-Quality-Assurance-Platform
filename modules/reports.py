"""Operational Reporting module with CSV downloads and Google Sheets export prep."""

import pandas as pd
import streamlit as st

from database.db_connection import fetch_df
from utils.helpers import (
    df_to_csv_bytes,
    df_to_tsv_string,
    render_section_header,
    timestamped_filename,
)


REPORT_QUERIES = {
    "Daily Campaign Performance Report": {
        "file_prefix": "daily_campaign_performance",
        "sql": """
            SELECT
                cr.call_timestamp::DATE AS call_date,
                c.campaign_id,
                c.campaign_name,
                COUNT(cr.call_id) AS total_calls,
                COUNT(cr.call_id) FILTER (WHERE cr.call_status = 'Connected') AS connected_calls,
                COUNT(cr.call_id) FILTER (WHERE cr.call_status = 'Failed') AS failed_calls,
                COUNT(cr.call_id) FILTER (WHERE cr.conversion_status = TRUE) AS conversions,
                ROUND(COUNT(cr.call_id) FILTER (WHERE cr.call_status = 'Connected')::NUMERIC / NULLIF(COUNT(cr.call_id), 0) * 100, 2) AS connectivity_rate_pct,
                ROUND(COALESCE(COUNT(cr.call_id) FILTER (WHERE cr.conversion_status = TRUE)::NUMERIC / NULLIF(COUNT(cr.call_id) FILTER (WHERE cr.call_status = 'Connected'), 0) * 100, 0), 2) AS conversion_rate_pct
            FROM call_records cr
            JOIN campaigns c ON cr.campaign_id = c.campaign_id
            GROUP BY cr.call_timestamp::DATE, c.campaign_id, c.campaign_name
            ORDER BY call_date DESC, c.campaign_id
        """,
    },
    "Weekly Performance Report": {
        "file_prefix": "weekly_performance_report",
        "sql": """
            SELECT
                DATE_TRUNC('week', cr.call_timestamp)::DATE AS week_start,
                COUNT(*) AS total_calls,
                COUNT(*) FILTER (WHERE cr.call_status = 'Connected') AS connected_calls,
                COUNT(*) FILTER (WHERE cr.call_status = 'Failed') AS failed_calls,
                COUNT(*) FILTER (WHERE cr.conversion_status = TRUE) AS conversions,
                ROUND(COUNT(*) FILTER (WHERE cr.call_status = 'Connected')::NUMERIC / NULLIF(COUNT(*), 0) * 100, 2) AS connectivity_rate_pct,
                ROUND(COALESCE(COUNT(*) FILTER (WHERE cr.conversion_status = TRUE)::NUMERIC / NULLIF(COUNT(*) FILTER (WHERE cr.call_status = 'Connected'), 0) * 100, 0), 2) AS conversion_rate_pct,
                ROUND(COALESCE(AVG(cr.call_duration_sec) FILTER (WHERE cr.call_status = 'Connected'), 0), 1) AS avg_connected_duration_sec
            FROM call_records cr
            GROUP BY DATE_TRUNC('week', cr.call_timestamp)::DATE
            ORDER BY week_start DESC
        """,
    },
    "Failed Call Analysis Report": {
        "file_prefix": "failed_call_analysis_report",
        "sql": """
            SELECT
                c.campaign_id,
                c.campaign_name,
                cr.failure_reason,
                COUNT(*) AS failed_calls,
                ROUND(AVG(cr.ai_confidence_score), 2) AS avg_ai_confidence
            FROM call_records cr
            JOIN campaigns c ON cr.campaign_id = c.campaign_id
            WHERE cr.call_status = 'Failed'
            GROUP BY c.campaign_id, c.campaign_name, cr.failure_reason
            ORDER BY failed_calls DESC
        """,
    },
    "Ticket Status Report": {
        "file_prefix": "ticket_status_report",
        "sql": """
            SELECT
                t.ticket_id,
                t.ticket_title,
                t.ticket_category,
                t.campaign_id,
                c.campaign_name,
                t.priority,
                t.assigned_team,
                t.created_date,
                t.due_date,
                t.ticket_status,
                CASE WHEN t.ticket_status != 'Completed' AND t.due_date < CURRENT_DATE THEN 'Yes' ELSE 'No' END AS overdue
            FROM tickets t
            JOIN campaigns c ON t.campaign_id = c.campaign_id
            ORDER BY t.created_date DESC, t.ticket_id
        """,
    },
    "QA Testing Report": {
        "file_prefix": "qa_testing_report",
        "sql": """
            SELECT
                q.test_id,
                q.ticket_id,
                t.ticket_category,
                q.campaign_id,
                q.test_date,
                q.call_connection_status,
                q.ai_agent_response_status,
                q.correct_campaign_used,
                q.data_accuracy_status,
                q.results_stored_correctly,
                q.call_flow_status,
                q.test_result,
                q.tester_name,
                q.tester_comments
            FROM qa_tests q
            JOIN tickets t ON q.ticket_id = t.ticket_id
            ORDER BY q.test_date DESC
        """,
    },
    "Client-wise Performance Report": {
        "file_prefix": "client_performance_report",
        "sql": """
            SELECT
                cl.client_id,
                cl.client_name,
                cl.industry,
                cl.account_manager,
                cl.tier,
                COUNT(DISTINCT c.campaign_id) AS campaigns_count,
                COUNT(cr.call_id) AS total_calls,
                COUNT(cr.call_id) FILTER (WHERE cr.call_status = 'Connected') AS connected_calls,
                COUNT(cr.call_id) FILTER (WHERE cr.call_status = 'Failed') AS failed_calls,
                COUNT(cr.call_id) FILTER (WHERE cr.conversion_status = TRUE) AS conversions,
                ROUND(COALESCE(COUNT(cr.call_id) FILTER (WHERE cr.call_status = 'Connected')::NUMERIC / NULLIF(COUNT(cr.call_id), 0) * 100, 0), 2) AS connectivity_rate_pct,
                ROUND(COALESCE(COUNT(cr.call_id) FILTER (WHERE cr.conversion_status = TRUE)::NUMERIC / NULLIF(COUNT(cr.call_id) FILTER (WHERE cr.call_status = 'Connected'), 0) * 100, 0), 2) AS conversion_rate_pct
            FROM clients cl
            LEFT JOIN campaigns c ON cl.client_id = c.client_id
            LEFT JOIN call_records cr ON c.campaign_id = cr.campaign_id
            GROUP BY cl.client_id, cl.client_name, cl.industry, cl.account_manager, cl.tier
            ORDER BY total_calls DESC
        """,
    },
}


def render() -> None:
    """Render the Operational Reporting & Export page."""
    st.title("Operational Reports & Google Sheets Export")
    st.caption(
        "Generate ready-to-share daily, weekly, failure, ticket, QA, and client reports in CSV or Google Sheets format."
    )

    selected_report = st.selectbox("Select Report Type", list(REPORT_QUERIES.keys()))
    cfg = REPORT_QUERIES[selected_report]
    df = fetch_df(cfg["sql"])

    render_section_header(f"{selected_report} ({len(df)} rows)")
    st.dataframe(df, use_container_width=True, hide_index=True)

    c1, c2 = st.columns(2)
    with c1:
        st.download_button(
            label="Download Report as CSV",
            data=df_to_csv_bytes(df),
            file_name=timestamped_filename(cfg["file_prefix"], "csv"),
            mime="text/csv",
            type="primary",
        )
    with c2:
        st.download_button(
            label="Download Google Sheets TSV Import File",
            data=df_to_tsv_string(df).encode("utf-8"),
            file_name=timestamped_filename(cfg["file_prefix"], "tsv"),
            mime="text/tab-separated-values",
        )

    with st.expander("Export Summary Directly for Google Sheets (Copy-Paste / Service Account)"):
        st.markdown(
            """
            1. **Instant Copy-Paste:** Copy the tab-separated summary below and paste straight into Google Sheets (`Ctrl+V`) — columns auto-align cleanly.
            2. **Automated Sync (`gspread`):** To push directly via API, mount a Google Service Account JSON key (`GOOGLE_APPLICATION_CREDENTIALS`) and share your target Google Sheet with the service account email.
            """
        )
        tsv_preview = df_to_tsv_string(df.head(50))
        st.text_area("Tab-Separated Preview (Top 50 Rows for Google Sheets)", value=tsv_preview, height=180)
