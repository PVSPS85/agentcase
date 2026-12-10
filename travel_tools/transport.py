"""Sample transport search tool and Member 1 ProviderResult adapter."""

from __future__ import annotations

from datetime import date
from typing import Any


try:
    from ai_agent.tools.mock_providers import (
        TravelDataProviderError as _BaseProviderError,
    )
except ImportError:
    _BaseProviderError = RuntimeError


class TransportSearchError(_BaseProviderError):
    """Raised when transport search inputs are invalid or no estimate is available."""


# Clearly labelled sample route catalog (per-traveller base prices in INR).
_SAMPLE_ROUTES: dict[tuple[str, str], list[dict[str, Any]]] = {
    ("delhi", "jaipur"): [
        {
            "mode": "Train",
            "provider": "Sample Shatabdi Express",
            "departure_time": "06:05",
            "arrival_time": "10:40",
            "duration": "4h 35m",
            "base_price": 850.0,
        },
        {
            "mode": "Bus",
            "provider": "Sample Volvo AC Coach",
            "departure_time": "07:30",
            "arrival_time": "13:00",
            "duration": "5h 30m",
            "base_price": 650.0,
        },
        {
            "mode": "Flight",
            "provider": "Sample Regional Air",
            "departure_time": "09:15",
            "arrival_time": "10:20",
            "duration": "1h 05m",
            "base_price": 3200.0,
        },
    ],
    ("mumbai", "goa"): [
        {
            "mode": "Flight",
            "provider": "Sample Coastal Air",
            "departure_time": "08:20",
            "arrival_time": "09:35",
            "duration": "1h 15m",
            "base_price": 4100.0,
        },
        {
            "mode": "Train",
            "provider": "Sample Konkan Express",
            "departure_time": "05:45",
            "arrival_time": "15:10",
            "duration": "9h 25m",
            "base_price": 1200.0,
        },
        {
            "mode": "Bus",
            "provider": "Sample Sleeper Coach",
            "departure_time": "20:00",
            "arrival_time": "08:30",
            "duration": "12h 30m",
            "base_price": 1100.0,
        },
    ],
    ("bengaluru", "mysuru"): [
        {
            "mode": "Train",
            "provider": "Sample Tippu Express",
            "departure_time": "07:00",
            "arrival_time": "09:15",
            "duration": "2h 15m",
            "base_price": 320.0,
        },
        {
            "mode": "Bus",
            "provider": "Sample Airavat Coach",
            "departure_time": "08:00",
            "arrival_time": "11:15",
            "duration": "3h 15m",
            "base_price": 450.0,
        },
    ],
    ("tokyo", "kyoto"): [
        {
            "mode": "Train",
            "provider": "Sample Shinkansen Hikari",
            "departure_time": "08:33",
            "arrival_time": "11:12",
            "duration": "2h 39m",
            "base_price": 9500.0,
        },
        {
            "mode": "Bus",
            "provider": "Sample Highway Express",
            "departure_time": "07:10",
            "arrival_time": "14:40",
            "duration": "7h 30m",
            "base_price": 4200.0,
        },
    ],
}


def _validate_inputs(
    source: str,
    destination: str,
    travel_date: str,
    traveller_count: int,
) -> tuple[str, str]:
    if not isinstance(source, str) or not source.strip():
        raise TransportSearchError("source must be a non-empty city name.")
    if not isinstance(destination, str) or not destination.strip():
        raise TransportSearchError("destination must be a non-empty city name.")
    try:
        date.fromisoformat(travel_date)
    except (TypeError, ValueError) as exc:
        raise TransportSearchError(
            "travel_date must be a valid ISO date (YYYY-MM-DD)."
        ) from exc
    if not isinstance(traveller_count, int) or isinstance(traveller_count, bool) or traveller_count < 1:
        raise TransportSearchError("traveller_count must be an integer >= 1.")
    return source.strip(), destination.strip()


def search_transport(
    source: str,
    destination: str,
    travel_date: str,
    traveller_count: int = 1,
    currency: str = "INR",
) -> dict[str, Any]:
    """Search clearly labelled sample transport options for a route and date."""
    clean_source, clean_destination = _validate_inputs(
        source, destination, travel_date, traveller_count
    )
    key = (clean_source.casefold(), clean_destination.casefold())
    raw_options = _SAMPLE_ROUTES.get(key)

    if not raw_options:
        return {
            "route_found": False,
            "source": clean_source,
            "destination": clean_destination,
            "travel_date": travel_date,
            "currency": currency,
            "is_simulated": True,
            "options": [],
            "message": (
                f"No sample transport route found from {clean_source} "
                f"to {clean_destination} on {travel_date}."
            ),
        }

    options: list[dict[str, Any]] = []
    for item in raw_options:
        total_price = round(item["base_price"] * traveller_count, 2)
        options.append(
            {
                "mode": item["mode"],
                "provider": item["provider"],
                "route": f"{clean_source} -> {clean_destination}",
                "travel_date": travel_date,
                "departure_time": item["departure_time"],
                "arrival_time": item["arrival_time"],
                "duration": item["duration"],
                "price": total_price,
                "estimated_cost": total_price,
                "currency": currency,
                "is_simulated": True,
            }
        )

    return {
        "route_found": True,
        "source": clean_source,
        "destination": clean_destination,
        "travel_date": travel_date,
        "currency": currency,
        "is_simulated": True,
        "options": options,
        "message": (
            f"Found {len(options)} SIMULATED transport option(s) from "
            f"{clean_source} to {clean_destination} on {travel_date}."
        ),
    }


def transport_estimate(trip: dict[str, Any]) -> dict[str, Any]:
    """Return a Member 1 ProviderResult-compatible transport cost estimate."""
    source = trip.get("departure_city") or ""
    destination = trip.get("destination") or ""
    travel_date = trip.get("start_date") or ""
    traveller_count = trip.get("traveller_count", 1)
    currency = trip.get("budget_currency") or "INR"

    result = search_transport(
        source=source,
        destination=destination,
        travel_date=travel_date,
        traveller_count=traveller_count,
        currency=currency,
    )
    if not result["route_found"]:
        raise TransportSearchError(result["message"])

    cheapest = min(result["options"], key=lambda opt: opt["price"])
    return {
        "provider": "sample_transport",
        "simulated": True,
        "summary": (
            f"SIMULATED transport options from {result['source']} to "
            f"{result['destination']} starting at {cheapest['price']} {currency} "
            f"({cheapest['mode']} - {cheapest['provider']})."
        ),
        "estimated_cost": cheapest["price"],
        "currency": currency,
    }
