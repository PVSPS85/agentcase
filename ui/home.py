"""Home / Landing screen (Page 1) for TravelPlanner AI."""

from __future__ import annotations

import streamlit as st

from ui.state import navigate_to


def render_home_page() -> None:
    """Render the TravelPlanner AI landing page with overview and CTA."""
    st.title("✈️ TravelPlanner AI")
    st.subheader("Your personal AI-powered trip planning assistant")

    st.markdown(
        """
        Plan a complete, day-by-day trip in minutes. **TravelPlanner AI** understands your
        travel preferences—origin, destination, dates, group size, budget, and interests—then
        checks transport options, hotels, weather forecasts, and estimated costs to build a
        tailored itinerary you can refine anytime through chat.
        """
    )

    st.info(
        "**MVP Note:** TravelPlanner AI provides planning estimates, suggested itineraries, "
        "and budget guidance rather than live ticket or hotel bookings."
    )

    st.markdown("### What You Can Do")
    col1, col2, col3 = st.columns(3)

    with col1:
        with st.container(border=True):
            st.markdown("#### 🗺️ Smart Trip Planning")
            st.write(
                "Enter your destination, dates, travellers, and interests to generate a "
                "structured day-by-day itinerary with transport and stay ideas."
            )

    with col2:
        with st.container(border=True):
            st.markdown("#### 💰 Budget & Weather Insights")
            st.write(
                "Review estimated costs across transport, lodging, and activities alongside "
                "destination weather expectations before you travel."
            )

    with col3:
        with st.container(border=True):
            st.markdown("#### 💬 Interactive AI Replanning")
            st.write(
                "Chat with the AI assistant to swap activities, adjust your pace, or update "
                "plans on the fly without starting from scratch."
            )

    st.markdown("---")
    if st.button("Plan Your Trip", type="primary", use_container_width=False):
        navigate_to("Plan Your Trip")

