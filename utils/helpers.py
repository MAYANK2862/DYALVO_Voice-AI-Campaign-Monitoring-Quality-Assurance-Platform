"""UI formatting, styling, and export helper utilities."""

import base64
from datetime import datetime
from functools import lru_cache
import io
import json
from pathlib import Path
import pandas as pd
import streamlit as st

from config import APP_SUBTITLE, APP_TITLE
from utils.audio_transcript import build_synthetic_transcript, generate_synthetic_call_wav


SAAS_CSS = """
<style>
    .block-container {
        padding-top: 1.4rem;
        padding-bottom: 2rem;
        max-width: 1440px;
    }
    .kpi-card {
        background: rgba(255, 255, 255, 0.94);
        backdrop-filter: blur(8px);
        border: 1px solid rgba(226, 232, 240, 0.85);
        border-radius: 12px;
        padding: 1rem 1.15rem;
        box-shadow: 0 4px 14px rgba(15, 23, 42, 0.14);
        margin-bottom: 0.75rem;
    }
    .kpi-label {
        font-size: 0.78rem;
        font-weight: 600;
        color: #64748b;
        text-transform: uppercase;
        letter-spacing: 0.04em;
        margin-bottom: 0.25rem;
    }
    .kpi-value {
        font-size: 1.65rem;
        font-weight: 700;
        color: #0f172a;
        line-height: 1.2;
    }
    .kpi-sub {
        font-size: 0.78rem;
        color: #475569;
        margin-top: 0.25rem;
    }
    .status-pill {
        display: inline-block;
        padding: 0.18rem 0.6rem;
        border-radius: 9999px;
        font-size: 0.75rem;
        font-weight: 600;
    }
    .pill-green { background-color: #dcfce7; color: #166534; }
    .pill-amber { background-color: #fef3c7; color: #92400e; }
    .pill-red   { background-color: #fee2e2; color: #991b1b; }
    .pill-blue  { background-color: #dbeafe; color: #1e40af; }
    .pill-slate { background-color: #e2e8f0; color: #334155; }
    .section-header {
        font-size: 1.05rem;
        font-weight: 700;
        color: #f1f5f9;
        margin-top: 0.75rem;
        margin-bottom: 0.5rem;
        border-left: 4px solid #3b82f6;
        padding-left: 0.6rem;
    }
    .dyalvo-topbar {
        display: flex;
        align-items: center;
        gap: 1rem;
        background: rgba(15, 23, 42, 0.72);
        backdrop-filter: blur(12px);
        border: 1px solid rgba(59, 130, 246, 0.28);
        border-radius: 14px;
        padding: 0.7rem 1.15rem;
        margin-bottom: 1rem;
        box-shadow: 0 6px 20px rgba(2, 6, 23, 0.35);
    }
    .dyalvo-topbar-logo {
        height: 48px;
        width: auto;
        object-fit: contain;
        filter: drop-shadow(0 0 10px rgba(56, 189, 248, 0.35));
    }
    .dyalvo-topbar-title {
        font-size: 1.15rem;
        font-weight: 700;
        color: #f8fafc;
        letter-spacing: 0.01em;
        line-height: 1.25;
    }
    .dyalvo-topbar-tagline {
        font-size: 0.76rem;
        font-weight: 500;
        color: #38bdf8;
        letter-spacing: 0.04em;
        margin-top: 0.15rem;
    }
    .dyalvo-sidebar-brand {
        text-align: center;
        padding: 0.25rem 0 0.4rem 0;
    }
    .dyalvo-sidebar-logo {
        width: 118px;
        height: auto;
        margin: 0 auto 0.45rem auto;
        display: block;
        filter: drop-shadow(0 0 12px rgba(56, 189, 248, 0.35));
    }
    .dyalvo-sidebar-name {
        font-size: 1.18rem;
        font-weight: 800;
        letter-spacing: 0.14em;
        color: #f8fafc;
        margin: 0;
    }
    .dyalvo-sidebar-full {
        font-size: 0.73rem;
        color: #cbd5e1;
        margin-top: 0.18rem;
        line-height: 1.3;
    }
    .dyalvo-sidebar-tagline {
        font-size: 0.7rem;
        color: #38bdf8;
        font-style: italic;
        margin-top: 0.25rem;
    }
</style>
"""

VIDEO_BG_HTML = """
<style>
    html, body, [data-testid="stApp"] {
        background-color: #0b1120 !important;
    }
    [data-testid="stAppViewContainer"] {
        background: transparent !important;
    }
    [data-testid="stMain"] {
        position: relative;
        z-index: 1;
        background: transparent !important;
    }
    [data-testid="stHeader"] {
        background: rgba(11, 17, 32, 0.55) !important;
        backdrop-filter: blur(6px);
        z-index: 3;
    }
    [data-testid="stSidebar"] {
        position: relative;
        z-index: 2;
        background: rgba(17, 24, 39, 0.86) !important;
        backdrop-filter: blur(10px);
    }
    #pulsevoice-bg-video {
        position: fixed;
        inset: 0;
        width: 100vw;
        height: 100vh;
        object-fit: cover;
        opacity: 0.22;
        z-index: 0;
        pointer-events: none;
    }
    #pulsevoice-bg-overlay {
        position: fixed;
        inset: 0;
        background: radial-gradient(circle at top right, rgba(15, 23, 42, 0.35), rgba(11, 17, 32, 0.72));
        z-index: 0;
        pointer-events: none;
    }
</style>
<video id="pulsevoice-bg-video" autoplay loop muted playsinline>
    <source src="http://localhost:8001/media/background.mp4" type="video/mp4">
    <source src="/app/static/background.mp4" type="video/mp4">
</video>
<div id="pulsevoice-bg-overlay"></div>
"""


def inject_saas_styles() -> None:
    """Inject consistent SaaS-style CSS and subtle looping background video if present."""
    st.markdown(SAAS_CSS, unsafe_allow_html=True)
    bg_video_path = Path(__file__).resolve().parent.parent / "static" / "background.mp4"
    if bg_video_path.exists() and bg_video_path.stat().st_size > 1024:
        st.markdown(VIDEO_BG_HTML, unsafe_allow_html=True)


@lru_cache(maxsize=1)
def _get_logo_data_uri() -> str:
    """Load and base64-encode the DYALVO logo for crisp inline rendering."""
    base_dir = Path(__file__).resolve().parent.parent / "static"
    for filename, mime in (("dyalvo_logo.png", "image/png"), ("dyalvo_logo.jpg", "image/jpeg")):
        p = base_dir / filename
        if p.exists():
            encoded = base64.b64encode(p.read_bytes()).decode("ascii")
            return f"data:{mime};base64,{encoded}"
    return ""


def render_sidebar_brand() -> None:
    """Render the DYALVO logo, full title, and tagline in the sidebar."""
    logo_uri = _get_logo_data_uri()
    img_html = f'<img src="{logo_uri}" class="dyalvo-sidebar-logo" alt="DYALVO Logo" />' if logo_uri else ""
    st.markdown(
        f"""
        <div class="dyalvo-sidebar-brand">
            {img_html}
            <div class="dyalvo-sidebar-name">DYALVO</div>
            <div class="dyalvo-sidebar-full">Voice AI Campaign Monitoring &amp; Quality Assurance Platform</div>
            <div class="dyalvo-sidebar-tagline">{APP_SUBTITLE}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_brand_header() -> None:
    """Render the top DYALVO brand banner above page content."""
    logo_uri = _get_logo_data_uri()
    img_html = f'<img src="{logo_uri}" class="dyalvo-topbar-logo" alt="DYALVO" />' if logo_uri else ""
    st.markdown(
        f"""
        <div class="dyalvo-topbar">
            {img_html}
            <div>
                <div class="dyalvo-topbar-title">{APP_TITLE}</div>
                <div class="dyalvo-topbar-tagline">{APP_SUBTITLE}</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_kpi_card(label: str, value: str, subtitle: str = "") -> None:
    """Render a clean styled KPI card."""
    sub_html = f'<div class="kpi-sub">{subtitle}</div>' if subtitle else ""
    st.markdown(
        f"""
        <div class="kpi-card">
            <div class="kpi-label">{label}</div>
            <div class="kpi-value">{value}</div>
            {sub_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_section_header(title: str) -> None:
    """Render a styled section header with blue accent bar."""
    st.markdown(f'<div class="section-header">{title}</div>', unsafe_allow_html=True)


def df_to_csv_bytes(df: pd.DataFrame) -> bytes:
    """Serialize a DataFrame to UTF-8 CSV bytes for download buttons."""
    return df.to_csv(index=False).encode("utf-8")


def df_to_tsv_string(df: pd.DataFrame) -> str:
    """Serialize a DataFrame to tab-separated text for easy Google Sheets paste."""
    buffer = io.StringIO()
    df.to_csv(buffer, sep="\t", index=False)
    return buffer.getvalue()


def timestamped_filename(prefix: str, ext: str = "csv") -> str:
    """Build a standardized export filename with timestamp."""
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return f"{prefix}_{stamp}.{ext}"


def render_call_audio_and_transcript(call_record: dict) -> None:
    """Render playable call audio and turn-by-turn AI/Customer transcript."""
    call_id = str(call_record.get("call_id", ""))
    call_status = str(call_record.get("call_status", "Failed"))
    failure_reason = call_record.get("failure_reason")
    duration_sec = int(call_record.get("call_duration_sec") or 0)
    recording_url = call_record.get("recording_url") or ""

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Call ID", call_id)
    m2.metric("Outcome", call_status)
    m3.metric("Duration", f"{duration_sec}s")
    m4.metric("Failure / Score", failure_reason or f"AI Conf: {call_record.get('ai_confidence_score', 0)}%")

    st.markdown("**Call Recording Playback:**")
    if isinstance(recording_url, str) and recording_url.startswith(("http://", "https://")):
        st.audio(recording_url)
        st.caption(f"Streaming recording from `{recording_url}`")
    else:
        wav_bytes = generate_synthetic_call_wav(call_id, call_status, duration_sec)
        st.audio(wav_bytes, format="audio/wav")
        st.caption("Synthetic telephony demo audio clip (replaces with cloud S3/GCS URL in live telephony mode).")

    raw_transcript = call_record.get("transcript")
    if isinstance(raw_transcript, str):
        try:
            transcript = json.loads(raw_transcript)
        except Exception:
            transcript = []
    elif isinstance(raw_transcript, list):
        transcript = raw_transcript
    else:
        transcript = []

    if not transcript:
        transcript = build_synthetic_transcript(
            call_status=call_status,
            failure_reason=failure_reason,
            conversion_status=bool(call_record.get("conversion_status", False)),
            customer_name=str(call_record.get("customer_name", "Customer")),
            campaign_id=str(call_record.get("campaign_id", "")),
        )

    st.markdown("**Conversation Transcript:**")
    for turn in transcript:
        speaker = turn.get("speaker", "System")
        ts = turn.get("time", "")
        msg = turn.get("text", "")
        if speaker == "AI Agent":
            with st.chat_message("assistant"):
                st.markdown(f"**AI Agent** `{ts}` — {msg}")
        elif speaker == "Customer":
            with st.chat_message("user"):
                st.markdown(f"**Customer** `{ts}` — {msg}")
        else:
            st.warning(f"**System Event** `{ts}` — {msg}")
