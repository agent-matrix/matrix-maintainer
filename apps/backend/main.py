from __future__ import annotations

import time
from typing import Any

from fastapi import Depends, FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from matrix_codex.api.auth import cors_origins, require_write_token
from matrix_codex.api.routes import router as maintainer_router
from matrix_codex.settings import get_settings
from matrix_codex.storage.models import EventRecord, StorageDB

app = FastAPI(title="matrix-codex-status")

app.add_middleware(
    CORSMiddleware,
    # Read-only, explicit origins (STATUS_CORS_ORIGINS); empty by default.
    allow_origins=cors_origins(),
    allow_credentials=False,
    allow_methods=["GET"],
    allow_headers=[],
)

clients: list[WebSocket] = []
settings = get_settings()
store = StorageDB(settings.state_dir / "maintainer_records.json")
STATE: dict[str, Any] = {"repos": {}, "actions": []}


def public_view(repo: str, status: str, updated: float) -> dict[str, Any]:
    """What the public dashboard may see of an event: no payload, no run details."""
    return {"repo": repo, "status": status, "updated": updated}


@app.on_event("startup")
def load_persisted_state() -> None:
    for event in store.list("events")[-200:]:
        repo = str(event.get("repo", "unknown"))
        status = str(event.get("status", "unknown"))
        updated = _timestamp(event)
        STATE["repos"][repo] = {"status": status, "updated": updated}
        STATE["actions"].append(public_view(repo, status, updated))


def _timestamp(event: dict[str, Any]) -> float:
    """The stored event's own time, if it has one (else now)."""
    for key in ("updated", "created_at", "timestamp"):
        value = event.get(key)
        if isinstance(value, (int, float)):
            return float(value)
        if isinstance(value, str):
            try:
                from datetime import datetime

                return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
            except ValueError:
                continue
    return time.time()


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/status")
def get_status() -> dict[str, Any]:
    return STATE


@app.post("/event", dependencies=[Depends(require_write_token)])
async def event(data: dict[str, Any]) -> dict[str, bool]:
    repo = str(data.get("repo", "unknown"))
    status = str(data.get("status", "unknown"))
    run_id = str(data.get("run_id", ""))

    # The full payload is stored (behind the token); the public state and
    # the WebSocket get only the projection.
    enriched = public_view(repo, status, time.time())

    STATE["repos"][repo] = {"status": status, "updated": enriched["updated"]}
    STATE["actions"].append(enriched)
    STATE["actions"] = STATE["actions"][-200:]

    from uuid import uuid4

    store.append(
        "events",
        EventRecord(
            event_id=str(uuid4()),
            run_id=run_id,
            repo=repo,
            status=status,
            payload=data,
        ),
    )

    stale: list[WebSocket] = []
    for client in clients:
        try:
            await client.send_json(enriched)
        except Exception:
            stale.append(client)
    for client in stale:
        if client in clients:
            clients.remove(client)

    return {"ok": True}


@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket) -> None:
    await ws.accept()
    clients.append(ws)
    try:
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        if ws in clients:
            clients.remove(ws)


app.include_router(maintainer_router)
