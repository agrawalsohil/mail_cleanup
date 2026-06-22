"""Inbox scan endpoints (Epic 3): start a background scan, poll it, fetch the result.

The scan aggregates per-sender message counts over the mailbox. It runs as a background
job (long for large mailboxes) and reports progress the UI can poll.
"""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response

from ..auth.deps import Verified, require_email, verified_client
from ..engine.scan import scan_senders
from ..jobs.store import Job, JobStore
from ..reports.excel import build_sender_workbook
from ..settings import Settings, get_settings
from .. import usage

_XLSX_MEDIA = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

router = APIRouter(prefix="/api/scan", tags=["scan"])


def _jobs(request: Request) -> JobStore:
    return request.app.state.jobs


def _owned_job(request: Request, job_id: str, email: str) -> Job:
    job = _jobs(request).get(job_id)
    if job is None or job.user != email or job.type != "scan":
        raise HTTPException(status_code=404, detail="Scan job not found.")
    return job


@router.post("")
def start_scan(
    request: Request,
    v: Verified = Depends(verified_client),
    settings: Settings = Depends(get_settings),
) -> dict:
    """Enqueue a scan for the signed-in user. 409 if one is already running."""
    jobs = _jobs(request)
    if jobs.active_for(v.email, "scan"):
        raise HTTPException(status_code=409, detail="A scan is already in progress.")

    job = jobs.create(v.email, "scan")
    client = v.client
    email = v.email
    data_dir = settings.data_dir

    def task() -> None:
        import time

        jobs.mark_running(job.id)
        started = time.monotonic()
        try:
            result = scan_senders(
                client, progress=lambda done, total: jobs.set_progress(job.id, done, total)
            )
            duration = time.monotonic() - started
            jobs.set_done(job.id, [{"address": s.address, "count": s.count} for s in result])
            usage.record_usage(
                data_dir, account=email, action="scan", duration_seconds=duration,
                emails=job.total, extra={"senders_found": len(result), "job": job.id},
            )
        except Exception as e:  # surface failure to the poller
            jobs.set_error(job.id, str(e))

    request.app.state.runner.submit(task)
    return {"job_id": job.id}


@router.get("/{job_id}")
def scan_status(request: Request, job_id: str, email: str = Depends(require_email)) -> dict:
    job = _owned_job(request, job_id, email)
    return {
        "job_id": job.id,
        "status": job.status,
        "progress": job.progress,
        "done": job.done,
        "total": job.total,
        "error": job.error,
    }


@router.get("/{job_id}/result")
def scan_result(
    request: Request,
    job_id: str,
    email: str = Depends(require_email),
    limit: int = 0,
    offset: int = 0,
) -> dict:
    job = _owned_job(request, job_id, email)
    if job.status == "error":
        raise HTTPException(status_code=409, detail=f"Scan failed: {job.error}")
    if job.status != "done":
        raise HTTPException(status_code=409, detail="Scan is not finished yet.")
    senders = job.result or []
    window = senders[offset: offset + limit] if limit else senders[offset:]
    # How many scanned senders this user previously chose to delete (auto-selected).
    remembered = request.app.state.prefs.get(email)
    preselected_count = sum(1 for s in senders if s["address"] in remembered)
    return {
        "total": len(senders),
        "offset": offset,
        "senders": window,
        "preselected_count": preselected_count,
    }


@router.get("/{job_id}/export.xlsx")
def scan_export(request: Request, job_id: str, email: str = Depends(require_email)) -> Response:
    """Download the scan result as an Excel workbook (Epic 4)."""
    job = _owned_job(request, job_id, email)
    if job.status != "done":
        raise HTTPException(status_code=409, detail="Scan is not finished yet.")
    # Pre-tick Delete? for senders this user previously chose to delete.
    remembered = request.app.state.prefs.get(email)
    data = build_sender_workbook(job.result or [], preselected=remembered)
    stamp = datetime.now().strftime("%Y%m%d")
    safe_email = email.replace("@", "-at-")
    filename = f"gmail-senders-{safe_email}-{stamp}.xlsx"
    return Response(
        content=data,
        media_type=_XLSX_MEDIA,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
