"""Google OAuth 2.0 **web** flow helpers (stories 1.1 / 1.2).

Unlike the reference CLI app (desktop ``InstalledAppFlow.run_local_server``), the web app
uses the redirect flow: we send the user to Google's consent screen and Google redirects
back to ``OAUTH_REDIRECT_URI`` with a ``code`` we exchange for tokens.

These are thin functions so the router stays small and tests can monkeypatch the two
network-touching calls (``fetch_credentials``, ``fetch_email``).
"""

from __future__ import annotations

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import build

# Full mailbox scope — required for trash now and permanent purge later (parity with
# the reference app's auth.SCOPES).
SCOPES = ["https://mail.google.com/"]


class AuthError(Exception):
    """Raised when the OAuth flow or credential refresh cannot complete."""


def _client_config(settings) -> dict:
    return {
        "web": {
            "client_id": settings.google_client_id,
            "client_secret": settings.google_client_secret,
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
            "redirect_uris": [settings.oauth_redirect_uri],
        }
    }


def _flow(settings, state: str | None = None) -> Flow:
    return Flow.from_client_config(
        _client_config(settings),
        scopes=SCOPES,
        state=state,
        redirect_uri=settings.oauth_redirect_uri,
    )


def authorization_url(settings, state: str) -> tuple[str, str | None]:
    """Build the Google consent URL for *state*. Returns (url, code_verifier).

    google-auth-oauthlib uses PKCE by default: ``authorization_url`` generates a
    ``code_verifier`` (stored on the flow) that must be replayed at token exchange. We
    return it so the caller can persist it in the session across the redirect.
    """
    flow = _flow(settings, state=state)
    prompt = getattr(settings, "oauth_prompt", "select_account consent")
    extra = {}
    # prompt=login is unreliable on its own (Google may skip the password if you signed in
    # recently). max_age=0 forces re-authentication per the OIDC spec: Google must prompt
    # if the last login is older than 0 seconds — i.e. every time.
    if "login" in prompt:
        extra["max_age"] = "0"  # string, not int 0 (oauthlib drops falsy values)
    url, _ = flow.authorization_url(
        access_type="offline",        # request a refresh token
        include_granted_scopes="true",
        # select_account -> account chooser; login -> force re-auth; consent -> refresh token
        prompt=prompt,
        state=state,
        **extra,
    )
    return url, getattr(flow, "code_verifier", None)


def fetch_credentials(
    settings, state: str, authorization_response_url: str, code_verifier: str | None = None
) -> Credentials:
    """Exchange the callback URL's ``code`` for credentials (network call).

    *code_verifier* must be the value from the matching ``authorization_url`` call (PKCE).
    """
    flow = _flow(settings, state=state)
    if code_verifier:
        flow.code_verifier = code_verifier
    flow.fetch_token(authorization_response=authorization_response_url)
    return flow.credentials


def fetch_email(credentials: Credentials) -> str:
    """Return the Gmail address the credentials belong to (network call)."""
    service = build("gmail", "v1", credentials=credentials, cache_discovery=False)
    profile = service.users().getProfile(userId="me").execute()
    return (profile.get("emailAddress") or "").lower()


# -- credential reload + refresh (story 1.4) -------------------------------------

def load_credentials(token_json: str) -> Credentials:
    """Reconstruct Credentials from stored JSON."""
    import json

    return Credentials.from_authorized_user_info(json.loads(token_json), SCOPES)


def revoke(creds: Credentials) -> None:
    """Revoke the token at Google's revocation endpoint (best-effort, network call)."""
    import requests

    token = creds.refresh_token or creds.token
    if not token:
        return
    requests.post(
        "https://oauth2.googleapis.com/revoke",
        params={"token": token},
        headers={"content-type": "application/x-www-form-urlencoded"},
        timeout=10,
    )


def refresh_if_needed(creds: Credentials) -> bool:
    """Refresh *creds* in place if expired. Returns True if a refresh happened.

    Raises AuthError if the credentials are invalid and cannot be refreshed (no usable
    refresh token), so the caller can prompt the user to sign in again.
    """
    if creds.valid:
        return False
    if creds.expired and creds.refresh_token:
        creds.refresh(Request())
        return True
    raise AuthError("Credentials are invalid and cannot be refreshed; re-authentication required.")
