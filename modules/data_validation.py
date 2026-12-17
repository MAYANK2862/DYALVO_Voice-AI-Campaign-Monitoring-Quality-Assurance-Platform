"""CSV Data Import & Validation module protecting PostgreSQL from bad records."""

from pathlib import Path
import pandas as pd
import streamlit as st

from database.db_connection import bulk_insert, execute_query, fetch_df
from utils.helpers import df_to_csv_bytes, render_kpi_card, render_section_header, timestamped_filename
from utils.validators import validate_call_records_df


def render() -> None:
    """Render the CSV Data Import & Validation page."""
    st.title("Data Import & Validation")
    st.caption(
        "Upload daily call-log CSV batches. Invalid and duplicate rows are blocked from PostgreSQL and exported in an error report."
    )

    sample_csv_path = Path(__file__).resolve().parent.parent / "data" / "sample_calls.csv"

    c_up, c_sample = st.columns([2, 1])
    with c_up:
        uploaded_file = st.file_uploader(
            "Upload Call Records CSV",
            type=["csv"],
            help="Required columns: call_id, campaign_id, customer_name, customer_phone, call_timestamp, call_duration_sec, call_status, failure_reason, conversion_status, ai_confidence_score",
        )
    with c_sample:
        st.markdown("**Need test data?**")
        if sample_csv_path.exists():
            sample_bytes = sample_csv_path.read_bytes()
            st.download_button(
                "Download Sample CSV (with test errors)",
                data=sample_bytes,
                file_name="sample_calls.csv",
                mime="text/csv",
            )
            use_local_sample = st.button("Validate Built-in sample_calls.csv")
        else:
            use_local_sample = False

    if "last_commit_msg" in st.session_state:
        st.success(st.session_state.pop("last_commit_msg"))

    if uploaded_file is not None:
        try:
            st.session_state["pending_csv_df"] = pd.read_csv(uploaded_file)
            st.session_state["pending_csv_name"] = uploaded_file.name
        except Exception as exc:
            st.error(f"Could not parse uploaded CSV: {exc}")
            return
    elif use_local_sample and sample_csv_path.exists():
        st.session_state["pending_csv_df"] = pd.read_csv(sample_csv_path)
        st.session_state["pending_csv_name"] = "sample_calls.csv"

    raw_df = st.session_state.get("pending_csv_df")
    source_name = st.session_state.get("pending_csv_name", "")

    if raw_df is not None:
        campaigns_df = fetch_df("SELECT campaign_id FROM campaigns")
        calls_df = fetch_df("SELECT call_id FROM call_records")

        report = validate_call_records_df(
            raw_df=raw_df,
            valid_campaign_ids=campaigns_df["campaign_id"].tolist(),
            existing_call_ids=calls_df["call_id"].tolist(),
        )

        valid_count = len(report.valid_df)
        k1, k2, k3, k4 = st.columns(4)
        with k1:
            render_kpi_card("Total Uploaded", f"{report.total_records}", source_name)
        with k2:
            render_kpi_card("Valid Records", f"{valid_count}", "Ready for PostgreSQL")
        with k3:
            render_kpi_card("Invalid Records", f"{report.invalid_count}", "Blocked from insert")
        with k4:
            render_kpi_card("Duplicates", f"{report.duplicate_count}", "CSV or DB collisions")

        if not report.errors_df.empty:
            render_section_header("Validation Error Details (Rejected Rows)")
            st.dataframe(report.errors_df, use_container_width=True, hide_index=True)
            st.download_button(
                label="Download Validation Error Report (CSV)",
                data=df_to_csv_bytes(report.errors_df),
                file_name=timestamped_filename("validation_errors"),
                mime="text/csv",
            )
        else:
            st.success("All uploaded rows passed every schema, reference, and business validation check!")

        if valid_count > 0:
            render_section_header("Valid Records Preview")
            st.dataframe(report.valid_df.head(50), use_container_width=True, hide_index=True)

            b_commit, b_clear = st.columns([2, 1])
            commit_clicked = b_commit.button(f"Commit {valid_count} Valid Records to PostgreSQL", type="primary")
            if b_clear.button("Clear Preview"):
                st.session_state.pop("pending_csv_df", None)
                st.session_state.pop("pending_csv_name", None)
                st.rerun()

            if commit_clicked:
                rows_to_insert = [
                    (
                        r["call_id"],
                        r["campaign_id"],
                        r["customer_name"],
                        r["customer_phone"],
                        r["call_timestamp"],
                        int(r["call_duration_sec"]),
                        r["call_status"],
                        r["failure_reason"],
                        bool(r["conversion_status"]),
                        float(r["ai_confidence_score"]),
                    )
                    for _, r in report.valid_df.iterrows()
                ]
                inserted = bulk_insert(
                    """
                    INSERT INTO call_records (
                        call_id, campaign_id, customer_name, customer_phone,
                        call_timestamp, call_duration_sec, call_status,
                        failure_reason, conversion_status, ai_confidence_score
                    )
                    VALUES %s
                    ON CONFLICT (call_id) DO NOTHING
                    """,
                    rows_to_insert,
                )

                err_summary = (
                    ", ".join(
                        f"{k} ({v})"
                        for k, v in report.errors_df["error_type"].value_counts().to_dict().items()
                    )
                    if not report.errors_df.empty
                    else "None"
                )
                import_status = (
                    "Completed"
                    if (report.invalid_count == 0 and report.duplicate_count == 0)
                    else ("Partial Success" if inserted > 0 else "Rejected")
                )
                execute_query(
                    """
                    INSERT INTO data_import_logs (
                        file_name, uploaded_by, total_records, valid_records,
                        invalid_records, duplicate_records, error_summary, import_status
                    )
                    VALUES (%s, 'Ops Engineer', %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        source_name,
                        report.total_records,
                        inserted,
                        report.invalid_count,
                        report.duplicate_count,
                        err_summary,
                        import_status,
                    ),
                )
                st.session_state.pop("pending_csv_df", None)
                st.session_state.pop("pending_csv_name", None)
                st.session_state["last_commit_msg"] = (
                    f"Committed {inserted} valid call records into PostgreSQL and logged batch '{source_name}'."
                )
                st.rerun()
        elif report.total_records > 0:
            st.warning("Zero valid records available to commit. Fix the CSV using the error report and re-upload.")

    st.divider()
    render_section_header("Historical Data Import Logs")
    logs_df = fetch_df(
        """
        SELECT
            import_id, file_name, uploaded_by, uploaded_at,
            total_records, valid_records, invalid_records, duplicate_records,
            error_summary, import_status
        FROM data_import_logs
        ORDER BY uploaded_at DESC
        """
    )
    st.dataframe(logs_df, use_container_width=True, hide_index=True)
