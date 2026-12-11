"""Automated UI and service-wiring tests for the TravelPlanner AI Streamlit frontend."""

from __future__ import annotations

import sys
import types
import unittest
import os
import tempfile
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from ai_agent.database_service import create_trip_with_agent as _real_create_trip_with_agent

APP_PATH = str(Path(__file__).resolve().parents[1] / "app.py")


class _FakeGraph:
    def invoke(self, payload: dict[str, object]) -> dict[str, object]:
        request = str(payload.get("user_request", "")).lower()
        cheaper = "cheaper" in request
        budget = 20000.0 if cheaper else 25000.0
        total = 15000.0 if cheaper else 20000.0
        activity = "Visit a local market" if cheaper else "Visit a local museum"
        return {
            "status": "complete",
            "message": "AI-generated itinerary estimate.",
            "updated_trip_context": {
                "departure_city": "Bengaluru",
                "destination": "Goa",
                "start_date": "2027-01-02",
                "end_date": "2027-01-04",
                "traveller_count": 2,
                "budget_amount": budget,
                "budget_currency": "INR",
                "interests": ["Beaches"],
            },
            "itinerary": [
                {"date": "2027-01-02", "activities": [activity]},
                {"date": "2027-01-03", "activities": ["Explore the coast"]},
                {"date": "2027-01-04", "activities": ["Visit a local market"]},
            ],
            "travel_data": {
                "transport": {
                    "provider": "sample_transport",
                    "simulated": True,
                    "summary": "SIMULATED transport estimate.",
                    "estimated_cost": 5000.0,
                    "currency": "INR",
                },
                "lodging": {
                    "provider": "sample_lodging",
                    "simulated": True,
                    "summary": "SIMULATED accommodation estimate.",
                    "estimated_cost": total - 5000.0,
                    "currency": "INR",
                },
                "weather": {
                    "provider": "sample_weather",
                    "simulated": True,
                    "summary": "SIMULATED weather summary.",
                    "estimated_cost": None,
                    "currency": None,
                },
            },
            "cost_estimate": {
                "total_amount": total,
                "currency": "INR",
                "breakdown": {
                    "transport": 5000.0,
                    "lodging": total - 5000.0,
                },
                "budget_amount": budget,
                "is_simulated": True,
                "disclaimer": "Illustrative simulated estimates, not bookable prices.",
            },
            "warnings": ["Verify local schedules."],
            "error": None,
        }


def _fill_and_submit_valid_trip(at):
    """Helper to navigate to Plan Your Trip and submit a valid trip request."""
    at.sidebar.radio[0].set_value("Plan Your Trip").run()
    at.text_input[0].input("Bengaluru")
    at.text_input[1].input("Goa")
    at.multiselect[0].select("Beaches")
    at.button[0].click().run()
    return at


class TestFrontendApp(unittest.TestCase):
    """End-to-end Streamlit AppTest suite for all 4 MVP screens."""

    def setUp(self) -> None:
        from streamlit.testing.v1 import AppTest

        globals()["AppTest"] = AppTest
        self._temp_dir = tempfile.TemporaryDirectory()
        self.agent_requests: list[str] = []
        self.agent_interests: list[list[str] | None] = []
        self._db_env = patch.dict(
            os.environ,
            {"DB_PATH": str(Path(self._temp_dir.name) / "frontend.sqlite")},
        )
        self._db_env.start()
        self._create_patch = patch(
            "ai_agent.database_service.create_trip_with_agent",
            side_effect=self._create_with_fake_graph,
        )
        self._create_patch.start()
        self._graph_patch = patch(
            "ai_agent.database_service.build_travel_planner_graph",
            side_effect=lambda: _FakeGraph(),
        )
        self._graph_patch.start()

    def tearDown(self) -> None:
        self._graph_patch.stop()
        self._create_patch.stop()
        self._db_env.stop()
        self._temp_dir.cleanup()

    def _create_with_fake_graph(
        self, user_request: str, interests: list[str] | None = None
    ) -> dict[str, object]:
        self.agent_requests.append(user_request)
        self.agent_interests.append(interests)
        return _real_create_trip_with_agent(
            user_request,
            graph=_FakeGraph(),
            interests=interests,
        )

    def test_home_screen_boots_and_navigates(self) -> None:
        at = AppTest.from_file(APP_PATH).run()
        self.assertFalse(at.exception)
        self.assertEqual(at.session_state["current_page"], "Home")
        self.assertTrue(any("TravelPlanner AI" in t.value for t in at.title))

        cta = [b for b in at.button if b.label == "Plan Your Trip"][0]
        cta.click().run()
        self.assertFalse(at.exception)
        self.assertEqual(at.session_state["current_page"], "Plan Your Trip")

    def test_form_validation_blocks_invalid_inputs(self) -> None:
        # 1. Empty origin & destination
        at = AppTest.from_file(APP_PATH).run()
        at.sidebar.radio[0].set_value("Plan Your Trip").run()
        at.button[0].click().run()
        self.assertEqual(at.session_state["current_page"], "Plan Your Trip")
        self.assertGreaterEqual(len(at.error), 1)

        # 2. Identical origin and destination
        at.text_input[0].input("Goa")
        at.text_input[1].input("goa")
        at.multiselect[0].select("Beaches")
        at.button[0].click().run()
        self.assertEqual(at.session_state["current_page"], "Plan Your Trip")
        self.assertTrue(any("different" in e.value.lower() for e in at.error))

        # 3. End date earlier than start date
        start = date.today() + timedelta(days=10)
        at.text_input[0].input("Bengaluru")
        at.text_input[1].input("Goa")
        at.date_input[0].set_value(start)
        at.date_input[1].set_value(start - timedelta(days=1))
        at.button[0].click().run()
        self.assertEqual(at.session_state["current_page"], "Plan Your Trip")
        self.assertTrue(any("earlier" in e.value.lower() for e in at.error))

        # 4. Same-day trips have no overnight stay and are rejected by the workflow.
        at.date_input[1].set_value(start)
        at.button[0].click().run()
        self.assertEqual(at.session_state["current_page"], "Plan Your Trip")
        self.assertTrue(any("after start date" in e.value.lower() for e in at.error))

        # 5. Duration > 30 days
        at.date_input[0].set_value(start)
        at.date_input[1].set_value(start + timedelta(days=35))
        at.button[0].click().run()
        self.assertEqual(at.session_state["current_page"], "Plan Your Trip")
        self.assertTrue(any("30 days" in e.value.lower() for e in at.error))

        # 6. Empty interests
        at = AppTest.from_file(APP_PATH).run()
        at.sidebar.radio[0].set_value("Plan Your Trip").run()
        at.text_input[0].input("Bengaluru")
        at.text_input[1].input("Goa")
        at.button[0].click().run()
        self.assertEqual(at.session_state["current_page"], "Plan Your Trip")
        self.assertTrue(any("interest" in e.value.lower() for e in at.error))

    def test_valid_submission_and_itinerary_sections(self) -> None:
        at = _fill_and_submit_valid_trip(AppTest.from_file(APP_PATH).run())
        self.assertFalse(at.exception)
        self.assertEqual(at.session_state["current_page"], "Generated Itinerary")
        self.assertIsNotNone(at.session_state["trip_request"])
        self.assertIsNotNone(at.session_state["active_trip"])
        request = self.agent_requests[-1]
        for field in (
            at.session_state["trip_request"]["origin"],
            at.session_state["trip_request"]["destination"],
            at.session_state["trip_request"]["start_date"],
            at.session_state["trip_request"]["end_date"],
            at.session_state["trip_request"]["budget"],
            "Beaches",
        ):
            self.assertIn(field, request)
        self.assertEqual(self.agent_interests[-1], ["Beaches"])

        subheaders = [s.value for s in at.subheader]
        for expected in (
            "1. Estimated Budget Breakdown",
            "2. Weather Summary",
            "3. Transport Estimate",
            "4. Accommodation Estimate",
            "5. Day-by-Day Schedule",
        ):
            self.assertIn(expected, subheaders)

        captions = [c.value for c in at.caption]
        self.assertTrue(any("Simulated / Sample Data" in c for c in captions))
        self.assertTrue(any("SIMULATED transport estimate" in c for c in captions))
        self.assertEqual(at.session_state["active_trip_id"], at.session_state["active_trip"]["id"])
        all_rendered = [m.value for m in at.markdown] + [t.value for t in at.text] + captions
        self.assertFalse(any(text.strip() == "None" for text in all_rendered))

    def test_itinerary_edge_cases_missing_fields_and_weather_error(self) -> None:
        at = AppTest.from_file(APP_PATH).run()
        at.session_state["active_trip"] = {
            "title": "Minimal Trip",
            "destination": "Mysuru",
            "weather": {"error": "Weather API timeout"},
            "transport": [],
            "hotels": None,
            "days": [],
            "budget_breakdown": {},
        }
        at.sidebar.radio[0].set_value("Generated Itinerary").run()
        self.assertFalse(at.exception)
        info_texts = [i.value for i in at.info]
        self.assertTrue(any("unavailable" in msg.lower() for msg in info_texts))
        self.assertTrue(any("no transport" in msg.lower() for msg in info_texts))
        self.assertTrue(any("no accommodation" in msg.lower() for msg in info_texts))
        self.assertTrue(any("no daily activities" in msg.lower() for msg in info_texts))

    def test_chat_empty_guard_and_discard_confirm_flow(self) -> None:
        # Empty guard when active_trip is None
        at = AppTest.from_file(APP_PATH).run()
        at.sidebar.radio[0].set_value("AI Assistant Chat").run()
        self.assertFalse(at.exception)
        self.assertTrue(any("active itinerary" in i.value.lower() for i in at.info))

        # Generate and save a trip, then test Discard and Confirm flows
        at = _fill_and_submit_valid_trip(AppTest.from_file(APP_PATH).run())
        save_btn = [
            b for b in at.button if b.label in {"💾 Save Trip", "💾 Update Saved Trip"}
        ][0]
        save_btn.click().run()
        saved_id = at.session_state["active_trip_id"]
        self.assertIsNotNone(saved_id)
        from backend import get_trip_workspace

        before_preview = get_trip_workspace(
            saved_id, thread_id=f"trip-{saved_id}"
        )
        self.assertIsNotNone(before_preview)

        chat_btn = [b for b in at.button if "Refine Plan in AI Chat" in b.label][0]
        chat_btn.click().run()
        self.assertEqual(at.session_state["current_page"], "AI Assistant Chat")

        original_hotel = at.session_state["active_trip"]["hotels"][0]["name"]
        at.chat_input[0].set_value("Replace the hotel").run()
        self.assertIsNotNone(at.session_state["pending_proposal"])
        during_preview = get_trip_workspace(
            saved_id, thread_id=f"trip-{saved_id}"
        )
        self.assertEqual(during_preview.trip.destination, before_preview.trip.destination)
        self.assertEqual(during_preview.trip.days, before_preview.trip.days)
        discard_btn = [b for b in at.button if "Discard Proposal" in b.label][0]
        discard_btn.click().run()
        self.assertIsNone(at.session_state["pending_proposal"])
        self.assertEqual(
            at.session_state["active_trip"]["hotels"][0]["name"], original_hotel
        )

        old_total = at.session_state["active_trip"]["budget_breakdown"]["estimated_total"]
        at.chat_input[0].set_value("Make it cheaper").run()
        self.assertLess(at.session_state["pending_proposal"]["budget_delta"], 0)
        before_confirm = get_trip_workspace(
            saved_id, thread_id=f"trip-{saved_id}"
        )
        self.assertEqual(
            before_confirm.trip.days[0]["items"][0]["title"],
            "Visit a local museum",
        )
        confirm_btn = [b for b in at.button if "Confirm & Apply Change" in b.label][0]
        confirm_btn.click().run()
        self.assertFalse(at.exception)
        self.assertIsNone(at.session_state["pending_proposal"])
        new_total = at.session_state["active_trip"]["budget_breakdown"]["estimated_total"]
        self.assertLess(new_total, old_total)
        after_confirm = get_trip_workspace(
            saved_id, thread_id=f"trip-{saved_id}"
        )
        self.assertEqual(
            after_confirm.trip.days[0]["items"][0]["title"],
            "Visit a local market",
        )
        self.assertGreaterEqual(
            len(after_confirm.agent_state["messages"]),
            len(at.session_state["chat_messages"]),
        )

    def test_chat_clarification_reply_uses_previous_turns(self) -> None:
        class ClarificationGraph:
            def __init__(self) -> None:
                self.invocations: list[dict[str, object]] = []

            def invoke(self, payload: dict[str, object]) -> dict[str, object]:
                self.invocations.append(payload)
                user_request = str(payload["user_request"])
                if "Hiking" not in user_request:
                    return {
                        "status": "needs_clarification",
                        "message": "Please provide the missing trip details: interests.",
                        "missing_fields": ["interests"],
                        "itinerary": None,
                    }
                result = _FakeGraph().invoke(payload)
                result["updated_trip_context"]["interests"] = ["Hiking"]
                return result

        at = _fill_and_submit_valid_trip(AppTest.from_file(APP_PATH).run())
        chat_button = [
            button for button in at.button if "Refine Plan in AI Chat" in button.label
        ][0]
        chat_button.click().run()
        graph = ClarificationGraph()

        with patch(
            "ai_agent.database_service.build_travel_planner_graph",
            return_value=graph,
        ):
            at.chat_input[0].set_value("Add more interests").run()
            self.assertIsNone(at.session_state["pending_proposal"])
            self.assertEqual(
                at.session_state["chat_messages"][-1]["content"],
                "Please provide the missing trip details: interests.",
            )

            at.chat_input[0].set_value("Hiking").run()

        self.assertIsNotNone(at.session_state["pending_proposal"])
        second_request = str(graph.invocations[1]["user_request"])
        self.assertIn("Add more interests", second_request)
        self.assertIn("Assistant: Please provide the missing trip details: interests.", second_request)
        self.assertIn("Latest user message:\nHiking", second_request)

        confirm_button = [
            button for button in at.button if "Confirm & Apply Change" in button.label
        ][0]
        confirm_button.click().run()
        self.assertFalse(at.exception)
        from backend import get_trip_workspace

        workspace = get_trip_workspace(
            at.session_state["active_trip_id"],
            thread_id=at.session_state["thread_id"],
        )
        self.assertIsNotNone(workspace)
        self.assertEqual(workspace.trip.interests, ["Hiking"])

    def test_saved_trips_session_lifecycle(self) -> None:
        at = _fill_and_submit_valid_trip(AppTest.from_file(APP_PATH).run())
        save_btn = [
            b for b in at.button if b.label in {"💾 Save Trip", "💾 Update Saved Trip"}
        ][0]
        save_btn.click().run()
        self.assertTrue(any(b.label == "Open" for b in at.sidebar.button))

        # Add a chat message and confirm so saved trip has chat history
        chat_btn = [b for b in at.button if "Refine Plan in AI Chat" in b.label][0]
        chat_btn.click().run()
        at.chat_input[0].set_value("Add more food & local spots").run()
        confirm_btn = [b for b in at.button if "Confirm & Apply Change" in b.label][0]
        confirm_btn.click().run()
        expected_total = at.session_state["active_trip"]["budget_breakdown"]["estimated_total"]
        expected_msgs = len(at.session_state["chat_messages"])

        # Clear active session state and reopen from sidebar
        at.session_state["active_trip"] = None
        at.session_state["chat_messages"] = []
        at.session_state["active_trip_id"] = None
        at.sidebar.radio[0].set_value("Home").run()

        open_btn = [b for b in at.sidebar.button if b.label == "Open"][0]
        open_btn.click().run()
        self.assertFalse(at.exception)
        self.assertEqual(at.session_state["current_page"], "Generated Itinerary")
        self.assertEqual(
            at.session_state["active_trip"]["budget_breakdown"]["estimated_total"],
            expected_total,
        )
        self.assertEqual(len(at.session_state["chat_messages"]), expected_msgs)

        # Delete from sidebar
        del_btn = [b for b in at.sidebar.button if b.label == "🗑️"][0]
        del_btn.click().run()
        self.assertFalse(at.exception)
        self.assertFalse(any(b.label == "Open" for b in at.sidebar.button))


class TestFrontendMappings(unittest.TestCase):
    def test_missing_fields_are_not_repeated_in_agent_message(self) -> None:
        from ui.services import _agent_result_error

        self.assertEqual(
            _agent_result_error(
                {
                    "message": "Please provide the missing trip details: interests.",
                    "missing_fields": ["interests"],
                }
            ),
            "Please provide the missing trip details: interests.",
        )

    def test_agent_output_maps_to_estimates_without_invented_details(self) -> None:
        from ui.services import trip_workspace_to_frontend_trip

        trip = SimpleNamespace(
            id=19,
            title="Original trip title",
            destination="Goa",
            origin="Bengaluru",
            start_date="2027-01-02",
            end_date="2027-01-04",
            num_days=3,
            num_travellers=2,
            budget="25000 INR",
            interests=["Beaches"],
            preferences={"budget_amount": 25000.0, "budget_currency": "INR"},
            summary="Previous summary",
            days=[],
        )
        workspace = SimpleNamespace(
            trip=trip,
            thread_id="trip-19",
            agent_state={},
        )
        active_trip = trip_workspace_to_frontend_trip(
            workspace,
            agent_output=_FakeGraph().invoke({"user_request": "Plan a trip"}),
            agent_context={"destination": "Goa"},
        )

        self.assertEqual(active_trip["id"], 19)
        self.assertEqual(active_trip["title"], "Original trip title")
        self.assertEqual(active_trip["origin"], "Bengaluru")
        self.assertEqual(active_trip["destination"], "Goa")
        self.assertEqual(active_trip["num_travellers"], 2)
        self.assertEqual(active_trip["interests"], ["Beaches"])
        self.assertEqual(
            active_trip["days"][0]["items"][0]["title"],
            "Visit a local museum",
        )
        self.assertEqual(active_trip["budget_breakdown"]["estimated_total"], 20000.0)
        self.assertTrue(active_trip["transport"][0]["is_simulated"])
        self.assertNotIn("route", active_trip["transport"][0])
        self.assertEqual(active_trip["hotels"][0]["name"], "Accommodation estimate")
        self.assertNotIn("rating", active_trip["hotels"][0])
        self.assertEqual(active_trip["weather"]["summary"], "SIMULATED weather summary.")
        self.assertTrue(active_trip["weather"]["simulated"])
        self.assertEqual(active_trip["warnings"], ["Verify local schedules."])


class TestMockedBackendContract(unittest.TestCase):
    """Verify ui/services.py calls Member 3's exact backend signatures."""

    def test_backend_service_contract_calls(self) -> None:
        mock_backend = types.ModuleType("backend")
        mock_services = types.ModuleType("backend.services")
        mock_models = types.ModuleType("backend.models")

        mock_services.initialize_backend = MagicMock(return_value="data/travel_planner.db")
        mock_services.create_saved_trip = MagicMock(return_value=101)
        mock_services.list_saved_trips = MagicMock(
            return_value=[
                SimpleNamespace(
                    id=101,
                    title="3-Day Trip to Goa",
                    destination="Goa",
                    num_days=3,
                    num_travellers=2,
                    start_date="2026-12-16",
                    end_date="2026-12-18",
                    budget="25000 INR",
                    created_at="2026-12-09",
                    updated_at="2026-12-09",
                )
            ]
        )
        mock_workspace = SimpleNamespace(
            trip=SimpleNamespace(
                id=101,
                title="3-Day Trip to Goa",
                destination="Goa",
                num_days=3,
                origin="Bengaluru",
                start_date="2026-12-16",
                end_date="2026-12-18",
                num_travellers=2,
                budget="25000 INR",
                interests=["Beaches"],
                preferences={
                    "currency": "INR",
                    "budget_amount": 25000.0,
                    "is_sample_preview": True,
                    "_thread_id": "thread-101",
                },
                summary="Sample summary",
                days=[
                    {
                        "day_number": 1,
                        "date": "2026-12-16",
                        "theme": "Arrival",
                        "items": [],
                    }
                ],
            ),
            thread_id="thread-101",
            agent_state={"messages": [{"role": "user", "content": "hi"}]},
        )
        mock_services.get_trip_workspace = MagicMock(return_value=mock_workspace)
        mock_services.save_trip_progress = MagicMock(return_value=mock_workspace)
        mock_services.update_saved_trip = MagicMock(return_value=True)
        mock_services.update_saved_trip_full = MagicMock(return_value=mock_workspace)
        mock_services.delete_saved_trip = MagicMock(return_value=True)

        mock_models.trip_create_from_dict = MagicMock(
            side_effect=lambda payload: SimpleNamespace(**payload)
        )
        mock_models.itinerary_days_from_list = MagicMock(side_effect=lambda days: days)

        patched_modules = {
            "backend": mock_backend,
            "backend.services": mock_services,
            "backend.models": mock_models,
        }
        with patch.dict(sys.modules, patched_modules):
            from ui import services

            with patch.object(services, "_load_agent_service", return_value=None):
                self.assertEqual(services.get_storage_mode(), "sqlite")
                sample_trip = services.build_sample_preview_trip(
                    {
                        "origin": "Bengaluru",
                        "destination": "Goa",
                        "num_days": 3,
                        "budget_amount": 25000,
                        "currency": "INR",
                        "interests": ["Beaches"],
                    }
                )
                messages = [{"role": "user", "content": "hi"}]

                saved_id, thread_id = services.save_or_update_trip(sample_trip, messages)
                self.assertEqual(saved_id, 101)
                mock_models.trip_create_from_dict.assert_called_once()
                mock_services.create_saved_trip.assert_called_once()

                trips = services.fetch_saved_trips()
                self.assertEqual(len(trips), 1)
                self.assertEqual(trips[0]["id"], 101)
                mock_services.list_saved_trips.assert_called_once()

                updated_id, updated_thread = services.save_or_update_trip(
                    sample_trip, messages, trip_id=101, thread_id=thread_id
                )
                self.assertEqual(updated_id, 101)
                self.assertEqual(updated_thread, thread_id)
                mock_models.itinerary_days_from_list.assert_called_once()
                mock_services.update_saved_trip_full.assert_called_once()
                mock_services.save_trip_progress.assert_not_called()

                loaded_trip, loaded_msgs, loaded_thread = services.open_saved_trip(
                    101, thread_id="thread-101"
                )
                self.assertIsNotNone(loaded_trip)
                self.assertEqual(loaded_trip["id"], 101)
                self.assertEqual(loaded_msgs, messages)
                self.assertEqual(loaded_thread, "thread-101")
                mock_services.get_trip_workspace.assert_called_with(
                    101, thread_id="thread-101"
                )

                self.assertTrue(services.remove_saved_trip(101))
                mock_services.delete_saved_trip.assert_called_once_with(101)


if __name__ == "__main__":
    unittest.main()
