"""Delete-sender list submission (Epic 5, story 5.4).

Accepts the list the user wants deleted via any of three modes — pasted text, a .txt
upload, or an .xlsx upload — parses + validates it, stores the candidate list against the
user, and returns a preview. No deletion happens here.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile

from ..auth.deps import require_email
from ..intake import parser
from ..store.candidate_store import CandidateStore

router = APIRouter(prefix="/api", tags=["delete-list"])

# Reject absurd uploads early (story 11 input limits).
_MAX_UPLOAD_BYTES = 5 * 1024 * 1024


def _store(request: Request) -> CandidateStore:
    return request.app.state.candidates


@router.post("/delete-list")
async def submit_delete_list(
    request: Request,
    email: str = Depends(require_email),
    file: UploadFile | None = File(default=None),
    text: str | None = Form(default=None),
) -> dict:
    """Parse the submitted list (file or pasted text) and store it for preview/apply."""
    if file is not None:
        content = await file.read()
        if len(content) > _MAX_UPLOAD_BYTES:
            raise HTTPException(status_code=413, detail="Uploaded file is too large.")
        name = (file.filename or "").lower()
        if name.endswith(".xlsx"):
            result = parser.parse_xlsx_bytes(content)
        elif name.endswith(".txt") or name.endswith(".csv"):
            result = parser.parse_txt_bytes(content)
        else:
            raise HTTPException(status_code=400, detail="Upload a .txt or .xlsx file.")
    elif text is not None and text.strip():
        result = parser.parse_text(text)
    else:
        raise HTTPException(status_code=400, detail="Provide a file or pasted addresses.")

    _store(request).set(email, result.valid)
    # Remember these choices so the next scan's Excel pre-selects them for this user.
    request.app.state.prefs.add(email, result.valid)
    return {
        "count": len(result.valid),
        "sample": result.valid[:20],
        "invalid": result.invalid,
    }


@router.get("/delete-list")
def get_delete_list(request: Request, email: str = Depends(require_email)) -> dict:
    """Return the currently stored candidate list for the user."""
    addresses = _store(request).get(email) or []
    return {"count": len(addresses), "sample": addresses[:20]}
