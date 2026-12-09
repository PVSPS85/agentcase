# agentcase

AI Travel Planner Agent — Backend V1 & SQLite Persistence Layer (`member-3/backend-database`).

## Requirements & Project Setup

- **Python:** 3.10+ (verified on Python 3.11)
- **Backend dependencies:** Uses Python's standard library only (`sqlite3`, `pathlib`, `dataclasses`, `json`, `logging`, `unittest`).

### Virtual Environment & Dependency Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### `DB_PATH` & `DB_TIMEOUT` Configuration

By default, the SQLite database resolves to `data/travel_planner.db` relative to the repository root (not the current terminal working directory), with a 10.0-second lock timeout.

```bash
export DB_PATH=data/custom_travel_planner.db
export DB_TIMEOUT=15.0
```

> **Note:** `.env.example` provides placeholder environment variables. `.env` files are **not** loaded automatically by `backend/` unless your application entrypoint loads them (e.g., via `python-dotenv` or shell `export`). Never commit `.env` or real API keys.

## Backend Module Responsibilities

- `backend/config.py` — Centralized `DB_PATH`/`DB_TIMEOUT` resolution, `SCHEMA_VERSION`, and standard-library logging (`get_backend_logger`).
- `backend/exceptions.py` — Exception hierarchy (`BackendError`, `ValidationError`, `TripNotFoundError`, `DatabaseError`, `MigrationError`).
- `backend/database.py` — SQLite connection management (`get_connection` with `PRAGMA foreign_keys = ON`), schema creation (`init_db`), and versioned migrations (`PRAGMA user_version`).
- `backend/models.py` — Input/output dataclasses (`TripRequestInput`, `TripCreateInput`, `ItineraryDayInput`, `ItineraryItemInput`, `TripSummary`, `TripDetail`, `ItineraryDayDetail`, `ItineraryItemDetail`, `TripWorkspace`) and dictionary converters (`trip_create_from_dict`, `itinerary_days_from_list`).
- `backend/repository.py` — Parameterized, transaction-safe CRUD for trips, itinerary days/items, and JSON-serialized agent state.
- `backend/services.py` — Application-facing service layer coordinating workflows, including atomic `create_saved_trip()` and `save_trip_progress()`.
- `backend/__init__.py` — Clean public API re-exporting all backend interfaces.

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

## Running Backend Tests & Demo

```bash
python3 -m unittest discover -s tests -v
python3 -m compileall -q backend tests scripts
python3 -m scripts.demo_backend
```
