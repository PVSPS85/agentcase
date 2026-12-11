# AI Travel Planner Agent

This repository contains a Streamlit application and Python backend for AI-assisted
travel planning. Groq handles request understanding, trip-detail extraction, and
itinerary suggestions. LangGraph coordinates the workflow; the default provider
adapts the `travel_tools` package's clearly labelled travel estimates. Saved trips
and confirmed replans are persisted in SQLite.

## Technology stack

- Python 3.10 or later.
- Groq's official Python SDK for language-model requests.
- LangGraph for typed state and workflow routing.
- `python-dotenv` for optional local `.env` configuration.
- `pycountry` for ISO 4217 currency-code validation.
- Streamlit for the four-screen user interface.
- SQLite for persistent trip, itinerary, and agent-state storage.
- Python's `unittest` framework for automated tests.

## Project layout

```text
ai_agent/
    __init__.py
    config.py
    exceptions.py
    groq_client.py
    nodes.py
    prompts.py
    schemas.py
    workflow.py
    tools/
        __init__.py
        mock_providers.py
        travel_tools_provider.py
backend/
travel_tools/
ui/
    home.py
    plan_trip.py
    itinerary.py
    chat.py
    services.py
    state.py
app.py
tests/
    test_groq_client.py
    test_workflow.py
    test_backend.py
    test_frontend.py
.env.example
.gitignore
requirements.txt
README.md
test_live_workflow.py
```

`test_live_workflow.py` is a local manual-run helper in the current working tree;
it is not tracked by Git and may not be present in a fresh clone.

## Requirements and setup

Python 3.10 or later is required. In Windows PowerShell, clone the repository,
create a virtual environment, and install the dependencies:

```powershell
git clone <repository-url> agentcase
Set-Location .\agentcase
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Replace `<repository-url>` with the repository URL provided by your team.

Create your local environment file from the placeholder template, then edit it
locally to add your own Groq API key:

```powershell
Copy-Item .env.example .env
notepad .env
```

Set `GROQ_API_KEY` to your own key. `GROQ_MODEL` is optional and defaults to
`openai/gpt-oss-20b`. The configuration also accepts these values from process
environment variables; existing process variables take precedence over `.env`.
The `.env` file is ignored by Git; do not commit it or share its contents.

Alternatively, run commands using the virtual environment's interpreter without
activating it:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## Running the Streamlit app

Start the application from the repository root:

```powershell
streamlit run app.py
```

The app uses the SQLite backend for saved trips. Planning and replanning require
a valid Groq API key. Replanning previews changes first and only persists them
after confirmation.

## Running the workflow

The workflow is built with `build_travel_planner_graph()` and invoked with
`graph.invoke(...)`. For example, from PowerShell this sends a real request to
Groq while using the local simulated travel providers:

```powershell
@'
from ai_agent.workflow import build_travel_planner_graph

graph = build_travel_planner_graph()
result = graph.invoke({
    "user_request": (
        "Plan a trip from Bengaluru to Goa from 2026-12-20 to 2026-12-23 "
        "for 2 travellers, with a budget of 20000 INR. Interests: beaches and food."
    )
})

print(result["status"])
print(result["message"])
print(result.get("itinerary"))
print(result.get("cost_estimate"))
'@ | python -
```

This makes Groq API requests and requires a valid local key. The helper script,
when present in the checkout, runs a similar live request:

```powershell
python .\test_live_workflow.py
```

### Input and output

The graph input is a dictionary with:

- `user_request` (string): the natural-language planning or replanning request.
- `active_trip_context` (optional object): the previous trip details for a
  replanning request. It is passed to each invocation; it is not stored by the
  graph.

The workflow extracts departure city, destination, start and end dates, traveller
count, budget, currency, and optional interests. Required details are departure
city, destination, both dates, traveller count, budget amount, and currency. Dates
must be valid `YYYY-MM-DD` dates with the end date after the start date. Traveller
count must be a positive whole number; the budget must be finite and greater than
zero; the currency must be an active, supported spendable ISO 4217 code. Missing
details produce a clarification result, while invalid values produce a controlled
validation result.

The result includes a workflow `status` and `message`, plus fields such as
`updated_trip_context`, `itinerary`, `travel_data`, `cost_estimate`, `warnings`,
and validation or error details when applicable. Statuses include `complete`,
`partial`, `needs_clarification`, `invalid_request`, `provider_failed`, and
`error`.

### Workflow

1. Groq classifies the request as trip planning, replanning, or non-travel.
2. Groq extracts trip details and explicitly requested changes.
3. The workflow validates required fields, dates, traveller count, budget, and
   currency.
4. A planning node records the planned tasks. The travel-data node calls
   transport, lodging, and weather providers in a fixed sequence; the task list
   does not dynamically select providers. The default provider delegates to
   `travel_tools`, while callers can inject another compatible provider.
5. Groq generates day-wise itinerary suggestions. The workflow requires exactly
   one non-empty day for every trip date, in chronological order; malformed
   output, duplicate dates, missing dates, and out-of-period dates produce an
   error result without an itinerary.
6. The workflow calculates an estimate from available mock transport and lodging
   values and returns a complete or partial result.

Groq configuration is loaded lazily by the reusable `GroqClient`; the graph can
be constructed without a key, but invoking a Groq-backed node requires one.
Missing configuration, authentication, connection, request, or malformed-model
response failures produce an error result without generating a fallback itinerary.
Provider failures are reported. If transport and lodging are both unavailable,
the workflow stops without generating an itinerary; otherwise it can return a
partial result with warnings.

### Active-trip context and replanning

Pass the existing trip as `active_trip_context` on the invocation that requests a
change. For example:

```python
result = graph.invoke({
    "user_request": "Change the destination to Vancouver and keep everything else unchanged.",
    "active_trip_context": {
        "departure_city": "Seattle",
        "destination": "Portland",
        "start_date": "2027-01-02",
        "end_date": "2027-01-04",
        "traveller_count": 2,
        "budget_amount": 1000,
        "budget_currency": "USD",
        "interests": ["museums"],
    },
})
```

The workflow returns `updated_trip_context`; it does not persist it. Unchanged
fields are preserved. Ambiguous changes, such as ΓÇ£make it cheaperΓÇ¥ without a
target budget, request clarification instead of inventing a value. A context that
cannot be JSON-serialized is rejected with a controlled validation result.

## Mock data, estimates, and factual uncertainty

The default provider delegates to the `travel_tools` package:

- Transport and lodging use clearly labelled sample route and hotel data.
- Weather uses OpenWeatherMap when configured, with a simulated fallback.
- Transport, lodging, and fallback weather data are marked simulated; estimates
  are not bookable.

The itinerary contains AI-generated suggestions, not reservations. Activity
opening days, schedules, event dates, and other factual details are not
independently verified. Weekday references are labelled as unverified, and users
should confirm schedules and facts with reliable local sources.

The workflow does not connect to live transport or hotel services. Weather may
make a forecast request when configured. It does not make bookings or payments.
The Streamlit app displays available estimates and clearly labels simulated data;
the SQLite backend persists trips and confirmed replans. The planning tasks are
currently static, and providers are invoked in a predetermined sequence.

## Automated tests

The automated tests use mocks and do not require a Groq API key:

```powershell
python -m pytest tests -v
```

The live Groq connectivity test is skipped by default. To opt in, configure your
key locally and run:

```powershell
$env:GROQ_RUN_LIVE_TEST = "1"
python -m unittest discover -s tests -v
Remove-Item Env:GROQ_RUN_LIVE_TEST
```

This opt-in test sends a real request to Groq. The default travel provider uses
sample transport and hotel data; it may request a live weather forecast if
`WEATHER_API_KEY` is configured.
## Member 2: Travel Tools Integration

The `travel_tools/` package provides:

- Transport search using clearly labelled sample route data.
- Hotel recommendations using sample hotel data.
- Weather lookup using OpenWeatherMap, with simulated fallback.
- Budget calculation for transport, accommodation, and food.

### Integration with the AI Agent

`TravelToolsProvider` adapts the package's exported transport, lodging, and
weather functions to the workflow provider interface and is used by default.
Callers can continue injecting `MockTravelProviders` or another compatible
provider with `build_travel_planner_graph(providers=...)`.

The travel-tools provider exceptions remain compatible with
`TravelDataProviderError` when the AI agent package is available.

The budget utility provides `calculate_budget()` and `to_cost_estimate()`. Food costs require a daily food estimate, so they should only be included when that input is available.

All sample transport and hotel prices are illustrative estimates, not actual quotes or bookable prices. Weather data may be simulated when the API is unavailable.

### `DB_PATH` & `DB_TIMEOUT` Configuration

By default, the SQLite database resolves to `data/travel_planner.db` relative to the repository root (not the current terminal working directory), with a 10.0-second lock timeout.

```bash
export DB_PATH=data/custom_travel_planner.db
export DB_TIMEOUT=15.0
```

> **Note:** `.env.example` provides placeholder environment variables. `.env` files are **not** loaded automatically by `backend/` unless your application entrypoint loads them (e.g., via `python-dotenv` or shell `export`). Never commit `.env` or real API keys.

## Backend Module Responsibilities

- `backend/config.py` ΓÇö Centralized `DB_PATH`/`DB_TIMEOUT` resolution, `SCHEMA_VERSION`, and standard-library logging (`get_backend_logger`).
- `backend/exceptions.py` ΓÇö Exception hierarchy (`BackendError`, `ValidationError`, `TripNotFoundError`, `DatabaseError`, `MigrationError`).
- `backend/database.py` ΓÇö SQLite connection management (`get_connection` with `PRAGMA foreign_keys = ON`), schema creation (`init_db`), and versioned migrations (`PRAGMA user_version`).
- `backend/models.py` ΓÇö Input/output dataclasses (`TripRequestInput`, `TripCreateInput`, `ItineraryDayInput`, `ItineraryItemInput`, `TripSummary`, `TripDetail`, `ItineraryDayDetail`, `ItineraryItemDetail`, `TripWorkspace`) and dictionary converters (`trip_create_from_dict`, `itinerary_days_from_list`).
- `backend/repository.py` ΓÇö Parameterized, transaction-safe CRUD for trips, itinerary days/items, and JSON-serialized agent state.
- `backend/services.py` ΓÇö Application-facing service layer coordinating workflows, including atomic `create_saved_trip()` and `save_trip_progress()`.
- `backend/__init__.py` ΓÇö Clean public API re-exporting all backend interfaces.

## Example Backend Operations

```python
from backend import (
    ItineraryDayInput,
    ItineraryItemInput,
    create_saved_trip,
    delete_saved_trip,
    initialize_backend,
    list_saved_trips,
    load_trip_progress,
    save_trip_progress,
    trip_create_from_dict,
)

initialize_backend()

trip_input = trip_create_from_dict(
    {
        "title": "Spring in Kyoto",
        "origin": "Tokyo",
        "destination": "Kyoto",
        "start_date": "2026-05-01",
        "end_date": "2026-05-03",
        "num_days": 3,
        "num_travellers": 2,
        "budget": "medium",
        "interests": ["temples", "food"],
        "preferences": {"pace": "relaxed"},
        "summary": "3-day cultural trip to Kyoto.",
    }
)
trip_id = create_saved_trip(trip_input)

workspace = save_trip_progress(
    trip_id,
    days=[
        ItineraryDayInput(
            day_number=1,
            date="2026-05-01",
            theme="Eastern Kyoto",
            items=[ItineraryItemInput(order_index=1, title="Kiyomizu-dera")],
        )
    ],
    thread_id="thread-kyoto-1",
    state={"messages": [{"role": "user", "content": "Focus on Kiyomizu-dera."}]},
)

summaries = list_saved_trips()
loaded = load_trip_progress(trip_id, thread_id="thread-kyoto-1")
deleted = delete_saved_trip(trip_id)
```

## Integration Contract

See [docs/backend_integration_contract.md](docs/backend_integration_contract.md) for all public models, repository/service signatures, exceptions, migrations, and backend-to-agent / backend-to-frontend contracts.

## Running Tests, App, and Demo

```bash
python -m pytest tests -v
python -m compileall -q backend ai_agent travel_tools tests scripts
python -m streamlit run app.py
python3 -m scripts.demo_backend
```
