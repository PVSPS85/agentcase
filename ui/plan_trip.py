"""Plan Your Trip screen (Page 2) for TravelPlanner AI."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

import streamlit as st

from ui.services import generate_trip_from_request
from ui.state import navigate_to

COMMON_INTERESTS: list[str] = [
    "Beaches",
    "Sightseeing",
    "Food & Culinary",
    "Adventure",
    "Culture & History",
    "Nature & Wildlife",
    "Shopping",
    "Relaxation",
]

CURRENCIES: list[str] = ["INR", "USD", "EUR"]


def _parse_default_dates(
    existing_request: dict[str, Any] | None,
) -> tuple[date, date]:
    """Return default (start_date, end_date), pre-filling from existing_request if valid."""
    default_start = date.today() + timedelta(days=7)
    default_end = default_start + timedelta(days=2)

    if not existing_request:
        return default_start, default_end

    try:
        parsed_start = date.fromisoformat(str(existing_request.get("start_date", "")))
        parsed_end = date.fromisoformat(str(existing_request.get("end_date", "")))
        return parsed_start, parsed_end
    except ValueError:
        return default_start, default_end


def _split_interests(existing_interests: list[str]) -> tuple[list[str], str]:
    """Split saved interests into preset multiselect values and custom comma-separated text."""
    preset = [item for item in existing_interests if item in COMMON_INTERESTS]
    custom = [item for item in existing_interests if item not in COMMON_INTERESTS]
    return preset, ", ".join(custom)


def _merge_interests(selected: list[str], custom_text: str) -> list[str]:
    """Combine preset and custom comma-separated interests while preserving order."""
    merged: list[str] = []
    seen: set[str] = set()

    custom_items = [part.strip() for part in custom_text.split(",") if part.strip()]
    for item in [*selected, *custom_items]:
        key = item.lower()
        if key not in seen:
            seen.add(key)
            merged.append(item)
    return merged


def _validate_inputs(
    origin: str,
    destination: str,
    start_date: date,
    end_date: date,
    num_travellers: int,
    budget_amount: float,
    interests: list[str],
) -> list[str]:
    """Validate trip form inputs and return a list of user-friendly error messages."""
    errors: list[str] = []
    clean_origin = origin.strip()
    clean_destination = destination.strip()

    if not clean_origin:
        errors.append("Please enter a departure city.")
    if not clean_destination:
        errors.append("Please enter a destination.")
    if (
        clean_origin
        and clean_destination
        and clean_origin.lower() == clean_destination.lower()
    ):
        errors.append("Departure city and destination must be different.")

    if end_date < start_date:
        errors.append("End date cannot be earlier than start date.")
    elif end_date == start_date:
        errors.append("End date must be after start date.")
    else:
        num_days = (end_date - start_date).days + 1
        if num_days > 30:
            errors.append("Trip duration must be between 2 and 30 days.")

    if num_travellers < 1:
        errors.append("Number of travellers must be at least 1.")
    if budget_amount <= 0:
        errors.append("Total budget must be greater than 0.")
    if not interests:
        errors.append("Please select or enter at least one travel interest.")

    return errors


def render_plan_trip_page() -> None:
    """Render the structured trip intake form and handle submission."""
    st.title("📝 Plan Your Trip")
    st.caption(
        "Tell us where you're heading, your travel dates, budget, and interests so we can "
        "build your personalized itinerary."
    )

    existing: dict[str, Any] = st.session_state.get("trip_request") or {}
    default_start, default_end = _parse_default_dates(existing)
    default_preset_interests, default_custom_interests = _split_interests(
        existing.get("interests", [])
    )

    saved_currency = existing.get("currency", "INR")
    currency_index = (
        CURRENCIES.index(saved_currency) if saved_currency in CURRENCIES else 0
    )

    with st.form("trip_planner_form"):
        col_origin, col_dest = st.columns(2)
        with col_origin:
            origin = st.text_input(
                "Departure City *",
                value=str(existing.get("origin", "")),
                placeholder="e.g., Bengaluru",
            )
        with col_dest:
            destination = st.text_input(
                "Destination *",
                value=str(existing.get("destination", "")),
                placeholder="e.g., Goa",
            )

        col_start, col_end = st.columns(2)
        with col_start:
            start_date = st.date_input("Start Date *", value=default_start)
        with col_end:
            end_date = st.date_input("End Date *", value=default_end)

        if end_date > start_date:
            calculated_days = (end_date - start_date).days + 1
            st.caption(f"Calculated trip duration: **{calculated_days} day(s)**")
        elif end_date == start_date:
            st.caption("At least one night is required for a valid trip.")
        else:
            st.caption(
                "Calculated trip duration: **Invalid range** (end date is before start date)"
            )

        col_trav, col_budget, col_curr = st.columns([1, 2, 1])
        with col_trav:
            num_travellers = st.number_input(
                "Number of Travellers *",
                min_value=1,
                max_value=20,
                value=int(existing.get("num_travellers", 2)),
                step=1,
            )
        with col_budget:
            budget_amount = st.number_input(
                "Total Budget *",
                min_value=1000,
                value=int(existing.get("budget_amount", 25000)),
                step=500,
            )
        with col_curr:
            currency = st.selectbox(
                "Currency",
                options=CURRENCIES,
                index=currency_index,
            )

        selected_interests = st.multiselect(
            "Interests *",
            options=COMMON_INTERESTS,
            default=default_preset_interests,
        )
        custom_interests = st.text_input(
            "Additional Interests (optional, comma-separated)",
            value=default_custom_interests,
            placeholder="e.g., Nightlife, Photography, Museums",
        )

        submitted = st.form_submit_button("Generate Itinerary", type="primary")

    if submitted:
        combined_interests = _merge_interests(selected_interests, custom_interests)
        errors = _validate_inputs(
            origin=origin,
            destination=destination,
            start_date=start_date,
            end_date=end_date,
            num_travellers=int(num_travellers),
            budget_amount=float(budget_amount),
            interests=combined_interests,
        )

        if errors:
            for error_msg in errors:
                st.error(error_msg)
            return

        num_days = (end_date - start_date).days + 1
        trip_request = {
            "origin": origin.strip(),
            "destination": destination.strip(),
            "start_date": start_date.isoformat(),
            "end_date": end_date.isoformat(),
            "num_days": num_days,
            "num_travellers": int(num_travellers),
            "budget": f"{int(budget_amount)} {currency}",
            "budget_amount": float(budget_amount),
            "currency": currency,
            "interests": combined_interests,
        }
        st.session_state.trip_request = trip_request

        # Reset stale trip/chat state when starting a new planning request.
        st.session_state.active_trip = None
        st.session_state.active_trip_id = None
        st.session_state.thread_id = None
        st.session_state.chat_messages = []
        st.session_state.pending_proposal = None
        st.session_state.generation_notice = None
        st.session_state.save_notice = None

        with st.spinner("Planning your trip..."):
            generated_trip, notice = generate_trip_from_request(trip_request)

        if generated_trip is None:
            st.error(notice or "Unable to generate an itinerary. Please try again.")
            return

        st.session_state.active_trip = generated_trip
        st.session_state.active_trip_id = generated_trip.get("id")
        st.session_state.thread_id = generated_trip.get("thread_id")
        st.session_state.generation_notice = notice
        navigate_to("Generated Itinerary")

