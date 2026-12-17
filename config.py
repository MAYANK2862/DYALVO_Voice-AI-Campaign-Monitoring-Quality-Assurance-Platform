"""Central configuration for the Voice AI Operations Management System."""

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class DatabaseConfig:
    """PostgreSQL connection settings loaded from environment variables."""

    host: str = os.getenv("POSTGRES_HOST", "localhost")
    port: int = int(os.getenv("POSTGRES_PORT", "5432"))
    dbname: str = os.getenv("POSTGRES_DB", "voice_ai_ops")
    user: str = os.getenv("POSTGRES_USER", "ops_admin")
    password: str = os.getenv("POSTGRES_PASSWORD", "ops_secure_pass_2026")


@dataclass(frozen=True)
class AlertThresholds:
    """Configurable rule thresholds for automated campaign alerts."""

    min_connectivity_rate: float = float(os.getenv("ALERT_MIN_CONNECTIVITY", "60.0"))
    max_failed_call_rate: float = float(os.getenv("ALERT_MAX_FAILURE_RATE", "20.0"))
    volume_drop_pct: float = float(os.getenv("ALERT_VOLUME_DROP_PCT", "35.0"))
    max_ai_agent_error_rate: float = float(os.getenv("ALERT_MAX_AI_ERROR_RATE", "5.0"))


APP_BRAND = "DYALVO"
APP_TITLE = "DYALVO – Voice AI Campaign Monitoring & Quality Assurance Platform"
APP_SUBTITLE = "Turning Conversations Into Intelligence."

FAILURE_CATEGORIES = (
    "Network Failure",
    "Customer Not Reachable",
    "Invalid Phone Number",
    "Call Disconnected",
    "AI Agent Error",
    "No Response",
    "Other",
)

CALL_STATUSES = ("Connected", "Failed")

CAMPAIGN_STATUSES = ("Active", "Paused", "Completed", "Scheduled")

TICKET_CATEGORIES = (
    "Campaign Setup",
    "Campaign Changes",
    "Data Import",
    "Report Field Update",
    "Connectivity Issue",
    "AI Agent Issue",
    "Product Bug",
    "Other",
)

TICKET_PRIORITIES = ("Low", "Medium", "High", "Critical")

TICKET_STATUSES = ("Open", "In Progress", "Testing", "Completed", "Blocked")

ASSIGNED_TEAMS = (
    "Voice Ops",
    "AI Engineering",
    "Telephony & Infra",
    "Data & Reporting",
    "Product QA",
)

QA_GATE_CATEGORIES = ("Campaign Setup", "Campaign Changes")

DB_CONFIG = DatabaseConfig()
ALERT_THRESHOLDS = AlertThresholds()
WEBHOOK_API_URL = os.getenv("WEBHOOK_API_URL", "http://localhost:8001")
