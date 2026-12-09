# Backend Integration Contract (`member-3/backend-database`)

This document defines the complete Backend V1 interface implemented in `backend/` and separates confirmed backend contracts from pending teammate implementations (`member-1/ai-agent`, `member-2/travel-tools`, `member-4/frontend`).

---

## 1. Confirmed vs. Pending Contracts

### Confirmed (Implemented & Tested in `backend/`)
- **Configuration & Logging (`backend/config.py`):** `PROJECT_ROOT`, `DEFAULT_DB_PATH`, `DEFAULT_DB_TIMEOUT`, `SCHEMA_VERSION` (`2`), `resolve_db_path()`, `get_backend_logger()`
- **Exceptions (`backend/exceptions.py`):** `BackendError`, `ValidationError(ValueError)`, `TripNotFoundError(LookupError)`, `DatabaseError`, `MigrationError`
- **Database & Migrations (`backend/database.py`):** `init_db()`, `get_connection()`, `get_schema_version()`
- **Models & Helpers (`backend/models.py`):** `TripRequestInput`, `TripCreateInput`, `ItineraryDayInput`, `ItineraryItemInput`, `TripSummary`, `TripDetail`, `ItineraryDayDetail`, `ItineraryItemDetail`, `TripWorkspace`, `trip_create_from_dict()`, `itinerary_days_from_list()`
- **Repository (`backend/repository.py`):** Full CRUD for trips, days, items, and agent state (`UNSET` sentinel supported)
- **Service Layer (`backend/services.py`):** `initialize_backend()`, `create_saved_trip()`, `list_saved_trips()`, `get_trip_workspace()`, `update_saved_trip()`, `delete_saved_trip()`, `replace_trip_itinerary()`, `update_day()`, `delete_day()`, `update_activity()`, `delete_activity()`, `save_trip_progress()`, `load_trip_progress()`

### Pending (Awaiting Teammate Implementations)
Inspection of `origin/member-1/ai-agent`, `origin/member-2/travel-tools`, and `origin/member-4/frontend` showed only `README.md` (`58dc5eb`):
- **Member 1 (`agent/`):** Exact LangGraph entry-point signature, output dictionary schema, and `thread_id` naming convention.
- **Member 2 (`tools/`):** External travel tool signatures and response payloads.
- **Member 4 (`app.py`, `ui/`):** Streamlit form fields and UI event handlers.

---

## 2. Database Schema & Versioned Migration (`SCHEMA_VERSION = 2`)

- **`trips`**: `id`, `title`, `destination`, `origin`, `start_date`, `end_date`, `num_days`, `num_travellers`, `budget`, `interests_json`, `preferences_json`, `summary`, `created_at`, `updated_at`
- **`itinerary_days`**: `id`, `trip_id` (FK → `trips.id` `ON DELETE CASCADE`), `day_number`, `date`, `theme`, `UNIQUE(trip_id, day_number)`
- **`itinerary_items`**: `id`, `day_id` (FK → `itinerary_days.id` `ON DELETE CASCADE`), `order_index`, `time_slot`, `title`, `category`, `location`, `description`, `estimated_cost`, `notes`, `UNIQUE(day_id, order_index)`
- **`agent_states`**: `id`, `trip_id` (FK → `trips.id` `ON DELETE CASCADE`), `thread_id`, `state_json`, `updated_at`, `UNIQUE(trip_id, thread_id)`

**Migration Procedure:** `init_db()` runs `_apply_migrations()` using SQLite `PRAGMA user_version`. Pre-existing v0/v1 databases missing `num_travellers` or `interests_json` are upgraded in-place via `ALTER TABLE` without losing existing rows, and `PRAGMA user_version` is set to `2`.

---

## 3. Public Service-Layer Interfaces (`backend/services.py`)

| Function | Signature | Return | Purpose |
| --- | --- | --- | --- |
| `initialize_backend` | `initialize_backend(db_path=None)` | `Path` | Initialize SQLite DB, tables, and migrations. |
| `create_saved_trip` | `create_saved_trip(trip: TripCreateInput, thread_id=None, agent_state=None, db_path=None)` | `int` | Atomically create trip, optional itinerary, and optional initial agent state. |
| `list_saved_trips` | `list_saved_trips(db_path=None)` | `list[TripSummary]` | List trips ordered by `updated_at DESC, id DESC`. |
| `get_trip_workspace` | `get_trip_workspace(trip_id: int, thread_id=None, db_path=None)` | `Optional[TripWorkspace]` | Load `TripDetail` and optional `agent_state`. |
| `update_saved_trip` | `update_saved_trip(trip_id: int, ..., num_travellers=UNSET, interests=UNSET, db_path=None)` | `bool` | Update trip metadata (`UNSET` vs `None` supported). |
| `delete_saved_trip` | `delete_saved_trip(trip_id: int, db_path=None)` | `bool` | Delete trip and cascade to days, items, and agent state. |
| `replace_trip_itinerary` | `replace_trip_itinerary(trip_id: int, days: list[ItineraryDayInput], db_path=None)` | `None` | Atomically replace a trip's itinerary. |
| `update_day` | `update_day(day_id: int, day_number=UNSET, date=UNSET, theme=UNSET, db_path=None)` | `bool` | Update an itinerary day. |
| `delete_day` | `delete_day(day_id: int, db_path=None)` | `bool` | Delete a day and cascade to its items. |
| `update_activity` | `update_activity(item_id: int, ..., db_path=None)` | `bool` | Update an itinerary activity item. |
| `delete_activity` | `delete_activity(item_id: int, db_path=None)` | `bool` | Delete an itinerary activity item. |
| `save_trip_progress` | `save_trip_progress(trip_id: int, days: list[ItineraryDayInput], thread_id: str, state: dict[str, Any], summary=UNSET, db_path=None)` | `TripWorkspace` | Atomically replace itinerary and upsert agent state in one transaction. |
| `load_trip_progress` | `load_trip_progress(trip_id: int, thread_id: str, db_path=None)` | `Optional[TripWorkspace]` | Load `TripWorkspace` for `(trip_id, thread_id)`. |

---

## 4. Backend-to-Frontend Contract (Member 4 → Member 3)

- **Startup:** Call `initialize_backend()` once (e.g., cached with `@st.cache_resource`).
- **Submit & Save:** Build `TripCreateInput` (or call `trip_create_from_dict(form_dict)`) and call `create_saved_trip(...)`.
- **History & Open:** Call `list_saved_trips()` for sidebar/history and `get_trip_workspace(trip_id, thread_id=...)` when opening a trip.
- **Edit & Delete:** Call `update_saved_trip(...)`, `update_day(...)`, `delete_day(...)`, `update_activity(...)`, `delete_activity(...)`, or `delete_saved_trip(trip_id)`.

---

## 5. Backend-to-Agent Contract (Member 1 ↔ Member 3)

- **Input to Agent (via Frontend or Caller):** `TripDetail` / `TripWorkspace` provides `origin`, `destination`, `start_date`, `end_date`, `num_days`, `num_travellers`, `budget`, `interests`, `preferences`, `days`, and `agent_state`.
- **Saving Generated/Revised Plans:** Convert generated days into `list[ItineraryDayInput]` (using `itinerary_days_from_list()` if starting from dicts) and call `save_trip_progress(trip_id, days, thread_id, state, summary=...)` to persist both atomically.
- **State Format:** `state` must be a JSON-serializable `dict[str, Any]`; `thread_id` must be a non-empty `str`.

---

## 6. Error Handling & Transactions

- `ValidationError` (subclass of `ValueError`): Raised on invalid dates, `end_date < start_date`, empty required strings, non-positive `num_days`/`num_travellers`/`day_number`, negative `order_index`/`estimated_cost`, non-list `interests`, or non-dict/non-JSON-serializable `state`.
- `TripNotFoundError` (subclass of `LookupError`): Raised when `trip_id` does not exist in `save_itinerary()`, `save_agent_state()`, or `save_trip_progress()`.
- `MigrationError` (subclass of `DatabaseError`): Raised if a schema migration fails.
- All multi-table writes (`create_saved_trip`, `save_itinerary`, `save_trip_progress`) run inside a single `get_connection()` transaction that rolls back completely on any error.

---

## 7. Complete Contract Examples

### 1. Initialize the Backend
```python
from backend import initialize_backend

db_path = initialize_backend()
```

### 2. Create a `TripRequestInput`
```python
from backend import TripRequestInput

request = TripRequestInput(
    origin="Tokyo",
    destination="Kyoto",
    start_date="2026-05-01",
    end_date="2026-05-03",
    num_days=3,
    num_travellers=2,
    budget="medium",
    interests=["temples", "food"],
    preferences={"pace": "relaxed"},
)
```

### 3. Create a Saved Trip
```python
from backend import TripCreateInput, create_saved_trip

trip_id = create_saved_trip(
    TripCreateInput(
        title="Spring in Kyoto",
        origin=request.origin,
        destination=request.destination,
        start_date=request.start_date,
        end_date=request.end_date,
        num_days=request.num_days,
        num_travellers=request.num_travellers,
        budget=request.budget,
        interests=request.interests,
        preferences=request.preferences,
        summary="3-day Kyoto highlights.",
    )
)
```

### 4. List Trip History
```python
from backend import list_saved_trips

summaries = list_saved_trips()
```

### 5. Open a Saved `TripWorkspace`
```python
from backend import get_trip_workspace

workspace = get_trip_workspace(trip_id, thread_id="thread-kyoto-1")
```

### 6. Save a Generated Itinerary
```python
from backend import ItineraryDayInput, ItineraryItemInput, replace_trip_itinerary

replace_trip_itinerary(
    trip_id,
    [
        ItineraryDayInput(
            day_number=1,
            date="2026-05-01",
            theme="Eastern Kyoto",
            items=[
                ItineraryItemInput(
                    order_index=1,
                    time_slot="09:00",
                    title="Fushimi Inari Taisha",
                    category="sightseeing",
                    estimated_cost=0.0,
                )
            ],
        )
    ],
)
```

### 7. Save Agent State
```python
from backend import save_agent_state

save_agent_state(
    trip_id,
    thread_id="thread-kyoto-1",
    state={"messages": [{"role": "assistant", "content": "Initial itinerary ready."}]},
)
```

### 8. Atomically Save Revised Itinerary and Agent State
```python
from backend import ItineraryDayInput, ItineraryItemInput, save_trip_progress

updated_workspace = save_trip_progress(
    trip_id,
    days=[
        ItineraryDayInput(
            day_number=1,
            date="2026-05-01",
            theme="Eastern Kyoto (Revised)",
            items=[
                ItineraryItemInput(order_index=1, title="Fushimi Inari Early Walk"),
                ItineraryItemInput(order_index=2, title="Nishiki Market Lunch", estimated_cost=20.0),
            ],
        )
    ],
    thread_id="thread-kyoto-1",
    state={"messages": [{"role": "user", "content": "Add Nishiki Market lunch."}]},
    summary="Revised 3-day Kyoto plan.",
)
```

### 9. Update and Delete Activities
```python
from backend import delete_activity, update_activity

item_id = updated_workspace.trip.days[0]["items"][1]["id"]
update_activity(item_id, estimated_cost=25.0, notes="Try matcha sweets")
delete_activity(item_id)
```

### 10. Delete a Trip
```python
from backend import delete_saved_trip

deleted = delete_saved_trip(trip_id)
```
