"""Automated Alert System module with rule evaluation and status workflow."""

from datetime import datetime
import pandas as pd
import streamlit as st

from config import ALERT_THRESHOLDS
from database.db_connection import execute_query, fetch_df
from utils.calculations import calculate_connectivity_rate, calculate_failed_call_rate, calculate_percentage
from utils.helpers import render_kpi_card, render_section_header


def evaluate_campaign_rules(
    min_connectivity: float,
    max_failed_rate: float,
    volume_drop_pct: float,
    max_ai_error_rate: float,
) -> list[dict]:
    """Evaluate all campaigns against operational thresholds and return detected rule breaches."""
    stats = fetch_df(
        """
        SELECT
            c.campaign_id,
            c.campaign_name,
            c.campaign_status,
            COUNT(cr.call_id) AS total_calls,
            COUNT(cr.call_id) FILTER (WHERE cr.call_status = 'Connected') AS connected_calls,
            COUNT(cr.call_id) FILTER (WHERE cr.call_status = 'Failed') AS failed_calls,
            COUNT(cr.call_id) FILTER (WHERE cr.failure_reason = 'AI Agent Error') AS ai_errors
        FROM campaigns c
        LEFT JOIN call_records cr ON c.campaign_id = cr.campaign_id
        WHERE c.campaign_status IN ('Active', 'Paused')
        GROUP BY c.campaign_id, c.campaign_name, c.campaign_status
        HAVING COUNT(cr.call_id) > 0
        """
    )

    vol_df = fetch_df(
        """
        WITH daily AS (
            SELECT
                campaign_id,
                call_timestamp::DATE AS dt,
                COUNT(*) AS cnt
            FROM call_records
            GROUP BY campaign_id, call_timestamp::DATE
        ),
        ranked AS (
            SELECT
                campaign_id,
                dt,
                cnt,
                MAX(dt) OVER (PARTITION BY campaign_id) AS max_dt
            FROM daily
        )
        SELECT
            campaign_id,
            COALESCE(AVG(cnt) FILTER (WHERE dt > max_dt - INTERVAL '3 days'), 0) AS recent_avg,
            COALESCE(AVG(cnt) FILTER (WHERE dt <= max_dt - INTERVAL '3 days'), 0) AS baseline_avg
        FROM ranked
        GROUP BY campaign_id
        """
    )
    vol_map = vol_df.set_index("campaign_id").to_dict(orient="index") if not vol_df.empty else {}

    detected: list[dict] = []
    for _, row in stats.iterrows():
        cid = row["campaign_id"]
        cname = row["campaign_name"]
        total = int(row["total_calls"])
        conn = int(row["connected_calls"])
        failed = int(row["failed_calls"])
        ai_err = int(row["ai_errors"])

        conn_rate = calculate_connectivity_rate(conn, total)
        fail_rate = calculate_failed_call_rate(failed, total)
        ai_err_rate = calculate_percentage(ai_err, total)

        if conn_rate < min_connectivity:
            detected.append(
                {
                    "campaign_id": cid,
                    "alert_rule": f"Connectivity Below {min_connectivity:.0f}%",
                    "severity": "Warning",
                    "alert_reason": f"[{cid} - {cname}] Connectivity rate is {conn_rate:.2f}% (threshold >= {min_connectivity:.0f}%).",
                }
            )

        if fail_rate > max_failed_rate:
            detected.append(
                {
                    "campaign_id": cid,
                    "alert_rule": f"Failed Call Rate > {max_failed_rate:.0f}%",
                    "severity": "Critical",
                    "alert_reason": f"[{cid} - {cname}] Failed call rate reached {fail_rate:.2f}% ({failed}/{total} calls).",
                }
            )

        if ai_err_rate > max_ai_error_rate:
            detected.append(
                {
                    "campaign_id": cid,
                    "alert_rule": f"AI Agent Errors > {max_ai_error_rate:.1f}%",
                    "severity": "Critical",
                    "alert_reason": f"[{cid} - {cname}] AI Agent Error rate is {ai_err_rate:.2f}% ({ai_err} errors).",
                }
            )

        if cid in vol_map:
            recent_avg = float(vol_map[cid]["recent_avg"])
            baseline_avg = float(vol_map[cid]["baseline_avg"])
            if baseline_avg > 0:
                drop_pct = ((baseline_avg - recent_avg) / baseline_avg) * 100.0
                if drop_pct >= volume_drop_pct:
                    detected.append(
                        {
                            "campaign_id": cid,
                            "alert_rule": f"Sudden Call Volume Drop (>= {volume_drop_pct:.0f}%)",
                            "severity": "Warning",
                            "alert_reason": (
                                f"[{cid} - {cname}] Recent 3-day avg ({recent_avg:.1f}/day) dropped "
                                f"{drop_pct:.1f}% vs baseline ({baseline_avg:.1f}/day)."
                            ),
                        }
                    )

    return detected


def sync_generated_alerts(detected_alerts: list[dict]) -> int:
    """Insert newly detected alerts unless an Open/Investigating alert for the same rule exists."""
    if not detected_alerts:
        return 0

    existing_df = fetch_df(
        """
        SELECT campaign_id, alert_rule
        FROM campaign_alerts
        WHERE alert_status IN ('Open', 'Investigating')
        """
    )
    active_keys = set(zip(existing_df["campaign_id"], existing_df["alert_rule"])) if not existing_df.empty else set()

    inserted = 0
    for item in detected_alerts:
        key = (item["campaign_id"], item["alert_rule"])
        if key in active_keys:
            continue
        execute_query(
            """
            INSERT INTO campaign_alerts (campaign_id, alert_rule, severity, alert_reason, detected_at, alert_status)
            VALUES (%s, %s, %s, %s, %s, 'Open')
            """,
            (item["campaign_id"], item["alert_rule"], item["severity"], item["alert_reason"], datetime.now()),
        )
        active_keys.add(key)
        inserted += 1
    return inserted


def render() -> None:
    """Render the Alerts Center page."""
    st.title("Automated Alerts Center")
    st.caption(
        "Rule-based operational alert engine monitoring connectivity drops, failure spikes, volume anomalies, and AI agent errors."
    )

    # --- Configurable Thresholds & Manual Scan Trigger ---
    with st.expander("Alert Rule Configuration & Automated Scan", expanded=True):
        c1, c2, c3, c4 = st.columns(4)
        with c1:
            min_conn = st.number_input(
                "Min Connectivity (%) [Warning]",
                min_value=10.0,
                max_value=95.0,
                value=ALERT_THRESHOLDS.min_connectivity_rate,
                step=1.0,
            )
        with c2:
            max_fail = st.number_input(
                "Max Failed Rate (%) [Critical]",
                min_value=5.0,
                max_value=90.0,
                value=ALERT_THRESHOLDS.max_failed_call_rate,
                step=1.0,
            )
        with c3:
            vol_drop = st.number_input(
                "Volume Drop (%) [Warning]",
                min_value=10.0,
                max_value=90.0,
                value=ALERT_THRESHOLDS.volume_drop_pct,
                step=5.0,
            )
        with c4:
            max_ai_err = st.number_input(
                "Max AI Error Rate (%) [Critical]",
                min_value=1.0,
                max_value=50.0,
                value=ALERT_THRESHOLDS.max_ai_agent_error_rate,
                step=0.5,
            )

        if st.button("Run Automated Alert Scan Now", type="primary"):
            detected = evaluate_campaign_rules(min_conn, max_fail, vol_drop, max_ai_err)
            added = sync_generated_alerts(detected)
            st.success(
                f"Scan complete: {len(detected)} rule breaches evaluated; {added} new Open alert(s) logged."
            )

    alerts_df = fetch_df(
        """
        SELECT
            a.alert_id,
            a.campaign_id,
            c.campaign_name,
            a.alert_rule,
            a.severity,
            a.alert_reason,
            a.detected_at,
            a.alert_status,
            a.resolved_at
        FROM campaign_alerts a
        JOIN campaigns c ON a.campaign_id = c.campaign_id
        ORDER BY
            CASE a.alert_status WHEN 'Open' THEN 1 WHEN 'Investigating' THEN 2 ELSE 3 END,
            CASE a.severity WHEN 'Critical' THEN 1 ELSE 2 END,
            a.detected_at DESC
        """
    )

    open_cnt = int((alerts_df["alert_status"] == "Open").sum()) if not alerts_df.empty else 0
    inv_cnt = int((alerts_df["alert_status"] == "Investigating").sum()) if not alerts_df.empty else 0
    crit_cnt = int(((alerts_df["severity"] == "Critical") & (alerts_df["alert_status"] != "Resolved")).sum()) if not alerts_df.empty else 0
    res_cnt = int((alerts_df["alert_status"] == "Resolved").sum()) if not alerts_df.empty else 0

    k1, k2, k3, k4 = st.columns(4)
    with k1:
        render_kpi_card("Open Alerts", f"{open_cnt}", "Awaiting triage")
    with k2:
        render_kpi_card("Investigating", f"{inv_cnt}", "Active ops review")
    with k3:
        render_kpi_card("Active Critical", f"{crit_cnt}", "Immediate escalation")
    with k4:
        render_kpi_card("Resolved Alerts", f"{res_cnt}", "Closed incidents")

    # --- Filters ---
    f1, f2 = st.columns(2)
    with f1:
        sev_filter = st.multiselect("Filter Severity", ["Critical", "Warning"], default=[])
    with f2:
        stat_filter = st.multiselect("Filter Alert Status", ["Open", "Investigating", "Resolved"], default=[])

    filtered = alerts_df.copy()
    if sev_filter:
        filtered = filtered[filtered["severity"].isin(sev_filter)]
    if stat_filter:
        filtered = filtered[filtered["alert_status"].isin(stat_filter)]

    render_section_header("Active & Historical Alerts")
    st.dataframe(filtered, use_container_width=True, hide_index=True)

    # --- Update Alert Status ---
    if not alerts_df.empty:
        render_section_header("Update Alert Status")
        with st.form("update_alert_form"):
            u1, u2 = st.columns([2, 1])
            with u1:
                selected_alert_id = st.selectbox(
                    "Select Alert",
                    options=alerts_df["alert_id"].tolist(),
                    format_func=lambda aid: (
                        f"{aid} | {alerts_df.loc[alerts_df['alert_id'] == aid, 'severity'].values[0]} | "
                        f"{alerts_df.loc[alerts_df['alert_id'] == aid, 'campaign_id'].values[0]} — "
                        f"{alerts_df.loc[alerts_df['alert_id'] == aid, 'alert_status'].values[0]}"
                    ),
                )
            with u2:
                new_status = st.selectbox("New Status", ["Open", "Investigating", "Resolved"])

            submitted = st.form_submit_button("Update Alert")
            if submitted:
                resolved_ts = datetime.now() if new_status == "Resolved" else None
                execute_query(
                    "UPDATE campaign_alerts SET alert_status = %s, resolved_at = %s WHERE alert_id = %s",
                    (new_status, resolved_ts, selected_alert_id),
                )
                st.success(f"Alert {selected_alert_id} updated to '{new_status}'.")
                st.rerun()
