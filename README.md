# agentcase — Member 2: Travel Tools & APIs (`member-2/travel-tools`)

Implements travel tools for transport search, hotel recommendations, OpenWeatherMap weather lookup (with mock fallback), and budget calculation under `travel_tools/`.

## Member 1 Integration Wiring Notes

1. **Provider Injection (`ai_agent/workflow.py`):**
   - Pass `providers=travel_tools` (or a thin wrapper object exposing `transport_estimate`, `lodging_estimate`, `weather_summary`) into `build_travel_planner_graph(providers=...)`.
   - `TransportSearchError`, `HotelSearchError`, and `WeatherLookupError` automatically inherit from `ai_agent.tools.mock_providers.TravelDataProviderError` when `ai_agent` is present.
2. **Budget & Food Cost (`ai_agent/nodes.py`):**
   - Member 1's `estimate_costs_node` currently sums only `"transport"` and `"lodging"` from `travel_data`.
   - To include `"food"` in `CostEstimate.breakdown` and `total_amount`, call `travel_tools.calculate_budget(...)` followed by `travel_tools.to_cost_estimate(...)`.
