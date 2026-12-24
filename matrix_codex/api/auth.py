"""Shared protection for the HTTP APIs (app/ and apps/backend).

Write endpoints (POST /event, /dispatch, /improvements/evaluate) need the
shared secret MATRIX_API_TOKEN, sent as `Authorization: Bearer <token>` or
`X-Matrix-Token: <token>`. When it is not configured (or shorter than 32
characters) write endpoints are disabled: they fail closed with 503 rather
than accepting anyone. Raw internal records (/maintainer/*) need the same
token to read; only the public projection (/status, /ws: repository,
status and time) is open.

Cross-origin browser access is limited to STATUS_CORS_ORIGINS (comma
separated, empty by default). The status dashboard reads /status through
its own server-side route and /ws is a WebSocket, so neither needs CORS.
"""
from __future__ import annotations

import hashlib
import hmac
import os

from fastapi import Header, HTTPException

MIN_TOKEN_LENGTH = 32


def _digest(value: str) -> bytes:
    return hashlib.sha256(value.encode("utf-8")).digest()


def require_write_token(
    authorization: str | None = Header(default=None),
    x_matrix_token: str | None = Header(default=None),
) -> None:
    expected = os.getenv("MATRIX_API_TOKEN", "")
    if len(expected) < MIN_TOKEN_LENGTH:
        raise HTTPException(status_code=503, detail="write API disabled: MATRIX_API_TOKEN is not configured")
    if x_matrix_token is not None:
        supplied = x_matrix_token
    elif authorization and authorization.startswith("Bearer "):
        supplied = authorization[7:]
    else:
        supplied = ""
    if not supplied or not hmac.compare_digest(_digest(supplied), _digest(expected)):
        raise HTTPException(status_code=401, detail="authentication required")


# Same check, for reads of raw internal records.
require_token = require_write_token


def cors_origins() -> list[str]:
    raw = os.getenv("STATUS_CORS_ORIGINS", "")
    return [o.strip() for o in raw.split(",") if o.strip() and o.strip() != "*"]
