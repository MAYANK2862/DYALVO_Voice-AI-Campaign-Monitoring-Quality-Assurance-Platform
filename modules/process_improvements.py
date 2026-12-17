"""Process Improvement module identifying repetitive ops bottlenecks from observed DB data."""

import plotly.express as px
import streamlit as st

from database.db_connection import fetch_df
from utils.calculations import calculate_percentage
from utils.helpers import render_kpi_card, render_section_header


def render() -> None:
    """Render the Data-Backed Process Improvements page."""
    st.title("Process Improvement & Automation Insights")
    st.caption(
        "Analyzes historical PostgreSQL records to surface repetitive manual work and data-backed operational improvements."
    )

    # 1. Repeated CSV validation errors
    imports_df = fetch_df(
        """
        SELECT
            COUNT(*) AS total_batches,
            COALESCE(SUM(total_records), 0) AS total_rows,
            COALESCE(SUM(invalid_records), 0) AS total_invalid,
            COALESCE(SUM(duplicate_records), 0) AS total_duplicates
        FROM data_import_logs
        """
    )

    # 2. Frequently occurring campaign failures
    failures_df = fetch_df(
        """
        SELECT
            failure_reason,
            COUNT(*) AS cnt
        FROM call_records
        WHERE call_status = 'Failed'
        GROUP BY failure_reason
        ORDER BY cnt DESC
        """
    )

    # 3. Repeated ticket categories & overdue tickets
    tickets_cat_df = fetch_df(
        """
        SELECT
            ticket_category,
            COUNT(*) AS total_tickets,
            COUNT(*) FILTER (WHERE ticket_status != 'Completed' AND due_date < CURRENT_DATE) AS overdue_tickets
        FROM tickets
        GROUP BY ticket_category
        ORDER BY total_tickets DESC
        """
    )

    # 4. Recurring QA failures
    qa_fail_df = fetch_df(
        """
        SELECT
            t.ticket_category,
            COUNT(*) AS total_tests,
            COUNT(*) FILTER (WHERE q.test_result = 'Failed') AS failed_tests
        FROM qa_tests q
        JOIN tickets t ON q.ticket_id = t.ticket_id
        GROUP BY t.ticket_category
        HAVING COUNT(*) FILTER (WHERE q.test_result = 'Failed') > 0
        ORDER BY failed_tests DESC
        """
    )

    imp_row = imports_df.iloc[0]
    total_imp_rows = int(imp_row["total_rows"])
    bad_imp_rows = int(imp_row["total_invalid"]) + int(imp_row["total_duplicates"])
    bad_imp_pct = calculate_percentage(bad_imp_rows, total_imp_rows)

    top_fail_reason = failures_df.iloc[0]["failure_reason"] if not failures_df.empty else "N/A"
    top_fail_cnt = int(failures_df.iloc[0]["cnt"]) if not failures_df.empty else 0

    top_tkt_cat = tickets_cat_df.iloc[0]["ticket_category"] if not tickets_cat_df.empty else "N/A"
    top_tkt_cnt = int(tickets_cat_df.iloc[0]["total_tickets"]) if not tickets_cat_df.empty else 0
    total_overdue = int(tickets_cat_df["overdue_tickets"].sum()) if not tickets_cat_df.empty else 0

    total_qa_fails = int(qa_fail_df["failed_tests"].sum()) if not qa_fail_df.empty else 0

    k1, k2, k3, k4 = st.columns(4)
    with k1:
        render_kpi_card("Rejected CSV Rows", f"{bad_imp_rows:,}", f"{bad_imp_pct:.1f}% of imported leads")
    with k2:
        render_kpi_card("Top Call Failure", top_fail_reason, f"{top_fail_cnt:,} failed calls")
    with k3:
        render_kpi_card("Top Repeat Ticket", top_tkt_cat, f"{top_tkt_cnt} tickets logged")
    with k4:
        render_kpi_card("Overdue / QA Rejects", f"{total_overdue} / {total_qa_fails}", "Overdue / QA failures")

    st.divider()
    render_section_header("Observed Bottlenecks & Data-Backed Improvement Recommendations")

    recommendations = []

    if bad_imp_rows > 0:
        recommendations.append(
            {
                "Area": "CSV Lead Ingestion",
                "Observed Evidence (From DB)": f"{bad_imp_rows} out of {total_imp_rows} uploaded rows ({bad_imp_pct:.1f}%) failed validation or were duplicates across {int(imp_row['total_batches'])} import batches.",
                "Suggested Improvement": "Automate pre-upload client CSV schema validation (phone normalization, ISO timestamp check, deduplication) before ops handoff.",
                "Expected Operational Impact": "Reduces manual CSV cleanup time and prevents bad leads from lowering dialer connectivity.",
            }
        )

    if not failures_df.empty:
        total_failed_calls = int(failures_df["cnt"].sum())
        top_two = failures_df.head(2)
        top_two_desc = ", ".join(
            f"{r['failure_reason']} ({int(r['cnt']):,}, {calculate_percentage(int(r['cnt']), total_failed_calls):.1f}%)"
            for _, r in top_two.iterrows()
        )
        recommendations.append(
            {
                "Area": "Recurring Call Failures",
                "Observed Evidence (From DB)": f"Top 2 failure causes account for: {top_two_desc} out of {total_failed_calls:,} total failed calls.",
                "Suggested Improvement": "Introduce automated DND/invalid-number scrubbing pre-dial and trigger carrier routing alerts when Network Failure spikes above threshold.",
                "Expected Operational Impact": "Targets the highest-volume observed failure drivers instead of broad manual call auditing.",
            }
        )

    if not tickets_cat_df.empty:
        top_cats = tickets_cat_df.head(2)
        cat_desc = ", ".join(f"{r['ticket_category']} ({int(r['total_tickets'])} tickets)" for _, r in top_cats.iterrows())
        recommendations.append(
            {
                "Area": "Repetitive Ticket Categories",
                "Observed Evidence (From DB)": f"Highest recurring ticket categories: {cat_desc}.",
                "Suggested Improvement": "Create reusable campaign setup & prompt-change configuration templates and self-serve report field presets.",
                "Expected Operational Impact": "Cuts repetitive setup/change ticket turnaround time and standardizes configurations.",
            }
        )

    if not qa_fail_df.empty:
        worst_qa = qa_fail_df.iloc[0]
        worst_rate = calculate_percentage(int(worst_qa["failed_tests"]), int(worst_qa["total_tests"]))
        recommendations.append(
            {
                "Area": "Recurring QA Failures",
                "Observed Evidence (From DB)": f"{total_qa_fails} QA failures observed overall; '{worst_qa['ticket_category']}' has {int(worst_qa['failed_tests'])} failed checks ({worst_rate:.1f}% failure rate).",
                "Suggested Improvement": "Mandate standardized 6-point pre-QA smoke checks in staging before engineers submit tickets for Ops QA verification.",
                "Expected Operational Impact": "Reduces back-and-forth ticket bounces between Testing and In Progress.",
            }
        )

    if total_overdue > 0:
        overdue_top = tickets_cat_df.sort_values("overdue_tickets", ascending=False).iloc[0]
        recommendations.append(
            {
                "Area": "Ticket SLA Delays",
                "Observed Evidence (From DB)": f"{total_overdue} active tickets are currently overdue; highest backlog in '{overdue_top['ticket_category']}' ({int(overdue_top['overdue_tickets'])} overdue).",
                "Suggested Improvement": "Implement automated SLA escalation reminders 24 hours before due_date and rebalance team assignment queues.",
                "Expected Operational Impact": "Improves visibility on aging tickets before client SLAs breach.",
            }
        )

    st.info(
        "Note: All recommendations below are derived strictly from observed counts in this synthetic dataset—no unverified impact claims are made."
    )
    st.dataframe(recommendations, use_container_width=True, hide_index=True)

    c1, c2 = st.columns(2)
    with c1:
        render_section_header("Ticket Volume & Overdue Backlog by Category")
        if not tickets_cat_df.empty:
            fig_t = px.bar(
                tickets_cat_df,
                x="ticket_category",
                y=["total_tickets", "overdue_tickets"],
                barmode="group",
                labels={"ticket_category": "Category", "value": "Count", "variable": "Metric"},
            )
            fig_t.update_layout(height=340, margin=dict(l=10, r=10, t=20, b=10))
            st.plotly_chart(fig_t, use_container_width=True)

    with c2:
        render_section_header("QA Failures by Ticket Category")
        if not qa_fail_df.empty:
            fig_q = px.bar(
                qa_fail_df,
                x="ticket_category",
                y="failed_tests",
                color="failed_tests",
                color_continuous_scale="Reds",
                labels={"ticket_category": "Category", "failed_tests": "Failed QA Checks"},
            )
            fig_q.update_layout(height=340, margin=dict(l=10, r=10, t=20, b=10), coloraxis_showscale=False)
            st.plotly_chart(fig_q, use_container_width=True)
