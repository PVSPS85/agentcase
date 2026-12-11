"""Tests for the LangGraph travel-planning workflow."""

import json
import unittest
from datetime import date, timedelta
from typing import Any
from unittest.mock import patch

from ai_agent.exceptions import (
    GroqConnectionError,
    GroqRequestError,
    InvalidGroqApiKeyError,
)
from ai_agent.tools.mock_providers import (
    MockTravelProviders,
    TravelDataProviderError,
)
from ai_agent.prompts import itinerary_prompt
from ai_agent.workflow import build_travel_planner_graph


class SequenceGroqClient:
    """Return queued model responses or raise queued exceptions."""

    def __init__(self, results: list[str | Exception]) -> None:
        self.results = results
        self.calls: list[str] = []

    def generate_response(self, prompt: str) -> str:
        self.calls.append(prompt)
        result = self.results[len(self.calls) - 1]
        if isinstance(result, Exception):
            raise result
        return result


def extraction_response(**overrides: Any) -> str:
    details: dict[str, Any] = {
        "requested_changes": [],
        "departure_city": "Seattle",
        "destination": "Portland",
        "start_date": "2027-01-02",
        "end_date": "2027-01-04",
        "traveller_count": 2,
        "budget_amount": 1000,
        "budget_currency": "USD",
        "interests": ["museums"],
    }
    details.update(overrides)
    return json.dumps(details)


def itinerary_response(start: str = "2027-01-02", end: str = "2027-01-04") -> str:
    first = date.fromisoformat(start)
    last = date.fromisoformat(end)
    days = []
    current = first
    while current <= last:
        days.append(
            {
                "date": current.isoformat(),
                "activities": ["Visit a local museum"],
            }
        )
        current += timedelta(days=1)
    return json.dumps({"days": days})


def normal_results() -> list[str]:
    return [
        json.dumps({"intent": "plan"}),
        extraction_response(),
        itinerary_response(),
    ]


class FailingMockProviders(MockTravelProviders):
    def __init__(self, failures: set[str]) -> None:
        self.failures = failures

    def transport_estimate(self, trip):
        if "transport" in self.failures:
            raise TravelDataProviderError("mock transport unavailable")
        return super().transport_estimate(trip)

    def lodging_estimate(self, trip):
        if "lodging" in self.failures:
            raise TravelDataProviderError("mock lodging unavailable")
        return super().lodging_estimate(trip)

    def weather_summary(self, trip):
        if "weather" in self.failures:
            raise TravelDataProviderError("mock weather unavailable")
        return super().weather_summary(trip)


class MissingTransportEstimateProviders(MockTravelProviders):
    def transport_estimate(self, trip):
        result = super().transport_estimate(trip)
        result["estimated_cost"] = None
        return result


class NonSimulatedWeatherMockProviders(MockTravelProviders):
    def weather_summary(self, trip):
        return {
            "provider": "weather_provider",
            "simulated": False,
            "summary": "Weather summary.",
            "estimated_cost": None,
            "currency": None,
        }


class MissingWeatherSimulationStatusProviders(MockTravelProviders):
    def weather_summary(self, trip):
        return {
            "provider": "weather_provider",
            "summary": "Weather summary.",
            "estimated_cost": None,
            "currency": None,
        }


class TravelPlannerWorkflowTests(unittest.TestCase):
    def test_default_provider_is_travel_tools_provider(self) -> None:
        with patch("ai_agent.workflow.TravelToolsProvider") as provider_factory:
            build_travel_planner_graph(groq_client=SequenceGroqClient([]))

        provider_factory.assert_called_once_with()

    def test_injected_mock_provider_is_preserved(self) -> None:
        providers = MockTravelProviders()
        client = SequenceGroqClient(normal_results())
        graph = build_travel_planner_graph(
            groq_client=client,
            providers=providers,
        )

        result = graph.invoke(
            {"user_request": "Plan a trip to Portland from Seattle."}
        )

        self.assertEqual(result["status"], "complete")
        self.assertEqual(result["travel_data"]["transport"]["provider"], "mock_transport")

    def invoke(self, results: list[str | Exception], **kwargs):
        client = SequenceGroqClient(results)
        graph = build_travel_planner_graph(
            groq_client=client,
            providers=kwargs.pop("providers", MockTravelProviders()),
        )
        result = graph.invoke(
            {
                "user_request": kwargs.pop(
                    "user_request", "Plan a trip to Portland from Seattle."
                ),
                **kwargs,
            }
        )
        return result, client

    def test_successful_workflow_returns_simulated_data_and_costs(self) -> None:
        result, client = self.invoke(normal_results())

        self.assertEqual(result["status"], "complete")
        self.assertEqual(len(result["itinerary"]), 3)
        self.assertEqual(
            [day["date"] for day in result["itinerary"]],
            ["2027-01-02", "2027-01-03", "2027-01-04"],
        )
        self.assertEqual(result["cost_estimate"]["total_amount"], 430.0)
        self.assertTrue(result["cost_estimate"]["within_budget"])
        self.assertTrue(result["cost_estimate"]["is_simulated"])
        self.assertIn(
            "not an actual quote or bookable price",
            result["cost_estimate"]["disclaimer"],
        )
        self.assertIn("outbound transport", result["cost_estimate"]["disclaimer"])
        self.assertIn("accommodation", result["cost_estimate"]["disclaimer"])
        for excluded_expense in ("return transport", "food", "activity expenses"):
            self.assertIn(excluded_expense, result["cost_estimate"]["disclaimer"])
        self.assertIn("not actual quotes or bookable prices", result["message"])
        self.assertIn("Weather data is simulated", result["message"])
        self.assertIn("cost estimate uses illustrative simulated prices", result["message"])
        self.assertTrue(all(day["activities"] for day in result["itinerary"]))
        self.assertTrue(all(item["simulated"] for item in result["travel_data"].values()))
        self.assertEqual(len(client.calls), 3)

    def test_itinerary_prompt_clarifies_transport_estimate_scope(self) -> None:
        prompt = itinerary_prompt(
            {"traveller_count": 3},
            {
                "transport": {
                    "estimated_cost": 450.0,
                    "provider": "sample_transport",
                    "simulated": True,
                }
            },
        )
        prompt = " ".join(prompt.split())

        self.assertIn("total for the entire traveller group", prompt)
        self.assertIn("not a per-person price", prompt)
        self.assertIn("outbound journey only", prompt)
        self.assertIn("Do not invent a return transport fare", prompt)
        self.assertIn("clearly state that its fare is not included", prompt)

    def test_non_simulated_weather_is_not_labelled_simulated(self) -> None:
        result, _ = self.invoke(
            normal_results(),
            providers=NonSimulatedWeatherMockProviders(),
        )

        self.assertEqual(result["status"], "complete")
        self.assertIn("Weather data is non-simulated", result["message"])
        self.assertNotIn("Weather data is simulated", result["message"])
        self.assertIn("Transport data is simulated", result["message"])
        self.assertIn("cost estimate uses illustrative simulated prices", result["message"])

    def test_missing_simulated_flag_is_reported_as_unavailable(self) -> None:
        result, _ = self.invoke(
            normal_results(),
            providers=MissingWeatherSimulationStatusProviders(),
        )

        self.assertEqual(result["status"], "complete")
        self.assertIn("Weather data is simulation status unavailable", result["message"])
        self.assertIn("Transport data is simulated", result["message"])

    def test_weekday_schedule_claim_is_labelled_and_warned(self) -> None:
        results = normal_results()
        itinerary = json.loads(results[2])
        itinerary["days"][1]["activities"] = [
            "Visit the Mapusa Saturday Market."
        ]
        results[2] = json.dumps(itinerary)

        result, _ = self.invoke(results)

        activity = result["itinerary"][1]["activities"][0]
        self.assertIn("UNVERIFIED SCHEDULE", activity)
        self.assertIn("does not match this itinerary date", activity)
        self.assertTrue(
            any("weekday is mentioned" in warning for warning in result["warnings"])
        )
        self.assertTrue(
            any(
                "schedules are not verified" in warning
                for warning in result["warnings"]
            )
        )

    def test_invalid_itinerary_dates_and_empty_activities_are_rejected(self) -> None:
        valid_days = json.loads(itinerary_response())["days"]
        duplicate_dates = [dict(day) for day in valid_days]
        duplicate_dates[1]["date"] = duplicate_dates[0]["date"]
        out_of_order_dates = list(reversed(valid_days))
        missing_date = valid_days[:-1]
        outside_trip_dates = [dict(day) for day in valid_days]
        outside_trip_dates[0]["date"] = "2027-01-01"
        empty_activities = [dict(day) for day in valid_days]
        empty_activities[0]["activities"] = []

        invalid_days = {
            "duplicate dates": duplicate_dates,
            "out-of-order dates": out_of_order_dates,
            "missing date": missing_date,
            "date outside trip": outside_trip_dates,
            "empty activities": empty_activities,
        }
        for case, days in invalid_days.items():
            with self.subTest(case=case):
                results = normal_results()
                results[2] = json.dumps({"days": days})

                result, _ = self.invoke(results)

                self.assertEqual(result["status"], "error")
                self.assertIsNone(result["itinerary"])
                self.assertIsNotNone(result["error"])

    def test_missing_required_information_requests_clarification(self) -> None:
        result, _ = self.invoke(
            [
                json.dumps({"intent": "plan"}),
                extraction_response(budget_currency=None, destination=None),
            ]
        )

        self.assertEqual(result["status"], "needs_clarification")
        self.assertIn("destination", result["missing_fields"])
        self.assertIsNone(result["itinerary"])

    def test_invalid_dates_are_rejected(self) -> None:
        for overrides in (
            {"start_date": "2027-02-30"},
            {"start_date": "20270102"},
            {"start_date": "2027-01-04", "end_date": "2027-01-02"},
        ):
            with self.subTest(overrides=overrides):
                result, _ = self.invoke(
                    [
                        json.dumps({"intent": "plan"}),
                        extraction_response(**overrides),
                    ]
                )
                self.assertEqual(result["status"], "invalid_request")
                self.assertIsNone(result["itinerary"])

    def test_invalid_budget_is_rejected(self) -> None:
        result, _ = self.invoke(
            [
                json.dumps({"intent": "plan"}),
                extraction_response(budget_amount=-5),
            ]
        )

        self.assertEqual(result["status"], "invalid_request")
        self.assertTrue(
            any("budget_amount" in error for error in result["validation_errors"])
        )
        self.assertIsNone(result["itinerary"])

    def test_unsupported_iso_currency_is_rejected(self) -> None:
        non_spendable_codes = (
            "ZZZ",
            "BOV",
            "CHE",
            "CHW",
            "CLF",
            "COU",
            "MXV",
            "USN",
            "UYI",
            "UYW",
            "XAD",
            "XAG",
            "XAU",
            "XBA",
            "XBB",
            "XBC",
            "XBD",
            "XDR",
            "XPD",
            "XPT",
            "XSU",
            "XTS",
            "XUA",
            "XXX",
        )
        for currency in non_spendable_codes:
            with self.subTest(currency=currency):
                result, _ = self.invoke(
                    [
                        json.dumps({"intent": "plan"}),
                        extraction_response(budget_currency=currency),
                    ]
                )

                self.assertEqual(result["status"], "invalid_request")
                self.assertTrue(
                    any("ISO 4217" in error for error in result["validation_errors"])
                )

    def test_supported_spendable_currency_codes_are_accepted(self) -> None:
        for currency in ("INR", "USD", "EUR"):
            with self.subTest(currency=currency):
                result, _ = self.invoke(
                    [
                        json.dumps({"intent": "plan"}),
                        extraction_response(budget_currency=currency),
                        itinerary_response(),
                    ]
                )

                self.assertEqual(result["status"], "complete")
                self.assertEqual(
                    result["updated_trip_context"]["budget_currency"], currency
                )

    def test_groq_failure_at_each_model_step_never_returns_itinerary(self) -> None:
        prefixes = [
            [],
            [json.dumps({"intent": "plan"})],
            [json.dumps({"intent": "plan"}), extraction_response()],
        ]
        failures = (
            GroqConnectionError("Could not connect to the Groq API."),
            InvalidGroqApiKeyError("Groq rejected the configured API key."),
            GroqRequestError("Groq request failed."),
        )
        for prefix in prefixes:
            for failure in failures:
                with self.subTest(
                    failed_call=len(prefix) + 1,
                    failure=type(failure).__name__,
                ):
                    results: list[str | Exception] = [*prefix, failure]
                    result, _ = self.invoke(results)
                    self.assertEqual(result["status"], "error")
                    self.assertIsNone(result["itinerary"])
                    self.assertIsNotNone(result["error"])

    def test_partial_provider_failure_keeps_supported_plan_and_marks_cost_partial(
        self,
    ) -> None:
        result, _ = self.invoke(
            normal_results(),
            providers=FailingMockProviders({"transport"}),
        )

        self.assertEqual(result["status"], "partial")
        self.assertIsNotNone(result["itinerary"])
        self.assertIsNone(result["cost_estimate"]["total_amount"])
        self.assertTrue(result["cost_estimate"]["is_partial"])
        self.assertNotIn("transport", result["travel_data"])
        self.assertTrue(any("transport" in warning for warning in result["warnings"]))

    def test_provider_failure_without_transport_or_lodging_stops_planning(self) -> None:
        result, client = self.invoke(
            normal_results()[:2],
            providers=FailingMockProviders({"transport", "lodging"}),
        )

        self.assertEqual(result["status"], "provider_failed")
        self.assertIsNone(result["itinerary"])
        self.assertEqual(len(client.calls), 2)

    def test_lodging_failure_returns_partial_itinerary_and_warning(self) -> None:
        result, _ = self.invoke(
            normal_results(),
            providers=FailingMockProviders({"lodging"}),
        )

        self.assertEqual(result["status"], "partial")
        self.assertIsNotNone(result["itinerary"])
        self.assertIsNone(result["cost_estimate"]["total_amount"])
        self.assertTrue(any("lodging" in warning for warning in result["warnings"]))

    def test_weather_failure_returns_partial_itinerary_and_warning(self) -> None:
        result, _ = self.invoke(
            normal_results(),
            providers=FailingMockProviders({"weather"}),
        )

        self.assertEqual(result["status"], "partial")
        self.assertIsNotNone(result["itinerary"])
        self.assertEqual(result["cost_estimate"]["total_amount"], 430.0)
        self.assertTrue(any("weather" in warning for warning in result["warnings"]))

    def test_all_provider_failures_stop_before_itinerary_generation(self) -> None:
        result, client = self.invoke(
            normal_results()[:2],
            providers=FailingMockProviders({"transport", "lodging", "weather"}),
        )

        self.assertEqual(result["status"], "provider_failed")
        self.assertEqual(result["travel_data"], {})
        self.assertIsNone(result["itinerary"])
        self.assertEqual(len(client.calls), 2)
        for provider in ("transport", "lodging", "weather"):
            self.assertTrue(any(provider in warning for warning in result["warnings"]))

    def test_missing_cost_result_is_partial_and_warned(self) -> None:
        result, _ = self.invoke(
            normal_results(),
            providers=MissingTransportEstimateProviders(),
        )

        self.assertEqual(result["status"], "partial")
        self.assertIsNone(result["cost_estimate"]["total_amount"])
        self.assertTrue(result["cost_estimate"]["is_partial"])
        self.assertTrue(result["cost_estimate"]["is_simulated"])
        self.assertIn(
            "not an actual quote or bookable price",
            result["cost_estimate"]["disclaimer"],
        )
        self.assertTrue(any("transport cost estimate" in warning for warning in result["warnings"]))

    def test_replanning_preserves_unchanged_context_and_updates_interests(self) -> None:
        active_context = {
            "departure_city": "Seattle",
            "destination": "Portland",
            "start_date": "2027-01-02",
            "end_date": "2027-01-04",
            "traveller_count": 2,
            "budget_amount": 1000.0,
            "budget_currency": "USD",
            "interests": ["museums"],
        }
        result, client = self.invoke(
            [
                json.dumps({"intent": "replan"}),
                extraction_response(
                    requested_changes=["budget_amount", "interests"],
                    departure_city=None,
                    destination=None,
                    start_date=None,
                    end_date=None,
                    traveller_count=None,
                    budget_amount=750,
                    budget_currency=None,
                    interests=["parks"],
                ),
                itinerary_response(),
            ],
            active_trip_context=active_context,
            user_request="Set my budget to 750 USD and change my interests to parks.",
        )

        self.assertEqual(result["status"], "complete")
        self.assertEqual(
            result["updated_trip_context"],
            {
                **active_context,
                "budget_amount": 750.0,
                "interests": ["parks"],
            },
        )
        self.assertEqual(result["cost_estimate"]["budget_amount"], 750.0)
        self.assertEqual(active_context["budget_amount"], 1000.0)
        self.assertEqual(active_context["interests"], ["museums"])
        self.assertIn(json.dumps(active_context), client.calls[1])

    def test_activity_replan_preserves_interests_and_passes_guidance_to_itinerary(
        self,
    ) -> None:
        active_context = {
            "departure_city": "Bengaluru",
            "destination": "Mysuru",
            "start_date": "2027-01-02",
            "end_date": "2027-01-04",
            "traveller_count": 2,
            "budget_amount": 25000.0,
            "budget_currency": "INR",
            "interests": ["historical places", "hiking", "local food"],
        }
        user_request = "Add more historical places and hiking activities."
        activity_itinerary = json.dumps(
            {
                "days": [
                    {
                        "date": "2027-01-02",
                        "activities": ["Visit a historical palace", "Hike a local trail"],
                    },
                    {
                        "date": "2027-01-03",
                        "activities": ["Explore a heritage site"],
                    },
                    {
                        "date": "2027-01-04",
                        "activities": ["Take a nature walk"],
                    },
                ]
            }
        )

        result, client = self.invoke(
            [
                json.dumps({"intent": "replan"}),
                extraction_response(
                    requested_changes=[],
                    departure_city=None,
                    destination=None,
                    start_date=None,
                    end_date=None,
                    traveller_count=None,
                    budget_amount=None,
                    budget_currency=None,
                    interests=None,
                ),
                activity_itinerary,
            ],
            active_trip_context=active_context,
            user_request=user_request,
        )

        self.assertEqual(result["status"], "complete")
        self.assertEqual(result["missing_fields"], [])
        self.assertEqual(result["updated_trip_context"], active_context)
        self.assertEqual(result["cost_estimate"]["budget_amount"], 25000.0)
        self.assertEqual(
            result["itinerary"][0]["activities"],
            ["Visit a historical palace", "Hike a local trail"],
        )
        self.assertIn("itinerary guidance", client.calls[1].lower())
        self.assertIn("saved, ongoing travel preferences", client.calls[1].lower())
        self.assertIn("add more historical places", client.calls[1].lower())
        self.assertIn(user_request, client.calls[2])

    def test_explicit_destination_change_preserves_other_trip_details(self) -> None:
        active_context = {
            "departure_city": "Seattle",
            "destination": "Portland",
            "start_date": "2027-01-02",
            "end_date": "2027-01-04",
            "traveller_count": 2,
            "budget_amount": 1000.0,
            "budget_currency": "USD",
            "interests": ["museums"],
        }
        result, _ = self.invoke(
            [
                json.dumps({"intent": "replan"}),
                extraction_response(
                    requested_changes=["destination"],
                    departure_city=None,
                    destination="Vancouver",
                    start_date=None,
                    end_date=None,
                    traveller_count=None,
                    budget_amount=None,
                    budget_currency=None,
                    interests=None,
                ),
                itinerary_response(),
            ],
            active_trip_context=active_context,
            user_request="Change the destination to Vancouver and keep everything else unchanged.",
        )

        self.assertEqual(result["status"], "complete")
        self.assertEqual(result["updated_trip_context"]["destination"], "Vancouver")
        for field in active_context.keys() - {"destination"}:
            self.assertEqual(result["updated_trip_context"][field], active_context[field])

    def test_unrequested_replan_value_is_rejected_without_context_overwrite(self) -> None:
        result, _ = self.invoke(
            [
                json.dumps({"intent": "replan"}),
                extraction_response(
                    requested_changes=[],
                    destination="Vancouver",
                ),
            ],
            active_trip_context={
                "departure_city": "Seattle",
                "destination": "Portland",
                "start_date": "2027-01-02",
                "end_date": "2027-01-04",
                "traveller_count": 2,
                "budget_amount": 1000.0,
                "budget_currency": "USD",
                "interests": ["museums"],
            },
            user_request="Keep everything else unchanged.",
        )

        self.assertEqual(result["status"], "error")
        self.assertIsNone(result["updated_trip_context"])
        self.assertIsNone(result["itinerary"])

    def test_replanning_without_active_context_is_rejected(self) -> None:
        result, client = self.invoke([json.dumps({"intent": "replan"})])

        self.assertEqual(result["status"], "invalid_request")
        self.assertIsNone(result["updated_trip_context"])
        self.assertEqual(len(client.calls), 1)

    def test_non_json_serializable_active_context_returns_validation_error(self) -> None:
        result, client = self.invoke(
            [json.dumps({"intent": "replan"})],
            active_trip_context={"start_date": date(2027, 1, 2)},
            user_request="Change the trip destination.",
        )

        self.assertEqual(result["status"], "invalid_request")
        self.assertTrue(
            any(
                "active_trip_context" in error
                and "JSON-serializable" in error
                for error in result["validation_errors"]
            )
        )
        self.assertIsNone(result["itinerary"])
        self.assertEqual(client.calls, [])

    def test_ambiguous_budget_replans_request_clarification_without_mutating_context(
        self,
    ) -> None:
        for request in ("Make it cheaper.", "Reduce the budget."):
            with self.subTest(request=request):
                active_context = {
                    "departure_city": "Seattle",
                    "destination": "Portland",
                    "start_date": "2027-01-02",
                    "end_date": "2027-01-04",
                    "traveller_count": 2,
                    "budget_amount": 1000.0,
                    "budget_currency": "USD",
                    "interests": ["museums"],
                }
                result, _ = self.invoke(
                    [
                        json.dumps({"intent": "replan"}),
                        extraction_response(
                            requested_changes=["budget_amount"],
                            departure_city=None,
                            destination=None,
                            start_date=None,
                            end_date=None,
                            traveller_count=None,
                            budget_amount=None,
                            budget_currency=None,
                            interests=None,
                        ),
                    ],
                    active_trip_context=active_context,
                    user_request=request,
                )

                self.assertEqual(result["status"], "needs_clarification")
                self.assertIn("budget_amount", result["missing_fields"])
                self.assertIsNone(result["itinerary"])
                self.assertIsNone(result["updated_trip_context"])
                self.assertEqual(active_context["budget_amount"], 1000.0)

    def test_destination_replan_without_new_destination_requests_clarification(
        self,
    ) -> None:
        result, _ = self.invoke(
            [
                json.dumps({"intent": "replan"}),
                extraction_response(
                    requested_changes=["destination"],
                    departure_city=None,
                    destination=None,
                    start_date=None,
                    end_date=None,
                    traveller_count=None,
                    budget_amount=None,
                    budget_currency=None,
                    interests=None,
                ),
            ],
            active_trip_context={
                "departure_city": "Seattle",
                "destination": "Portland",
                "start_date": "2027-01-02",
                "end_date": "2027-01-04",
                "traveller_count": 2,
                "budget_amount": 1000.0,
                "budget_currency": "USD",
                "interests": ["museums"],
            },
            user_request="Change the destination.",
        )

        self.assertEqual(result["status"], "needs_clarification")
        self.assertEqual(result["missing_fields"], ["destination"])
        self.assertIsNone(result["updated_trip_context"])

    def test_add_another_traveller_uses_absolute_count_from_active_context(self) -> None:
        result, _ = self.invoke(
            [
                json.dumps({"intent": "replan"}),
                extraction_response(
                    requested_changes=["traveller_count"],
                    departure_city=None,
                    destination=None,
                    start_date=None,
                    end_date=None,
                    traveller_count=3,
                    budget_amount=None,
                    budget_currency=None,
                    interests=None,
                ),
                itinerary_response(),
            ],
            active_trip_context={
                "departure_city": "Seattle",
                "destination": "Portland",
                "start_date": "2027-01-02",
                "end_date": "2027-01-04",
                "traveller_count": 2,
                "budget_amount": 1000.0,
                "budget_currency": "USD",
                "interests": ["museums"],
            },
            user_request="Add another traveller and keep everything else unchanged.",
        )

        self.assertEqual(result["status"], "complete")
        self.assertEqual(result["updated_trip_context"]["traveller_count"], 3)
        self.assertEqual(result["updated_trip_context"]["destination"], "Portland")
        self.assertEqual(result["updated_trip_context"]["budget_amount"], 1000.0)

    def test_replanning_with_incomplete_context_requests_missing_details(self) -> None:
        result, _ = self.invoke(
            [
                json.dumps({"intent": "replan"}),
                extraction_response(
                    departure_city=None,
                    destination=None,
                    start_date=None,
                    end_date=None,
                    traveller_count=None,
                    budget_amount=None,
                    budget_currency=None,
                    interests=None,
                ),
            ],
            active_trip_context={"destination": "Portland"},
            user_request="Change my existing trip.",
        )

        self.assertEqual(result["status"], "needs_clarification")
        self.assertIn("departure_city", result["missing_fields"])
        self.assertIn("budget_amount", result["missing_fields"])
        self.assertIsNone(result["itinerary"])

    def test_non_travel_request_is_rejected(self) -> None:
        result, client = self.invoke([json.dumps({"intent": "not_travel"})])

        self.assertEqual(result["status"], "invalid_request")
        self.assertEqual(len(client.calls), 1)

    def test_invalid_structured_model_response_at_each_model_step_is_error(self) -> None:
        invalid_results = (
            ["not-json"],
            [json.dumps({"intent": "plan"}), "not-json"],
            [
                json.dumps({"intent": "plan"}),
                extraction_response(),
                "not-json",
            ],
        )
        for results in invalid_results:
            with self.subTest(model_step=len(results)):
                result, _ = self.invoke(results)
                self.assertEqual(result["status"], "error")
                self.assertIsNone(result["itinerary"])


if __name__ == "__main__":
    unittest.main()
