"""Account confirmation (Epic 2): the "this is the mailbox you'll clean" screen.

Since signing in with Google *is* the login, the "enter email to clean" step is really a
confirmation that the connected account is the right one. Goes through ``verified_client``
so the live profile is re-checked against the session.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends

from ..auth.deps import Verified, verified_client

router = APIRouter(prefix="/api", tags=["account"])


@router.get("/account")
def account(v: Verified = Depends(verified_client)) -> dict:
    """Return the connected mailbox's address and high-level totals."""
    p = v.profile
    return {
        "email": v.email,
        "messages_total": p.get("messagesTotal"),
        "threads_total": p.get("threadsTotal"),
    }
