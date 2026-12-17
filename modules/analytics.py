"""SQL Analytics module executing and explaining 15 practical PostgreSQL queries."""

import streamlit as st

from database.db_connection import fetch_df
from utils.helpers import df_to_csv_bytes, render_section_header, timestamped_filename


SQL_CATALOG = [
    {
        "title": "1. Total Calls per Campaign",
        "why": "Measures dialer execution against target_calls so Ops can spot pacing gaps early.",
        "sql": """
SELECT
    c.campaign_id,
    c.campaign_name,
    cl.client_name,
    c.target_calls,
    COUNT(cr.call_id) AS total_calls,
    ROUND(COUNT(cr.call_id)::NUMERIC / NULLIF(c.target_calls, 0) * 100, 2) AS target_attainment_pct
FROM campaigns c
JOIN clients cl ON c.client_id = cl.client_id
LEFT JOIN call_records cr ON c.campaign_id = cr.campaign_id
GROUP BY c.campaign_id, c.campaign_name, cl.client_name, c.target_calls
ORDER BY total_calls DESC;
""",
    },
    {
        "title": "2. Daily Calling Volume",
        "why": "Tracks daily operational throughput, answered calls, and conversion trends.",
        "sql": """
SELECT
    call_timestamp::DATE AS call_date,
    COUNT(*) AS total_calls,
    COUNT(*) FILTER (WHERE call_status = 'Connected') AS connected_calls,
    COUNT(*) FILTER (WHERE call_status = 'Failed') AS failed_calls,
    COUNT(*) FILTER (WHERE conversion_status = TRUE) AS conversions
FROM call_records
GROUP BY call_timestamp::DATE
ORDER BY call_date DESC;
""",
    },
    {
        "title": "3. Campaign Connectivity Rate",
        "why": "Evaluates pickup efficiency per campaign using Connected / Total Calls * 100.",
        "sql": """
SELECT
    c.campaign_id,
    c.campaign_name,
    COUNT(cr.call_id) AS total_calls,
    COUNT(cr.call_id) FILTER (WHERE cr.call_status = 'Connected') AS connected_calls,
    ROUND(
        COALESCE(
            COUNT(cr.call_id) FILTER (WHERE cr.call_status = 'Connected')::NUMERIC
            / NULLIF(COUNT(cr.call_id), 0) * 100,
            0
        ),
        2
    ) AS connectivity_rate_pct
FROM campaigns c
LEFT JOIN call_records cr ON c.campaign_id = cr.campaign_id
GROUP BY c.campaign_id, c.campaign_name
ORDER BY connectivity_rate_pct DESC;
""",
    },
    {
        "title": "4. Campaign Conversion Rate",
        "why": "Measures AI agent sales effectiveness among connected customers.",
        "sql": """
SELECT
    c.campaign_id,
    c.campaign_name,
    COUNT(cr.call_id) FILTER (WHERE cr.call_status = 'Connected') AS connected_calls,
    COUNT(cr.call_id) FILTER (WHERE cr.conversion_status = TRUE) AS conversions,
    ROUND(
        COALESCE(
            COUNT(cr.call_id) FILTER (WHERE cr.conversion_status = TRUE)::NUMERIC
            / NULLIF(COUNT(cr.call_id) FILTER (WHERE cr.call_status = 'Connected'), 0) * 100,
            0
        ),
        2
    ) AS conversion_rate_pct
FROM campaigns c
LEFT JOIN call_records cr ON c.campaign_id = cr.campaign_id
GROUP BY c.campaign_id, c.campaign_name
ORDER BY conversion_rate_pct DESC;
""",
    },
    {
        "title": "5. Failed Call Percentage",
        "why": "Quantifies dialer and telephony failure load across campaigns.",
        "sql": """
SELECT
    c.campaign_id,
    c.campaign_name,
    COUNT(cr.call_id) AS total_calls,
    COUNT(cr.call_id) FILTER (WHERE cr.call_status = 'Failed') AS failed_calls,
    ROUND(
        COALESCE(
            COUNT(cr.call_id) FILTER (WHERE cr.call_status = 'Failed')::NUMERIC
            / NULLIF(COUNT(cr.call_id), 0) * 100,
            0
        ),
        2
    ) AS failed_call_pct
FROM campaigns c
LEFT JOIN call_records cr ON c.campaign_id = cr.campaign_id
GROUP BY c.campaign_id, c.campaign_name
ORDER BY failed_call_pct DESC;
""",
    },
    {
        "title": "6. Top Five Failure Reasons",
        "why": "Highlights the highest-impact failure categories to prioritize technical fixes.",
        "sql": """
WITH failed_totals AS (
    SELECT COUNT(*) AS all_failed
    FROM call_records
    WHERE call_status = 'Failed'
)
SELECT
    cr.failure_reason,
    COUNT(*) AS failure_count,
    ROUND(COUNT(*)::NUMERIC / NULLIF(ft.all_failed, 0) * 100, 2) AS share_of_failures_pct
FROM call_records cr
CROSS JOIN failed_totals ft
WHERE cr.call_status = 'Failed'
GROUP BY cr.failure_reason, ft.all_failed
ORDER BY failure_count DESC
LIMIT 5;
""",
    },
    {
        "title": "7. Campaigns with Poor Connectivity (< 60%)",
        "why": "Flags underperforming campaigns breaching the 60% connectivity threshold.",
        "sql": """
WITH campaign_conn AS (
    SELECT
        c.campaign_id,
        c.campaign_name,
        cl.client_name,
        c.campaign_status,
        COUNT(cr.call_id) AS total_calls,
        COUNT(cr.call_id) FILTER (WHERE cr.call_status = 'Connected') AS connected_calls,
        ROUND(
            COALESCE(
                COUNT(cr.call_id) FILTER (WHERE cr.call_status = 'Connected')::NUMERIC
                / NULLIF(COUNT(cr.call_id), 0) * 100,
                0
            ),
            2
        ) AS connectivity_rate_pct
    FROM campaigns c
    JOIN clients cl ON c.client_id = cl.client_id
    LEFT JOIN call_records cr ON c.campaign_id = cr.campaign_id
    GROUP BY c.campaign_id, c.campaign_name, cl.client_name, c.campaign_status
)
SELECT *
FROM campaign_conn
WHERE total_calls > 0 AND connectivity_rate_pct < 60.0
ORDER BY connectivity_rate_pct ASC;
""",
    },
    {
        "title": "8. Average Call Duration",
        "why": "Checks engagement depth on connected calls across campaigns.",
        "sql": """
SELECT
    c.campaign_id,
    c.campaign_name,
    COUNT(cr.call_id) FILTER (WHERE cr.call_status = 'Connected') AS connected_calls,
    ROUND(COALESCE(AVG(cr.call_duration_sec) FILTER (WHERE cr.call_status = 'Connected'), 0), 1) AS avg_connected_duration_sec,
    MAX(cr.call_duration_sec) FILTER (WHERE cr.call_status = 'Connected') AS max_duration_sec
FROM campaigns c
LEFT JOIN call_records cr ON c.campaign_id = cr.campaign_id
GROUP BY c.campaign_id, c.campaign_name
ORDER BY avg_connected_duration_sec DESC;
""",
    },
    {
        "title": "9. Daily Performance Comparison (LAG Window Function)",
        "why": "Compares day-over-day volume and connectivity changes using PostgreSQL LAG().",
        "sql": """
WITH daily_stats AS (
    SELECT
        call_timestamp::DATE AS call_date,
        COUNT(*) AS total_calls,
        ROUND(
            COUNT(*) FILTER (WHERE call_status = 'Connected')::NUMERIC
            / NULLIF(COUNT(*), 0) * 100,
            2
        ) AS connectivity_rate_pct
    FROM call_records
    GROUP BY call_timestamp::DATE
)
SELECT
    call_date,
    total_calls,
    LAG(total_calls) OVER (ORDER BY call_date) AS prev_day_calls,
    total_calls - COALESCE(LAG(total_calls) OVER (ORDER BY call_date), total_calls) AS call_volume_delta,
    connectivity_rate_pct,
    ROUND(
        connectivity_rate_pct - COALESCE(LAG(connectivity_rate_pct) OVER (ORDER BY call_date), connectivity_rate_pct),
        2
    ) AS connectivity_delta_pct
FROM daily_stats
ORDER BY call_date DESC;
""",
    },
    {
        "title": "10. Tickets Pending Beyond Due Date",
        "why": "Surfaces SLA-overdue operational tickets needing immediate team follow-up.",
        "sql": """
SELECT
    t.ticket_id,
    t.ticket_title,
    t.ticket_category,
    t.campaign_id,
    c.campaign_name,
    t.priority,
    t.assigned_team,
    t.due_date,
    (CURRENT_DATE - t.due_date) AS days_overdue,
    t.ticket_status
FROM tickets t
JOIN campaigns c ON t.campaign_id = c.campaign_id
WHERE t.ticket_status != 'Completed'
  AND t.due_date < CURRENT_DATE
ORDER BY days_overdue DESC, t.priority DESC;
""",
    },
    {
        "title": "11. QA Pass and Failure Rates",
        "why": "Shows which ticket categories experience the highest QA rejection rates.",
        "sql": """
SELECT
    t.ticket_category,
    COUNT(q.test_id) AS total_qa_tests,
    COUNT(q.test_id) FILTER (WHERE q.test_result = 'Passed') AS passed_tests,
    COUNT(q.test_id) FILTER (WHERE q.test_result = 'Failed') AS failed_tests,
    ROUND(
        COALESCE(
            COUNT(q.test_id) FILTER (WHERE q.test_result = 'Passed')::NUMERIC
            / NULLIF(COUNT(q.test_id), 0) * 100,
            0
        ),
        2
    ) AS qa_pass_rate_pct
FROM qa_tests q
JOIN tickets t ON q.ticket_id = t.ticket_id
GROUP BY t.ticket_category
ORDER BY qa_pass_rate_pct ASC;
""",
    },
    {
        "title": "12. Campaigns with Unusually High Failure Rates",
        "why": "Benchmarks every campaign against the fleet-wide average failure rate using a window average.",
        "sql": """
WITH camp_failures AS (
    SELECT
        c.campaign_id,
        c.campaign_name,
        COUNT(cr.call_id) AS total_calls,
        COUNT(cr.call_id) FILTER (WHERE cr.call_status = 'Failed') AS failed_calls,
        ROUND(
            COUNT(cr.call_id) FILTER (WHERE cr.call_status = 'Failed')::NUMERIC
            / NULLIF(COUNT(cr.call_id), 0) * 100,
            2
        ) AS failed_rate_pct
    FROM campaigns c
    JOIN call_records cr ON c.campaign_id = cr.campaign_id
    GROUP BY c.campaign_id, c.campaign_name
),
benchmarked AS (
    SELECT *, ROUND(AVG(failed_rate_pct) OVER (), 2) AS fleet_avg_fail_pct
    FROM camp_failures
)
SELECT
    campaign_id,
    campaign_name,
    total_calls,
    failed_calls,
    failed_rate_pct,
    fleet_avg_fail_pct,
    ROUND(failed_rate_pct - fleet_avg_fail_pct, 2) AS excess_above_avg_pct
FROM benchmarked
WHERE failed_rate_pct > fleet_avg_fail_pct + 10.0 OR failed_rate_pct > 35.0
ORDER BY failed_rate_pct DESC;
""",
    },
    {
        "title": "13. Client-wise Campaign Performance",
        "why": "Summarizes enterprise account performance for QBRs and client success syncs.",
        "sql": """
SELECT
    cl.client_id,
    cl.client_name,
    cl.industry,
    cl.tier,
    COUNT(DISTINCT c.campaign_id) AS total_campaigns,
    COUNT(cr.call_id) AS total_calls,
    COUNT(cr.call_id) FILTER (WHERE cr.call_status = 'Connected') AS connected_calls,
    COUNT(cr.call_id) FILTER (WHERE cr.conversion_status = TRUE) AS conversions,
    ROUND(
        COALESCE(
            COUNT(cr.call_id) FILTER (WHERE cr.call_status = 'Connected')::NUMERIC
            / NULLIF(COUNT(cr.call_id), 0) * 100,
            0
        ),
        2
    ) AS connectivity_rate_pct,
    ROUND(
        COALESCE(
            COUNT(cr.call_id) FILTER (WHERE cr.conversion_status = TRUE)::NUMERIC
            / NULLIF(COUNT(cr.call_id) FILTER (WHERE cr.call_status = 'Connected'), 0) * 100,
            0
        ),
        2
    ) AS conversion_rate_pct
FROM clients cl
LEFT JOIN campaigns c ON cl.client_id = c.client_id
LEFT JOIN call_records cr ON c.campaign_id = cr.campaign_id
GROUP BY cl.client_id, cl.client_name, cl.industry, cl.tier
ORDER BY total_calls DESC;
""",
    },
    {
        "title": "14. Weekly Campaign Trends",
        "why": "Aggregates weekly call volume, connectivity, and conversion progression.",
        "sql": """
SELECT
    DATE_TRUNC('week', call_timestamp)::DATE AS week_start,
    COUNT(*) AS total_calls,
    COUNT(*) FILTER (WHERE call_status = 'Connected') AS connected_calls,
    COUNT(*) FILTER (WHERE call_status = 'Failed') AS failed_calls,
    COUNT(*) FILTER (WHERE conversion_status = TRUE) AS conversions,
    ROUND(
        COUNT(*) FILTER (WHERE call_status = 'Connected')::NUMERIC / NULLIF(COUNT(*), 0) * 100,
        2
    ) AS connectivity_rate_pct,
    ROUND(
        COUNT(*) FILTER (WHERE conversion_status = TRUE)::NUMERIC
        / NULLIF(COUNT(*) FILTER (WHERE call_status = 'Connected'), 0) * 100,
        2
    ) AS conversion_rate_pct
FROM call_records
GROUP BY DATE_TRUNC('week', call_timestamp)::DATE
ORDER BY week_start DESC;
""",
    },
    {
        "title": "15. Overall Operational Performance",
        "why": "Single executive snapshot combining calling KPIs, ticket backlog, QA rate, and active alerts.",
        "sql": """
SELECT
    (SELECT COUNT(*) FROM clients) AS total_clients,
    (SELECT COUNT(*) FROM campaigns WHERE campaign_status = 'Active') AS active_campaigns,
    (SELECT COUNT(*) FROM call_records) AS total_calls,
    (SELECT ROUND(COUNT(*) FILTER (WHERE call_status = 'Connected')::NUMERIC / NULLIF(COUNT(*), 0) * 100, 2) FROM call_records) AS overall_connectivity_pct,
    (SELECT ROUND(COUNT(*) FILTER (WHERE conversion_status = TRUE)::NUMERIC / NULLIF(COUNT(*) FILTER (WHERE call_status = 'Connected'), 0) * 100, 2) FROM call_records) AS overall_conversion_pct,
    (SELECT COUNT(*) FROM tickets WHERE ticket_status != 'Completed') AS open_tickets,
    (SELECT COUNT(*) FROM tickets WHERE ticket_status != 'Completed' AND due_date < CURRENT_DATE) AS overdue_tickets,
    (SELECT ROUND(COUNT(*) FILTER (WHERE test_result = 'Passed')::NUMERIC / NULLIF(COUNT(*), 0) * 100, 2) FROM qa_tests) AS qa_pass_rate_pct,
    (SELECT COUNT(*) FROM campaign_alerts WHERE alert_status != 'Resolved') AS active_alerts;
""",
    },
]


def render() -> None:
    """Render the interactive SQL Analytics module."""
    st.title("PostgreSQL Business Analytics")
    st.caption(
        "Run 15 production-style PostgreSQL analytical queries (CTEs, joins, CASE/FILTER, and window functions) directly against live database records."
    )

    selected_title = st.selectbox(
        "Select Business Analysis Query",
        options=[q["title"] for q in SQL_CATALOG],
    )

    query_obj = next(q for q in SQL_CATALOG if q["title"] == selected_title)
    st.info(f"**Operational Purpose:** {query_obj['why']}")

    with st.expander("View PostgreSQL Query", expanded=True):
        st.code(query_obj["sql"].strip(), language="sql")

    render_section_header("Live Query Results")
    result_df = fetch_df(query_obj["sql"])
    st.dataframe(result_df, use_container_width=True, hide_index=True)

    st.download_button(
        label="Export Query Result (CSV)",
        data=df_to_csv_bytes(result_df),
        file_name=timestamped_filename("sql_analytics_export"),
        mime="text/csv",
    )
