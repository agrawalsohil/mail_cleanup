"""Parse the user's delete-sender list from pasted text, a .txt file, or an .xlsx file.

All three modes funnel through ``_classify`` so validation/normalization (trim, lower-case,
dedupe, email-shape check) is identical. Returns valid + invalid lists so the UI can show
exactly what was accepted and what was rejected — invalid entries are never silently dropped.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from io import BytesIO

# Pragmatic email shape; we do not try to fully implement RFC 5322.
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

# Values in a "Delete?" column that mean "yes, delete this sender".
_YES = {"yes", "y", "true", "1", "x", "delete"}

# Header labels our exported workbook uses (story 5.3 round-trip).
_ADDR_HEADERS = {"sender address", "address", "sender", "email", "from"}
_DELETE_HEADERS = {"delete? (yes)", "delete?", "delete"}


@dataclass
class ParseResult:
    valid: list[str] = field(default_factory=list)
    invalid: list[str] = field(default_factory=list)


def _classify(raw_items: list[str]) -> ParseResult:
    seen: set[str] = set()
    res = ParseResult()
    for item in raw_items:
        s = (item or "").strip().lower()
        if not s:
            continue
        if _EMAIL_RE.match(s):
            if s not in seen:
                seen.add(s)
                res.valid.append(s)
        else:
            res.invalid.append(item.strip())
    return res


def _split_text(text: str) -> list[str]:
    # Accept newline-, comma-, semicolon- or whitespace-separated addresses.
    return re.split(r"[\s,;]+", text or "")


def parse_text(text: str) -> ParseResult:
    """Parse pasted/typed addresses (story 5.1)."""
    return _classify(_split_text(text))


def parse_txt_bytes(content: bytes) -> ParseResult:
    """Parse an uploaded .txt file (story 5.2). utf-8-sig drops the Windows BOM."""
    return parse_text(content.decode("utf-8-sig", errors="replace"))


def parse_xlsx_bytes(content: bytes) -> ParseResult:
    """Parse an uploaded .xlsx file (story 5.3).

    If the sheet looks like our exported workbook (has a Sender Address column and a
    Delete? column), only rows flagged in Delete? are taken. Otherwise the first column
    that looks like addresses is used. The TOTAL footer row is ignored.
    """
    from openpyxl import load_workbook

    wb = load_workbook(BytesIO(content), read_only=True, data_only=True)
    ws = wb.active
    rows = [list(r) for r in ws.iter_rows(values_only=True)]
    if not rows:
        return ParseResult()

    header = [str(c).strip().lower() if c is not None else "" for c in rows[0]]
    addr_col = next((i for i, h in enumerate(header) if h in _ADDR_HEADERS), None)
    delete_col = next((i for i, h in enumerate(header) if h in _DELETE_HEADERS), None)

    items: list[str] = []
    if addr_col is not None:
        for row in rows[1:]:
            if addr_col >= len(row) or row[addr_col] is None:
                continue
            addr = str(row[addr_col]).strip()
            if addr.upper() == "TOTAL":
                continue
            if delete_col is not None:
                flag = row[delete_col] if delete_col < len(row) else None
                if str(flag).strip().lower() not in _YES:
                    continue
            items.append(addr)
    else:
        # No recognizable header: take the first column, skip a TOTAL footer.
        for row in rows:
            if row and row[0] is not None and str(row[0]).strip().upper() != "TOTAL":
                items.append(str(row[0]).strip())

    return _classify(items)
