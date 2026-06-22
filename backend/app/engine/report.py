"""Console + CSV reporting of what a command did or would do."""

from __future__ import annotations

import csv
from datetime import datetime, timezone
from pathlib import Path


def human_size(num_bytes: float) -> str:
    """Bytes -> '1.234 GB' / '512.0 MB' / '4.0 KB'."""
    num = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if num < 1024 or unit == "TB":
            return f"{num:.1f} {unit}" if unit != "GB" else f"{num:.3f} {unit}"
        num /= 1024
    return f"{num:.3f} TB"


def _truncate(s: str, n: int) -> str:
    s = (s or "").replace("\n", " ").strip()
    return s if len(s) <= n else s[: n - 1] + "…"


def print_table(rows: list[dict], columns: list[tuple[str, str, int]]) -> None:
    """Print *rows* as a fixed-width table.

    columns: list of (dict_key, header, width).
    """
    if not rows:
        print("  (none)")
        return
    header = "  ".join(h.ljust(w) for _, h, w in columns)
    print(header)
    print("  ".join("-" * w for _, _, w in columns))
    for r in rows:
        print("  ".join(_truncate(str(r.get(k, "")), w).ljust(w) for k, _, w in columns))


_LEDGER_FIELDS = ["executed_at", "account", "address", "count"]


def append_ledger(reports_dir: Path, account: str, rows: list[dict]) -> Path:
    """Append one row per sender to a cumulative, append-only ledger CSV.

    The ledger is never overwritten — each execution adds rows tagged with a UTC
    timestamp, so the trashed count per sender accumulates across runs. *rows* need
    'address' and 'count'. Returns the ledger path.
    """
    reports_dir.mkdir(parents=True, exist_ok=True)
    path = reports_dir / "deletion-ledger.csv"
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    new_file = not path.exists()
    with path.open("a", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=_LEDGER_FIELDS, extrasaction="ignore")
        if new_file:
            writer.writeheader()
        for r in rows:
            writer.writerow({
                "executed_at": stamp, "account": account,
                "address": r["address"], "count": r["count"],
            })
    return path


def ledger_totals(reports_dir: Path) -> list[dict]:
    """Read the ledger and return cumulative per-sender totals, biggest first."""
    path = Path(reports_dir) / "deletion-ledger.csv"
    if not path.exists():
        return []
    agg: dict[str, dict] = {}
    with path.open(newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            a = agg.setdefault(r["address"], {"address": r["address"], "count": 0,
                                              "executions": 0})
            a["count"] += int(r.get("count", 0) or 0)
            a["executions"] += 1
    return sorted(agg.values(), key=lambda x: -x["count"])


def write_csv(rows: list[dict], fieldnames: list[str], reports_dir: Path, prefix: str) -> Path:
    """Write *rows* to a timestamped CSV in *reports_dir*; return the path."""
    reports_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    path = reports_dir / f"{prefix}-{stamp}.csv"
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    return path
