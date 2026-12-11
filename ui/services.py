"""Storage and agent integration adapter for TravelPlanner AI."""

from __future__ import annotations

import copy
import logging
from datetime import date, timedelta
from typing import Any
from uuid import uuid4

import streamlit as st

logger = logging.getLogger(__name__)

_EXTRA_TRIP_KEYS: tuple[str, ...] = (
    "budget_breakdown",
    "weather",
    "transport",
    "hotels",
    "budget_amount",
    "currency",
    "is_sample_preview",
    "warnings",
    "disclaimer",
)


def _load_backend() -> tuple[Any, Any]:
    """Safely import Member 3's backend.services and backend.models if available."""
    try:
        import backend.models as backend_models
        import backend.services as backend_services

        return backend_services, backend_models
    except ImportError:
        return None, None


def _load_agent_service() -> Any:
    """Load the current AI persistence service without hiding runtime failures."""
    try:
        import ai_agent.database_service as agent_service

        return agent_service
    except ImportError:
        return None


def get_storage_mode() -> str:
    """Return 'sqlite' when Member 3's backend is available, else 'session_fallback'."""
    backend_services, _ = _load_backend()
    return "sqlite" if backend_services is not None else "session_fallback"


def _format_amount(amount: float | int | None, currency: str) -> str:
    """Format a numeric amount with currency."""
    if amount is None:
        return "N/A"
    numeric = float(amount)
    if numeric.is_integer():
        return f"{numeric:,.0f} {currency}"
    return f"{numeric:,.2f} {currency}"


def build_sample_preview_trip(trip_request: dict[str, Any]) -> dict[str, Any]:
    """Build a clearly labeled sample itinerary matching the user's trip_request."""
    origin = str(trip_request.get("origin", "Origin"))
    destination = str(trip_request.get("destination", "Destination"))
    start_str = trip_request.get("start_date")
    end_str = trip_request.get("end_date")
    num_days = int(trip_request.get("num_days", 3))
    num_travellers = int(trip_request.get("num_travellers", 1))
    budget_amount = float(trip_request.get("budget_amount", 25000.0))
    currency = str(trip_request.get("currency", "INR"))
    interests: list[str] = list(trip_request.get("interests", []))

    transport_est = round(budget_amount * 0.25, 2)
    hotel_est = round(budget_amount * 0.35, 2)
    activities_est = round(budget_amount * 0.22, 2)
    misc_est = round(budget_amount * 0.08, 2)
    total_est = round(transport_est + hotel_est + activities_est + misc_est, 2)

    parsed_start: date | None = None
    if start_str:
        try:
            parsed_start = date.fromisoformat(str(start_str))
        except ValueError:
            parsed_start = None

    primary_interest = interests[0] if interests else "Sightseeing"
    secondary_interest = interests[1] if len(interests) > 1 else primary_interest

    days: list[dict[str, Any]] = []
    for idx in range(num_days):
        day_num = idx + 1
        day_date = (
            (parsed_start + timedelta(days=idx)).isoformat()
            if parsed_start is not None
            else None
        )
        per_day_activity_cost = round(activities_est / max(num_days, 1) / 2, 2)

        if day_num == 1:
            theme = f"Arrival & {primary_interest} Introduction"
            items = [
                {
                    "order_index": 1,
                    "time_slot": "09:30 - 11:30",
                    "title": f"Arrive in {destination} & Hotel Check-in",
                    "category": "Logistics",
                    "location": f"{destination} Central Area",
                    "description": f"Travel from {origin} to {destination} and settle in.",
                    "estimated_cost": 0.0,
                    "notes": "Keep digital booking references handy.",
                },
                {
                    "order_index": 2,
                    "time_slot": "14:00 - 17:30",
                    "title": f"{primary_interest} Walk & Local Landmarks",
                    "category": primary_interest,
                    "location": f"Old Quarter, {destination}",
                    "description": f"Explore highlights tailored to {primary_interest.lower()}.",
                    "estimated_cost": per_day_activity_cost,
                    "notes": "Comfortable walking shoes recommended.",
                },
            ]
        elif day_num == num_days:
            theme = f"Local Flavors & Departure to {origin}"
            items = [
                {
                    "order_index": 1,
                    "time_slot": "09:00 - 11:30",
                    "title": f"Morning {secondary_interest} & Souvenir Stop",
                    "category": secondary_interest,
                    "location": f"{destination} Market District",
                    "description": "Pick up local specialties before heading back.",
                    "estimated_cost": per_day_activity_cost,
                    "notes": None,
                },
                {
                    "order_index": 2,
                    "time_slot": "15:00 - 18:00",
                    "title": f"Return Journey to {origin}",
                    "category": "Logistics",
                    "location": f"{destination} Transit Hub",
                    "description": "Check out and depart on your return route.",
                    "estimated_cost": 0.0,
                    "notes": "Allow buffer time for transit.",
                },
            ]
        else:
            theme = f"Full-Day {secondary_interest} & Exploration"
            items = [
                {
                    "order_index": 1,
                    "time_slot": "09:30 - 13:00",
                    "title": f"{secondary_interest} Guided Experience",
                    "category": secondary_interest,
                    "location": f"{destination} Scenic Zone",
                    "description": f"Spend the morning immersed in {secondary_interest.lower()}.",
                    "estimated_cost": per_day_activity_cost,
                    "notes": "Arrive early to avoid peak crowds.",
                },
                {
                    "order_index": 2,
                    "time_slot": "16:00 - 19:30",
                    "title": "Sunset Viewpoint & Regional Dinner",
                    "category": "Food & Culinary",
                    "location": f"{destination} Waterfront / Promenade",
                    "description": "Relaxed evening dining with local dishes.",
                    "estimated_cost": per_day_activity_cost,
                    "notes": None,
                },
            ]

        days.append(
            {
                "day_number": day_num,
                "date": day_date,
                "theme": theme,
                "items": items,
            }
        )

    nightly_rate = round(hotel_est / max(num_days - 1, 1), 2)
    return {
        "is_sample_preview": True,
        "title": f"{num_days}-Day Trip to {destination}",
        "origin": origin,
        "destination": destination,
        "start_date": start_str,
        "end_date": end_str,
        "num_days": num_days,
        "num_travellers": num_travellers,
        "budget": trip_request.get("budget", _format_amount(budget_amount, currency)),
        "budget_amount": budget_amount,
        "currency": currency,
        "interests": interests,
        "summary": (
            f"Sample {num_days}-day itinerary from {origin} to {destination} for "
            f"{num_travellers} traveller(s), focused on {', '.join(interests) or 'general sightseeing'}."
        ),
        "budget_breakdown": {
            "target_budget": budget_amount,
            "estimated_total": total_est,
            "currency": currency,
            "categories": {
                "Transport": transport_est,
                "Accommodation": hotel_est,
                "Activities & Food": activities_est,
                "Miscellaneous": misc_est,
            },
        },
        "weather": {
            "temperature_range": "24°C - 31°C",
            "condition": "Partly cloudy with mild breeze",
            "tip": "Carry light clothing, sunglasses, and stay hydrated during midday walks.",
        },
        "transport": [
            {
                "mode": "Flight",
                "provider": "Sample Air Express",
                "route": f"{origin} → {destination}",
                "duration": "1h 45m",
                "estimated_cost": round(transport_est * 0.65, 2),
                "is_simulated": True,
            },
            {
                "mode": "Overnight Train / Bus",
                "provider": "Sample Rail & Coach",
                "route": f"{origin} → {destination}",
                "duration": "8h 30m",
                "estimated_cost": round(transport_est * 0.35, 2),
                "is_simulated": True,
            },
        ],
        "hotels": [
            {
                "name": f"{destination} Central Residency",
                "location": f"Central {destination}",
                "rating": "4.3 / 5",
                "price_per_night": nightly_rate,
                "total_cost": hotel_est,
                "highlights": "Complimentary breakfast, Wi-Fi, near major transit",
                "is_simulated": True,
            },
            {
                "name": "Harborview Boutique Stay",
                "location": f"{destination} Scenic District",
                "rating": "4.6 / 5",
                "price_per_night": round(nightly_rate * 1.15, 2),
                "total_cost": round(hotel_est * 1.15, 2),
                "highlights": "Quiet neighborhood, rooftop cafe, late check-out",
                "is_simulated": True,
            },
        ],
        "days": days,
    }


def _recalculate_total(trip: dict[str, Any]) -> float:
    """Recalculate and store estimated_total from budget_breakdown categories."""
    breakdown = trip.setdefault("budget_breakdown", {})
    categories = breakdown.get("categories") or {}
    if categories:
        total = round(sum(float(v) for v in categories.values() if v is not None), 2)
        breakdown["estimated_total"] = total
        return total
    return float(breakdown.get("estimated_total") or 0.0)


def build_simulated_proposal(
    user_text: str, active_trip: dict[str, Any]
) -> dict[str, Any]:
    """Generate a deterministic simulated modification proposal on a deep copy."""
    updated = copy.deepcopy(active_trip)
    breakdown = updated.setdefault("budget_breakdown", {})
    categories = breakdown.setdefault("categories", {})
    currency = str(breakdown.get("currency") or updated.get("currency") or "INR")
    old_total = float(breakdown.get("estimated_total") or _recalculate_total(updated))

    lowered = user_text.lower()

    if any(word in lowered for word in ("cheaper", "budget", "cost", "save", "reduce")):
        if "Accommodation" in categories:
            categories["Accommodation"] = round(categories["Accommodation"] * 0.8, 2)
        if "Activities & Food" in categories:
            categories["Activities & Food"] = round(
                categories["Activities & Food"] * 0.85, 2
            )
        for hotel in updated.get("hotels") or []:
            if hotel.get("price_per_night") is not None:
                hotel["price_per_night"] = round(float(hotel["price_per_night"]) * 0.8, 2)
            if hotel.get("total_cost") is not None:
                hotel["total_cost"] = round(float(hotel["total_cost"]) * 0.8, 2)
        for day in updated.get("days") or []:
            for item in day.get("items") or []:
                if item.get("estimated_cost"):
                    item["estimated_cost"] = round(float(item["estimated_cost"]) * 0.85, 2)

        new_total = _recalculate_total(updated)
        summary = (
            "Simulated Proposal: Reduced accommodation estimate by 20% and activity/food "
            "estimates by 15% to lower overall trip cost."
        )

    elif any(word in lowered for word in ("hotel", "stay", "accommodation", "room")):
        destination = updated.get("destination", "Destination")
        hotels = updated.setdefault("hotels", [])
        current_hotel_cost = float(categories.get("Accommodation") or 6000.0)
        new_hotel_cost = round(current_hotel_cost * 0.9, 2)
        num_days = max(int(updated.get("num_days", 3)) - 1, 1)
        new_hotel = {
            "name": f"{destination} Comfort Suites (Alternative)",
            "location": f"Midtown {destination}",
            "rating": "4.4 / 5",
            "price_per_night": round(new_hotel_cost / num_days, 2),
            "total_cost": new_hotel_cost,
            "highlights": "Updated option with flexible check-in & breakfast included",
            "is_simulated": True,
        }
        if hotels:
            hotels[0] = new_hotel
        else:
            hotels.append(new_hotel)
        if "Accommodation" in categories:
            categories["Accommodation"] = new_hotel_cost

        new_total = _recalculate_total(updated)
        summary = (
            f"Simulated Proposal: Replaced primary hotel with '{new_hotel['name']}' "
            "and updated accommodation budget estimate."
        )

    elif any(word in lowered for word in ("food", "culinary", "eat", "restaurant", "spot")):
        days = updated.setdefault("days", [])
        extra_cost = 800.0 if currency == "INR" else 25.0
        if days:
            first_day = days[0]
            items = first_day.setdefault("items", [])
            next_index = max((i.get("order_index", 0) for i in items), default=0) + 1
            items.append(
                {
                    "order_index": next_index,
                    "time_slot": "19:30 - 21:00",
                    "title": f"Local Food Walk in {updated.get('destination', 'Town')}",
                    "category": "Food & Culinary",
                    "location": "Local Market Street",
                    "description": "Added sample evening food tasting stop based on your request.",
                    "estimated_cost": extra_cost,
                    "notes": "Simulated suggestion — verify local timings.",
                }
            )
        if "Activities & Food" in categories:
            categories["Activities & Food"] = round(
                float(categories["Activities & Food"]) + extra_cost, 2
            )

        new_total = _recalculate_total(updated)
        summary = (
            "Simulated Proposal: Added a Local Food Walk to Day 1 and updated "
            "Activities & Food budget."
        )

    else:
        days = updated.get("days") or []
        if days:
            days[0]["theme"] = f"{days[0].get('theme', 'Day 1')} (Relaxed Pace)"
            for item in days[0].get("items") or []:
                if not item.get("notes"):
                    item["notes"] = "Adjusted for a more relaxed pace."
        new_total = _recalculate_total(updated)
        summary = (
            f"Simulated Proposal: Adjusted Day 1 pace and schedule notes based on "
            f"your request ('{user_text}')."
        )

    budget_delta = round(new_total - old_total, 2)
    return {
        "summary": summary,
        "updated_trip": updated,
        "budget_delta": budget_delta,
        "currency": currency,
    }


def _normalize_days_for_backend(days: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Normalize day/item dicts to satisfy Member 3's itinerary_days_from_list contract."""
    normalized_days: list[dict[str, Any]] = []
    for day_idx, day in enumerate(days or []):
        raw_items = day.get("items") or []
        normalized_items: list[dict[str, Any]] = []
        for item_idx, item in enumerate(raw_items):
            cost = item.get("estimated_cost")
            normalized_items.append(
                {
                    "order_index": int(item.get("order_index", item_idx + 1)),
                    "title": str(item.get("title") or "Untitled Activity"),
                    "time_slot": item.get("time_slot"),
                    "category": item.get("category"),
                    "location": item.get("location"),
                    "description": item.get("description"),
                    "estimated_cost": float(cost) if cost is not None else None,
                    "notes": item.get("notes"),
                }
            )
        normalized_days.append(
            {
                "day_number": int(day.get("day_number", day_idx + 1)),
                "date": day.get("date"),
                "theme": day.get("theme"),
                "items": normalized_items,
            }
        )
    return normalized_days


def _extract_preferences(
    active_trip: dict[str, Any], thread_id: str | None = None
) -> dict[str, Any]:
    """Pack extra UI metadata into preferences so zero trip details are lost in SQLite."""
    prefs = copy.deepcopy(active_trip.get("preferences") or {})
    for key in _EXTRA_TRIP_KEYS:
        if key in active_trip:
            prefs[key] = copy.deepcopy(active_trip[key])
    if thread_id:
        prefs["_thread_id"] = thread_id
    return prefs


def _restore_trip_from_workspace(workspace: Any) -> tuple[dict[str, Any], list[dict[str, Any]], str | None]:
    """Convert Member 3's TripWorkspace into (active_trip, chat_messages, thread_id)."""
    trip = workspace.trip
    agent_state = workspace.agent_state or {}
    chat_messages = copy.deepcopy(agent_state.get("messages") or [])
    try:
        from ai_agent.database_adapter import workspace_to_agent_context

        agent_context = workspace_to_agent_context(workspace)
    except ImportError:
        agent_context = None
    restored = trip_workspace_to_frontend_trip(
        workspace,
        agent_context=agent_context,
        chat_messages=chat_messages,
    )
    saved_thread = (trip.preferences or {}).get("_thread_id")
    resolved_thread_id = workspace.thread_id or saved_thread
    return restored, chat_messages, resolved_thread_id


def _agent_days_to_frontend(itinerary: Any) -> list[dict[str, Any]]:
    """Map AgentOutput itinerary days into the frontend's persisted-day shape."""
    if not isinstance(itinerary, list):
        return []
    days: list[dict[str, Any]] = []
    for day_number, day in enumerate(itinerary, start=1):
        if not isinstance(day, dict):
            continue
        activities = day.get("activities")
        if not isinstance(activities, list):
            activities = []
        days.append(
            {
                "day_number": day_number,
                "date": day.get("date"),
                "theme": None,
                "items": [
                    {"order_index": order, "title": activity}
                    for order, activity in enumerate(activities, start=1)
                    if isinstance(activity, str) and activity.strip()
                ],
            }
        )
    return days


def _provider_estimate(result: Any, title: str) -> list[dict[str, Any]]:
    """Convert a ProviderResult to one honest summary estimate for display."""
    if not isinstance(result, dict):
        return []
    estimate = {
        "mode": title,
        "name": title,
        "provider": result.get("provider"),
        "estimated_cost": result.get("estimated_cost"),
        "total_cost": result.get("estimated_cost"),
        "is_simulated": bool(result.get("simulated", False)),
        "summary": result.get("summary"),
    }
    return [estimate]


def trip_workspace_to_frontend_trip(
    workspace: Any,
    agent_output: dict[str, Any] | None = None,
    agent_context: dict[str, Any] | None = None,
    chat_messages: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Map a TripWorkspace and optional AgentOutput into the Streamlit trip shape."""
    trip = workspace.trip
    prefs = copy.deepcopy(trip.preferences or {})
    state = copy.deepcopy(workspace.agent_state or {})
    if chat_messages is not None:
        state["messages"] = copy.deepcopy(chat_messages)
    output = agent_output or state
    context = output.get("updated_trip_context")
    if not isinstance(context, dict):
        context = {}
    travel_data = output.get("travel_data")
    if not isinstance(travel_data, dict):
        travel_data = {}
    cost = output.get("cost_estimate")
    if not isinstance(cost, dict):
        cost = {}

    currency = (
        context.get("budget_currency")
        or prefs.get("budget_currency")
        or (cost.get("currency") if isinstance(cost.get("currency"), str) else None)
        or "INR"
    )
    budget_amount = context.get("budget_amount")
    if budget_amount is None:
        budget_amount = prefs.get("budget_amount", cost.get("budget_amount"))

    raw_breakdown = cost.get("breakdown")
    categories: dict[str, Any] = {}
    if isinstance(raw_breakdown, dict):
        labels = {"transport": "Transport", "lodging": "Accommodation"}
        categories = {
            labels.get(key, str(key).replace("_", " ").title()): value
            for key, value in raw_breakdown.items()
            if isinstance(value, (int, float)) and not isinstance(value, bool)
        }
    total = cost.get("total_amount")
    budget_breakdown = {
        "target_budget": budget_amount,
        "estimated_total": total,
        "currency": currency,
        "categories": categories,
        "disclaimer": cost.get("disclaimer"),
        "is_simulated": bool(cost.get("is_simulated", False)),
    }

    weather_result = travel_data.get("weather")
    weather = None
    if isinstance(weather_result, dict):
        weather = {
            "summary": weather_result.get("summary"),
            "simulated": bool(weather_result.get("simulated", False)),
        }
    if weather is None and agent_output is None:
        weather = prefs.get("weather")

    transport = _provider_estimate(travel_data.get("transport"), "Transport estimate")
    hotels = _provider_estimate(travel_data.get("lodging"), "Accommodation estimate")
    if not travel_data and agent_output is None:
        transport = copy.deepcopy(prefs.get("transport") or [])
        hotels = copy.deepcopy(prefs.get("hotels") or [])

    details = {
        "origin": context.get("departure_city") or trip.origin,
        "destination": context.get("destination") or trip.destination,
        "start_date": context.get("start_date") or trip.start_date,
        "end_date": context.get("end_date") or trip.end_date,
        "num_travellers": context.get("traveller_count") or trip.num_travellers,
        "interests": context.get("interests") or list(trip.interests or []),
    }
    days = (
        _agent_days_to_frontend(agent_output.get("itinerary"))
        if agent_output and agent_output.get("itinerary") is not None
        else copy.deepcopy(trip.days or [])
    )
    result = {
        "id": trip.id,
        "thread_id": workspace.thread_id or f"trip-{trip.id}",
        "title": trip.title,
        **details,
        "num_days": len(days) or trip.num_days,
        "budget": trip.budget,
        "budget_amount": budget_amount,
        "currency": currency,
        "preferences": prefs,
        "summary": (
            agent_output.get("message")
            if agent_output and agent_output.get("message")
            else trip.summary
        ),
        "days": days,
        "budget_breakdown": budget_breakdown,
        "transport": transport,
        "hotels": hotels,
        "weather": weather,
        "warnings": copy.deepcopy(
            (output.get("warnings") or [])
            if agent_output is not None
            else (output.get("warnings") or prefs.get("warnings") or [])
        ),
        "is_sample_preview": bool(prefs.get("is_sample_preview", False)),
        "_agent_state": state,
        "_agent_context": copy.deepcopy(agent_context or context),
    }
    return result


class TripStorageService:
    """Storage adapter using Member 3's SQLite backend or a session-state fallback."""

    @staticmethod
    def _ensure_fallback_store() -> dict[int, dict[str, Any]]:
        if "_fallback_saved_trips" not in st.session_state:
            st.session_state["_fallback_saved_trips"] = {}
        if "_fallback_next_id" not in st.session_state:
            st.session_state["_fallback_next_id"] = 1
        return st.session_state["_fallback_saved_trips"]

    def list_trips(self) -> list[dict[str, Any]]:
        """Return saved trip summaries ordered by most recently updated."""
        backend_services, _ = _load_backend()
        if backend_services is not None:
            backend_services.initialize_backend()
            summaries = backend_services.list_saved_trips()
            return [
                {
                    "id": s.id,
                    "title": s.title,
                    "destination": s.destination,
                    "num_days": s.num_days,
                    "num_travellers": s.num_travellers,
                    "start_date": s.start_date,
                    "end_date": s.end_date,
                    "budget": s.budget,
                    "created_at": s.created_at,
                    "updated_at": s.updated_at,
                }
                for s in summaries
            ]

        store = self._ensure_fallback_store()
        return [
            {
                "id": record["id"],
                "title": record["trip"].get("title", "Saved Trip"),
                "destination": record["trip"].get("destination", ""),
                "num_days": record["trip"].get("num_days", 1),
                "num_travellers": record["trip"].get("num_travellers", 1),
                "start_date": record["trip"].get("start_date"),
                "end_date": record["trip"].get("end_date"),
                "budget": record["trip"].get("budget"),
            }
            for record in reversed(list(store.values()))
        ]

    def save_or_update(
        self,
        active_trip: dict[str, Any],
        chat_messages: list[dict[str, Any]],
        trip_id: int | None = None,
        thread_id: str | None = None,
    ) -> tuple[int, str]:
        """Save a new trip or update an existing saved trip, returning (trip_id, thread_id)."""
        backend_services, backend_models = _load_backend()
        if backend_services is not None and backend_models is not None:
            backend_services.initialize_backend()
            normalized_days = _normalize_days_for_backend(active_trip.get("days") or [])
            resolved_thread_id = thread_id or (
                f"trip-{trip_id}" if trip_id is not None else f"thread-{uuid4().hex[:12]}"
            )
            preferences = _extract_preferences(active_trip, thread_id=resolved_thread_id)
            agent_state = copy.deepcopy(active_trip.get("_agent_state") or {})
            agent_state["messages"] = copy.deepcopy(chat_messages)

            if trip_id is None:
                payload = {
                    "title": active_trip.get("title")
                    or f"Trip to {active_trip.get('destination', 'Destination')}",
                    "destination": active_trip.get("destination", ""),
                    "num_days": int(active_trip.get("num_days", 1)),
                    "origin": active_trip.get("origin"),
                    "start_date": active_trip.get("start_date"),
                    "end_date": active_trip.get("end_date"),
                    "num_travellers": int(active_trip.get("num_travellers", 1)),
                    "budget": active_trip.get("budget"),
                    "interests": list(active_trip.get("interests") or []),
                    "preferences": preferences,
                    "summary": active_trip.get("summary"),
                    "days": normalized_days,
                }
                trip_input = backend_models.trip_create_from_dict(payload)
                new_id = backend_services.create_saved_trip(
                    trip_input,
                    thread_id=resolved_thread_id,
                    agent_state=agent_state,
                )
                return new_id, resolved_thread_id

            workspace = backend_services.get_trip_workspace(
                trip_id, thread_id=resolved_thread_id
            )
            if workspace is None:
                raise ValueError(f"Saved trip {trip_id} could not be found.")
            if not active_trip.get("_agent_state"):
                agent_state = copy.deepcopy(workspace.agent_state or {})
                agent_state["messages"] = copy.deepcopy(chat_messages)

            day_inputs = backend_models.itinerary_days_from_list(normalized_days)
            backend_services.update_saved_trip_full(
                trip_id,
                days=day_inputs,
                thread_id=resolved_thread_id,
                state=agent_state,
                title=workspace.trip.title,
                destination=active_trip.get("destination") or workspace.trip.destination,
                origin=active_trip.get("origin"),
                start_date=active_trip.get("start_date"),
                end_date=active_trip.get("end_date"),
                num_days=int(active_trip.get("num_days") or len(day_inputs) or 1),
                num_travellers=int(
                    active_trip.get("num_travellers") or workspace.trip.num_travellers
                ),
                budget=active_trip.get("budget"),
                interests=list(active_trip.get("interests") or []),
                preferences=preferences,
                summary=active_trip.get("summary"),
            )
            return trip_id, resolved_thread_id

        # Session fallback mode
        store = self._ensure_fallback_store()
        if trip_id is None or trip_id not in store:
            new_id = int(st.session_state["_fallback_next_id"])
            st.session_state["_fallback_next_id"] = new_id + 1
            resolved_thread_id = thread_id or f"trip-{new_id}"
        else:
            new_id = trip_id
            resolved_thread_id = thread_id or store[new_id].get("thread_id") or f"trip-{new_id}"

        store[new_id] = {
            "id": new_id,
            "thread_id": resolved_thread_id,
            "trip": copy.deepcopy(active_trip),
            "chat_messages": copy.deepcopy(chat_messages),
        }
        return new_id, resolved_thread_id

    def open_trip(
        self, trip_id: int, thread_id: str | None = None
    ) -> tuple[dict[str, Any] | None, list[dict[str, Any]], str | None]:
        """Load a saved trip and its chat history."""
        backend_services, _ = _load_backend()
        if backend_services is not None:
            backend_services.initialize_backend()
            agent_service = _load_agent_service()
            if agent_service is not None and thread_id in {
                None,
                f"trip-{trip_id}",
            }:
                loaded = agent_service.load_saved_trip(trip_id)
                if loaded is not None:
                    workspace = loaded["workspace"]
                    saved_thread = (workspace.trip.preferences or {}).get("_thread_id")
                    if workspace.agent_state is None and saved_thread:
                        legacy_workspace = backend_services.get_trip_workspace(
                            trip_id,
                            thread_id=saved_thread,
                        )
                        if legacy_workspace is not None:
                            workspace = legacy_workspace
                    restored = trip_workspace_to_frontend_trip(
                        workspace,
                        agent_context=loaded.get("agent_context"),
                    )
                    messages = copy.deepcopy(
                        (workspace.agent_state or {}).get("messages") or []
                    )
                    return (
                        restored,
                        messages,
                        workspace.thread_id or f"trip-{trip_id}",
                    )

            workspace = backend_services.get_trip_workspace(trip_id, thread_id=thread_id)
            if workspace is None:
                return None, [], None
            if workspace.agent_state is None and thread_id is None:
                saved_tid = (workspace.trip.preferences or {}).get("_thread_id") or f"trip-{trip_id}"
                workspace = backend_services.get_trip_workspace(trip_id, thread_id=saved_tid)
                if workspace is None:
                    return None, [], None
            return _restore_trip_from_workspace(workspace)

        store = self._ensure_fallback_store()
        record = store.get(trip_id)
        if record is None:
            return None, [], None
        return (
            copy.deepcopy(record["trip"]),
            copy.deepcopy(record["chat_messages"]),
            record.get("thread_id"),
        )

    def delete_trip(self, trip_id: int) -> bool:
        """Delete a saved trip by ID."""
        backend_services, _ = _load_backend()
        if backend_services is not None:
            backend_services.initialize_backend()
            return bool(backend_services.delete_saved_trip(trip_id))

        store = self._ensure_fallback_store()
        return store.pop(trip_id, None) is not None


_storage_service = TripStorageService()


def fetch_saved_trips() -> list[dict[str, Any]]:
    """Fetch saved trip summaries from the active storage backend."""
    return _storage_service.list_trips()


def save_or_update_trip(
    active_trip: dict[str, Any],
    chat_messages: list[dict[str, Any]],
    trip_id: int | None = None,
    thread_id: str | None = None,
) -> tuple[int, str]:
    """Save or update a trip and its chat history."""
    return _storage_service.save_or_update(
        active_trip=active_trip,
        chat_messages=chat_messages,
        trip_id=trip_id,
        thread_id=thread_id,
    )


def open_saved_trip(
    trip_id: int, thread_id: str | None = None
) -> tuple[dict[str, Any] | None, list[dict[str, Any]], str | None]:
    """Open a saved trip and restore its itinerary and chat messages."""
    return _storage_service.open_trip(trip_id=trip_id, thread_id=thread_id)


def remove_saved_trip(trip_id: int) -> bool:
    """Delete a saved trip."""
    return _storage_service.delete_trip(trip_id)


def generate_trip_from_request(
    trip_request: dict[str, Any],
) -> tuple[dict[str, Any] | None, str | None]:
    """Generate and save a trip with the current AI workflow."""
    agent_service = _load_agent_service()
    if agent_service is None:
        return None, "The AI travel planner service is unavailable."

    interests = ", ".join(trip_request.get("interests") or []) or "none specified"
    user_request = (
        f"Plan a trip from {trip_request.get('origin', '')} to "
        f"{trip_request.get('destination', '')}, from "
        f"{trip_request.get('start_date', '')} through "
        f"{trip_request.get('end_date', '')} "
        f"({trip_request.get('num_days', '')} days), for "
        f"{trip_request.get('num_travellers', '')} travellers. "
        f"Total budget: {trip_request.get('budget', '')}. "
        f"Interests: {interests}."
    )
    try:
        created = agent_service.create_trip_with_agent(
            user_request,
            interests=list(trip_request.get("interests") or []),
        )
        if not isinstance(created, dict):
            return None, "The AI planner returned an unexpected response."
        agent_result = created.get("agent_result")
        trip_id = created.get("trip_id")
        if trip_id is None:
            return None, _agent_result_error(agent_result)

        loaded = agent_service.load_saved_trip(trip_id)
        if loaded is None:
            return None, "The generated trip was saved but could not be reloaded."
        workspace = loaded["workspace"]
        active_trip = trip_workspace_to_frontend_trip(
            workspace,
            agent_output=agent_result,
            agent_context=loaded.get("agent_context"),
        )
        return active_trip, None
    except Exception as exc:
        logger.exception("AI trip generation or persistence failed")
        return None, f"Could not generate and save the trip: {exc}"


def _agent_result_error(agent_result: Any) -> str:
    """Format an unsuccessful AgentOutput for the frontend."""
    if not isinstance(agent_result, dict):
        return "The AI planner returned an invalid response."
    parts = [str(agent_result.get("message") or "The AI planner did not complete the trip.")]
    missing = agent_result.get("missing_fields")
    if isinstance(missing, list) and missing:
        message_lower = parts[0].casefold()
        unmentioned = [
            str(field)
            for field in missing
            if str(field).casefold() not in message_lower
        ]
        if unmentioned:
            parts.append("Missing information: " + ", ".join(unmentioned) + ".")
    errors = agent_result.get("validation_errors")
    if isinstance(errors, list) and errors:
        parts.append(" ".join(map(str, errors)))
    error = agent_result.get("error")
    if error:
        parts.append(str(error))
    return " ".join(parts)


def request_trip_modification(
    user_text: str,
    active_trip: dict[str, Any],
    chat_messages: list[dict[str, Any]],
) -> tuple[dict[str, Any] | None, str | None]:
    """Preview a replanning proposal without changing its saved trip."""
    agent_service = _load_agent_service()
    trip_id = active_trip.get("id") or st.session_state.get("active_trip_id")
    if agent_service is None:
        return None, "The AI replanning service is unavailable."
    if trip_id is None:
        return None, "Save this trip before requesting a persistent replan."

    history = list(chat_messages)
    if (
        history
        and history[-1].get("role") == "user"
        and history[-1].get("content") == user_text
    ):
        history.pop()

    try:
        preview = agent_service.preview_saved_trip_replanning(
            int(trip_id),
            user_text,
            conversation_history=history,
        )
        if preview.get("status") not in {"complete", "partial"}:
            error = preview.get("error")
            if error:
                return None, str(error)
            message = _agent_result_error(preview.get("agent_result"))
            if preview.get("status") in {
                "invalid_itinerary",
                "invalid_trip_details",
            }:
                return None, f"Could not use the proposed changes: {message}"
            return None, message
        workspace = preview.get("workspace")
        agent_result = preview.get("agent_result")
        if workspace is None or not isinstance(agent_result, dict):
            return None, "The AI planner returned an incomplete proposal."

        updated_trip = trip_workspace_to_frontend_trip(
            workspace,
            agent_output=agent_result,
            agent_context=preview.get("agent_context"),
            chat_messages=chat_messages,
        )
        old_total = (active_trip.get("budget_breakdown") or {}).get("estimated_total")
        new_total = (updated_trip.get("budget_breakdown") or {}).get("estimated_total")
        budget_delta = (
            float(new_total) - float(old_total)
            if isinstance(new_total, (int, float))
            and isinstance(old_total, (int, float))
            else None
        )
        proposal = {
            "trip_id": int(trip_id),
            "base_updated_at": workspace.trip.updated_at,
            "agent_result": agent_result,
            "updated_trip": updated_trip,
            "summary": agent_result.get("message")
            or "The AI planner proposed an itinerary update.",
            "budget_delta": budget_delta,
            "currency": updated_trip.get("currency") or "INR",
        }
        return proposal, None
    except Exception as exc:
        logger.exception("AI trip replan preview failed")
        return None, f"Could not preview trip changes: {exc}"


def apply_confirmed_replan(
    proposal: dict[str, Any],
    chat_messages: list[dict[str, Any]],
) -> tuple[dict[str, Any], str]:
    """Revalidate and atomically persist a confirmed replanning proposal."""
    agent_service = _load_agent_service()
    backend_services, _ = _load_backend()
    if agent_service is None or backend_services is None:
        raise RuntimeError("AI and SQLite services are required to apply this proposal.")

    trip_id = proposal.get("trip_id")
    agent_result = proposal.get("agent_result")
    if not isinstance(trip_id, int):
        raise ValueError("The pending proposal has no valid saved trip ID.")
    validation_status = agent_service.validate_replan_output(agent_result)
    if validation_status is not None:
        raise ValueError(f"The pending proposal is no longer valid ({validation_status}).")

    loaded = agent_service.load_saved_trip(trip_id)
    if loaded is None:
        raise ValueError(f"Saved trip {trip_id} no longer exists.")
    workspace = loaded["workspace"]
    if proposal.get("base_updated_at") != workspace.trip.updated_at:
        raise ValueError("This trip changed after the proposal was created. Please replan again.")

    from ai_agent.database_adapter import (
        build_persisted_agent_state,
        itinerary_to_backend_days,
        trip_details_to_create_input,
    )

    itinerary = agent_result["itinerary"]
    trip_input = trip_details_to_create_input(
        agent_result["updated_trip_context"],
        itinerary,
        title=workspace.trip.title,
    )
    state = build_persisted_agent_state(agent_result)
    state["messages"] = copy.deepcopy(chat_messages)
    thread_id = workspace.thread_id or f"trip-{trip_id}"

    updated_trip = proposal.get("updated_trip")
    if not isinstance(updated_trip, dict):
        raise ValueError("The pending proposal has no mapped trip details.")
    preferences = copy.deepcopy(workspace.trip.preferences or {})
    for key in _EXTRA_TRIP_KEYS:
        preferences.pop(key, None)
    preferences.update(trip_input.preferences or {})
    for key in _EXTRA_TRIP_KEYS:
        if key in updated_trip:
            preferences[key] = copy.deepcopy(updated_trip[key])
    preferences["_thread_id"] = thread_id

    updated_workspace = backend_services.update_saved_trip_full(
        trip_id,
        title=workspace.trip.title,
        destination=trip_input.destination,
        origin=trip_input.origin,
        start_date=trip_input.start_date,
        end_date=trip_input.end_date,
        num_days=trip_input.num_days,
        num_travellers=trip_input.num_travellers,
        budget=trip_input.budget,
        interests=trip_input.interests,
        preferences=preferences,
        summary=agent_result.get("message"),
        days=itinerary_to_backend_days(itinerary),
        thread_id=thread_id,
        state=state,
    )
    return (
        trip_workspace_to_frontend_trip(
            updated_workspace,
            agent_output=agent_result,
            agent_context=loaded.get("agent_context"),
        ),
        thread_id,
    )

