"""LangGraph node functions for understanding and planning trips."""

import json
import math
import re
from datetime import date, timedelta
from functools import partial
from typing import Any

import pycountry

from .exceptions import AgentResponseError, GroqClientError
from .groq_client import GroqClient
from .prompts import (
    TRIP_FIELDS,
    extraction_prompt,
    itinerary_prompt,
    understanding_prompt,
)
from .schemas import AgentState, ItineraryDay, ProviderResult, TripDetails
from .tools.mock_providers import TravelDataProvider, TravelDataProviderError

_REQUIRED_FIELDS = (
    "departure_city",
    "destination",
    "start_date",
    "end_date",
    "traveller_count",
    "budget_amount",
    "budget_currency",
)
_CURRENCY_PATTERN = re.compile(r"^[A-Z]{3}$")
_NON_SPENDABLE_CURRENCY_CODES = frozenset(
    {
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
    }
)
_WEEKDAY_NAMES = (
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "Sunday",
)
_WEEKDAY_PATTERN = re.compile(
    r"\b(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)\b",
    re.IGNORECASE,
)
_COST_ESTIMATE_DISCLAIMER = (
    "Includes outbound transport and accommodation when both are available. "
    "Excludes return transport, food, and activity expenses. Uses illustrative "
    "simulated prices; not an actual quote or bookable price."
)
_SCHEDULE_WARNING = (
    "Activity opening days, operating hours, and event schedules are not verified; "
    "confirm locally before visiting."
)


def _parse_object(response: str, label: str) -> dict[str, Any]:
    try:
        value = json.loads(response)
    except json.JSONDecodeError as exc:
        raise AgentResponseError(f"{label} response was not valid JSON.") from exc
    if not isinstance(value, dict):
        raise AgentResponseError(f"{label} response must be a JSON object.")
    return value


def _failure_update(error: Exception) -> dict[str, Any]:
    """Return safe workflow error state without creating downstream content."""
    return {
        "status": "error",
        "error": str(error),
        "itinerary": None,
        "cost_estimate": None,
    }


def understand_request_node(
    state: AgentState, *, groq_client: GroqClient
) -> dict[str, Any]:
    user_request = state.get("user_request", "")
    if not isinstance(user_request, str):
        return {
            "status": "invalid_request",
            "validation_errors": ["user_request must be text."],
        }
    active_context = state.get("active_trip_context")
    if active_context is not None and not isinstance(active_context, dict):
        return {
            "status": "invalid_request",
            "validation_errors": ["active_trip_context must be an object."],
        }
    if active_context is not None:
        try:
            json.dumps(active_context, ensure_ascii=True, allow_nan=False)
        except (TypeError, ValueError):
            return {
                "status": "invalid_request",
                "validation_errors": [
                    "active_trip_context must contain JSON-serializable values."
                ],
            }
    user_request = user_request.strip()
    if not user_request:
        return {
            "status": "needs_clarification",
            "missing_fields": ["user_request"],
            "intent": "plan",
        }

    try:
        response = groq_client.generate_response(
            understanding_prompt(user_request, active_context is not None)
        )
        parsed = _parse_object(response, "Request understanding")
        intent = parsed.get("intent")
        if intent not in {"plan", "replan", "not_travel"}:
            raise AgentResponseError(
                "Request understanding returned an unsupported intent."
            )
    except (GroqClientError, AgentResponseError) as exc:
        return _failure_update(exc)

    if intent == "not_travel":
        return {
            "intent": intent,
            "status": "invalid_request",
            "validation_errors": ["The request is not a travel-planning request."],
        }
    if intent == "replan" and active_context is None:
        return {
            "intent": intent,
            "status": "invalid_request",
            "validation_errors": [
                "A replan request requires an active trip context."
            ],
        }
    return {"intent": intent}


def extract_trip_information_node(
    state: AgentState, *, groq_client: GroqClient
) -> dict[str, Any]:
    try:
        response = groq_client.generate_response(
            extraction_prompt(
                state.get("user_request", ""),
                state["intent"],
                state.get("active_trip_context"),
            )
        )
        parsed = _parse_object(response, "Trip extraction")
        if not any(field in parsed for field in TRIP_FIELDS):
            raise AgentResponseError("Trip extraction returned no trip fields.")
        requested_changes = _validated_requested_changes(parsed)
        extracted = _validated_extracted_fields(parsed)
    except (GroqClientError, AgentResponseError) as exc:
        return _failure_update(exc)

    if state["intent"] == "replan" and any(
        extracted[field] is not None and field not in requested_changes
        for field in TRIP_FIELDS
    ):
        return _failure_update(
            AgentResponseError(
                "Trip extraction returned values for fields not listed in requested_changes."
            )
        )

    active_context = state.get("active_trip_context") or {}
    trip_details: TripDetails = dict(active_context) if state["intent"] == "replan" else {}
    for field in TRIP_FIELDS:
        value = extracted.get(field)
        if state["intent"] == "replan" and field not in requested_changes:
            continue
        if value is not None:
            trip_details[field] = value

    ambiguous_changes = [
        field
        for field in requested_changes
        if state["intent"] == "replan" and extracted[field] is None
    ]
    if ambiguous_changes:
        return {
            "trip_details": trip_details,
            "status": "needs_clarification",
            "missing_fields": ambiguous_changes,
            "validation_errors": [],
        }

    if isinstance(trip_details.get("budget_currency"), str):
        trip_details["budget_currency"] = trip_details["budget_currency"].upper()

    return {"trip_details": trip_details}


def _validated_requested_changes(parsed: dict[str, Any]) -> list[str]:
    requested_changes = parsed.get("requested_changes")
    if not isinstance(requested_changes, list) or any(
        not isinstance(field, str) or field not in TRIP_FIELDS
        for field in requested_changes
    ):
        raise AgentResponseError(
            "Trip extraction 'requested_changes' must be a list of supported trip fields."
        )
    return requested_changes


def _validated_extracted_fields(parsed: dict[str, Any]) -> TripDetails:
    extracted: TripDetails = {}
    string_fields = (
        "departure_city",
        "destination",
        "start_date",
        "end_date",
        "budget_currency",
    )
    for field in string_fields:
        value = parsed.get(field)
        if value is not None and not isinstance(value, str):
            raise AgentResponseError(f"Trip extraction field '{field}' must be text.")
        extracted[field] = value

    traveller_count = parsed.get("traveller_count")
    if traveller_count is not None and (
        not isinstance(traveller_count, int) or isinstance(traveller_count, bool)
    ):
        raise AgentResponseError(
            "Trip extraction field 'traveller_count' must be an integer."
        )
    extracted["traveller_count"] = traveller_count

    budget_amount = parsed.get("budget_amount")
    if budget_amount is not None and (
        not isinstance(budget_amount, (int, float))
        or isinstance(budget_amount, bool)
    ):
        raise AgentResponseError(
            "Trip extraction field 'budget_amount' must be numeric."
        )
    extracted["budget_amount"] = (
        float(budget_amount) if budget_amount is not None else None
    )

    interests = parsed.get("interests")
    if interests is not None and (
        not isinstance(interests, list)
        or any(not isinstance(interest, str) for interest in interests)
    ):
        raise AgentResponseError(
            "Trip extraction field 'interests' must be a list of text values or null."
        )
    extracted["interests"] = interests
    return extracted


def validate_trip_information_node(state: AgentState) -> dict[str, Any]:
    trip = state.get("trip_details", {})
    missing_fields = [
        field
        for field in _REQUIRED_FIELDS
        if trip.get(field) is None
        or (isinstance(trip.get(field), str) and not trip[field].strip())
    ]
    if missing_fields:
        return {
            "status": "needs_clarification",
            "missing_fields": missing_fields,
            "validation_errors": [],
        }

    errors: list[str] = []
    for field in ("departure_city", "destination"):
        if not isinstance(trip[field], str):
            errors.append(f"{field} must be text.")

    try:
        if not _is_iso_date(trip["start_date"]) or not _is_iso_date(trip["end_date"]):
            raise ValueError("Dates must use YYYY-MM-DD format.")
        start = date.fromisoformat(trip["start_date"])
        end = date.fromisoformat(trip["end_date"])
        if end <= start:
            errors.append("end_date must be after start_date.")
    except (TypeError, ValueError):
        errors.append("start_date and end_date must be valid ISO dates (YYYY-MM-DD).")

    budget = trip["budget_amount"]
    if (
        not isinstance(budget, (int, float))
        or isinstance(budget, bool)
        or not math.isfinite(budget)
        or budget <= 0
    ):
        errors.append("budget_amount must be a finite number greater than zero.")
    currency = trip["budget_currency"]
    if not _is_supported_currency(currency):
        errors.append("budget_currency must be a supported ISO 4217 currency code.")
    if not isinstance(trip["traveller_count"], int) or isinstance(
        trip["traveller_count"], bool
    ):
        errors.append("traveller_count must be a whole number.")
    elif trip["traveller_count"] < 1:
        errors.append("traveller_count must be at least one.")
    interests = trip.get("interests")
    if interests is not None and (
        not isinstance(interests, list)
        or any(not isinstance(interest, str) for interest in interests)
    ):
        errors.append("interests must be a list of text values.")

    if errors:
        return {
            "status": "invalid_request",
            "missing_fields": [],
            "validation_errors": errors,
        }
    return {
        "status": "ready",
        "missing_fields": [],
        "validation_errors": [],
        "updated_trip_context": dict(trip),
    }


def _is_iso_date(value: object) -> bool:
    return (
        isinstance(value, str)
        and re.fullmatch(r"\d{4}-\d{2}-\d{2}", value) is not None
    )


def _is_supported_currency(value: object) -> bool:
    if (
        not isinstance(value, str)
        or not _CURRENCY_PATTERN.fullmatch(value)
        or value in _NON_SPENDABLE_CURRENCY_CODES
    ):
        return False
    currency = pycountry.currencies.get(alpha_3=value)
    return currency is not None and not getattr(currency, "withdrawal_date", None)


def planning_node(state: AgentState) -> dict[str, Any]:
    return {
        "planning_tasks": [
            "obtain transport estimate",
            "obtain lodging estimate",
            "obtain weather summary",
            "generate day-wise itinerary",
            "calculate estimated costs",
        ]
    }


def mock_travel_data_node(
    state: AgentState, *, providers: TravelDataProvider
) -> dict[str, Any]:
    trip = state["trip_details"]
    calls = (
        ("transport", providers.transport_estimate),
        ("lodging", providers.lodging_estimate),
        ("weather", providers.weather_summary),
    )
    travel_data: dict[str, ProviderResult] = {}
    failures: list[str] = []
    for name, provider_call in calls:
        try:
            travel_data[name] = provider_call(trip)
        except TravelDataProviderError as exc:
            failures.append(f"{name}: {exc}")

    warnings = [
        f"{name.capitalize()} provider data is unavailable: {message}"
        for name, message in (failure.split(": ", 1) for failure in failures)
    ]
    if "transport" not in travel_data and "lodging" not in travel_data:
        return {
            "travel_data": travel_data,
            "provider_failures": failures,
            "warnings": warnings,
            "status": "provider_failed",
        }
    return {
        "travel_data": travel_data,
        "provider_failures": failures,
        "warnings": warnings,
        "status": "partial" if failures else "ready",
    }


def generate_itinerary_node(
    state: AgentState, *, groq_client: GroqClient
) -> dict[str, Any]:
    try:
        response = groq_client.generate_response(
            itinerary_prompt(
                state["trip_details"],
                state.get("travel_data", {}),
                state.get("user_request"),
            )
        )
        parsed = _parse_object(response, "Itinerary")
        itinerary = _validated_itinerary(parsed, state["trip_details"])
    except (GroqClientError, AgentResponseError) as exc:
        return _failure_update(exc)
    update: dict[str, Any] = {"itinerary": itinerary}
    if any(
        _WEEKDAY_PATTERN.search(activity)
        for day in itinerary
        for activity in day["activities"]
    ):
        warnings = list(state.get("warnings", []))
        warnings.append(
            "A weekday is mentioned in an activity, but its event schedule is unverified."
        )
        update["warnings"] = warnings
    return update


def _validated_itinerary(
    parsed: dict[str, Any], trip: TripDetails
) -> list[ItineraryDay]:
    days = parsed.get("days")
    if not isinstance(days, list):
        raise AgentResponseError("Itinerary response must contain a days array.")

    start = date.fromisoformat(trip["start_date"])
    end = date.fromisoformat(trip["end_date"])
    expected_dates: list[str] = []
    current = start
    while current <= end:
        expected_dates.append(current.isoformat())
        current += timedelta(days=1)

    itinerary: list[ItineraryDay] = []
    for item in days:
        if not isinstance(item, dict):
            raise AgentResponseError("Each itinerary day must be an object.")
        day_date = item.get("date")
        activities = item.get("activities")
        if (
            not isinstance(activities, list)
            or not activities
            or any(
                not isinstance(activity, str) or not activity.strip()
                for activity in activities
            )
        ):
            raise AgentResponseError(
                "Each itinerary day needs an ISO date and non-empty activity strings."
            )
        if not _is_iso_date(day_date):
            raise AgentResponseError("Itinerary dates must use YYYY-MM-DD format.")
        try:
            date.fromisoformat(day_date)
        except ValueError as exc:
            raise AgentResponseError(
                "Itinerary dates must use YYYY-MM-DD format."
            ) from exc
        labelled_activities = [
            _label_unverified_schedule(activity, day_date) for activity in activities
        ]
        itinerary.append({"date": day_date, "activities": labelled_activities})

    actual_dates = [day["date"] for day in itinerary]
    if actual_dates != expected_dates:
        raise AgentResponseError(
            "Itinerary must include each trip date exactly once in chronological order."
        )
    return itinerary


def _label_unverified_schedule(activity: str, day_date: str) -> str:
    weekday_matches = _WEEKDAY_PATTERN.findall(activity)
    if not weekday_matches:
        return activity

    date_weekday = _WEEKDAY_NAMES[date.fromisoformat(day_date).weekday()]
    if any(weekday.casefold() != date_weekday.casefold() for weekday in weekday_matches):
        note = (
            "UNVERIFIED SCHEDULE: weekday reference does not match this itinerary "
            f"date ({day_date}); confirm the event date before visiting."
        )
    else:
        note = (
            "UNVERIFIED SCHEDULE: confirm the event date, opening days, and hours "
            "before visiting."
        )
    return f"{activity} [{note}]"


def estimate_costs_node(state: AgentState) -> dict[str, Any]:
    trip = state["trip_details"]
    travel_data = state.get("travel_data", {})
    breakdown: dict[str, float] = {}
    for category in ("transport", "lodging"):
        result = travel_data.get(category)
        if result is None:
            continue
        amount = result.get("estimated_cost")
        if amount is not None and result.get("currency") == trip["budget_currency"]:
            breakdown[category] = float(amount)

    all_cost_categories_available = set(breakdown) == {"transport", "lodging"}
    subtotal = round(sum(breakdown.values()), 2)
    total = subtotal if all_cost_categories_available else None
    estimate = {
        "total_amount": total,
        "subtotal_amount": subtotal,
        "currency": trip["budget_currency"],
        "breakdown": breakdown,
        "is_partial": not all_cost_categories_available,
        "is_simulated": True,
        "disclaimer": _COST_ESTIMATE_DISCLAIMER,
        "budget_amount": trip["budget_amount"],
        "within_budget": total <= trip["budget_amount"] if total is not None else None,
    }
    warnings = list(state.get("warnings", []))
    for category in ("transport", "lodging"):
        if category not in breakdown:
            warnings.append(
                f"The {category} cost estimate is unavailable; total cost is partial."
            )
    return {
        "cost_estimate": estimate,
        "status": (
            "complete"
            if state.get("status") == "ready" and all_cost_categories_available
            else "partial"
        ),
        "warnings": warnings,
    }


def final_result_node(state: AgentState) -> dict[str, Any]:
    status = state.get("status", "error")
    warnings = list(state.get("warnings", []))
    missing = state.get("missing_fields", [])
    validation_errors = state.get("validation_errors", [])
    travel_data = state.get("travel_data", {})
    provider_statuses = []
    for name, result in travel_data.items():
        if result.get("simulated") is True:
            data_status = "simulated"
        elif result.get("simulated") is False:
            data_status = "non-simulated"
        else:
            data_status = "simulation status unavailable"
        provider_statuses.append(f"{name.capitalize()} data is {data_status}")
    provider_status = (
        "Provider data: " + "; ".join(provider_statuses) + "."
        if provider_statuses
        else "Provider data status is unavailable."
    )

    if status == "complete":
        warnings.append(_SCHEDULE_WARNING)
        message = (
            "Trip itinerary and estimated costs are ready. "
            f"{provider_status} The cost estimate uses illustrative simulated prices, "
            "not actual quotes or bookable prices. Activities are AI-generated "
            "suggestions, not verified bookings. Opening days and schedules are "
            "unverified."
        )
    elif status == "partial":
        warnings.append(_SCHEDULE_WARNING)
        message = (
            "A partial trip plan is ready. Some provider data or cost categories are "
            f"unavailable. {provider_status} The available cost estimate uses "
            "illustrative simulated prices, not actual quotes or bookable prices. "
            "Activities are AI-generated suggestions, not verified bookings. "
            "Opening days and schedules are unverified."
        )
    elif status == "needs_clarification":
        message = "Please provide the missing trip details: " + ", ".join(missing) + "."
    elif status == "invalid_request":
        message = "The trip request could not be validated: " + " ".join(
            validation_errors
        )
    elif status == "provider_failed":
        message = "Travel-data providers failed; there is not enough data to build a plan."
    else:
        status = "error"
        message = state.get("error") or "The travel-planning workflow failed."
        warnings.append("No itinerary was generated because the workflow failed.")

    return {
        "status": status,
        "message": message,
        "updated_trip_context": state.get("updated_trip_context"),
        "itinerary": state.get("itinerary"),
        "travel_data": travel_data,
        "cost_estimate": state.get("cost_estimate"),
        "missing_fields": missing,
        "validation_errors": validation_errors,
        "warnings": warnings,
        "error": state.get("error"),
    }


def bind_groq_nodes(groq_client: GroqClient) -> tuple[Any, Any, Any]:
    """Bind the existing Groq client to the three LLM-backed graph nodes."""
    return (
        partial(understand_request_node, groq_client=groq_client),
        partial(extract_trip_information_node, groq_client=groq_client),
        partial(generate_itinerary_node, groq_client=groq_client),
    )
