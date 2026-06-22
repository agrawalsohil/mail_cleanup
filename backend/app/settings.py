"""Application settings, loaded from environment / .env via pydantic-settings.

This is the single place env vars enter the app. ``to_engine_config`` adapts them into
the cleanup engine's ``Config`` dataclass so the engine never reads the environment.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from .engine.config import CleanupConfig, Config, PurgeConfig


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
        # Allow setting fields by their Python name as well as their env-var alias, so
        # constructing Settings(size_sample_per_sender=0) in tests/code works alongside
        # env loading via the SIZE_SAMPLE_PER_SENDER alias.
        populate_by_name=True,
    )

    # --- Google OAuth (Web application client) ---
    google_client_id: str = Field(default="", alias="GOOGLE_CLIENT_ID")
    google_client_secret: str = Field(default="", alias="GOOGLE_CLIENT_SECRET")
    oauth_redirect_uri: str = Field(
        default="http://localhost:8000/api/auth/callback", alias="OAUTH_REDIRECT_URI"
    )
    # Fallback client source for local dev: a Google OAuth client JSON ("web" or
    # "installed"). Used only when GOOGLE_CLIENT_ID is not set in the environment.
    google_credentials_file: Path = Field(
        default=Path("credentials/credentials.json"), alias="GOOGLE_CREDENTIALS_FILE"
    )
    # OAuth prompt behavior. "login consent" forces Google to re-authenticate (re-enter
    # password) AND re-consent on every sign-in — strongest for a multi-user mailbox tool.
    # Use "select_account consent" for just an account chooser without forcing the password.
    oauth_prompt: str = Field(default="login consent", alias="OAUTH_PROMPT")

    # --- Session / crypto ---
    session_secret: str = Field(default="dev-insecure-session-secret", alias="SESSION_SECRET")
    token_encryption_key: str = Field(default="", alias="TOKEN_ENCRYPTION_KEY")
    # Session cookie lifetime; default 8h (vs Starlette's 14-day default) for a sensitive app.
    session_max_age_seconds: int = Field(default=8 * 3600, alias="SESSION_MAX_AGE_SECONDS")

    # --- App behaviour ---
    data_dir: Path = Field(default=Path("./data"), alias="DATA_DIR")
    frontend_origin: str = Field(default="http://localhost:5173", alias="FRONTEND_ORIGIN")

    # --- Cleanup engine defaults ---
    delete_older_than_days: int = Field(default=30, alias="DELETE_OLDER_THAN_DAYS")
    verify_list_unsubscribe: bool = Field(default=True, alias="VERIFY_LIST_UNSUBSCRIBE")
    size_sample_per_sender: int = Field(default=3, alias="SIZE_SAMPLE_PER_SENDER")
    purge_grace_days: int = Field(default=14, alias="PURGE_GRACE_DAYS")
    artifact_ttl_days: int = Field(default=30, alias="ARTIFACT_TTL_DAYS")

    # Tooled convenience: full OAuth scope required for trash + future permanent purge.
    oauth_scopes: tuple[str, ...] = ("https://mail.google.com/",)

    def to_engine_config(
        self, delete_senders: list[str] | None = None, verify: bool | None = None
    ) -> Config:
        """Build an engine ``Config`` from these settings.

        *delete_senders* is the per-request deny-list (e.g. the user's submitted list);
        defaults to empty for scan/preview flows that don't yet have one. *verify* overrides
        the bulk-mail (List-Unsubscribe) safety check; ``None`` uses the configured default.
        """
        if self.size_sample_per_sender < 1:
            raise ValueError("SIZE_SAMPLE_PER_SENDER must be >= 1")
        if self.delete_older_than_days < 0:
            raise ValueError("DELETE_OLDER_THAN_DAYS must be >= 0")
        if self.purge_grace_days < 0:
            raise ValueError("PURGE_GRACE_DAYS must be >= 0")
        return Config(
            cleanup=CleanupConfig(
                delete_senders=sorted({s.strip().lower() for s in (delete_senders or []) if s.strip()}),
                verify_list_unsubscribe_per_sender=(
                    self.verify_list_unsubscribe if verify is None else verify
                ),
                size_sample_per_sender=self.size_sample_per_sender,
                delete_older_than_days=self.delete_older_than_days,
            ),
            purge=PurgeConfig(grace_days=self.purge_grace_days),
        )


@lru_cache
def get_settings() -> Settings:
    """Cached settings singleton (FastAPI dependency-injectable)."""
    return Settings()
