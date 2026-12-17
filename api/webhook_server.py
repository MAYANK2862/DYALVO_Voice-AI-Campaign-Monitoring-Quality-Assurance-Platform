"""FastAPI Post-Call Webhook Service for real-time call record ingestion into PostgreSQL."""

from datetime import datetime
import json
from pathlib import Path
import random
from typing import Literal, Optional
import uuid

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, model_validator

from config import FAILURE_CATEGORIES
from database.db_connection import execute_query, fetch_all, fetch_one, test_connection
from utils.audio_transcript import build_synthetic_transcript

app = FastAPI(
    title="Voice AI Post-Call Webhook API",
    description="Receives completed Voice AI call webhooks, validates payloads, and writes live records to PostgreSQL.",
    version="1.0.0",
)


class CallWebhookPayload(BaseModel):
    """Schema for incoming post-call webhook events from a Voice AI dialer."""

    call_id: str = Field(..., min_length=3, max_length=30)
    campaign_id: str = Field(..., min_length=3, max_length=20)
    customer_name: str = Field(..., min_length=1, max_length=120)
    customer_phone: str = Field(..., min_length=6, max_length=20)
    call_timestamp: datetime = Field(default_factory=datetime.now)
    call_duration_sec: int = Field(..., ge=0)
    call_status: Literal["Connected", "Failed"]
    failure_reason: Optional[str] = None
    conversion_status: bool = False
    ai_confidence_score: float = Field(..., ge=0.0, le=100.0)
    recording_url: Optional[str] = None
    transcript: Optional[list[dict[str, str]]] = None

    @model_validator(mode="after")
    def validate_call_logic(self) -> "CallWebhookPayload":
        """Enforce call_status, failure_reason, and conversion consistency."""
        if self.call_status == "Connected":
            if self.failure_reason:
                raise ValueError("Connected calls cannot include a failure_reason.")
            self.failure_reason = None
        else:
            if not self.failure_reason:
                raise ValueError("Failed calls must include a failure_reason.")
            if self.failure_reason not in FAILURE_CATEGORIES:
                raise ValueError(f"Unsupported failure_reason: {self.failure_reason}")
            if self.conversion_status:
                raise ValueError("Failed calls cannot have conversion_status=true.")
        return self


def ingest_call_webhook(payload: CallWebhookPayload) -> dict:
    """Validate campaign existence & call_id uniqueness, then insert into call_records."""
    campaign = fetch_one(
        "SELECT campaign_id FROM campaigns WHERE campaign_id = %s",
        (payload.campaign_id,),
    )
    if not campaign:
        raise HTTPException(
            status_code=404,
            detail=f"Unknown campaign_id '{payload.campaign_id}'.",
        )

    existing = fetch_one(
        "SELECT call_id FROM call_records WHERE call_id = %s",
        (payload.call_id,),
    )
    if existing:
        raise HTTPException(
            status_code=409,
            detail=f"Duplicate call_id '{payload.call_id}' already exists.",
        )

    rec_url = payload.recording_url or f"synthetic://audio/{payload.call_id}.wav"
    transcript_data = payload.transcript or build_synthetic_transcript(
        call_status=payload.call_status,
        failure_reason=payload.failure_reason,
        conversion_status=payload.conversion_status,
        customer_name=payload.customer_name,
        campaign_id=payload.campaign_id,
    )

    execute_query(
        """
        INSERT INTO call_records (
            call_id, campaign_id, customer_name, customer_phone,
            call_timestamp, call_duration_sec, call_status,
            failure_reason, conversion_status, ai_confidence_score,
            recording_url, transcript
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb)
        """,
        (
            payload.call_id,
            payload.campaign_id,
            payload.customer_name,
            payload.customer_phone,
            payload.call_timestamp,
            payload.call_duration_sec,
            payload.call_status,
            payload.failure_reason,
            payload.conversion_status,
            payload.ai_confidence_score,
            rec_url,
            json.dumps(transcript_data),
        ),
    )
    saved = payload.model_dump(mode="json")
    saved["recording_url"] = rec_url
    saved["transcript"] = transcript_data
    return saved


def generate_simulated_webhook_events(count: int = 5, campaign_id: Optional[str] = None) -> list[dict]:
    """Generate and ingest N realistic synthetic post-call webhook events."""
    if campaign_id:
        cids = [campaign_id]
    else:
        rows = fetch_all("SELECT campaign_id FROM campaigns WHERE campaign_status = 'Active'")
        cids = [r["campaign_id"] for r in rows] or ["CMP-101"]

    first_names = ["Aarav", "Diya", "Rohan", "Ananya", "Vivaan", "Meera", "Karan", "Sneha"]
    last_names = ["Sharma", "Patel", "Nair", "Kulkarni", "Verma", "Iyer", "Gupta"]

    ingested = []
    for _ in range(count):
        cid = random.choice(cids)
        connected = random.random() < 0.72
        payload = CallWebhookPayload(
            call_id=f"WH-{uuid.uuid4().hex[:10].upper()}",
            campaign_id=cid,
            customer_name=f"{random.choice(first_names)} {random.choice(last_names)}",
            customer_phone=f"+91-9000{random.randint(100000, 999999)}",
            call_timestamp=datetime.now(),
            call_duration_sec=random.randint(40, 290) if connected else random.randint(0, 15),
            call_status="Connected" if connected else "Failed",
            failure_reason=None if connected else random.choice(FAILURE_CATEGORIES),
            conversion_status=(random.random() < 0.25) if connected else False,
            ai_confidence_score=round(random.uniform(76.0, 97.0), 2)
            if connected
            else round(random.uniform(28.0, 65.0), 2),
        )
        ingested.append(ingest_call_webhook(payload))
    return ingested


@app.get("/health")
def health() -> dict:
    """Return service and PostgreSQL connectivity status."""
    ok, details = test_connection()
    if not ok:
        raise HTTPException(status_code=503, detail=f"PostgreSQL unavailable: {details}")
    return {"status": "ok", "database": "connected"}


@app.api_route("/media/background.mp4", methods=["GET", "HEAD"])
def serve_background_video():
    """Serve the dashboard background video with proper video/mp4 MIME type and range support."""
    video_path = Path(__file__).resolve().parent.parent / "static" / "background.mp4"
    if not video_path.exists():
        raise HTTPException(status_code=404, detail="Background video not found.")
    return FileResponse(str(video_path), media_type="video/mp4")


@app.post("/api/webhooks/call-completed", status_code=201)
def receive_call_webhook(payload: CallWebhookPayload) -> dict:
    """Receive a single completed call event from the Voice AI dialer."""
    saved = ingest_call_webhook(payload)
    return {"status": "ingested", "record": saved}


@app.post("/api/webhooks/simulate-calls", status_code=201)
def simulate_call_webhooks(
    count: int = Query(default=5, ge=1, le=50),
    campaign_id: Optional[str] = Query(default=None),
) -> dict:
    """Simulate N completed call webhooks arriving from a live Voice AI dialer."""
    records = generate_simulated_webhook_events(count=count, campaign_id=campaign_id)
    return {"status": "ingested", "count": len(records), "records": records}
