"""Synthetic dataset generator for the Voice AI Operations Platform.

Generates completely fictional, Indian-style enterprise clients, campaigns,
5,000 call records, 100 operational tickets, 150 QA test records, 50 alerts,
historical import logs, and a sample CSV file for testing data import.
"""

from datetime import date, datetime, timedelta
import json
from pathlib import Path
import random

import pandas as pd

from config import (
    ASSIGNED_TEAMS,
    FAILURE_CATEGORIES,
    TICKET_CATEGORIES,
    TICKET_PRIORITIES,
)
from database.db_connection import bulk_insert, execute_query, fetch_all, fetch_one, get_db_connection, initialize_schema
from utils.audio_transcript import build_synthetic_transcript

SEED = 42


def _build_clients() -> list[tuple]:
    return [
        ("CL-001", "FinVista Lending India", "FinTech & Lending", "Rohan Kulkarni", "ops@finvista.example", "Enterprise"),
        ("CL-002", "AarogyaShield Health Insurance", "Insurance", "Priya Nair", "voiceops@aarogyashield.example", "Enterprise"),
        ("CL-003", "EduSpark Career Academy", "EdTech", "Ankit Verma", "campaigns@eduspark.example", "Mid-Market"),
        ("CL-004", "Swadesh Auto Finance", "Auto Lending", "Sneha Iyer", "support@swadeshauto.example", "Enterprise"),
        ("CL-005", "NirmanHome Housing Loans", "Banking & Mortgages", "Vikram Malhotra", "ops@nirmanhome.example", "Enterprise"),
        ("CL-006", "KisanMitra AgriTech", "AgriTech", "Deepika Joshi", "outreach@kisanmitra.example", "Growth"),
        ("CL-007", "PayBazaar Credit Cards", "Payments & Cards", "Siddharth Mehta", "voice@paybazaar.example", "Enterprise"),
        ("CL-008", "VayuMart Retail Credit", "E-Commerce Finance", "Kavita Deshmukh", "ops@vayumart.example", "Mid-Market"),
        ("CL-009", "BimaCare Life Solutions", "Insurance", "Arjun Bansal", "care@bimacare.example", "Mid-Market"),
        ("CL-010", "MetroRide EV Mobility", "Mobility & Leasing", "Neha Kapoor", "salesops@metroride.example", "Growth"),
    ]


def _build_campaigns(today: date) -> tuple[list[tuple], dict[str, dict]]:
    # Profiles ensure realistic variety: Healthy, Watchlist, and Underperforming
    specs = [
        ("CMP-101", "CL-001", "FinVista Personal Loan Renewal Q4", "Outbound Sales", -28, 15, 600, "Active", "v2.5-Sales", 0.78, 0.24, "normal"),
        ("CMP-102", "CL-001", "FinVista Pre-Approved Credit Line", "Outbound Sales", -25, 10, 500, "Active", "v2.5-Sales", 0.53, 0.14, "network_heavy"),
        ("CMP-103", "CL-002", "AarogyaShield Family Floater Drive", "Policy Renewal", -30, 5, 550, "Active", "v2.4-Care", 0.76, 0.22, "normal"),
        ("CMP-104", "CL-002", "AarogyaShield Senior Citizen TopUp", "Cross-Sell", -22, 12, 400, "Active", "v2.3-Legacy", 0.56, 0.11, "ai_error_heavy"),
        ("CMP-105", "CL-003", "EduSpark Data Science Admissions", "Lead Qualification", -29, -2, 450, "Completed", "v2.4-Edu", 0.74, 0.26, "normal"),
        ("CMP-106", "CL-003", "EduSpark MBA Webinar Followup", "Event Reminder", -20, 14, 350, "Active", "v2.5-Sales", 0.68, 0.19, "normal"),
        ("CMP-107", "CL-004", "Swadesh Two-Wheeler Loan KYC", "Onboarding", -27, 20, 500, "Active", "v2.4-Sales", 0.48, 0.10, "invalid_num_heavy"),
        ("CMP-108", "CL-004", "Swadesh EV Auto Upgrade Offer", "Outbound Sales", -18, 25, 300, "Paused", "v2.4-Sales", 0.61, 0.15, "volume_drop"),
        ("CMP-109", "CL-005", "NirmanHome Balance Transfer Drive", "Outbound Sales", -30, 18, 550, "Active", "v2.5-Sales", 0.81, 0.25, "normal"),
        ("CMP-110", "CL-005", "NirmanHome TopUp Loan Outreach", "Cross-Sell", -26, -4, 350, "Completed", "v2.4-Sales", 0.72, 0.20, "normal"),
        ("CMP-111", "CL-006", "KisanMitra Crop Advisory Renewal", "Renewal", -24, 15, 350, "Active", "v2.4-Regional", 0.55, 0.12, "network_heavy"),
        ("CMP-112", "CL-006", "KisanMitra Solar Pump Subsidy", "Lead Qualification", -15, 25, 250, "Active", "v2.5-Regional", 0.71, 0.21, "normal"),
        ("CMP-113", "CL-007", "PayBazaar RuPay Card Activation", "Activation", -29, 8, 600, "Active", "v2.5-Sales", 0.79, 0.27, "normal"),
        ("CMP-114", "CL-007", "PayBazaar EMI Conversion Pitch", "Cross-Sell", -21, 14, 450, "Active", "v2.3-Legacy", 0.52, 0.13, "ai_error_heavy"),
        ("CMP-115", "CL-008", "VayuMart BNPL Limit Upgrade", "Outbound Sales", -28, 10, 400, "Active", "v2.5-Sales", 0.73, 0.22, "normal"),
        ("CMP-116", "CL-008", "VayuMart Cart Recovery Calling", "Retention", -19, 20, 350, "Paused", "v2.4-Sales", 0.59, 0.14, "volume_drop"),
        ("CMP-117", "CL-009", "BimaCare Term Plan Quote Followup", "Outbound Sales", -27, 16, 450, "Active", "v2.5-Sales", 0.75, 0.21, "normal"),
        ("CMP-118", "CL-009", "BimaCare Lapsed Policy Winback", "Retention", -25, -1, 350, "Completed", "v2.4-Care", 0.64, 0.16, "normal"),
        ("CMP-119", "CL-010", "MetroRide Fleet Partner Onboarding", "Lead Qualification", -22, 20, 300, "Active", "v2.5-Sales", 0.77, 0.23, "normal"),
        ("CMP-120", "CL-010", "MetroRide Festive EV Subscription", "Outbound Sales", 2, 30, 300, "Scheduled", "v2.5-Sales", 0.75, 0.20, "scheduled"),
    ]
    rows = []
    meta = {}
    for cid, cl_id, name, ctype, s_off, e_off, target, status, ver, conn_p, conv_p, issue in specs:
        s_date = today + timedelta(days=s_off)
        e_date = today + timedelta(days=e_off)
        rows.append((cid, cl_id, name, ctype, s_date, e_date, target, status, ver))
        meta[cid] = {
            "start": s_date,
            "end": min(e_date, today),
            "status": status,
            "conn_p": conn_p,
            "conv_p": conv_p,
            "issue": issue,
        }
    return rows, meta


def _build_call_records(rng: random.Random, campaigns_meta: dict[str, dict], today: date) -> list[tuple]:
    first_names = [
        "Aarav", "Vivaan", "Aditya", "Vihaan", "Arjun", "Reyansh", "Krishna", "Ishaan",
        "Ananya", "Diya", "Saanvi", "Aadhya", "Kavya", "Meera", "Riya", "Pooja",
        "Rahul", "Nikhil", "Karan", "Manish", "Suresh", "Ramesh", "Deepak", "Neha",
    ]
    last_names = [
        "Sharma", "Verma", "Gupta", "Patel", "Reddy", "Nair", "Iyer", "Kulkarni",
        "Joshi", "Malhotra", "Bansal", "Deshmukh", "Chopra", "Sinha", "Mishra", "Yadav",
    ]

    # Exclude scheduled future campaign from historical call logs; distribute 5,000 calls across 19 campaigns
    active_cids = [cid for cid, m in campaigns_meta.items() if m["issue"] != "scheduled"]
    weights = [320 if cid in ("CMP-101", "CMP-103", "CMP-109", "CMP-113") else 250 for cid in active_cids]

    records = []
    for idx in range(1, 5001):
        cid = rng.choices(active_cids, weights=weights, k=1)[0]
        m = campaigns_meta[cid]
        span_days = max((m["end"] - m["start"]).days, 1)

        if m["issue"] == "volume_drop":
            # Bias 85% of calls to earlier days so the recent 3 days show a sharp volume drop
            if rng.random() < 0.85 and span_days > 4:
                day_offset = rng.randint(0, span_days - 4)
            else:
                day_offset = rng.randint(max(0, span_days - 3), span_days)
        else:
            day_offset = rng.randint(0, span_days)

        call_dt = datetime.combine(
            m["start"] + timedelta(days=day_offset),
            datetime.min.time(),
        ) + timedelta(hours=rng.randint(9, 20), minutes=rng.randint(0, 59), seconds=rng.randint(0, 59))
        if call_dt > datetime.now():
            call_dt = datetime.now() - timedelta(minutes=rng.randint(15, 240))

        is_connected = rng.random() < m["conn_p"]
        if is_connected:
            call_status = "Connected"
            failure_reason = None
            duration_sec = rng.randint(35, 340)
            converted = rng.random() < m["conv_p"]
            confidence = round(rng.uniform(76.0, 98.5), 2)
        else:
            call_status = "Failed"
            converted = False
            duration_sec = rng.randint(0, 18)
            confidence = round(rng.uniform(25.0, 68.0), 2)
            if m["issue"] == "network_heavy":
                failure_reason = rng.choices(
                    FAILURE_CATEGORIES, weights=[38, 22, 8, 16, 4, 8, 4], k=1
                )[0]
            elif m["issue"] == "ai_error_heavy":
                failure_reason = rng.choices(
                    FAILURE_CATEGORIES, weights=[10, 14, 6, 12, 42, 12, 4], k=1
                )[0]
            elif m["issue"] == "invalid_num_heavy":
                failure_reason = rng.choices(
                    FAILURE_CATEGORIES, weights=[8, 16, 46, 10, 5, 10, 5], k=1
                )[0]
            else:
                failure_reason = rng.choices(
                    FAILURE_CATEGORIES, weights=[18, 28, 12, 16, 8, 13, 5], k=1
                )[0]

        cust_name = f"{rng.choice(first_names)} {rng.choice(last_names)}"
        # Strictly synthetic masked phone pattern (90000-series dummy prefix)
        phone = f"+91-9000{rng.randint(100000, 999999)}"
        call_id = f"CALL-{idx:06d}"
        transcript_json = json.dumps(
            build_synthetic_transcript(
                call_status=call_status,
                failure_reason=failure_reason,
                conversion_status=converted,
                customer_name=cust_name,
                campaign_id=cid,
            )
        )
        recording_url = f"synthetic://audio/{call_id}.wav"
        records.append((
            call_id, cid, cust_name, phone, call_dt,
            duration_sec, call_status, failure_reason, converted, confidence,
            recording_url, transcript_json,
        ))
    return records


def _build_tickets_and_qa(
    rng: random.Random, campaign_ids: list[str], today: date
) -> tuple[list[tuple], list[tuple]]:
    title_templates = {
        "Campaign Setup": "Configure new outbound dialer rules & script for {}",
        "Campaign Changes": "Update prompt objection handling & retry window on {}",
        "Data Import": "Resolve malformed lead CSV headers & phone formatting in {}",
        "Report Field Update": "Add client disposition column to daily export for {}",
        "Connectivity Issue": "Investigate SIP trunk drop and low pickup rate on {}",
        "AI Agent Issue": "Fix ASR silence timeout and intent fallback in {}",
        "Product Bug": "Webhook duplicate event logged during call transfer in {}",
        "Other": "Coordinate client SLA review & audio audit for {}",
    }
    testers = ["Aarav Kulkarni", "Meera Nair", "Rohan Sharma", "Priya Iyer"]

    tickets = []
    qa_tests = []
    qa_counter = 1

    for idx in range(1, 101):
        tkt_id = f"TKT-{idx:04d}"
        cid = rng.choice(campaign_ids)
        # Weight repeated operational categories realistically so Process Improvements catches patterns
        category = rng.choices(
            TICKET_CATEGORIES,
            weights=[16, 18, 15, 8, 15, 14, 9, 5],
            k=1,
        )[0]
        priority = rng.choices(TICKET_PRIORITIES, weights=[20, 40, 28, 12], k=1)[0]
        team = rng.choice(ASSIGNED_TEAMS)
        created_dt = today - timedelta(days=rng.randint(2, 26))
        due_dt = created_dt + timedelta(days=rng.randint(2, 10))
        status = rng.choices(
            ["Open", "In Progress", "Testing", "Completed", "Blocked"],
            weights=[18, 22, 15, 35, 10],
            k=1,
        )[0]

        # Make sure several non-completed tickets are intentionally overdue
        if status != "Completed" and idx % 4 == 0:
            due_dt = today - timedelta(days=rng.randint(1, 7))
            if due_dt < created_dt:
                created_dt = due_dt - timedelta(days=2)

        title = title_templates[category].format(cid)
        desc = f"Operational workflow ticket ({category}) raised by Voice Ops for campaign {cid}."
        notes = (
            "Verified logs, applied fix, and passed pre-closure QA checklist."
            if status == "Completed"
            else "Investigation in progress; monitoring next dialer batch."
        )
        tickets.append((
            tkt_id, title, desc, category, cid, priority,
            team, created_dt, due_dt, status, notes
        ))

        # Attach QA tests so total reaches 150 and Completed setup/change tickets always have a Passed QA record
        if status == "Completed":
            # Optional failed attempt before passing
            if idx % 3 == 0 and qa_counter <= 149:
                qa_tests.append((
                    f"QA-{qa_counter:04d}", tkt_id, cid,
                    datetime.combine(due_dt - timedelta(days=1), datetime.min.time()) + timedelta(hours=11),
                    True, False, True, True, True, False,
                    "Failed", rng.choice(testers),
                    "AI agent hesitated on pricing objection; sent back to In Progress."
                ))
                qa_counter += 1
            if qa_counter <= 150:
                qa_tests.append((
                    f"QA-{qa_counter:04d}", tkt_id, cid,
                    datetime.combine(due_dt, datetime.min.time()) + timedelta(hours=15),
                    True, True, True, True, True, True,
                    "Passed", rng.choice(testers),
                    "All 6 QA checklist checks verified on test call."
                ))
                qa_counter += 1
        elif status in ("Testing", "In Progress", "Blocked") and qa_counter <= 150:
            passed = status == "Testing" and (idx % 2 == 0)
            qa_tests.append((
                f"QA-{qa_counter:04d}", tkt_id, cid,
                datetime.combine(min(today, created_dt + timedelta(days=2)), datetime.min.time()) + timedelta(hours=14),
                True if passed else rng.choice([True, False]),
                passed,
                True,
                True if passed else rng.choice([True, False]),
                True,
                passed,
                "Passed" if passed else "Failed",
                rng.choice(testers),
                "Ready for closure." if passed else "Failed test call validation; awaiting re-test.",
            ))
            qa_counter += 1

    # Top up remaining QA records up to 150 for broad QA summary statistics
    while qa_counter <= 150:
        tkt = rng.choice(tickets)
        tkt_id, cid = tkt[0], tkt[4]
        passed = rng.random() < 0.72
        qa_tests.append((
            f"QA-{qa_counter:04d}", tkt_id, cid,
            datetime.now() - timedelta(days=rng.randint(0, 20), hours=rng.randint(1, 8)),
            True if passed else rng.choice([True, False]),
            passed,
            True,
            True if passed else rng.choice([True, False]),
            True,
            passed,
            "Passed" if passed else "Failed",
            rng.choice(testers),
            "Routine regression test call passed." if passed else "Data field mismatch observed during test call.",
        ))
        qa_counter += 1

    return tickets, qa_tests


def _build_alerts(rng: random.Random, campaign_ids: list[str]) -> list[tuple]:
    rules = [
        ("Connectivity Below 60%", "Warning", "Campaign connectivity rate dropped below 60% threshold."),
        ("Failed Call Rate > 20%", "Critical", "Failed call percentage exceeded 20% SLA threshold."),
        ("Sudden Call Volume Drop", "Warning", "Daily calling volume fell >35% compared to 7-day rolling baseline."),
        ("AI Agent Error Spike", "Critical", "AI Agent Error share exceeded 5% of total campaign attempts."),
    ]
    alerts = []
    for idx in range(1, 51):
        cid = rng.choice(campaign_ids)
        rule, severity, reason = rng.choice(rules)
        detected_at = datetime.now() - timedelta(days=rng.randint(0, 21), hours=rng.randint(0, 12))
        status = rng.choices(["Open", "Investigating", "Resolved"], weights=[35, 25, 40], k=1)[0]
        resolved_at = detected_at + timedelta(hours=rng.randint(2, 36)) if status == "Resolved" else None
        alerts.append((
            f"ALT-{idx:04d}", cid, rule, severity, f"[{cid}] {reason}",
            detected_at, status, resolved_at
        ))
    return alerts


def _build_import_logs() -> list[tuple]:
    now = datetime.now()
    return [
        ("IMP-0001", "finvista_leads_batch_01.csv", "Ananya Ops", now - timedelta(days=12), 500, 482, 12, 6, "Invalid Phone Number / Missing campaign_id", "Partial Success"),
        ("IMP-0002", "aarogya_renewal_dec08.csv", "Rohan Ops", now - timedelta(days=9), 650, 650, 0, 0, "None", "Completed"),
        ("IMP-0003", "swadesh_kyc_raw_export.csv", "Ananya Ops", now - timedelta(days=6), 420, 355, 45, 20, "Malformed timestamps (18), Invalid numeric duration (15), Duplicate call_id (20)", "Partial Success"),
        ("IMP-0004", "paybazaar_daily_dump.csv", "Vikram Ops", now - timedelta(days=3), 300, 268, 22, 10, "Unknown failure_reason category (14), Missing call_status (8)", "Partial Success"),
    ]


def generate_sample_csv(output_path: Path, campaign_ids: list[str]) -> None:
    """Create a realistic sample CSV with valid rows + intentional validation edge cases."""
    rng = random.Random(SEED + 99)
    rows = []
    now = datetime.now()
    for i in range(1, 106):
        cid = rng.choice(campaign_ids[:15])
        ts = (now - timedelta(hours=rng.randint(1, 72))).strftime("%Y-%m-%d %H:%M:%S")
        connected = rng.random() < 0.72
        rows.append({
            "call_id": f"CSV-CALL-{90000 + i}",
            "campaign_id": cid,
            "customer_name": f"Test Customer {i}",
            "customer_phone": f"+91-9000{rng.randint(100000, 999999)}",
            "call_timestamp": ts,
            "call_duration_sec": rng.randint(40, 250) if connected else rng.randint(0, 12),
            "call_status": "Connected" if connected else "Failed",
            "failure_reason": "" if connected else rng.choice(FAILURE_CATEGORIES),
            "conversion_status": rng.choice([True, False]) if connected else False,
            "ai_confidence_score": round(rng.uniform(70, 97), 2) if connected else round(rng.uniform(30, 65), 2),
        })

    # Intentional bad & duplicate rows to showcase Data Validation module
    bad_rows = [
        {"call_id": "CSV-CALL-90001", "campaign_id": "CMP-101", "customer_name": "Dup Inside CSV", "customer_phone": "+91-9000111222", "call_timestamp": now.strftime("%Y-%m-%d %H:%M:%S"), "call_duration_sec": 60, "call_status": "Connected", "failure_reason": "", "conversion_status": False, "ai_confidence_score": 88.0},
        {"call_id": "CALL-000001", "campaign_id": "CMP-101", "customer_name": "Dup Against DB", "customer_phone": "+91-9000111223", "call_timestamp": now.strftime("%Y-%m-%d %H:%M:%S"), "call_duration_sec": 55, "call_status": "Connected", "failure_reason": "", "conversion_status": True, "ai_confidence_score": 91.0},
        {"call_id": "CSV-ERR-001", "campaign_id": "", "customer_name": "Missing Campaign", "customer_phone": "+91-9000111224", "call_timestamp": now.strftime("%Y-%m-%d %H:%M:%S"), "call_duration_sec": 45, "call_status": "Connected", "failure_reason": "", "conversion_status": False, "ai_confidence_score": 80.0},
        {"call_id": "CSV-ERR-002", "campaign_id": "CMP-999", "customer_name": "Unknown Campaign", "customer_phone": "+91-9000111225", "call_timestamp": now.strftime("%Y-%m-%d %H:%M:%S"), "call_duration_sec": 45, "call_status": "Connected", "failure_reason": "", "conversion_status": False, "ai_confidence_score": 80.0},
        {"call_id": "CSV-ERR-003", "campaign_id": "CMP-101", "customer_name": "Bad Timestamp", "customer_phone": "+91-9000111226", "call_timestamp": "not-a-timestamp", "call_duration_sec": 30, "call_status": "Connected", "failure_reason": "", "conversion_status": False, "ai_confidence_score": 75.0},
        {"call_id": "CSV-ERR-004", "campaign_id": "CMP-102", "customer_name": "Missing Status", "customer_phone": "+91-9000111227", "call_timestamp": now.strftime("%Y-%m-%d %H:%M:%S"), "call_duration_sec": 20, "call_status": "", "failure_reason": "", "conversion_status": False, "ai_confidence_score": 60.0},
        {"call_id": "CSV-ERR-005", "campaign_id": "CMP-102", "customer_name": "Negative Duration", "customer_phone": "+91-9000111228", "call_timestamp": now.strftime("%Y-%m-%d %H:%M:%S"), "call_duration_sec": -15, "call_status": "Failed", "failure_reason": "Network Failure", "conversion_status": False, "ai_confidence_score": 45.0},
        {"call_id": "CSV-ERR-006", "campaign_id": "CMP-103", "customer_name": "Non-Numeric Duration", "customer_phone": "+91-9000111229", "call_timestamp": now.strftime("%Y-%m-%d %H:%M:%S"), "call_duration_sec": "abc", "call_status": "Connected", "failure_reason": "", "conversion_status": False, "ai_confidence_score": 82.0},
        {"call_id": "CSV-ERR-007", "campaign_id": "CMP-104", "customer_name": "Unknown Failure", "customer_phone": "+91-9000111230", "call_timestamp": now.strftime("%Y-%m-%d %H:%M:%S"), "call_duration_sec": 5, "call_status": "Failed", "failure_reason": "Alien Interference", "conversion_status": False, "ai_confidence_score": 30.0},
    ]

    output_path.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows + bad_rows).to_csv(output_path, index=False)


def _ensure_call_media_columns_and_backfill() -> None:
    """Safely migrate existing call_records table and backfill transcripts if missing."""
    execute_query(
        """
        ALTER TABLE call_records
        ADD COLUMN IF NOT EXISTS recording_url TEXT NULL,
        ADD COLUMN IF NOT EXISTS transcript JSONB NULL;
        """
    )
    missing = fetch_all(
        """
        SELECT call_id, campaign_id, customer_name, call_status, failure_reason, conversion_status
        FROM call_records
        WHERE transcript IS NULL OR recording_url IS NULL
        """
    )
    if not missing:
        return

    from psycopg2.extras import execute_batch

    updates = [
        (
            f"synthetic://audio/{r['call_id']}.wav",
            json.dumps(
                build_synthetic_transcript(
                    call_status=r["call_status"],
                    failure_reason=r["failure_reason"],
                    conversion_status=bool(r["conversion_status"]),
                    customer_name=r["customer_name"],
                    campaign_id=r["campaign_id"],
                )
            ),
            r["call_id"],
        )
        for r in missing
    ]
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            execute_batch(
                cur,
                "UPDATE call_records SET recording_url = %s, transcript = %s::jsonb WHERE call_id = %s",
                updates,
                page_size=500,
            )


def seed_database(force_reset: bool = False) -> dict[str, int]:
    """Initialize schema and populate synthetic data if database is empty (or force_reset=True)."""
    base_dir = Path(__file__).resolve().parent.parent
    initialize_schema(str(base_dir / "database" / "schema.sql"))
    _ensure_call_media_columns_and_backfill()

    existing = fetch_one("SELECT COUNT(*) AS cnt FROM clients;")
    if existing and existing["cnt"] > 0 and not force_reset:
        counts = fetch_one(
            """
            SELECT
                (SELECT COUNT(*) FROM clients) AS clients,
                (SELECT COUNT(*) FROM campaigns) AS campaigns,
                (SELECT COUNT(*) FROM call_records) AS call_records,
                (SELECT COUNT(*) FROM tickets) AS tickets,
                (SELECT COUNT(*) FROM qa_tests) AS qa_tests,
                (SELECT COUNT(*) FROM campaign_alerts) AS campaign_alerts
            """
        )
        return dict(counts)

    if force_reset:
        execute_query(
            "TRUNCATE TABLE qa_tests, campaign_alerts, tickets, call_records, campaigns, clients, data_import_logs RESTART IDENTITY CASCADE;"
        )

    rng = random.Random(SEED)
    today = date.today()

    clients = _build_clients()
    campaigns, campaigns_meta = _build_campaigns(today)
    campaign_ids = [c[0] for c in campaigns]
    call_records = _build_call_records(rng, campaigns_meta, today)
    tickets, qa_tests = _build_tickets_and_qa(rng, campaign_ids, today)
    alerts = _build_alerts(rng, campaign_ids)
    import_logs = _build_import_logs()

    bulk_insert(
        "INSERT INTO clients (client_id, client_name, industry, account_manager, contact_email, tier) VALUES %s ON CONFLICT DO NOTHING",
        clients,
    )
    bulk_insert(
        "INSERT INTO campaigns (campaign_id, client_id, campaign_name, campaign_type, start_date, end_date, target_calls, campaign_status, ai_agent_version) VALUES %s ON CONFLICT DO NOTHING",
        campaigns,
    )
    bulk_insert(
        "INSERT INTO call_records (call_id, campaign_id, customer_name, customer_phone, call_timestamp, call_duration_sec, call_status, failure_reason, conversion_status, ai_confidence_score, recording_url, transcript) VALUES %s ON CONFLICT DO NOTHING",
        call_records,
    )
    bulk_insert(
        "INSERT INTO tickets (ticket_id, ticket_title, description, ticket_category, campaign_id, priority, assigned_team, created_date, due_date, ticket_status, resolution_notes) VALUES %s ON CONFLICT DO NOTHING",
        tickets,
    )
    bulk_insert(
        "INSERT INTO qa_tests (test_id, ticket_id, campaign_id, test_date, call_connection_status, ai_agent_response_status, correct_campaign_used, data_accuracy_status, results_stored_correctly, call_flow_status, test_result, tester_name, tester_comments) VALUES %s ON CONFLICT DO NOTHING",
        qa_tests,
    )
    bulk_insert(
        "INSERT INTO campaign_alerts (alert_id, campaign_id, alert_rule, severity, alert_reason, detected_at, alert_status, resolved_at) VALUES %s ON CONFLICT DO NOTHING",
        alerts,
    )
    bulk_insert(
        "INSERT INTO data_import_logs (import_id, file_name, uploaded_by, uploaded_at, total_records, valid_records, invalid_records, duplicate_records, error_summary, import_status) VALUES %s ON CONFLICT DO NOTHING",
        import_logs,
    )

    # Sync PostgreSQL sequences past seeded IDs so future inserts get clean IDs
    execute_query("SELECT setval('seq_ticket_id', (SELECT COALESCE(MAX(SUBSTRING(ticket_id FROM 5)::INT), 0) FROM tickets));")
    execute_query("SELECT setval('seq_qa_test_id', (SELECT COALESCE(MAX(SUBSTRING(test_id FROM 4)::INT), 0) FROM qa_tests));")
    execute_query("SELECT setval('seq_alert_id', (SELECT COALESCE(MAX(SUBSTRING(alert_id FROM 5)::INT), 0) FROM campaign_alerts));")
    execute_query("SELECT setval('seq_import_id', (SELECT COALESCE(MAX(SUBSTRING(import_id FROM 5)::INT), 0) FROM data_import_logs));")

    generate_sample_csv(base_dir / "data" / "sample_calls.csv", campaign_ids)

    return {
        "clients": len(clients),
        "campaigns": len(campaigns),
        "call_records": len(call_records),
        "tickets": len(tickets),
        "qa_tests": len(qa_tests),
        "campaign_alerts": len(alerts),
    }


if __name__ == "__main__":
    summary = seed_database(force_reset=False)
    print("Database seeded successfully:", summary)
