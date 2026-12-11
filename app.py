"""Main Streamlit entry point for TravelPlanner AI."""

from __future__ import annotations

import streamlit as st

from ui.chat import render_chat_page
from ui.home import render_home_page
from ui.itinerary import render_itinerary_page
from ui.plan_trip import render_plan_trip_page
from ui.services import (
    fetch_saved_trips,
    get_storage_mode,
    open_saved_trip,
    remove_saved_trip,
)
from ui.state import VALID_PAGES, init_session_state


def _render_sidebar() -> None:
    """Render sidebar branding, 4-screen navigation, and saved trips list."""
    with st.sidebar:
        st.title("✈️ TravelPlanner AI")
        st.caption("AI Travel Planner MVP")

        current_page = st.session_state.current_page
        selected_page = st.radio(
            "Navigation",
            options=VALID_PAGES,
            index=VALID_PAGES.index(current_page),
        )
        if selected_page != current_page:
            st.session_state.current_page = selected_page
            st.rerun()

        st.divider()
        st.subheader("My Trips")
        storage_mode = get_storage_mode()
        if storage_mode == "sqlite":
            st.caption("Storage: SQLite Database")
        else:
            st.caption("Storage: Session Storage (not persistent)")

        try:
            saved_trips = fetch_saved_trips()
        except Exception as exc:
            st.error(f"Could not load saved trips: {exc}")
            saved_trips = []

        if not saved_trips:
            st.caption("No saved trips yet")
            return

        for trip in saved_trips:
            trip_id = trip["id"]
            title = trip.get("title") or trip.get("destination") or f"Trip #{trip_id}"
            num_days = trip.get("num_days", "?")
            with st.container(border=True):
                st.markdown(f"**{title}**")
                st.caption(f"{trip.get('destination', '')} · {num_days} day(s)")
                col_open, col_del = st.columns([3, 1])
                with col_open:
                    if st.button("Open", key=f"open_trip_{trip_id}"):
                        try:
                            loaded_trip, loaded_msgs, loaded_thread = open_saved_trip(
                                trip_id
                            )
                            if loaded_trip is None:
                                st.error("Saved trip could not be found.")
                            else:
                                st.session_state.active_trip = loaded_trip
                                st.session_state.active_trip_id = trip_id
                                st.session_state.thread_id = loaded_thread
                                st.session_state.chat_messages = loaded_msgs
                                st.session_state.pending_proposal = None
                                st.session_state.generation_notice = None
                                st.session_state.save_notice = None
                                st.session_state.current_page = "Generated Itinerary"
                                st.rerun()
                        except Exception as exc:
                            st.error(f"Failed to open trip: {exc}")
                with col_del:
                    if st.button("🗑️", key=f"delete_trip_{trip_id}"):
                        try:
                            remove_saved_trip(trip_id)
                            if st.session_state.get("active_trip_id") == trip_id:
                                st.session_state.active_trip = None
                                st.session_state.active_trip_id = None
                                st.session_state.thread_id = None
                                st.session_state.chat_messages = []
                                st.session_state.pending_proposal = None
                            st.rerun()
                        except Exception as exc:
                            st.error(f"Failed to delete trip: {exc}")


def main() -> None:
    """Configure the Streamlit app, initialize state, and route to the active page."""
    st.set_page_config(
        page_title="TravelPlanner AI",
        page_icon="✈️",
        layout="wide",
    )
    init_session_state()
    _render_sidebar()

    current_page = st.session_state.current_page
    if current_page == "Home":
        render_home_page()
    elif current_page == "Plan Your Trip":
        render_plan_trip_page()
    elif current_page == "Generated Itinerary":
        render_itinerary_page()
    elif current_page == "AI Assistant Chat":
        render_chat_page()


if __name__ == "__main__":
    main()

