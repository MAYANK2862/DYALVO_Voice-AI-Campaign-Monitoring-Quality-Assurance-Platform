"""Main Streamlit entrypoint for the Voice AI Campaign Monitoring & Operations Platform."""

from pathlib import Path
import streamlit as st

from config import APP_TITLE
from database.db_connection import test_connection
from database.seed_data import seed_database
from modules import (
    alerts,
    analytics,
    campaigns,
    dashboard,
    data_validation,
    failed_calls,
    process_improvements,
    qa_testing,
    reports,
    tickets,
)
from utils.helpers import inject_saas_styles, render_brand_header, render_sidebar_brand

_LOGO_PNG = Path(__file__).resolve().parent / "static" / "dyalvo_logo.png"

st.set_page_config(
    page_title=APP_TITLE,
    page_icon=str(_LOGO_PNG) if _LOGO_PNG.exists() else "📞",
    layout="wide",
    initial_sidebar_state="expanded",
)


def _ensure_database_ready() -> tuple[bool, str]:
    """Verify PostgreSQL connectivity and ensure synthetic dataset is seeded once."""
    ok, info = test_connection()
    if not ok:
        return False, info

    if "db_seeded" not in st.session_state:
        seed_database(force_reset=False)
        st.session_state["db_seeded"] = True
    return True, info


def main() -> None:
    """Render sidebar navigation and route to the active operations module."""
    inject_saas_styles()

    with st.sidebar:
        render_sidebar_brand()
        st.divider()

        ok, db_info = _ensure_database_ready()
        if ok:
            st.success("PostgreSQL Connected")
        else:
            st.error("PostgreSQL Disconnected")
            st.caption(f"Details: {db_info}")

        pages = {
            "Overview Dashboard": dashboard.render,
            "Campaign Monitoring": campaigns.render,
            "Failed Call Analysis": failed_calls.render,
            "Alerts Center": alerts.render,
            "Ticket Management": tickets.render,
            "QA & Testing": qa_testing.render,
            "Data Import & Validation": data_validation.render,
            "SQL Analytics": analytics.render,
            "Reports": reports.render,
            "Process Improvements": process_improvements.render,
        }
        selected_page = st.radio("Operations Navigation", list(pages.keys()), index=0)

        st.divider()
        st.caption("Synthetic Demo Environment")
        st.caption("All client, customer & phone records are 100% synthetic.")

    if not ok:
        st.error(
            "Unable to connect to PostgreSQL. Verify Docker / PostgreSQL is running and check config.py settings."
        )
        return

    render_brand_header()
    pages[selected_page]()


if __name__ == "__main__":
    main()
