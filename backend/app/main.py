"""FastAPI application entry point.

Wires middleware (CORS, session) and routers. Routers for scan/cleanup arrive in later
epics; today: meta (health/version) and auth (Epic 1).

Run locally:  uvicorn app.main:app --reload --port 8000
For local OAuth over http, set OAUTHLIB_INSECURE_TRANSPORT=1 in the environment.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

from .api import account, auth, cleanup, delete_list, health, scan
from .auth.deps import build_client
from .jobs.runner import ThreadRunner
from .jobs.store import JobStore
from .maintenance import purge_expired_artifacts
from .middleware import SecurityMiddleware
from .settings import Settings, get_settings
from .store.candidate_store import CandidateStore
from .store.prefs_store import PrefsStore
from .store.preview_store import PreviewStore
from .store.token_store import TokenStore, TokenStoreError

logger = logging.getLogger(__name__)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()

    # Local dev over plain http://localhost: oauthlib refuses a non-HTTPS OAuth callback
    # unless this is set. Never enabled for non-localhost (production must be HTTPS).
    if settings.oauth_redirect_uri.startswith(("http://localhost", "http://127.0.0.1")):
        os.environ["OAUTHLIB_INSECURE_TRANSPORT"] = "1"
    # Google may return scopes in a different order/case than requested; don't 500 on it.
    os.environ.setdefault("OAUTHLIB_RELAX_TOKEN_SCOPE", "1")

    app = FastAPI(
        title="Gmail Cleanup",
        version="0.1.0",
        description="Scan a Gmail inbox, report senders, and trash mail by a deny-list.",
    )

    # Signed, HTTP-only session cookie holding only the user's email.
    app.add_middleware(
        SessionMiddleware,
        secret_key=settings.session_secret,
        same_site="lax",
        https_only=not settings.oauth_redirect_uri.startswith("http://localhost"),
        # Sensitive tool (full mailbox access): keep sessions short rather than the 14-day
        # default, so a left-open browser doesn't stay authenticated for weeks.
        max_age=settings.session_max_age_seconds,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.frontend_origin],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    # Security headers + cross-origin CSRF guard for unsafe methods (story 11.1).
    app.add_middleware(SecurityMiddleware, allowed_origin=settings.frontend_origin)

    # Per-user encrypted token store. Built best-effort: a missing/invalid encryption
    # key shouldn't stop /api/health booting — auth routes will surface the error.
    try:
        app.state.token_store = TokenStore(
            settings.data_dir / "tokens.db", settings.token_encryption_key
        )
    except TokenStoreError as e:
        logger.warning("Token store not initialized: %s", e)
        app.state.token_store = None

    # Background-job registry + execution strategy (tests swap in InlineRunner).
    app.state.jobs = JobStore()
    app.state.runner = ThreadRunner()
    # Per-user submitted delete-sender candidate lists + last dry-run preview.
    app.state.candidates = CandidateStore()
    app.state.previews = PreviewStore()
    # Durable per-user remembered delete-choices (auto-select on next scan's Excel).
    app.state.prefs = PrefsStore(settings.data_dir / "prefs.db")
    # Factory for a WRITE (dry_run=False) Gmail client, used by the cleanup-apply job.
    # Tests override this to inject a fake write client.
    app.state.write_client_factory = lambda email: build_client(
        email, app.state.token_store, dry_run=False
    )

    # Bind the resolved settings so routes (Depends(get_settings)) and the middleware/
    # token store above use the same instance — essential when tests pass custom settings.
    app.dependency_overrides[get_settings] = lambda: settings

    # Best-effort artifact retention sweep at startup (story 9.3).
    try:
        purge_expired_artifacts(settings.data_dir, settings.artifact_ttl_days)
    except Exception as e:  # never block startup on cleanup
        logger.warning("Artifact purge skipped: %s", e)

    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(auth.me_router)
    app.include_router(account.router)
    app.include_router(scan.router)
    app.include_router(delete_list.router)
    app.include_router(cleanup.router)
    app.include_router(cleanup.ledger_router)

    # Serve the built React SPA (single-container deploy). The Docker build copies the
    # frontend's dist/ here. Mounted last so it doesn't shadow /api routes.
    static_dir = Path(__file__).parent / "static"
    if static_dir.is_dir():
        app.mount("/", StaticFiles(directory=str(static_dir), html=True), name="spa")

    return app


app = create_app()
