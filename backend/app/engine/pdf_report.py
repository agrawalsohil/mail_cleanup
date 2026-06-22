"""Execution-level PDF reporting for cleanup runs.

Keeps an append-only JSON-lines log of executions (when, which account, emails
deleted, approx size) and renders a professional PDF: branded header, footer with
page numbers, a summary panel, and a table of every run.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas
from reportlab.platypus import (
    Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle,
)

from .report import human_size

_LOG = "executions.jsonl"
_PDF_PREFIX = "cleanup-report"

_BRAND = colors.HexColor("#1F3A5F")      # deep blue
_ACCENT = colors.HexColor("#2E7D6F")     # teal
_LIGHT = colors.HexColor("#EEF2F6")      # light row band
_GREY = colors.HexColor("#6B7280")


# --------------------------------------------------------------------------- #
# Data log
# --------------------------------------------------------------------------- #
def record_execution(reports_dir: Path, account: str, emails: int,
                     approx_bytes: float, mode: str) -> dict:
    """Append one execution summary to the JSON-lines log and return it."""
    rec = {
        "executed_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "account": account or "default",
        "emails": int(emails),
        "approx_bytes": int(approx_bytes),
        "mode": mode,
    }
    reports_dir = Path(reports_dir)
    reports_dir.mkdir(parents=True, exist_ok=True)
    with (reports_dir / _LOG).open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec) + "\n")
    return rec


def read_executions(reports_dir: Path) -> list[dict]:
    path = Path(reports_dir) / _LOG
    if not path.exists():
        return []
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            out.append(json.loads(line))
    return out


# --------------------------------------------------------------------------- #
# PDF rendering
# --------------------------------------------------------------------------- #
class _NumberedCanvas(canvas.Canvas):
    """Draws the branded header + footer (with 'Page X of Y') on every page."""

    def __init__(self, *args, meta=None, **kwargs):
        super().__init__(*args, **kwargs)
        self._saved = []
        self._meta = meta or {}

    def showPage(self):
        self._saved.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        total = len(self._saved)
        for idx, state in enumerate(self._saved, 1):
            self.__dict__.update(state)
            self._draw_header()
            self._draw_footer(idx, total)
            super().showPage()
        super().save()

    def _draw_header(self):
        w, h = self._pagesize
        self.setFillColor(_BRAND)
        self.rect(0, h - 26 * mm, w, 26 * mm, fill=1, stroke=0)
        self.setFillColor(_ACCENT)
        self.rect(0, h - 27.5 * mm, w, 1.5 * mm, fill=1, stroke=0)
        self.setFillColor(colors.white)
        self.setFont("Helvetica-Bold", 17)
        self.drawString(18 * mm, h - 14 * mm, "Gmail Cleanup")
        self.setFont("Helvetica", 10)
        self.drawString(18 * mm, h - 20 * mm, "Execution Report")
        self.setFont("Helvetica", 9)
        self.drawRightString(w - 18 * mm, h - 13 * mm,
                             self._meta.get("account", ""))
        self.drawRightString(w - 18 * mm, h - 19 * mm,
                             "Generated " + self._meta.get("generated", ""))

    def _draw_footer(self, page_num, total):
        w, _ = self._pagesize
        self.setStrokeColor(_GREY)
        self.setLineWidth(0.5)
        self.line(18 * mm, 14 * mm, w - 18 * mm, 14 * mm)
        self.setFillColor(_GREY)
        self.setFont("Helvetica", 8)
        self.drawString(18 * mm, 10 * mm,
                        "gmail-cleanup • automated mailbox cleanup • confidential")
        self.drawRightString(w - 18 * mm, 10 * mm, f"Page {page_num} of {total}")


def _stat_panel(execs: list[dict], styles) -> Table:
    total_runs = len(execs)
    total_emails = sum(e.get("emails", 0) for e in execs)
    total_bytes = sum(e.get("approx_bytes", 0) for e in execs)
    last = execs[-1] if execs else {}

    label = ParagraphStyle("lbl", parent=styles["Normal"], fontSize=8,
                           textColor=_GREY, spaceAfter=1)
    value = ParagraphStyle("val", parent=styles["Normal"], fontSize=15,
                           textColor=_BRAND, fontName="Helvetica-Bold", leading=17)

    def card(lbl, val):
        return [Paragraph(lbl, label), Paragraph(val, value)]

    data = [[
        card("EXECUTIONS", str(total_runs)),
        card("EMAILS DELETED", f"{total_emails:,}"),
        card("APPROX. SIZE", human_size(total_bytes)),
        card("LAST RUN (UTC)", (last.get("executed_at", "—")[:16]).replace("T", " ")),
    ]]
    t = Table(data, colWidths=[43 * mm] * 4)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), _LIGHT),
        ("BOX", (0, 0), (-1, -1), 0.5, _LIGHT),
        ("INNERGRID", (0, 0), (-1, -1), 4, colors.white),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]))
    return t


def _executions_table(execs: list[dict], styles) -> Table:
    cell = ParagraphStyle("cell", parent=styles["Normal"], fontSize=8.5, leading=11)
    head = ["#", "Executed (UTC)", "Account", "Mode", "Emails Deleted", "Approx Size"]
    rows = [head]
    # newest first
    for i, e in enumerate(reversed(execs), 1):
        rows.append([
            str(i),
            e.get("executed_at", "").replace("T", " ").replace("+00:00", ""),
            Paragraph(e.get("account", ""), cell),
            e.get("mode", ""),
            f"{e.get('emails', 0):,}",
            human_size(e.get("approx_bytes", 0)),
        ])
    t = Table(rows, colWidths=[10 * mm, 38 * mm, 48 * mm, 26 * mm, 28 * mm, 24 * mm],
              repeatRows=1)
    style = [
        ("BACKGROUND", (0, 0), (-1, 0), _BRAND),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, 0), 9),
        ("FONTSIZE", (0, 1), (-1, -1), 8.5),
        ("ALIGN", (4, 0), (5, -1), "RIGHT"),
        ("ALIGN", (0, 0), (0, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#D7DEE6")),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
    ]
    for r in range(1, len(rows)):
        if r % 2 == 0:
            style.append(("BACKGROUND", (0, r), (-1, r), _LIGHT))
    t.setStyle(TableStyle(style))
    return t


def build_pdf(reports_dir: Path, account_filter: str | None = None) -> Path | None:
    """Render the cumulative execution report PDF. Returns the path, or None if empty."""
    reports_dir = Path(reports_dir)
    execs = read_executions(reports_dir)
    if account_filter:
        execs = [e for e in execs if e.get("account") == account_filter]
    if not execs:
        return None

    styles = getSampleStyleSheet()
    h2 = ParagraphStyle("h2", parent=styles["Heading2"], textColor=_BRAND, fontSize=12,
                        spaceBefore=4, spaceAfter=6)
    note = ParagraphStyle("note", parent=styles["Normal"], fontSize=8, textColor=_GREY)

    generated = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    accounts = sorted({e.get("account", "") for e in execs})
    meta = {"generated": generated,
            "account": account_filter or (accounts[0] if len(accounts) == 1 else "All accounts")}

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    path = reports_dir / f"{_PDF_PREFIX}-{stamp}.pdf"
    doc = SimpleDocTemplate(
        str(path), pagesize=A4,
        leftMargin=18 * mm, rightMargin=18 * mm,
        topMargin=34 * mm, bottomMargin=20 * mm,
        title="Gmail Cleanup Execution Report", author="gmail-cleanup",
    )
    story = [
        Paragraph("Summary", h2),
        _stat_panel(execs, styles),
        Spacer(1, 8 * mm),
        Paragraph("Execution History", h2),
        _executions_table(execs, styles),
        Spacer(1, 6 * mm),
        Paragraph("Sizes are approximate, estimated from per-sender sampling. Counts are "
                  "emails moved to Trash; permanent removal occurs at purge. "
                  "Address-level detail is in deletion-ledger.csv.", note),
    ]
    doc.build(story, canvasmaker=lambda *a, **k: _NumberedCanvas(*a, meta=meta, **k))
    return path
