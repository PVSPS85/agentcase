"""Generated Itinerary screen (Page 3) for TravelPlanner AI."""

from __future__ import annotations

from typing import Any

import streamlit as st

from ui.services import generate_trip_from_request, save_or_update_trip
from ui.state import navigate_to


def _format_amount(amount: float | int | None, currency: str) -> str:
    """Format a numeric cost with currency, returning 'N/A' when missing."""
    if amount is None:
        return "N/A"
    numeric = float(amount)
    if numeric.is_integer():
        return f"{numeric:,.0f} {currency}"
    return f"{numeric:,.2f} {currency}"


def _render_empty_state() -> None:
    """Render empty state when neither trip_request nor active_trip exists."""
    st.info(
        "No trip has been planned yet. Fill out your destination, dates, budget, and "
        "interests to generate an itinerary."
    )
    if st.button("Go to Plan Your Trip", type="primary"):
        navigate_to("Plan Your Trip")


def _render_pending_request_state(trip_request: dict[str, Any]) -> None:
    """Render a submitted request when generation has not produced a trip."""
    origin = trip_request.get("origin", "—")
    destination = trip_request.get("destination", "—")
    start_date = trip_request.get("start_date", "—")
    end_date = trip_request.get("end_date", "—")
    num_days = trip_request.get("num_days", "—")
    num_travellers = trip_request.get("num_travellers", "—")
    budget = trip_request.get("budget", "—")
    interests = ", ".join(trip_request.get("interests", [])) or "—"

    with st.container(border=True):
        st.subheader(f"Trip Request: {origin} → {destination}")
        st.write(
            f"**Dates:** {start_date} to {end_date} ({num_days} day(s))  |  "
            f"**Travellers:** {num_travellers}  |  **Target Budget:** {budget}"
        )
        st.write(f"**Interests:** {interests}")

    st.info("No itinerary was generated. Retry the AI planner or edit your trip details.")

    col_retry, col_edit = st.columns([2, 1])
    with col_retry:
        if st.button("Retry AI Planning", type="primary"):
            with st.spinner("Planning your trip..."):
                generated_trip, notice = generate_trip_from_request(trip_request)
            if generated_trip is None:
                st.error(notice or "The AI planner could not generate a trip.")
            else:
                st.session_state.active_trip = generated_trip
                st.session_state.active_trip_id = generated_trip.get("id")
                st.session_state.thread_id = generated_trip.get("thread_id")
                st.session_state.generation_notice = notice
                st.rerun()
    with col_edit:
        if st.button("Edit Trip Details"):
            navigate_to("Plan Your Trip")


def _render_budget_section(active_trip: dict[str, Any]) -> None:
    """Render Section 1: Estimated Budget Breakdown & Comparison."""
    st.subheader("1. Estimated Budget Breakdown")
    breakdown = active_trip.get("budget_breakdown") or {}
    currency = str(
        breakdown.get("currency") or active_trip.get("currency") or "INR"
    )
    target_budget = breakdown.get("target_budget", active_trip.get("budget_amount"))
    categories: dict[str, float] = breakdown.get("categories") or {}

    estimated_total = breakdown.get("estimated_total")
    if estimated_total is None and categories:
        estimated_total = sum(float(v) for v in categories.values() if v is not None)

    col1, col2, col3 = st.columns(3)
    with col1:
        st.metric("Target Budget", _format_amount(target_budget, currency))
    with col2:
        st.metric("Estimated Total Cost", _format_amount(estimated_total, currency))
    with col3:
        if target_budget is not None and estimated_total is not None:
            diff = float(target_budget) - float(estimated_total)
            label = "Remaining Budget" if diff >= 0 else "Over Budget By"
            st.metric(label, _format_amount(abs(diff), currency))
        else:
            st.metric("Remaining / Difference", "N/A")

    if categories:
        cat_cols = st.columns(len(categories))
        for col, (cat_name, cat_value) in zip(cat_cols, categories.items()):
            with col:
                with st.container(border=True):
                    st.caption(cat_name)
                    st.write(f"**{_format_amount(cat_value, currency)}**")
    else:
        st.info("Detailed category breakdown is not available for this itinerary yet.")

    disclaimer = breakdown.get("disclaimer")
    st.caption(
        disclaimer
        or "Note: All figures are planning estimates, not live prices or bookings."
    )
    if breakdown.get("is_simulated"):
        st.caption("🏷️ Budget estimates use simulated travel-tool data")


def _render_weather_section(active_trip: dict[str, Any]) -> None:
    """Render Section 2: Weather Summary with graceful fallback."""
    st.subheader("2. Weather Summary")
    weather = active_trip.get("weather")

    if not weather or not isinstance(weather, dict) or weather.get("error"):
        st.info(
            "Weather forecast details are currently unavailable. Check local forecasts "
            "closer to your departure date."
        )
        return

    with st.container(border=True):
        temp = weather.get("temperature_range") or weather.get("temperature")
        condition = weather.get("condition")
        tip = weather.get("tip") or weather.get("summary")

        parts: list[str] = []
        if temp:
            parts.append(f"**Temperature:** {temp}")
        if condition:
            parts.append(f"**Conditions:** {condition}")
        if parts:
            st.write("  |  ".join(parts))
        if tip:
            st.caption(tip)
        if weather.get("simulated"):
            st.caption("🏷️ Simulated weather summary")
        if not parts and not tip:
            st.info("No weather details provided.")


def _render_transport_section(active_trip: dict[str, Any], currency: str) -> None:
    """Render the available transport estimate with a simulated-data badge."""
    st.subheader("3. Transport Estimate")
    options = active_trip.get("transport") or []
    if not options:
        st.info("No transport estimate is available for this itinerary.")
        return

    for opt in options:
        if not isinstance(opt, dict):
            continue
        with st.container(border=True):
            mode = opt.get("mode") or "Transport"
            provider = opt.get("provider")
            route = opt.get("route")
            duration = opt.get("duration")
            est_cost = opt.get("estimated_cost")
            is_simulated = opt.get("is_simulated", True)

            header_cols = st.columns([3, 1])
            with header_cols[0]:
                title_text = f"**{mode}**" + (f" — {provider}" if provider else "")
                st.markdown(title_text)
            with header_cols[1]:
                if is_simulated:
                    st.caption("🏷️ Simulated / Sample Data")

            details: list[str] = []
            if route:
                details.append(f"Route: {route}")
            if duration:
                details.append(f"Duration: {duration}")
            if est_cost is not None:
                details.append(f"Est. Cost: {_format_amount(est_cost, currency)}")
            if details:
                st.write("  |  ".join(details))
            if opt.get("summary"):
                st.caption(opt["summary"])


def _render_hotels_section(active_trip: dict[str, Any], currency: str) -> None:
    """Render accommodation estimates without implying specific hotel options."""
    st.subheader("4. Accommodation Estimate")
    hotels = active_trip.get("hotels") or []
    if not hotels:
        st.info("No accommodation estimate is available for this itinerary.")
        return

    for hotel in hotels:
        if not isinstance(hotel, dict):
            continue
        with st.container(border=True):
            name = hotel.get("name") or "Accommodation estimate"
            location = hotel.get("location")
            rating = hotel.get("rating")
            price_per_night = hotel.get("price_per_night")
            total_cost = hotel.get("total_cost")
            highlights = hotel.get("highlights")
            is_simulated = hotel.get("is_simulated", True)

            header_cols = st.columns([3, 1])
            with header_cols[0]:
                st.markdown(f"**{name}**" + (f" ({location})" if location else ""))
            with header_cols[1]:
                if is_simulated:
                    st.caption("🏷️ Simulated / Sample Data")

            meta: list[str] = []
            if rating:
                meta.append(f"Rating: {rating}")
            if price_per_night is not None:
                meta.append(
                    f"Est. Nightly: {_format_amount(price_per_night, currency)}"
                )
            if total_cost is not None:
                meta.append(f"Est. Stay Total: {_format_amount(total_cost, currency)}")
            if meta:
                st.write("  |  ".join(meta))
            if highlights:
                st.caption(highlights)
            if hotel.get("summary"):
                st.caption(hotel["summary"])


def _render_schedule_section(active_trip: dict[str, Any], currency: str) -> None:
    """Render Section 5: Day-by-Day Schedule aligned with Member 3's days contract."""
    st.subheader("5. Day-by-Day Schedule")
    raw_days = active_trip.get("days") or []
    if not raw_days:
        st.info("No daily activities scheduled yet.")
        return

    sorted_days = sorted(raw_days, key=lambda d: d.get("day_number", 0))
    for idx, day in enumerate(sorted_days):
        day_num = day.get("day_number", idx + 1)
        day_date = day.get("date")
        theme = day.get("theme")

        label_parts = [f"Day {day_num}"]
        if day_date:
            label_parts.append(str(day_date))
        if theme:
            label_parts.append(str(theme))

        with st.expander(" — ".join(label_parts), expanded=(idx == 0)):
            items = sorted(
                day.get("items") or [],
                key=lambda item: item.get("order_index", 0),
            )
            if not items:
                st.caption("No activities added for this day.")
                continue

            for item in items:
                with st.container(border=True):
                    title = item.get("title") or "Untitled Activity"
                    time_slot = item.get("time_slot")
                    category = item.get("category")
                    location = item.get("location")
                    description = item.get("description")
                    estimated_cost = item.get("estimated_cost")
                    notes = item.get("notes")

                    heading = f"**{time_slot}** — {title}" if time_slot else f"**{title}**"
                    st.markdown(heading)

                    meta_parts: list[str] = []
                    if category:
                        meta_parts.append(f"Category: {category}")
                    if location:
                        meta_parts.append(f"Location: {location}")
                    if estimated_cost is not None:
                        meta_parts.append(
                            f"Est. Cost: {_format_amount(estimated_cost, currency)}"
                        )
                    if meta_parts:
                        st.caption("  |  ".join(meta_parts))

                    if description:
                        st.write(description)
                    if notes:
                        st.caption(f"Note: {notes}")


def render_itinerary_page() -> None:
    """Render the Generated Itinerary page (Page 3)."""
    st.title("📅 Generated Itinerary")

    active_trip = st.session_state.get("active_trip")
    trip_request = st.session_state.get("trip_request")

    if active_trip is None and trip_request is None:
        _render_empty_state()
        return

    if active_trip is None and trip_request is not None:
        _render_pending_request_state(trip_request)
        return

    assert active_trip is not None

    generation_notice = st.session_state.get("generation_notice")
    if generation_notice:
        st.info(generation_notice)

    save_notice = st.session_state.get("save_notice")
    if save_notice:
        st.success(save_notice)
        st.session_state.save_notice = None

    if active_trip.get("is_sample_preview"):
        st.warning(
            "This is a sample preview, not a result generated by the AI planner."
        )

    currency = str(active_trip.get("currency") or "INR")
    title = active_trip.get("title") or "Your Trip Itinerary"
    origin = active_trip.get("origin")
    destination = active_trip.get("destination")
    start_date = active_trip.get("start_date")
    end_date = active_trip.get("end_date")
    num_days = active_trip.get("num_days")
    num_travellers = active_trip.get("num_travellers")
    summary = active_trip.get("summary")

    st.header(title)
    header_meta: list[str] = []
    if origin and destination:
        header_meta.append(f"**Route:** {origin} → {destination}")
    elif destination:
        header_meta.append(f"**Destination:** {destination}")
    if start_date and end_date:
        header_meta.append(f"**Dates:** {start_date} to {end_date}")
    if num_days:
        header_meta.append(f"**Duration:** {num_days} day(s)")
    if num_travellers:
        header_meta.append(f"**Travellers:** {num_travellers}")
    if header_meta:
        st.write("  |  ".join(header_meta))
    if summary:
        st.write(summary)
    warnings = active_trip.get("warnings") or []
    if isinstance(warnings, list):
        for warning in warnings:
            if warning:
                st.warning(str(warning))

    st.divider()
    _render_budget_section(active_trip)
    st.divider()
    _render_weather_section(active_trip)
    st.divider()
    _render_transport_section(active_trip, currency)
    st.divider()
    _render_hotels_section(active_trip, currency)
    st.divider()
    _render_schedule_section(active_trip, currency)

    st.divider()
    active_trip_id = st.session_state.get("active_trip_id")
    save_label = "💾 Update Saved Trip" if active_trip_id is not None else "💾 Save Trip"

    col_save, col_chat, col_edit = st.columns(3)
    with col_save:
        if st.button(save_label):
            try:
                saved_id, saved_thread = save_or_update_trip(
                    active_trip=active_trip,
                    chat_messages=st.session_state.get("chat_messages") or [],
                    trip_id=active_trip_id,
                    thread_id=st.session_state.get("thread_id"),
                )
                st.session_state.active_trip_id = saved_id
                st.session_state.thread_id = saved_thread
                st.session_state.save_notice = f"Trip saved successfully! (Trip ID: {saved_id})"
                st.rerun()
            except Exception as exc:
                st.error(f"Could not save trip: {exc}")
    with col_chat:
        if st.button("💬 Refine Plan in AI Chat", type="primary"):
            navigate_to("AI Assistant Chat")
    with col_edit:
        if st.button("✏️ Edit Trip Inputs"):
            navigate_to("Plan Your Trip")

