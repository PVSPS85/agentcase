"""UI package for the TravelPlanner AI Streamlit frontend."""

from ui.chat import render_chat_page
from ui.home import render_home_page
from ui.itinerary import render_itinerary_page
from ui.plan_trip import render_plan_trip_page
from ui.services import (
    TripStorageService,
    apply_confirmed_replan,
    fetch_saved_trips,
    generate_trip_from_request,
    get_storage_mode,
    open_saved_trip,
    remove_saved_trip,
    request_trip_modification,
    save_or_update_trip,
)
from ui.state import VALID_PAGES, init_session_state, navigate_to

__all__ = [
    "TripStorageService",
    "VALID_PAGES",
    "apply_confirmed_replan",
    "fetch_saved_trips",
    "generate_trip_from_request",
    "get_storage_mode",
    "init_session_state",
    "navigate_to",
    "open_saved_trip",
    "remove_saved_trip",
    "render_chat_page",
    "render_home_page",
    "render_itinerary_page",
    "render_plan_trip_page",
    "request_trip_modification",
    "save_or_update_trip",
]

