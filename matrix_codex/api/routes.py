from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from matrix_codex.api.auth import require_token, require_write_token
from matrix_codex.settings import get_settings
from matrix_codex.storage.models import EventRecord, StorageDB

# Raw maintainer records can hold run details and event payloads: every
# route needs MATRIX_API_TOKEN, reads included. The public dashboard uses the
# status backend's /status and /ws, which publish only repo/status/time.
router = APIRouter(prefix="/maintainer", tags=["maintainer"], dependencies=[Depends(require_token)])
# Same file the backend and CLI use (STATE_DIR). This imported a repo_root()
# helper that did not exist, so the status backend failed at import.
storage = StorageDB(get_settings().state_dir / "maintainer_records.json")


class EventInput(BaseModel):
    run_id: str = Field(min_length=1)
    repo: str = Field(min_length=1)
    status: str = Field(min_length=1)
    payload: dict[str, object] = Field(default_factory=dict)


@router.get("/runs")
def list_runs() -> list[dict[str, object]]:
    return storage.list("runs")


@router.get("/tasks")
def list_tasks() -> list[dict[str, object]]:
    return storage.list("tasks")


@router.get("/events")
def list_events() -> list[dict[str, object]]:
    return storage.list("events")


@router.get("/health_scans")
def list_health_scans() -> list[dict[str, object]]:
    return storage.list("health_scans")


@router.post("/event", dependencies=[Depends(require_write_token)])
def push_event(event: EventInput) -> dict[str, str]:
    from uuid import uuid4

    storage.append(
        "events",
        EventRecord(
            event_id=str(uuid4()),
            run_id=event.run_id,
            repo=event.repo,
            status=event.status,
            payload=event.payload,
        ),
    )
    return {"status": "ok"}
