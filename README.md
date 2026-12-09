# TravelPlanner AI — Frontend (`member-4/frontend`)

Streamlit multi-screen frontend for the **AI Travel Planner Agent** MVP.

## Frontend Architecture

- `app.py` — Main Streamlit entry point, sidebar navigation, and **"My Trips"** saved-trips panel.
- `ui/state.py` — `st.session_state` initialization and page-routing helpers (`VALID_PAGES`, `init_session_state`, `navigate_to`).
- `ui/home.py` — **Page 1 (Home)**: Overview, MVP planning-estimate notice, feature cards, and `"Plan Your Trip"` CTA.
- `ui/plan_trip.py` — **Page 2 (Plan Your Trip)**: Structured trip intake form (`origin`, `destination`, `start_date`, `end_date`, `num_travellers`, `budget`, `currency`, `interests`) with validation and pre-fill support.
- `ui/itinerary.py` — **Page 3 (Generated Itinerary)**: 5-section itinerary view (Budget Breakdown, Weather Summary, Transport Options, Hotel Recommendations, Day-by-Day Schedule) with visible `"Simulated / Sample Data"` badges and Save/Update actions.
- `ui/chat.py` — **Page 4 (AI Assistant Chat)**: Quick-suggestion chips, chat history, and human-in-the-loop `"Confirm & Apply Change"` / `"Discard Proposal"` confirmation flow.
- `ui/services.py` — Integration adapter for Member 3's SQLite backend (`backend.services` / `backend.models`) and Member 1's AI agent (`agent`).
- `tests/test_frontend.py` — Automated `unittest` + `streamlit.testing.v1.AppTest` suite.

## Integration Behavior

`ui/services.py` automatically detects `backend` (Member 3) and `agent` (Member 1) at runtime once merged onto `integration`:
- **When `backend` is present:** Trips and chat histories are persisted to SQLite via `backend.services`.
- **When `agent` is present:** Trip generation and chat modifications call Member 1's agent entry points.
- **When run standalone on `member-4/frontend`:** Uses session-scoped fallback storage and clearly labeled simulated/sample data (`is_sample_preview=True`, `🏷️ Simulated / Sample Data`) so all 4 screens can be tested end-to-end.

## Prerequisites & Local Setup

- **Python:** 3.10+
- Install dependencies:

```bash
pip install -r requirements.txt
```

## Running the App

```bash
streamlit run app.py
```

## Running Frontend Tests

```bash
python -m py_compile app.py ui/*.py tests/test_frontend.py
python -m unittest discover -s tests -v
```
