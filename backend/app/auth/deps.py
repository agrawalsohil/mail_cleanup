"""FastAPI dependencies for auth: current user, token store, authorized Gmail client."""

from __future__ import annotations

from dataclasses import dataclass

from fastapi import Depends, HTTPException, Request
from googleapiclient.discovery import build

from ..engine.gmail_client import GmailClient
from ..store.token_store import TokenStore
from . import google_oauth


def get_token_store(request: Request) -> TokenStore:
    store = getattr(request.app.state, "token_store", None)
    if store is None:
        raise HTTPException(status_code=500, detail="Token store is not configured.")
    return store


def require_email(request: Request) -> str:
    """Return the signed-in user's email, or 401 if there is no session."""
    email = request.session.get("email")
    if not email:
        raise HTTPException(status_code=401, detail="Not authenticated.")
    return email


def build_client(email: str, store: TokenStore, dry_run: bool = True) -> GmailClient:
    """Build a GmailClient for *email* from the stored token (plain helper, not a dep).

    Refreshes the access token if expired and persists the refreshed token. Raises 401
    if no token is stored or it can no longer be refreshed (user must re-authenticate).
    Background jobs (cleanup apply) call this directly with ``dry_run=False``.
    """
    token_json = store.load(email)
    if token_json is None:
        raise HTTPException(status_code=401, detail="No stored credentials; sign in again.")
    creds = google_oauth.load_credentials(token_json)
    try:
        if google_oauth.refresh_if_needed(creds):
            store.save(email, creds.to_json())
    except google_oauth.AuthError as e:
        raise HTTPException(status_code=401, detail=str(e)) from e
    service = build("gmail", "v1", credentials=creds, cache_discovery=False)
    return GmailClient(service, dry_run=dry_run)


def authorized_client(
    email: str = Depends(require_email),
    store: TokenStore = Depends(get_token_store),
) -> GmailClient:
    """Read-only (dry-run) GmailClient dependency for the signed-in user."""
    return build_client(email, store, dry_run=True)


@dataclass
class Verified:
    """A GmailClient confirmed to be operating on the session user's own mailbox."""

    client: GmailClient
    email: str
    profile: dict


def verified_client(
    email: str = Depends(require_email),
    client: GmailClient = Depends(authorized_client),
) -> Verified:
    """Guard (story 2.2): re-verify the live Gmail profile matches the session email.

    Every Gmail-touching route depends on this so we can never act on the wrong mailbox
    (e.g. if the stored token somehow belongs to a different account). Mismatch -> 409.
    """
    profile = client.get_profile()
    live = (profile.get("emailAddress") or "").lower()
    if live != email.lower():
        raise HTTPException(
            status_code=409,
            detail=(
                "Connected Gmail account does not match your session. "
                "Please sign out and sign in again."
            ),
        )
    return Verified(client=client, email=email, profile=profile)
