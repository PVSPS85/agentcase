"""Unit tests for Phase 1 transport search."""

import unittest

from travel_tools.transport import (
    TransportSearchError,
    search_transport,
    transport_estimate,
)


class TestTransportSearch(unittest.TestCase):
    def test_known_route_returns_multiple_options_with_required_fields(self) -> None:
        result = search_transport("Delhi", "Jaipur", "2026-05-01", traveller_count=2)
        self.assertTrue(result["route_found"])
        self.assertTrue(result["is_simulated"])
        self.assertGreaterEqual(len(result["options"]), 2)
        for opt in result["options"]:
            self.assertIn("mode", opt)
            self.assertIn("departure_time", opt)
            self.assertIn("arrival_time", opt)
            self.assertIn("price", opt)
            self.assertTrue(opt["is_simulated"])

    def test_case_insensitive_and_trimmed_route_lookup(self) -> None:
        result = search_transport("  mumbai ", " GOA ", "2026-06-10")
        self.assertTrue(result["route_found"])
        self.assertEqual(result["source"], "mumbai")
        self.assertEqual(result["destination"], "GOA")

    def test_missing_route_handled_gracefully(self) -> None:
        result = search_transport("Chennai", "Shimla", "2026-07-01")
        self.assertFalse(result["route_found"])
        self.assertEqual(result["options"], [])
        self.assertTrue(result["is_simulated"])

    def test_invalid_inputs_raise_error(self) -> None:
        with self.assertRaises(TransportSearchError):
            search_transport("", "Jaipur", "2026-05-01")
        with self.assertRaises(TransportSearchError):
            search_transport("Delhi", "Jaipur", "01-05-2026")
        with self.assertRaises(TransportSearchError):
            search_transport("Delhi", "Jaipur", "2026-05-01", traveller_count=0)

    def test_transport_estimate_matches_member1_provider_result(self) -> None:
        trip = {
            "departure_city": "Delhi",
            "destination": "Jaipur",
            "start_date": "2026-05-01",
            "traveller_count": 2,
            "budget_currency": "INR",
        }
        estimate = transport_estimate(trip)
        self.assertEqual(estimate["provider"], "sample_transport")
        self.assertTrue(estimate["simulated"])
        self.assertEqual(estimate["currency"], "INR")
        self.assertIsInstance(estimate["estimated_cost"], float)
        self.assertIn("SIMULATED", estimate["summary"])

    def test_transport_estimate_raises_on_missing_route(self) -> None:
        trip = {
            "departure_city": "UnknownCity",
            "destination": "Nowhere",
            "start_date": "2026-05-01",
            "traveller_count": 1,
            "budget_currency": "INR",
        }
        with self.assertRaises(TransportSearchError):
            transport_estimate(trip)


if __name__ == "__main__":
    unittest.main()
