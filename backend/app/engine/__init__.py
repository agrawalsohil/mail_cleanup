"""Gmail cleanup engine — CLI-free core ported from the reference app (../gmail_cleanup).

These modules contain no web/CLI dependency: they take a ``GmailClient`` and plain
dataclasses, so both the FastAPI routes and the original CLI can drive them. Keep them
pure — all I/O orchestration lives in the API layer.
"""

from .cleanup import CleanupResult, SenderResult, run_cleanup
from .config import CleanupConfig, Config, ConfigError, Paths, PurgeConfig
from .gmail_client import GmailClient, MessageMeta
from .state import StateStore, TrashedRow

__all__ = [
    "run_cleanup",
    "CleanupResult",
    "SenderResult",
    "GmailClient",
    "MessageMeta",
    "Config",
    "CleanupConfig",
    "PurgeConfig",
    "Paths",
    "ConfigError",
    "StateStore",
    "TrashedRow",
]
