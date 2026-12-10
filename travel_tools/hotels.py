"""Sample hotel search tool and Member 1 ProviderResult adapter."""

from __future__ import annotations

import math
from datetime import date
from math import ceil
from typing import Any

try:
    from ai_agent.tools.mock_providers import (
        TravelDataProviderError as _BaseProviderError,
    )
except ImportError:
    _BaseProviderError = RuntimeError


class HotelSearchError(_BaseProviderError):
    """Raised when hotel search inputs are invalid or no lodging estimate is available."""


# Clearly labelled sample hotel catalog (nightly rates in INR).
_SAMPLE_HOTELS: dict[str, list[dict[str, Any]]] = {
    "jaipur": [
        {
            "name": "Sample Pink City Residency",
            "location": "MI Road, Jaipur",
            "price_per_night": 2800.0,
            "rating": 4.2,
            "highlights": "Complimentary breakfast, Wi-Fi, central transit access",
        },
        {
            "name": "Sample Heritage Haveli",
            "location": "Bani Park, Jaipur",
            "price_per_night": 4500.0,
            "rating": 4.5,
            "highlights": "Rooftop dining, courtyard garden, heritage decor",
        },
        {
            "name": "Sample Budget Inn Jaipur",
            "location": "Sindhi Camp, Jaipur",
            "price_per_night": 1600.0,
            "rating": 3.9,
            "highlights": "Near bus/rail hub, 24h check-in, Wi-Fi",
        },
    ],
    "goa": [
        {
            "name": "Sample Sunset Beach Resort",
            "location": "Calangute, Goa",
            "price_per_night": 5200.0,
            "rating": 4.4,
            "highlights": "Beach access, swimming pool, breakfast included",
        },
        {
            "name": "Sample Palm Grove Stay",
            "location": "Candolim, Goa",
            "price_per_night": 3400.0,
            "rating": 4.1,
            "highlights": "Quiet garden rooms, Wi-Fi, scooter rental desk",
        },
        {
            "name": "Sample Coastal Hostel & Rooms",
            "location": "Anjuna, Goa",
            "price_per_night": 1800.0,
            "rating": 4.0,
            "highlights": "Social lounge, near flea market, Wi-Fi",
        },
    ],
    "mysuru": [
        {
            "name": "Sample Palace View Hotel",
            "location": "Devaraja Mohalla, Mysuru",
            "price_per_night": 2600.0,
            "rating": 4.3,
            "highlights": "Walking distance to Mysuru Palace, breakfast included",
        },
        {
            "name": "Sample Garden Courtyard",
            "location": "Vijayanagar, Mysuru",
            "price_per_night": 1900.0,
            "rating": 4.0,
            "highlights": "Quiet neighborhood, free parking, Wi-Fi",
        },
    ],
    "kyoto": [
        {
            "name": "Sample Kamo Riverside Inn",
            "location": "Nakagyo Ward, Kyoto",
            "price_per_night": 7800.0,
            "rating": 4.6,
            "highlights": "River views, near subway station, traditional breakfast",
        },
        {
            "name": "Sample Machiya Guesthouse",
            "location": "Higashiyama, Kyoto",
            "price_per_night": 5400.0,
            "rating": 4.3,
            "highlights": "Historic wooden townhouse, near shrines, Wi-Fi",
        },
    ],
}


def _validate_hotel_inputs(
    destination: str,
    budget: float | None,
    nights: int | None,
) -> str:
    if not isinstance(destination, str) or not destination.strip():
        raise HotelSearchError("destination must be a non-empty city name.")
    if budget is not None:
        if (
            not isinstance(budget, (int, float))
            or isinstance(budget, bool)
            or not math.isfinite(budget)
            or budget <= 0
        ):
            raise HotelSearchError("budget must be a finite number greater than zero.")
    if nights is not None:
        if not isinstance(nights, int) or isinstance(nights, bool) or nights < 1:
            raise HotelSearchError("nights must be an integer >= 1.")
    return destination.strip()


def search_hotels(
    destination: str,
    budget: float | None = None,
    currency: str = "INR",
    nights: int | None = None,
) -> dict[str, Any]:
    """Search clearly labelled sample hotel options by destination and optional nightly budget."""
    clean_dest = _validate_hotel_inputs(destination, budget, nights)
    raw_hotels = _SAMPLE_HOTELS.get(clean_dest.casefold(), [])

    matched = [
        h
        for h in raw_hotels
        if budget is None or h["price_per_night"] <= float(budget)
    ]

    if not matched:
        return {
            "hotels_found": False,
            "destination": clean_dest,
            "currency": currency,
            "is_simulated": True,
            "options": [],
            "message": (
                f"No sample hotels found in {clean_dest}"
                + (f" within {budget} {currency}/night." if budget is not None else ".")
            ),
        }

    options: list[dict[str, Any]] = []
    for item in matched:
        nightly = round(float(item["price_per_night"]), 2)
        total_cost = round(nightly * nights, 2) if nights is not None else None
        options.append(
            {
                "name": item["name"],
                "location": item["location"],
                "price_per_night": nightly,
                "rating": item["rating"],
                "currency": currency,
                "total_cost": total_cost,
                "highlights": item["highlights"],
                "is_simulated": True,
            }
        )

    return {
        "hotels_found": True,
        "destination": clean_dest,
        "currency": currency,
        "is_simulated": True,
        "options": options,
        "message": (
            f"Found {len(options)} SIMULATED hotel option(s) in {clean_dest}."
        ),
    }


def lodging_estimate(trip: dict[str, Any]) -> dict[str, Any]:
    """Return a Member 1 ProviderResult-compatible lodging cost estimate."""
    destination = trip.get("destination") or ""
    currency = trip.get("budget_currency") or "INR"
    traveller_count = trip.get("traveller_count", 1)
    if not isinstance(traveller_count, int) or isinstance(traveller_count, bool) or traveller_count < 1:
        raise HotelSearchError("traveller_count must be an integer >= 1.")

    try:
        start = date.fromisoformat(trip["start_date"])
        end = date.fromisoformat(trip["end_date"])
    except (KeyError, TypeError, ValueError) as exc:
        raise HotelSearchError(
            "start_date and end_date must be valid ISO dates (YYYY-MM-DD)."
        ) from exc

    nights = (end - start).days
    if nights < 1:
        raise HotelSearchError("end_date must be after start_date.")

    result = search_hotels(
        destination=destination,
        currency=currency,
        nights=nights,
    )
    if not result["hotels_found"]:
        raise HotelSearchError(result["message"])

    rooms = ceil(traveller_count / 2)
    cheapest = min(result["options"], key=lambda opt: opt["price_per_night"])
    estimated_cost = round(cheapest["total_cost"] * rooms, 2)
    return {
        "provider": "sample_lodging",
        "simulated": True,
        "summary": (
            f"SIMULATED lodging estimate for {nights} night(s), {rooms} room(s) "
            f"in {result['destination']} starting at {estimated_cost} {currency} "
            f"({cheapest['name']})."
        ),
        "estimated_cost": estimated_cost,
        "currency": currency,
    }
