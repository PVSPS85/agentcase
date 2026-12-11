"""AI Assistant Chat screen (Page 4) for TravelPlanner AI."""

from __future__ import annotations

from typing import Any

import streamlit as st

from ui.services import apply_confirmed_replan, request_trip_modification
from ui.state import navigate_to

QUICK_SUGGESTIONS: list[str] = [
    "Make it cheaper",
    "Replace the hotel",
    "Add more food & local spots",
    "Relax the schedule",
]


def _format_currency(amount: float | int | None, currency: str) -> str:
    """Format a numeric amount with currency."""
    if amount is None:
        return "N/A"
    numeric = float(amount)
    if numeric.is_integer():
        return f"{numeric:,.0f} {currency}"
    return f"{numeric:,.2f} {currency}"


def _submit_user_message(user_text: str, active_trip: dict[str, Any]) -> None:
    """Append user message, request a modification proposal, and append assistant reply."""
    st.session_state.chat_messages.append({"role": "user", "content": user_text})
    proposal, error_msg = request_trip_modification(
        user_text, active_trip, st.session_state.chat_messages
    )

    if error_msg or proposal is None:
        st.session_state.chat_messages.append(
            {
                "role": "assistant",
                "content": error_msg or "Unable to process that request right now.",
            }
        )
        return

    st.session_state.pending_proposal = proposal

    delta = proposal.get("budget_delta")
    currency = proposal.get("currency") or "INR"
    if isinstance(delta, (int, float)) and delta < 0:
        impact_text = f"Estimated total decreases by {_format_currency(abs(delta), currency)}."
    elif isinstance(delta, (int, float)) and delta > 0:
        impact_text = f"Estimated total increases by {_format_currency(delta, currency)}."
    elif isinstance(delta, (int, float)):
        impact_text = "No change to estimated total cost."
    else:
        impact_text = "Budget impact is unavailable."

    st.session_state.chat_messages.append(
        {
            "role": "assistant",
            "content": (
                f"{proposal['summary']} {impact_text} Please review the proposal below "
                "and click **Confirm & Apply Change** or **Discard Proposal**."
            ),
        }
    )


def _render_no_active_trip_guard() -> None:
    """Render guard message when user opens chat before generating/loading a trip."""
    st.info(
        "You need an active itinerary before chatting with the AI assistant. "
        "Plan a trip or open a saved trip first."
    )
    col1, col2 = st.columns(2)
    with col1:
        if st.button("📝 Plan Your Trip", type="primary"):
            navigate_to("Plan Your Trip")
    with col2:
        if st.button("📅 Generated Itinerary"):
            navigate_to("Generated Itinerary")


def _render_trip_context_header(active_trip: dict[str, Any]) -> None:
    """Render a compact summary bar for the active trip."""
    title = active_trip.get("title") or "Active Trip"
    origin = active_trip.get("origin")
    destination = active_trip.get("destination")
    num_days = active_trip.get("num_days")
    breakdown = active_trip.get("budget_breakdown") or {}
    currency = str(breakdown.get("currency") or active_trip.get("currency") or "INR")
    target = breakdown.get("target_budget", active_trip.get("budget_amount"))
    est_total = breakdown.get("estimated_total")

    with st.container(border=True):
        col_info, col_btn = st.columns([3, 1])
        with col_info:
            route = f"{origin} → {destination}" if origin and destination else (destination or "")
            st.markdown(f"**{title}**" + (f" ({route})" if route else ""))
            meta: list[str] = []
            if num_days:
                meta.append(f"Duration: {num_days} day(s)")
            meta.append(f"Target: {_format_currency(target, currency)}")
            meta.append(f"Est. Total: {_format_currency(est_total, currency)}")
            st.caption("  |  ".join(meta))
        with col_btn:
            if st.button("View Full Itinerary"):
                navigate_to("Generated Itinerary")


def _render_pending_proposal(proposal: dict[str, Any]) -> None:
    """Render the human-in-the-loop confirmation card for a proposed trip change."""
    currency = str(proposal.get("currency") or "INR")
    raw_delta = proposal.get("budget_delta")
    delta = float(raw_delta) if isinstance(raw_delta, (int, float)) else None
    if delta is not None and delta < 0:
        delta_label = f"-{_format_currency(abs(delta), currency)} (Savings)"
    elif delta is not None and delta > 0:
        delta_label = f"+{_format_currency(delta, currency)}"
    elif delta is not None:
        delta_label = f"0 {currency} (No cost change)"
    else:
        delta_label = "Unavailable"

    with st.container(border=True):
        st.subheader("Proposed Itinerary Update (Awaiting Confirmation)")
        st.write(proposal.get("summary", "Proposed update ready."))
        st.caption(f"Estimated Budget Impact: **{delta_label}**")

        col_confirm, col_discard = st.columns(2)
        with col_confirm:
            if st.button("✅ Confirm & Apply Change", type="primary"):
                messages = list(st.session_state.get("chat_messages") or [])
                messages.append(
                    {
                        "role": "assistant",
                        "content": "Changes confirmed and applied to your saved itinerary.",
                    }
                )
                try:
                    updated_trip, saved_thread = apply_confirmed_replan(
                        proposal,
                        messages,
                    )
                except Exception as exc:
                    st.error(f"Could not apply the proposed changes: {exc}")
                else:
                    st.session_state.active_trip = updated_trip
                    st.session_state.active_trip_id = proposal["trip_id"]
                    st.session_state.thread_id = saved_thread
                    st.session_state.chat_messages = messages
                    st.session_state.pending_proposal = None
                    st.rerun()
        with col_discard:
            if st.button("❌ Discard Proposal"):
                st.session_state.chat_messages.append(
                    {
                        "role": "assistant",
                        "content": "Proposal discarded. Your active itinerary remains unchanged.",
                    }
                )
                st.session_state.pending_proposal = None
                st.rerun()


def render_chat_page() -> None:
    """Render the AI Assistant Chat page (Page 4)."""
    st.title("💬 AI Assistant Chat")

    active_trip = st.session_state.get("active_trip")
    if active_trip is None:
        _render_no_active_trip_guard()
        return

    _render_trip_context_header(active_trip)

    st.caption("Quick suggestions:")
    chip_cols = st.columns(len(QUICK_SUGGESTIONS))
    for col, suggestion in zip(chip_cols, QUICK_SUGGESTIONS):
        with col:
            if st.button(suggestion, key=f"chip_{suggestion}"):
                _submit_user_message(suggestion, active_trip)
                st.rerun()

    st.divider()

    messages = st.session_state.get("chat_messages") or []
    if not messages:
        with st.chat_message("assistant"):
            st.write(
                "Hi! I can help you refine your active itinerary—ask me to lower costs, "
                "swap hotels, add food spots, or adjust your daily pace. Any proposed "
                "changes will ask for your confirmation before updating the plan."
            )
    else:
        for msg in messages:
            with st.chat_message(msg["role"]):
                st.write(msg["content"])

    pending_proposal = st.session_state.get("pending_proposal")
    if pending_proposal is not None:
        _render_pending_proposal(pending_proposal)

    if user_input := st.chat_input("Ask the AI assistant to modify your trip..."):
        _submit_user_message(user_input, active_trip)
        st.rerun()

