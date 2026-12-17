"""Operational Ticket Management module with QA closure gate enforcement."""

from datetime import date, datetime, timedelta
import plotly.express as px
import streamlit as st

from config import (
    ASSIGNED_TEAMS,
    QA_GATE_CATEGORIES,
    TICKET_CATEGORIES,
    TICKET_PRIORITIES,
    TICKET_STATUSES,
)
from database.db_connection import execute_query, execute_returning_one, fetch_df, fetch_one
from utils.calculations import calculate_percentage
from utils.helpers import render_kpi_card, render_section_header


def has_passed_qa(ticket_id: str) -> bool:
    """Check whether the given ticket has a Passing QA record."""
    row = fetch_one(
        """
        SELECT test_id
        FROM qa_tests
        WHERE ticket_id = %s AND test_result = 'Passed'
        ORDER BY test_date DESC
        LIMIT 1
        """,
        (ticket_id,),
    )
    return row is not None


def can_complete_ticket(ticket_id: str, ticket_category: str) -> tuple[bool, str]:
    """Enforce business rule: Campaign Setup / Campaign Changes require Passed QA before completion."""
    if ticket_category in QA_GATE_CATEGORIES and not has_passed_qa(ticket_id):
        return (
            False,
            f"Blocked by QA Gate: Tickets in '{ticket_category}' cannot be marked Completed until a QA test passes in the QA & Testing module.",
        )
    return True, "Eligible for completion."


def render() -> None:
    """Render the Operational Ticket Management page."""
    st.title("Operational Ticket Management")
    st.caption(
        "Manage campaign setup, AI agent issues, data imports, and product bugs with overdue tracking and QA closure rules."
    )

    campaigns_df = fetch_df("SELECT campaign_id, campaign_name FROM campaigns ORDER BY campaign_id")
    if campaigns_df.empty:
        st.warning("No campaigns found in database.")
        return

    tickets_df = fetch_df(
        """
        SELECT
            t.ticket_id,
            t.ticket_title,
            t.description,
            t.ticket_category,
            t.campaign_id,
            c.campaign_name,
            t.priority,
            t.assigned_team,
            t.created_date,
            t.due_date,
            t.ticket_status,
            t.resolution_notes,
            t.updated_at,
            CASE
                WHEN t.ticket_status != 'Completed' AND t.due_date < CURRENT_DATE THEN TRUE
                ELSE FALSE
            END AS is_overdue
        FROM tickets t
        JOIN campaigns c ON t.campaign_id = c.campaign_id
        ORDER BY
            CASE WHEN t.ticket_status != 'Completed' AND t.due_date < CURRENT_DATE THEN 0 ELSE 1 END,
            t.due_date ASC,
            t.ticket_id DESC
        """
    )

    total_tickets = len(tickets_df)
    completed_tickets = int((tickets_df["ticket_status"] == "Completed").sum()) if total_tickets else 0
    overdue_tickets = int(tickets_df["is_overdue"].sum()) if total_tickets else 0
    open_active = total_tickets - completed_tickets
    completion_pct = calculate_percentage(completed_tickets, total_tickets)

    k1, k2, k3, k4 = st.columns(4)
    with k1:
        render_kpi_card("Total Tickets", f"{total_tickets}", "All operational requests")
    with k2:
        render_kpi_card("Open / Active", f"{open_active}", "Pending completion")
    with k3:
        render_kpi_card("Overdue Tickets", f"{overdue_tickets}", "Past due date & unclosed")
    with k4:
        render_kpi_card("Completion Rate", f"{completion_pct:.1f}%", f"{completed_tickets} completed")

    tab_view, tab_create, tab_update = st.tabs(
        ["Ticket Queue & Stats", "Create New Ticket", "Update / Assign / Close Ticket"]
    )

    # --- TAB 1: Search, Filter, Overdue View & Stats ---
    with tab_view:
        f1, f2, f3, f4 = st.columns([1.4, 1.0, 1.0, 0.9])
        with f1:
            search_q = st.text_input("Search Tickets (ID, Title, Campaign)", key="tkt_search").strip().lower()
        with f2:
            cat_filter = st.multiselect("Category", options=list(TICKET_CATEGORIES), default=[], key="tkt_cat")
        with f3:
            status_filter = st.multiselect("Status", options=list(TICKET_STATUSES), default=[], key="tkt_stat")
        with f4:
            only_overdue = st.checkbox("Overdue Only", value=False, key="tkt_overdue")

        view_df = tickets_df.copy()
        if search_q:
            mask = (
                view_df["ticket_id"].str.lower().str.contains(search_q, na=False)
                | view_df["ticket_title"].str.lower().str.contains(search_q, na=False)
                | view_df["campaign_id"].str.lower().str.contains(search_q, na=False)
            )
            view_df = view_df[mask]
        if cat_filter:
            view_df = view_df[view_df["ticket_category"].isin(cat_filter)]
        if status_filter:
            view_df = view_df[view_df["ticket_status"].isin(status_filter)]
        if only_overdue:
            view_df = view_df[view_df["is_overdue"]]

        render_section_header(f"Tickets ({len(view_df)} shown)")
        display_cols = [
            "ticket_id",
            "ticket_title",
            "ticket_category",
            "campaign_id",
            "priority",
            "assigned_team",
            "created_date",
            "due_date",
            "ticket_status",
            "is_overdue",
            "resolution_notes",
        ]
        st.dataframe(view_df[display_cols], use_container_width=True, hide_index=True)

        c_left, c_right = st.columns(2)
        with c_left:
            render_section_header("Tickets by Status")
            if not tickets_df.empty:
                st_counts = tickets_df.groupby("ticket_status", as_index=False).size()
                fig_s = px.bar(
                    st_counts,
                    x="ticket_status",
                    y="size",
                    color="ticket_status",
                    labels={"ticket_status": "Status", "size": "Tickets"},
                )
                fig_s.update_layout(height=300, showlegend=False, margin=dict(l=10, r=10, t=15, b=10))
                st.plotly_chart(fig_s, use_container_width=True)
        with c_right:
            render_section_header("Tickets by Category")
            if not tickets_df.empty:
                cat_counts = tickets_df.groupby("ticket_category", as_index=False).size()
                fig_c = px.bar(
                    cat_counts.sort_values("size", ascending=True),
                    x="size",
                    y="ticket_category",
                    orientation="h",
                    labels={"ticket_category": "Category", "size": "Tickets"},
                )
                fig_c.update_layout(height=300, margin=dict(l=10, r=10, t=15, b=10))
                st.plotly_chart(fig_c, use_container_width=True)

    # --- TAB 2: Create Ticket ---
    with tab_create:
        render_section_header("Log New Operational Ticket")
        with st.form("create_ticket_form", clear_on_submit=True):
            title = st.text_input("Ticket Title *", placeholder="e.g. Configure outbound retry rules for CMP-102")
            desc = st.text_area("Description *", placeholder="Describe operational issue, expected change, or client request...")
            c1, c2, c3 = st.columns(3)
            with c1:
                category = st.selectbox("Category", list(TICKET_CATEGORIES))
                priority = st.selectbox("Priority", list(TICKET_PRIORITIES), index=1)
            with c2:
                campaign_id = st.selectbox(
                    "Campaign",
                    options=campaigns_df["campaign_id"].tolist(),
                    format_func=lambda cid: f"{cid} — {campaigns_df.loc[campaigns_df['campaign_id'] == cid, 'campaign_name'].values[0]}",
                )
                team = st.selectbox("Assign Team", list(ASSIGNED_TEAMS))
            with c3:
                created_dt = st.date_input("Created Date", value=date.today())
                due_dt = st.date_input("Due Date", value=date.today() + timedelta(days=3))

            submitted = st.form_submit_button("Create Ticket", type="primary")
            if submitted:
                if not title.strip() or not desc.strip():
                    st.error("Ticket Title and Description are required.")
                elif due_dt < created_dt:
                    st.error("Due Date cannot be earlier than Created Date.")
                else:
                    created = execute_returning_one(
                        """
                        INSERT INTO tickets (
                            ticket_title, description, ticket_category, campaign_id,
                            priority, assigned_team, created_date, due_date, ticket_status, resolution_notes
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'Open', '')
                        RETURNING ticket_id
                        """,
                        (title.strip(), desc.strip(), category, campaign_id, priority, team, created_dt, due_dt),
                    )
                    st.success(f"Ticket {created['ticket_id']} created successfully!")
                    st.rerun()

    # --- TAB 3: Update / Assign / Close ---
    with tab_update:
        render_section_header("Update Existing Ticket")
        if tickets_df.empty:
            st.info("No tickets available to update.")
        else:
            selected_tid = st.selectbox(
                "Select Ticket ID",
                options=tickets_df["ticket_id"].tolist(),
                format_func=lambda tid: (
                    f"{tid} | {tickets_df.loc[tickets_df['ticket_id'] == tid, 'ticket_status'].values[0]} | "
                    f"{tickets_df.loc[tickets_df['ticket_id'] == tid, 'ticket_title'].values[0]}"
                ),
                key="update_tkt_selector",
            )
            current = tickets_df[tickets_df["ticket_id"] == selected_tid].iloc[0]

            if current["ticket_category"] in QA_GATE_CATEGORIES:
                passed = has_passed_qa(selected_tid)
                if passed:
                    st.success(f"QA Check Status for {selected_tid}: PASSED (Eligible to mark Completed).")
                else:
                    st.warning(
                        f"QA Gate Active: '{current['ticket_category']}' tickets require a Passing QA check before marking Completed."
                    )

            with st.form("update_ticket_form"):
                u1, u2, u3 = st.columns(3)
                with u1:
                    new_status = st.selectbox(
                        "Ticket Status",
                        list(TICKET_STATUSES),
                        index=list(TICKET_STATUSES).index(current["ticket_status"]),
                    )
                with u2:
                    team_idx = list(ASSIGNED_TEAMS).index(current["assigned_team"]) if current["assigned_team"] in ASSIGNED_TEAMS else 0
                    new_team = st.selectbox("Assigned Team", list(ASSIGNED_TEAMS), index=team_idx)
                with u3:
                    prio_idx = list(TICKET_PRIORITIES).index(current["priority"])
                    new_priority = st.selectbox("Priority", list(TICKET_PRIORITIES), index=prio_idx)

                new_notes = st.text_area("Resolution Notes", value=current["resolution_notes"] or "")
                save_btn = st.form_submit_button("Save Ticket Changes", type="primary")

                if save_btn:
                    if new_status == "Completed":
                        allowed, msg = can_complete_ticket(selected_tid, current["ticket_category"])
                        if not allowed:
                            st.error(msg)
                            st.stop()

                    execute_query(
                        """
                        UPDATE tickets
                        SET ticket_status = %s,
                            assigned_team = %s,
                            priority = %s,
                            resolution_notes = %s,
                            updated_at = %s
                        WHERE ticket_id = %s
                        """,
                        (new_status, new_team, new_priority, new_notes.strip(), datetime.now(), selected_tid),
                    )
                    st.success(f"Ticket {selected_tid} updated to '{new_status}'.")
                    st.rerun()
