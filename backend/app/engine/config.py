"""Typed config dataclasses for the cleanup engine.

Ported from the reference CLI app. In the web app we build ``Config`` directly from
``app.settings`` (see ``settings.to_engine_config``) instead of parsing a YAML file, so
``triage``/``paths``/``project_root`` are optional here. The YAML ``load_config`` loader is
kept for parity with the reference app but is not used by the web backend.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


class ConfigError(Exception):
    """Raised when configuration is missing keys or has invalid values."""


@dataclass
class Paths:
    credentials_file: Path | None = None
    token_file: Path | None = None
    state_db: Path | None = None
    reports_dir: Path | None = None


@dataclass
class CleanupConfig:
    delete_senders: list[str]              # exact sender addresses safe to delete
    verify_list_unsubscribe_per_sender: bool = True
    size_sample_per_sender: int = 3
    delete_older_than_days: int = 0        # only act on mail older than this (0 = no age limit)


@dataclass
class PurgeConfig:
    grace_days: int = 14


@dataclass
class TopicRule:
    name: str
    from_domains: list[str]
    subject_keywords: list[str]


@dataclass
class TriageConfig:
    apply_to_query: str
    fallback_label: str | None
    labels: list["TopicRule"]


@dataclass
class Config:
    cleanup: CleanupConfig
    purge: PurgeConfig = field(default_factory=PurgeConfig)
    paths: Paths | None = None
    project_root: Path | None = None
    triage: TriageConfig | None = None

    def resolve(self, p: Path) -> Path:
        """Resolve a config path against the project root unless it is absolute."""
        if self.project_root is None or p.is_absolute():
            return p
        return self.project_root / p


def _require(d: dict, key: str, ctx: str):
    if key not in d:
        raise ConfigError(f"Missing required key '{ctx}.{key}' in config.yaml")
    return d[key]


def _norm(items: list[str]) -> list[str]:
    """Lower-case and strip a list of strings (domains/keywords/senders)."""
    return [str(x).strip().lower() for x in (items or [])]


def _load_senders_file(spec_value, project_root: Path, ctx: str) -> list[str]:
    """Read a newline-delimited address file (blank lines and # comments ignored)."""
    if not spec_value:
        return []
    sf = Path(spec_value)
    sf = sf if sf.is_absolute() else (project_root / sf)
    if not sf.is_file():
        raise ConfigError(f"{ctx} file not found: {sf}")
    out = []
    # utf-8-sig strips a leading BOM (Windows editors / PowerShell add one).
    for line in sf.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            out.append(line.lower())
    return out


def load_config(path: str | os.PathLike) -> Config:
    """Read config.yaml from *path* and return a validated Config (reference-app parity)."""
    import yaml

    cfg_path = Path(path).resolve()
    if not cfg_path.is_file():
        raise ConfigError(f"Config file not found: {cfg_path}")

    project_root = cfg_path.parent.parent
    with cfg_path.open("r", encoding="utf-8") as fh:
        raw = yaml.safe_load(fh) or {}

    p = _require(raw, "paths", "")
    paths = Paths(
        credentials_file=Path(_require(p, "credentials_file", "paths")),
        token_file=Path(_require(p, "token_file", "paths")),
        state_db=Path(_require(p, "state_db", "paths")),
        reports_dir=Path(p.get("reports_dir", "reports")),
    )

    c = _require(raw, "cleanup", "")
    delete_senders = _norm(c.get("delete_senders", []))
    delete_senders += _load_senders_file(
        c.get("delete_senders_file"), project_root, "cleanup.delete_senders_file"
    )
    cleanup = CleanupConfig(
        delete_senders=sorted(set(delete_senders)),
        verify_list_unsubscribe_per_sender=bool(c.get("verify_list_unsubscribe_per_sender", True)),
        size_sample_per_sender=int(c.get("size_sample_per_sender", 3)),
        delete_older_than_days=int(c.get("delete_older_than_days", 0)),
    )
    if cleanup.size_sample_per_sender < 1:
        raise ConfigError("cleanup.size_sample_per_sender must be >= 1")
    if cleanup.delete_older_than_days < 0:
        raise ConfigError("cleanup.delete_older_than_days must be >= 0")

    pu = raw.get("purge", {}) or {}
    purge = PurgeConfig(grace_days=int(pu.get("grace_days", 14)))
    if purge.grace_days < 0:
        raise ConfigError("purge.grace_days must be >= 0")

    triage = None
    t = raw.get("triage")
    if t:
        raw_labels = t.get("labels") or {}
        topics = [
            TopicRule(
                name=str(name),
                from_domains=_norm((spec or {}).get("from_domains", [])),
                subject_keywords=_norm((spec or {}).get("subject_keywords", [])),
            )
            for name, spec in raw_labels.items()
        ]
        fallback = t.get("fallback_label")
        triage = TriageConfig(
            apply_to_query=str(t.get("apply_to_query", "in:inbox -in:trash")).strip(),
            fallback_label=str(fallback) if fallback else None,
            labels=topics,
        )

    return Config(
        cleanup=cleanup,
        purge=purge,
        paths=paths,
        project_root=project_root,
        triage=triage,
    )
