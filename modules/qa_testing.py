"""Quality Assurance & Simulated Test Call module with ticket closure integration."""

from datetime import datetime
import plotly.express as px
import streamlit as st

from config import QA_GATE_CATEGORIES
from database.db_connection import execute_query, execute_returning_one, fetch_df
from utils.calculations import calculate_qa_pass_rate
from utils.helpers import render_call_audio_and_transcript, render_kpi_card, render_section_header


def evaluate_qa_checklist(checks: list[bool]) -> str:
    """Return 'Passed' only when all 6 QA checklist checks are True."""
    return "Passed" if all(checks) else "Failed"


def render() -> None:
    """Render the QA & Test Call Verification page."""
    st.title("Quality Assurance & Test Call Verification")
    st.caption(
        "Simulate pre-release test calls against operational tickets. Campaign Setup & Changes tickets require Passed QA before closure."
    )

    qa_df = fetch_df(
        """
        SELECT
            q.test_id,
            q.ticket_id,
            t.ticket_title,
            t.ticket_category,
            t.ticket_status,
            q.campaign_id,
            c.campaign_name,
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
        JOIN campaigns c ON q.campaign_id = c.campaign_id
        ORDER BY q.test_date DESC
        """
    )

    total_tests = len(qa_df)
    passed_tests = int((qa_df["test_result"] == "Passed").sum()) if total_tests else 0
    failed_tests = total_tests - passed_tests
    pass_rate = calculate_qa_pass_rate(passed_tests, total_tests)

    k1, k2, k3, k4 = st.columns(4)
    with k1:
        render_kpi_card("Total QA Tests", f"{total_tests}", "Simulated test calls")
    with k2:
        render_kpi_card("Passed Tests", f"{passed_tests}", "All 6 checks verified")
    with k3:
        render_kpi_card("Failed Tests", f"{failed_tests}", "Returned for rework")
    with k4:
        render_kpi_card("QA Pass Rate", f"{pass_rate:.1f}%", "Overall verification rate")

    st.divider()

    # --- Log Simulated QA Test Call ---
    tickets_df = fetch_df(
        """
        SELECT t.ticket_id, t.ticket_title, t.ticket_category, t.campaign_id, t.ticket_status
        FROM tickets t
        ORDER BY
            CASE WHEN t.ticket_status IN ('Testing', 'In Progress', 'Open') THEN 0 ELSE 1 END,
            t.ticket_id DESC
        """
    )

    col_form, col_chart = st.columns([1.25, 1.0])
    with col_form:
        render_section_header("Run Pre-Closure QA Checklist (Simulated Test Call)")
        if tickets_df.empty:
            st.warning("No tickets found to test.")
        else:
            with st.form("log_qa_form", clear_on_submit=True):
                selected_tid = st.selectbox(
                    "Target Ticket",
                    options=tickets_df["ticket_id"].tolist(),
                    format_func=lambda tid: (
                        f"{tid} [{tickets_df.loc[tickets_df['ticket_id'] == tid, 'ticket_category'].values[0]} | "
                        f"{tickets_df.loc[tickets_df['ticket_id'] == tid, 'ticket_status'].values[0]}] — "
                        f"{tickets_df.loc[tickets_df['ticket_id'] == tid, 'ticket_title'].values[0][:45]}"
                    ),
                )
                selected_row = tickets_df[tickets_df["ticket_id"] == selected_tid].iloc[0]
                st.caption(
                    f"Campaign: **{selected_row['campaign_id']}** | Category: **{selected_row['ticket_category']}** "
                    f"({'QA Gate Enforced' if selected_row['ticket_category'] in QA_GATE_CATEGORIES else 'Standard QA'})"
                )

                st.markdown("**6-Point QA Verification Checklist:**")
                chk_conn = st.checkbox("1. Did the test call connect successfully?", value=True)
                chk_ai = st.checkbox("2. Did the AI agent respond correctly?", value=True)
                chk_camp = st.checkbox("3. Was the correct campaign used?", value=True)
                chk_data = st.checkbox("4. Was the customer data accurate?", value=True)
                chk_store = st.checkbox("5. Were call results stored correctly?", value=True)
                chk_flow = st.checkbox("6. Was the call outcome & flow recorded correctly?", value=True)

                t1, t2 = st.columns(2)
                with t1:
                    tester_name = st.text_input("Tester Name", value="Aarav Kulkarni")
                with t2:
                    fail_target_status = st.selectbox(
                        "If QA Fails, Route Ticket To",
                        ["In Progress", "Testing"],
                    )
                comments = st.text_area(
                    "Tester Comments",
                    placeholder="Observations from simulated test call (audio clarity, intent capture, DB payload)...",
                )

                submit_qa = st.form_submit_button("Submit QA Test Result", type="primary")
                if submit_qa:
                    checks = [chk_conn, chk_ai, chk_camp, chk_data, chk_store, chk_flow]
                    result = evaluate_qa_checklist(checks)
                    created_qa = execute_returning_one(
                        """
                        INSERT INTO qa_tests (
                            ticket_id, campaign_id, test_date,
                            call_connection_status, ai_agent_response_status,
                            correct_campaign_used, data_accuracy_status,
                            results_stored_correctly, call_flow_status,
                            test_result, tester_name, tester_comments
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                        RETURNING test_id
                        """,
                        (
                            selected_tid,
                            selected_row["campaign_id"],
                            datetime.now(),
                            chk_conn,
                            chk_ai,
                            chk_camp,
                            chk_data,
                            chk_store,
                            chk_flow,
                            result,
                            tester_name.strip() or "Ops QA Lead",
                            comments.strip() or ("All 6 checks passed." if result == "Passed" else "Failed QA verification."),
                        ),
                    )

                    # Apply workflow rule: if failed, move ticket back to In Progress or Testing
                    if result == "Failed":
                        execute_query(
                            """
                            UPDATE tickets
                            SET ticket_status = %s,
                                resolution_notes = CONCAT(resolution_notes, %s),
                                updated_at = %s
                            WHERE ticket_id = %s
                            """,
                            (
                                fail_target_status,
                                f"\n[QA {created_qa['test_id']} Failed]: {comments.strip() or 'Checklist failed.'}",
                                datetime.now(),
                                selected_tid,
                            ),
                        )
                        st.error(
                            f"QA Test {created_qa['test_id']} FAILED. Ticket {selected_tid} moved to '{fail_target_status}'."
                        )
                    else:
                        if selected_row["ticket_status"] in ("Open", "In Progress"):
                            execute_query(
                                "UPDATE tickets SET ticket_status = 'Testing', updated_at = %s WHERE ticket_id = %s",
                                (datetime.now(), selected_tid),
                            )
                        st.success(
                            f"QA Test {created_qa['test_id']} PASSED! Ticket {selected_tid} is now cleared for completion."
                        )
                    st.rerun()

    with col_chart:
        render_section_header("QA Pass vs Failure Breakdown")
        if not qa_df.empty:
            fig_qa = px.pie(
                qa_df,
                names="test_result",
                color="test_result",
                hole=0.5,
                color_discrete_map={"Passed": "#16a34a", "Failed": "#dc2626"},
            )
            fig_qa.update_layout(height=300, margin=dict(l=10, r=10, t=20, b=10))
            st.plotly_chart(fig_qa, use_container_width=True)

            # Failure breakdown across the 6 checklist items
            check_cols = {
                "Call Connection": "call_connection_status",
                "AI Agent Response": "ai_agent_response_status",
                "Correct Campaign": "correct_campaign_used",
                "Data Accuracy": "data_accuracy_status",
                "Results Stored": "results_stored_correctly",
                "Call Flow": "call_flow_status",
            }
            fail_stats = [
                {"check": label, "failures": int((~qa_df[col]).sum())}
                for label, col in check_cols.items()
            ]
            fig_chk = px.bar(
                fail_stats,
                x="failures",
                y="check",
                orientation="h",
                color_discrete_sequence=["#dc2626"],
                labels={"failures": "Failed Checks", "check": "Checklist Step"},
            )
            fig_chk.update_layout(height=270, margin=dict(l=10, r=10, t=10, b=10))
            st.plotly_chart(fig_chk, use_container_width=True)

    render_section_header("Recent QA Test Results")
    st.dataframe(
        qa_df[
            [
                "test_id",
                "ticket_id",
                "ticket_category",
                "campaign_id",
                "test_date",
                "call_connection_status",
                "ai_agent_response_status",
                "data_accuracy_status",
                "call_flow_status",
                "test_result",
                "tester_name",
                "tester_comments",
            ]
        ].head(100),
        use_container_width=True,
        hide_index=True,
    )

    with st.expander("Audit Call Recording & Transcript (QA Sample Review)", expanded=False):
        sample_calls = fetch_df(
            """
            SELECT
                call_id, campaign_id, customer_name, call_timestamp,
                call_duration_sec, call_status, failure_reason,
                conversion_status, ai_confidence_score, recording_url, transcript
            FROM call_records
            ORDER BY call_timestamp DESC
            LIMIT 40
            """
        )
        if not sample_calls.empty:
            qa_call_id = st.selectbox(
                "Select Recent Call to Audit",
                options=sample_calls["call_id"].tolist(),
                format_func=lambda cid: (
                    f"{cid} | {sample_calls.loc[sample_calls['call_id'] == cid, 'campaign_id'].values[0]} | "
                    f"{sample_calls.loc[sample_calls['call_id'] == cid, 'call_status'].values[0]}"
                ),
                key="qa_audio_call_select",
            )
            render_call_audio_and_transcript(
                sample_calls[sample_calls["call_id"] == qa_call_id].iloc[0].to_dict()
            )
