"""Cleanup execution (Epic 6): dry-run preview, then apply (move matching mail to Trash).

Flow & safety rails:
- ``/preview`` runs the engine with a **dry-run** client (trashes nothing) over the user's
  submitted delete-list and returns per-sender would-trash counts + sizes.
- ``/apply`` requires ``confirm: true`` AND a *fresh* preview for the exact same sender set
  (412 otherwise), then runs the real cleanup as a background job. Large lists need an extra
  acknowledgement. Only mail older than ``DELETE_OLDER_THAN_DAYS`` is ever touched (engine).
"""

from __future__ import annotations

import logging
import re
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel

from ..auth.deps import Verified, require_email, verified_client
from ..engine import pdf_report
from ..engine.cleanup import CleanupResult, run_cleanup
from ..engine.report import append_ledger, human_size, ledger_totals
from ..engine.state import StateStore
from ..jobs.store import Job, JobStore
from ..reports.excel import build_cleanup_workbook
from ..settings import Settings, get_settings
from .. import usage
from ..store.candidate_store import CandidateStore
from ..store.preview_store import PreviewStore

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/cleanup", tags=["cleanup"])
# Cumulative per-user ledger lives outside the /api/cleanup prefix.
ledger_router = APIRouter(prefix="/api", tags=["cleanup"])

_XLSX_MEDIA = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _safe(email: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", email.lower())


def reports_dir_for(data_dir: Path, email: str) -> Path:
    """Per-user reports directory holding the ledger + execution log."""
    return Path(data_dir) / "reports" / _safe(email)

# Above this many senders, apply needs an explicit acknowledge_large flag (safety rail).
_LARGE_LIST_THRESHOLD = 1000


class PreviewBody(BaseModel):
    # None = use the configured default; False = delete ALL mail from the listed senders
    # (skip the bulk/List-Unsubscribe safety check); True = require bulk.
    verify: bool | None = None


class ApplyBody(BaseModel):
    confirm: bool = False
    acknowledge_large: bool = False
    verify: bool | None = None


def _candidates(request: Request) -> CandidateStore:
    return request.app.state.candidates


def _previews(request: Request) -> PreviewStore:
    return request.app.state.previews


def _jobs(request: Request) -> JobStore:
    return request.app.state.jobs


def _serialize(result: CleanupResult) -> dict:
    return {
        "senders_total": result.senders_total,
        "senders_with_mail": result.senders_with_mail,
        "would_trash": result.trashed,
        "est_bytes": result.est_bytes,
        "est_size_human": human_size(result.est_bytes),
        "older_than_days": result.older_than_days,
        "per_sender": [
            {"address": s.address, "count": s.count, "est_size_human": human_size(s.est_bytes)}
            for s in result.per_sender
        ],
        "skipped_no_unsub": [
            {"address": s.address, "count": s.count} for s in result.skipped_no_unsub
        ],
    }


def _require_candidates(request: Request, email: str) -> list[str]:
    senders = _candidates(request).get(email)
    if not senders:
        raise HTTPException(status_code=400, detail="Submit a delete-sender list first.")
    return senders


def _resolve_verify(settings: Settings, override: bool | None) -> bool:
    return settings.verify_list_unsubscribe if override is None else override


@router.post("/preview")
def preview(
    request: Request,
    body: PreviewBody | None = None,
    v: Verified = Depends(verified_client),
    settings: Settings = Depends(get_settings),
) -> dict:
    """Dry-run the cleanup; performs no writes. Records the preview for the apply guard."""
    senders = _require_candidates(request, v.email)
    verify = _resolve_verify(settings, body.verify if body else None)
    cfg = settings.to_engine_config(senders, verify=verify)
    result = run_cleanup(v.client, cfg)  # v.client is dry-run -> nothing is trashed
    payload = _serialize(result)
    payload["verify"] = verify
    _previews(request).set(v.email, senders, verify, payload)
    return payload


@router.post("/apply")
def apply(
    request: Request,
    body: ApplyBody,
    v: Verified = Depends(verified_client),
    settings: Settings = Depends(get_settings),
) -> dict:
    """Run the real cleanup as a background job (move matching mail to Trash)."""
    if not body.confirm:
        raise HTTPException(status_code=400, detail="Apply requires confirm=true.")
    senders = _require_candidates(request, v.email)
    verify = _resolve_verify(settings, body.verify)
    if not _previews(request).matches(v.email, senders, verify):
        raise HTTPException(
            status_code=412,
            detail="Run a fresh preview for the current list before applying.",
        )
    if len(senders) > _LARGE_LIST_THRESHOLD and not body.acknowledge_large:
        raise HTTPException(
            status_code=400,
            detail=f"List has {len(senders)} senders; set acknowledge_large=true to proceed.",
        )

    jobs = _jobs(request)
    if jobs.active_for(v.email, "cleanup"):
        raise HTTPException(status_code=409, detail="A cleanup is already in progress.")

    job = jobs.create(v.email, "cleanup")
    jobs.set_progress(job.id, 0, len(senders))
    email = v.email
    data_dir = settings.data_dir
    write_factory = request.app.state.write_client_factory

    def task() -> None:
        import time

        jobs.mark_running(job.id)
        started = time.monotonic()
        try:
            client = write_factory(email)  # dry_run=False client
            state = StateStore(data_dir / f"state-{_safe(email)}.db")
            cfg = settings.to_engine_config(senders, verify=verify)
            result = run_cleanup(client, cfg, state=state)
            state.close()
            duration = time.monotonic() - started

            # Exit-report trail (Epic 7): cumulative ledger + execution log for the PDF.
            rdir = reports_dir_for(data_dir, email)
            append_ledger(rdir, email,
                          [{"address": s.address, "count": s.count} for s in result.per_sender])
            pdf_report.record_execution(rdir, email, result.trashed, result.est_bytes, "apply")

            # Usage logging (enhancement #1): who cleaned how much, and how long it took.
            usage.record_usage(
                data_dir, account=email, action="cleanup",
                duration_seconds=duration, emails=result.trashed,
                approx_bytes=result.est_bytes,
                extra={"senders": len(senders), "verify": verify, "job": job.id},
            )

            payload = _serialize(result)
            payload["duration_seconds"] = round(duration, 1)
            jobs.set_done(job.id, payload)
        except Exception as e:
            jobs.set_error(job.id, str(e))

    request.app.state.runner.submit(task)
    return {"job_id": job.id}


@router.get("/{job_id}")
def cleanup_status(request: Request, job_id: str, email: str = Depends(require_email)) -> dict:
    job: Job | None = _jobs(request).get(job_id)
    if job is None or job.user != email or job.type != "cleanup":
        raise HTTPException(status_code=404, detail="Cleanup job not found.")
    return {
        "job_id": job.id,
        "status": job.status,
        "progress": job.progress,
        "error": job.error,
        "result": job.result,
    }


def _done_cleanup_job(request: Request, job_id: str, email: str) -> Job:
    job = _jobs(request).get(job_id)
    if job is None or job.user != email or job.type != "cleanup":
        raise HTTPException(status_code=404, detail="Cleanup job not found.")
    if job.status != "done":
        raise HTTPException(status_code=409, detail="Cleanup is not finished yet.")
    return job


@router.get("/{job_id}/report.xlsx")
def cleanup_report_xlsx(
    request: Request, job_id: str, email: str = Depends(require_email)
) -> Response:
    """Download the exit cleanup report as Excel (Epic 7)."""
    job = _done_cleanup_job(request, job_id, email)
    data = build_cleanup_workbook(job.result or {})
    stamp = datetime.now().strftime("%Y%m%d")
    filename = f"cleanup-report-{_safe(email)}-{stamp}.xlsx"
    return Response(content=data, media_type=_XLSX_MEDIA,
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@router.get("/{job_id}/report.pdf")
def cleanup_report_pdf(
    request: Request,
    job_id: str,
    email: str = Depends(require_email),
    settings: Settings = Depends(get_settings),
) -> Response:
    """Download the cumulative execution report as a branded PDF (Epic 7)."""
    _done_cleanup_job(request, job_id, email)
    rdir = reports_dir_for(settings.data_dir, email)
    path = pdf_report.build_pdf(rdir, account_filter=email)
    if path is None:
        raise HTTPException(status_code=404, detail="No execution history to report yet.")
    data = Path(path).read_bytes()
    return Response(content=data, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{Path(path).name}"'})


@ledger_router.get("/ledger")
def ledger(
    email: str = Depends(require_email),
    settings: Settings = Depends(get_settings),
) -> dict:
    """Cumulative messages trashed per sender across all of the user's runs (story 7.3)."""
    rdir = reports_dir_for(settings.data_dir, email)
    return {"totals": ledger_totals(rdir)}
