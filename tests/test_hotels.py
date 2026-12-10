"""Unit tests for Phase 2 hotel search."""

import unittest

from travel_tools.hotels import HotelSearchError, lodging_estimate, search_hotels


class TestHotelSearch(unittest.TestCase):
    def test_known_destination_returns_multiple_hotels(self) -> None:
        result = search_hotels("Jaipur", nights=3)
        self.assertTrue(result["hotels_found"])
        self.assertTrue(result["is_simulated"])
        self.assertGreaterEqual(len(result["options"]), 2)
        for opt in result["options"]:
            self.assertIn("name", opt)
            self.assertIn("location", opt)
            self.assertIn("price_per_night", opt)
            self.assertIn("rating", opt)
            self.assertIn("highlights", opt)
            self.assertEqual(opt["currency"], "INR")
            self.assertEqual(opt["total_cost"], round(opt["price_per_night"] * 3, 2))
            self.assertTrue(opt["is_simulated"])

    def test_nightly_budget_filtering(self) -> None:
        result = search_hotels("Jaipur", budget=3000.0)
        self.assertTrue(result["hotels_found"])
        for opt in result["options"]:
            self.assertLessEqual(opt["price_per_night"], 3000.0)

    def test_no_matching_hotels_handled_gracefully(self) -> None:
        unknown = search_hotels("UnknownCity")
        self.assertFalse(unknown["hotels_found"])
        self.assertEqual(unknown["options"], [])

        over_budget = search_hotels("Jaipur", budget=100.0)
        self.assertFalse(over_budget["hotels_found"])
        self.assertEqual(over_budget["options"], [])

    def test_invalid_inputs_raise_error(self) -> None:
        with self.assertRaises(HotelSearchError):
            search_hotels("")
        with self.assertRaises(HotelSearchError):
            search_hotels("Jaipur", budget=-500.0)
        with self.assertRaises(HotelSearchError):
            search_hotels("Jaipur", nights=0)

    def test_lodging_estimate_matches_member1_provider_result(self) -> None:
        trip = {
            "destination": "Jaipur",
            "start_date": "2026-05-01",
            "end_date": "2026-05-04",
            "traveller_count": 3,
            "budget_currency": "INR",
        }
        estimate = lodging_estimate(trip)
        self.assertEqual(estimate["provider"], "sample_lodging")
        self.assertTrue(estimate["simulated"])
        self.assertEqual(estimate["currency"], "INR")
        # 3 travellers -> 2 rooms, 3 nights, cheapest Jaipur hotel = 1600/night -> 9600.0
        self.assertEqual(estimate["estimated_cost"], 9600.0)
        self.assertIn("SIMULATED", estimate["summary"])

    def test_lodging_estimate_raises_on_invalid_dates_or_missing_city(self) -> None:
        with self.assertRaises(HotelSearchError):
            lodging_estimate(
                {
                    "destination": "Jaipur",
                    "start_date": "2026-05-04",
                    "end_date": "2026-05-01",
                    "traveller_count": 1,
                    "budget_currency": "INR",
                }
            )
        with self.assertRaises(HotelSearchError):
            lodging_estimate(
                {
                    "destination": "UnknownCity",
                    "start_date": "2026-05-01",
                    "end_date": "2026-05-03",
                    "traveller_count": 1,
                    "budget_currency": "INR",
                }
            )


if __name__ == "__main__":
    unittest.main()
