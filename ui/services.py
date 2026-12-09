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
)


def _load_backend() -> tuple[Any, Any]:
    """Safely import Member 3's backend.services and backend.models if available."""
    try:
        import backend.models as backend_models
        import backend.services as backend_services

        return backend_services, backend_models
    except ImportError:
        return None, None


def _load_agent() -> Any:
    """Safely import Member 1's agent module if available."""
    try:
        import agent  # type: ignore[import-not-found]

        return agent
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
    prefs = copy.deepcopy(trip.preferences or {})
    restored: dict[str, Any] = {
        "id": trip.id,
        "title": trip.title,
        "destination": trip.destination,
        "origin": trip.origin,
        "start_date": trip.start_date,
        "end_date": trip.end_date,
        "num_days": trip.num_days,
        "num_travellers": trip.num_travellers,
        "budget": trip.budget,
        "interests": list(trip.interests or []),
        "summary": trip.summary,
        "days": copy.deepcopy(trip.days or []),
    }
    for key in _EXTRA_TRIP_KEYS:
        if key in prefs:
            restored[key] = prefs.pop(key)
    saved_thread = prefs.pop("_thread_id", None)
    restored["preferences"] = prefs

    agent_state = workspace.agent_state or {}
    chat_messages = copy.deepcopy(agent_state.get("messages") or [])
    resolved_thread_id = workspace.thread_id or saved_thread
    return restored, chat_messages, resolved_thread_id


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
            agent_state = {"messages": copy.deepcopy(chat_messages)}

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

            day_inputs = backend_models.itinerary_days_from_list(normalized_days)
            backend_services.save_trip_progress(
                trip_id,
                days=day_inputs,
                thread_id=resolved_thread_id,
                state=agent_state,
                summary=active_trip.get("summary"),
            )
            if hasattr(backend_services, "update_saved_trip"):
                backend_services.update_saved_trip(
                    trip_id,
                    preferences=preferences,
                    budget=active_trip.get("budget"),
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
    """Generate a trip itinerary via Member 1's agent or return a labeled sample fallback."""
    agent_mod = _load_agent()
    if agent_mod is not None:
        entry_point = getattr(agent_mod, "generate_trip", None) or getattr(
            agent_mod, "plan_trip", None
        )
        if callable(entry_point):
            try:
                result = entry_point(trip_request)
                if isinstance(result, dict):
                    return result, None
                return None, "Agent returned an unexpected response format."
            except Exception as exc:
                logger.exception("Agent trip generation failed")
                return None, f"Failed to generate itinerary via AI agent: {exc}"

    return (
        build_sample_preview_trip(trip_request),
        "Agent module not merged yet — loaded clearly labeled sample itinerary.",
    )


def request_trip_modification(
    user_text: str,
    active_trip: dict[str, Any],
    chat_messages: list[dict[str, Any]],
) -> tuple[dict[str, Any] | None, str | None]:
    """Request an itinerary modification via Member 1's agent or simulated modifier."""
    agent_mod = _load_agent()
    if agent_mod is not None:
        modify_fn = getattr(agent_mod, "modify_trip", None) or getattr(
            agent_mod, "replan_trip", None
        )
        if callable(modify_fn):
            try:
                proposal = modify_fn(user_text, active_trip, chat_messages)
                if isinstance(proposal, dict):
                    return proposal, None
                return None, "Agent returned an unexpected modification format."
            except Exception as exc:
                logger.exception("Agent modification failed")
                return None, f"Failed to process modification via AI agent: {exc}"

    return build_simulated_proposal(user_text, active_trip), None

