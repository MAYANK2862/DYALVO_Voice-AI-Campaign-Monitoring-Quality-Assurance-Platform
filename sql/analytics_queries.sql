-- Voice AI Operations Management System
-- 15 Practical PostgreSQL Business Analysis Queries

-- 1. Total calls per campaign
-- Purpose: Measures dialer volume per campaign against target_calls to track execution pacing.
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

-- 2. Daily calling volume
-- Purpose: Tracks daily operational throughput and identifies quiet days or capacity spikes.
SELECT
    call_timestamp::DATE AS call_date,
    COUNT(*) AS total_calls,
    COUNT(*) FILTER (WHERE call_status = 'Connected') AS connected_calls,
    COUNT(*) FILTER (WHERE call_status = 'Failed') AS failed_calls,
    COUNT(*) FILTER (WHERE conversion_status = TRUE) AS conversions
FROM call_records
GROUP BY call_timestamp::DATE
ORDER BY call_date DESC;

-- 3. Campaign connectivity rate
-- Purpose: Identifies how effectively each campaign reaches customers (Connected / Total * 100).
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

-- 4. Campaign conversion rate
-- Purpose: Evaluates sales outcome efficiency among connected calls (Conversions / Connected * 100).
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

-- 5. Failed call percentage
-- Purpose: Quantifies dialer waste and carrier/agent failure load across every campaign.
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

-- 6. Top five failure reasons
-- Purpose: Pinpoints the highest-volume root causes behind failed calls for immediate engineering or lead cleanup.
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

-- 7. Campaigns with poor connectivity
-- Purpose: Surfaces active or paused campaigns falling below the 60% connectivity SLA threshold.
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

-- 8. Average call duration
-- Purpose: Evaluates conversation depth on connected calls and identifies overly brief or stagnant pitches.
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

-- 9. Daily performance comparison
-- Purpose: Uses LAG window functions to compare each day's volume and connectivity against the prior day.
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

-- 10. Tickets pending beyond their due date
-- Purpose: Highlights SLA-breached operational tickets requiring urgent escalation.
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

-- 11. QA pass and failure rates
-- Purpose: Measures pre-release testing reliability across ticket categories and testers.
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

-- 12. Campaigns with unusually high failure rates
-- Purpose: Uses a CTE and window average to flag campaigns exceeding the fleet average failure rate + 10 pts.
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
    SELECT
        *,
        ROUND(AVG(failed_rate_pct) OVER (), 2) AS fleet_avg_fail_pct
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

-- 13. Client-wise campaign performance
-- Purpose: Aggregates call outcomes and conversions per enterprise client for account reviews.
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

-- 14. Weekly campaign trends
-- Purpose: Rolls up call volume, connectivity, and conversions by ISO week for leadership reviews.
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

-- 15. Overall operational performance
-- Purpose: Executive single-row snapshot combining calls, tickets, QA reliability, and open alerts.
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
