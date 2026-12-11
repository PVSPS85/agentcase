"""Session state initialization and navigation helpers for TravelPlanner AI."""

from __future__ import annotations

import streamlit as st

VALID_PAGES: list[str] = [
    "Home",
    "Plan Your Trip",
    "Generated Itinerary",
    "AI Assistant Chat",
]


def init_session_state() -> None:
    """Initialize all required st.session_state keys with sensible defaults."""
    defaults = {
        "current_page": "Home",
        "trip_request": None,
        "active_trip": None,
        "chat_messages": [],
        "active_trip_id": None,
        "thread_id": None,
        "pending_proposal": None,
        "generation_notice": None,
        "save_notice": None,
    }
    for key, default_value in defaults.items():
        if key not in st.session_state:
            # Copy mutable defaults so sessions never share list/dict instances.
            st.session_state[key] = (
                default_value.copy()
                if isinstance(default_value, (list, dict))
                else default_value
            )


def navigate_to(page: str) -> None:
    """Switch the active page and trigger a Streamlit rerun."""
    if page not in VALID_PAGES:
        raise ValueError(f"Unsupported page '{page}'. Expected one of {VALID_PAGES}.")
    st.session_state.current_page = page
    st.rerun()

