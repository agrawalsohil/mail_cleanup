"""Health and version endpoints — no auth, used by load balancers and CI smoke tests."""

from __future__ import annotations

import time

from fastapi import APIRouter

from .. import __version__

router = APIRouter(prefix="/api", tags=["meta"])

_STARTED_AT = time.time()


@router.get("/health")
def health() -> dict:
    """Liveness probe: 200 when the app is up."""
    return {
        "status": "ok",
        "version": __version__,
        "uptime_seconds": round(time.time() - _STARTED_AT, 1),
    }


@router.get("/version")
def version() -> dict:
    """Build/version info."""
    return {"name": "gmail-cleanup-web", "version": __version__}
