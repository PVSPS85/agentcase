"""Adapter from the travel_tools package to the workflow provider interface."""

import travel_tools

from ..schemas import ProviderResult, TripDetails


class TravelToolsProvider:
    """Delegate workflow estimates to the exported travel_tools functions."""

    def transport_estimate(self, trip: TripDetails) -> ProviderResult:
        return travel_tools.transport_estimate(trip)

    def lodging_estimate(self, trip: TripDetails) -> ProviderResult:
        return travel_tools.lodging_estimate(trip)

    def weather_summary(self, trip: TripDetails) -> ProviderResult:
        return travel_tools.weather_summary(trip)
