"""Unit and integration tests for calculations, CSV validators, QA rules, SQL queries, and PostgreSQL."""

from pathlib import Path
import pandas as pd

from database.db_connection import fetch_df, test_connection as check_db_connection
from modules.alerts import evaluate_campaign_rules
from modules.analytics import SQL_CATALOG
from modules.qa_testing import evaluate_qa_checklist
from modules.reports import REPORT_QUERIES
from modules.tickets import can_complete_ticket
from utils.calculations import (
    calculate_connectivity_rate,
    calculate_conversion_rate,
    calculate_failed_call_rate,
    calculate_qa_pass_rate,
    classify_campaign_health,
    format_duration,
)
from utils.validators import validate_call_records_df


# --- Calculation Tests ---
def test_connectivity_rate_normal_and_zero():
    assert calculate_connectivity_rate(75, 100) == 75.0
    assert calculate_connectivity_rate(0, 0) == 0.0


def test_conversion_rate_normal_and_zero():
    assert calculate_conversion_rate(15, 75) == 20.0
    assert calculate_conversion_rate(5, 0) == 0.0


def test_failed_call_rate_and_qa_pass_rate():
    assert calculate_failed_call_rate(25, 100) == 25.0
    assert calculate_failed_call_rate(10, 0) == 0.0
    assert calculate_qa_pass_rate(9, 12) == 75.0
    assert calculate_qa_pass_rate(0, 0) == 0.0


def test_format_duration_and_health_classification():
    assert format_duration(0) == "0m 0s"
    assert format_duration(138) == "2m 18s"
    assert classify_campaign_health(75.0, 12.0) == "Healthy"
    assert classify_campaign_health(55.0, 18.0) == "Warning"
    assert classify_campaign_health(48.0, 35.0) == "Critical"


# --- QA Checklist Logic ---
def test_qa_checklist_logic():
    assert evaluate_qa_checklist([True, True, True, True, True, True]) == "Passed"
    assert evaluate_qa_checklist([True, False, True, True, True, True]) == "Failed"


# --- CSV Data Validation Tests ---
def test_csv_validator_detects_duplicates_and_invalid_rows():
    df = pd.DataFrame(
        [
            {
                "call_id": "TEST-001",
                "campaign_id": "CMP-101",
                "customer_name": "Aarav Sharma",
                "customer_phone": "+91-9000111222",
                "call_timestamp": "2026-12-15 10:15:00",
                "call_duration_sec": 95,
                "call_status": "Connected",
                "failure_reason": "",
                "conversion_status": True,
                "ai_confidence_score": 89.5,
            },
            {
                "call_id": "TEST-001",
                "campaign_id": "CMP-101",
                "customer_name": "Dup CSV",
                "customer_phone": "+91-9000111223",
                "call_timestamp": "2026-12-15 10:20:00",
                "call_duration_sec": 45,
                "call_status": "Connected",
                "failure_reason": "",
                "conversion_status": False,
                "ai_confidence_score": 82.0,
            },
            {
                "call_id": "EXISTING-001",
                "campaign_id": "CMP-101",
                "customer_name": "Dup DB",
                "customer_phone": "+91-9000111224",
                "call_timestamp": "2026-12-15 10:25:00",
                "call_duration_sec": 40,
                "call_status": "Connected",
                "failure_reason": "",
                "conversion_status": False,
                "ai_confidence_score": 78.0,
            },
            {
                "call_id": "TEST-002",
                "campaign_id": "",
                "customer_name": "Bad Row",
                "customer_phone": "+91-9000111225",
                "call_timestamp": "invalid-date",
                "call_duration_sec": -5,
                "call_status": "Failed",
                "failure_reason": "UnknownCategory",
                "conversion_status": False,
                "ai_confidence_score": 150.0,
            },
        ]
    )

    report = validate_call_records_df(
        raw_df=df,
        valid_campaign_ids={"CMP-101", "CMP-102"},
        existing_call_ids={"EXISTING-001"},
    )

    assert report.total_records == 4
    assert len(report.valid_df) == 1
    assert report.duplicate_count == 2
    assert report.invalid_count == 1
    error_types = set(report.errors_df["error_type"].tolist())
    assert "Duplicate Call ID (CSV)" in error_types
    assert "Duplicate Call ID (DB)" in error_types
    assert "Missing Campaign ID" in error_types
    assert "Invalid Timestamp" in error_types
    assert "Invalid Call Duration" in error_types
    assert "Unknown Failure Category" in error_types
    assert "Invalid AI Confidence Score" in error_types


# --- Live PostgreSQL Integration Tests ---
def test_postgres_connection_and_seeded_counts():
    ok, _ = check_db_connection()
    assert ok is True
    assert len(fetch_df("SELECT * FROM clients")) == 10
    assert len(fetch_df("SELECT * FROM campaigns")) == 20
    assert len(fetch_df("SELECT * FROM call_records")) >= 5000
    assert len(fetch_df("SELECT * FROM tickets")) >= 100
    assert len(fetch_df("SELECT * FROM qa_tests")) >= 150
    assert len(fetch_df("SELECT * FROM campaign_alerts")) >= 50


def test_sample_csv_validation_against_db():
    sample_path = Path(__file__).resolve().parent.parent / "data" / "sample_calls.csv"
    assert sample_path.exists()
    raw_df = pd.read_csv(sample_path)
    campaigns = fetch_df("SELECT campaign_id FROM campaigns")["campaign_id"].tolist()
    existing_calls = fetch_df("SELECT call_id FROM call_records")["call_id"].tolist()
    report = validate_call_records_df(raw_df, campaigns, existing_calls)
    assert report.total_records == 114
    assert len(report.valid_df) == 105
    assert report.duplicate_count == 2
    assert report.invalid_count == 7


def test_all_15_sql_analytics_queries_execute():
    assert len(SQL_CATALOG) == 15
    for q in SQL_CATALOG:
        df = fetch_df(q["sql"])
        assert df is not None


def test_all_6_report_queries_execute():
    assert len(REPORT_QUERIES) == 6
    for _, cfg in REPORT_QUERIES.items():
        df = fetch_df(cfg["sql"])
        assert df is not None


def test_alert_evaluation_and_qa_closure_gate():
    detected = evaluate_campaign_rules(60.0, 20.0, 35.0, 5.0)
    assert len(detected) > 0

    # Verify QA Gate blocks Campaign Setup/Changes tickets without Passed QA
    blocked_candidate = fetch_df(
        """
        SELECT t.ticket_id, t.ticket_category
        FROM tickets t
        WHERE t.ticket_category IN ('Campaign Setup', 'Campaign Changes')
          AND NOT EXISTS (
              SELECT 1 FROM qa_tests q WHERE q.ticket_id = t.ticket_id AND q.test_result = 'Passed'
          )
        LIMIT 1
        """
    )
    if not blocked_candidate.empty:
        row = blocked_candidate.iloc[0]
        allowed, _ = can_complete_ticket(row["ticket_id"], row["ticket_category"])
        assert allowed is False


def test_all_10_streamlit_pages_render_without_exception():
    from streamlit.testing.v1 import AppTest

    pages = [
        "Overview Dashboard",
        "Campaign Monitoring",
        "Failed Call Analysis",
        "Alerts Center",
        "Ticket Management",
        "QA & Testing",
        "Data Import & Validation",
        "SQL Analytics",
        "Reports",
        "Process Improvements",
    ]
    for page_name in pages:
        at = AppTest.from_file("app.py", default_timeout=20)
        at.run()
        assert not at.exception, f"Initial load failed on {page_name}: {at.exception}"
        at.sidebar.radio[0].set_value(page_name).run()
        assert not at.exception, f"Exception on page '{page_name}': {at.exception}"
        assert not at.error, f"Error alert on page '{page_name}': {at.error}"


def test_webhook_api_health_and_validation():
    from fastapi.testclient import TestClient
    from api.webhook_server import app as webhook_app
    from database.db_connection import execute_query

    client = TestClient(webhook_app)

    health_resp = client.get("/health")
    assert health_resp.status_code == 200
    assert health_resp.json()["database"] == "connected"

    # Invalid Connected call with failure_reason should be rejected (422)
    bad_resp = client.post(
        "/api/webhooks/call-completed",
        json={
            "call_id": "TEST-WH-BAD-1",
            "campaign_id": "CMP-101",
            "customer_name": "Bad Payload",
            "customer_phone": "+91-9000111222",
            "call_duration_sec": 30,
            "call_status": "Connected",
            "failure_reason": "Network Failure",
            "conversion_status": False,
            "ai_confidence_score": 80.0,
        },
    )
    assert bad_resp.status_code == 422

    # Valid call ingestion + duplicate rejection + cleanup
    test_call_id = "TEST-WH-OK-9991"
    execute_query("DELETE FROM call_records WHERE call_id = %s", (test_call_id,))
    ok_resp = client.post(
        "/api/webhooks/call-completed",
        json={
            "call_id": test_call_id,
            "campaign_id": "CMP-101",
            "customer_name": "Webhook Test User",
            "customer_phone": "+91-9000999888",
            "call_duration_sec": 120,
            "call_status": "Connected",
            "failure_reason": None,
            "conversion_status": True,
            "ai_confidence_score": 92.5,
        },
    )
    assert ok_resp.status_code == 201
    dup_resp = client.post(
        "/api/webhooks/call-completed",
        json={
            "call_id": test_call_id,
            "campaign_id": "CMP-101",
            "customer_name": "Webhook Test User",
            "customer_phone": "+91-9000999888",
            "call_duration_sec": 120,
            "call_status": "Connected",
            "failure_reason": None,
            "conversion_status": True,
            "ai_confidence_score": 92.5,
        },
    )
    assert dup_resp.status_code == 409
    execute_query("DELETE FROM call_records WHERE call_id = %s", (test_call_id,))


def test_audio_wav_and_transcript_generation():
    from utils.audio_transcript import build_synthetic_transcript, generate_synthetic_call_wav

    conn_transcript = build_synthetic_transcript("Connected", None, True, "Aarav Sharma", "CMP-101")
    fail_transcript = build_synthetic_transcript("Failed", "AI Agent Error", False, "Diya Patel", "CMP-104")
    assert len(conn_transcript) == 5
    assert any("AI Agent Error" in t["text"] for t in fail_transcript)

    wav_bytes = generate_synthetic_call_wav("CALL-000001", "Connected", 90)
    assert wav_bytes[:4] == b"RIFF"
    assert wav_bytes[8:12] == b"WAVE"
    assert len(wav_bytes) > 1000

    null_transcripts = fetch_df("SELECT COUNT(*) AS cnt FROM call_records WHERE transcript IS NULL")
    assert int(null_transcripts.iloc[0]["cnt"]) == 0

