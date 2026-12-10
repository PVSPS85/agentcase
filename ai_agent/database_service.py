"""Coordinate agent runs with saved trips and backend persistence."""


from pathlib import Path
from typing import Any

from backend import (
    create_saved_trip,
    initialize_backend,
    load_trip_progress,
    save_trip_progress,
)

from .database_adapter import (
    build_persisted_agent_state,
    trip_details_to_create_input,
    workspace_to_agent_context,
)
from .schemas import AgentOutput
from .workflow import build_travel_planner_graph


def create_trip_with_agent(
    user_request: str,
    graph: Any | None = None,
    title: str | None = None,
    db_path: Path | str | None = None,
) -> dict[str, Any]:
    """Run the planner and persist a complete or partial trip result.

    Returns ``{"trip_id": int | None, "agent_result": AgentOutput}``.
    ``trip_id`` is ``None`` when the workflow is unsuccessful or its result
    lacks an itinerary or destination needed for persistence.
    """
    initialize_backend(db_path)
    planner = graph if graph is not None else build_travel_planner_graph()
    agent_result: AgentOutput = planner.invoke(
        {"user_request": user_request, "active_trip_context": {}}
    )

    if agent_result.get("status") not in {"complete", "partial"}:
        return {"trip_id": None, "agent_result": agent_result}

    itinerary = agent_result.get("itinerary")
    trip_details = agent_result.get("updated_trip_context")
    destination = trip_details.get("destination") if trip_details else None
    if not itinerary or not isinstance(destination, str) or not destination.strip():
        return {"trip_id": None, "agent_result": agent_result}

    trip_input = trip_details_to_create_input(trip_details, itinerary, title=title)
    days = trip_input.days
    trip_id = create_saved_trip(
    trip_input,
    db_path=db_path,
)
    thread_id = f"trip-{trip_id}"
    save_trip_progress(
        trip_id=trip_id,
        days=days,
        thread_id=thread_id,
        state=build_persisted_agent_state(agent_result),
        summary=agent_result.get("message"),
        db_path=db_path,
    )
    return {"trip_id": trip_id, "agent_result": agent_result}


def load_saved_trip(
    trip_id: int,
    db_path: Path | str | None = None,
) -> dict[str, Any] | None:
    """Load a saved workspace and its restored agent trip context without invoking Groq."""
    initialize_backend(db_path)
    workspace = load_trip_progress(
        trip_id,
        thread_id=f"trip-{trip_id}",
        db_path=db_path,
    )
    if workspace is None:
        return None

    return {
        "workspace": workspace,
        "agent_context": workspace_to_agent_context(workspace),
    }
