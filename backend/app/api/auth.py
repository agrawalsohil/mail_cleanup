"""Authentication routes (Epic 1): Google OAuth login, callback, current-user, logout.

Signing in with Google is the app's login — the same consent grants Gmail access to the
user's own mailbox. The session is a signed, HTTP-only cookie (SessionMiddleware) holding
just the user's email; OAuth tokens live encrypted in the TokenStore, never in the cookie.
"""

from __future__ import annotations

import logging
import secrets
import shutil

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse

from ..auth import google_oauth
from ..auth.deps import get_token_store, require_email
from ..settings import Settings, get_settings
from ..store.token_store import TokenStore

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/auth", tags=["auth"])
# /api/me lives outside the /api/auth prefix.
me_router = APIRouter(prefix="/api", tags=["auth"])


@me_router.get("/me")
def me(email: str = Depends(require_email)):
    """Return the current signed-in user (401 if not authenticated)."""
    return {"email": email, "connected": True}


@router.get("/login")
def login(request: Request, settings: Settings = Depends(get_settings)):
    """Start the OAuth flow: stash a CSRF state in the session, redirect to Google."""
    if not settings.google_client_id:
        raise HTTPException(status_code=500, detail="Google OAuth client is not configured.")
    state = secrets.token_urlsafe(32)
    url, code_verifier = google_oauth.authorization_url(settings, state)
    request.session["oauth_state"] = state
    request.session["code_verifier"] = code_verifier
    return RedirectResponse(url, status_code=302)


@router.get("/callback")
def callback(
    request: Request,
    settings: Settings = Depends(get_settings),
    store: TokenStore = Depends(get_token_store),
):
    """Handle Google's redirect: validate state, exchange code, open a session."""
    expected = request.session.get("oauth_state")
    returned = request.query_params.get("state")
    if not expected or not returned or not secrets.compare_digest(returned, expected):
        raise HTTPException(status_code=400, detail="Invalid or missing OAuth state.")
    if request.query_params.get("error"):
        raise HTTPException(status_code=400, detail=f"OAuth error: {request.query_params['error']}")

    creds = google_oauth.fetch_credentials(
        settings, expected, str(request.url), code_verifier=request.session.get("code_verifier")
    )
    email = google_oauth.fetch_email(creds)
    if not email:
        raise HTTPException(status_code=400, detail="Could not determine the Google account email.")

    store.save(email, creds.to_json())
    request.session.pop("oauth_state", None)
    request.session.pop("code_verifier", None)
    request.session["email"] = email
    return RedirectResponse(settings.frontend_origin, status_code=302)


@router.post("/logout")
def logout(request: Request):
    """Clear the session (does not revoke the Google token; see Epic 11.2 for that)."""
    request.session.clear()
    return {"ok": True}


@router.post("/disconnect")
def disconnect(
    request: Request,
    email: str = Depends(require_email),
    store: TokenStore = Depends(get_token_store),
    settings: Settings = Depends(get_settings),
):
    """Revoke the Google token and delete all of the user's stored data (story 11.2)."""
    # Best-effort revoke at Google so our access is withdrawn even if data lingers anywhere.
    token_json = store.load(email)
    if token_json:
        try:
            creds = google_oauth.load_credentials(token_json)
            google_oauth.revoke(creds)
        except Exception as e:  # revocation is best-effort
            logger.warning("Token revoke failed for %s: %s", email, e)

    # Wipe stored token + in-memory state + on-disk artifacts.
    store.delete(email)
    request.app.state.candidates.clear(email)
    request.app.state.previews.clear(email)

    from ..api.cleanup import _safe, reports_dir_for

    rdir = reports_dir_for(settings.data_dir, email)
    shutil.rmtree(rdir, ignore_errors=True)
    state_db = settings.data_dir / f"state-{_safe(email)}.db"
    state_db.unlink(missing_ok=True)

    request.session.clear()
    logger.info("AUDIT disconnect: account=%s data wiped", email)
    return {"ok": True}
