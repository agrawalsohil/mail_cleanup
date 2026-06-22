"""Delete-list parsers (stories 5.1/5.2/5.3)."""

from app.intake.parser import parse_text, parse_txt_bytes, parse_xlsx_bytes
from app.reports.excel import build_sender_workbook


def test_parse_text_normalizes_and_dedupes():
    res = parse_text("A@X.com, b@y.com\n a@x.com ;c@z.com")
    assert res.valid == ["a@x.com", "b@y.com", "c@z.com"]
    assert res.invalid == []


def test_parse_text_separates_invalid():
    res = parse_text("good@x.com\nnot-an-email\n@nope\nalso bad")
    assert res.valid == ["good@x.com"]
    assert set(res.invalid) == {"not-an-email", "@nope", "also", "bad"}


def test_parse_txt_handles_bom():
    content = "﻿first@x.com\nsecond@y.com".encode("utf-8")
    res = parse_txt_bytes(content)
    assert res.valid == ["first@x.com", "second@y.com"]  # BOM not glued to first address


def test_xlsx_roundtrip_honors_delete_column():
    # Export our workbook, mark some rows "yes", re-parse -> only those addresses.
    from io import BytesIO

    from openpyxl import load_workbook

    data = build_sender_workbook([
        {"address": "keep@a.com", "count": 1},
        {"address": "del1@b.com", "count": 2},
        {"address": "del2@c.com", "count": 3},
    ])
    wb = load_workbook(BytesIO(data))
    ws = wb.active
    # Delete? is column 3; mark rows 3 and 4 (del1, del2).
    ws.cell(row=3, column=3, value="yes")
    ws.cell(row=4, column=3, value="Y")
    out = BytesIO()
    wb.save(out)

    res = parse_xlsx_bytes(out.getvalue())
    assert res.valid == ["del1@b.com", "del2@c.com"]  # keep@a.com not flagged; TOTAL ignored


def test_xlsx_plain_first_column():
    # A workbook with no recognizable header -> take the first column.
    from io import BytesIO

    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    ws.append(["one@x.com"])
    ws.append(["two@y.com"])
    out = BytesIO()
    wb.save(out)
    res = parse_xlsx_bytes(out.getvalue())
    assert res.valid == ["one@x.com", "two@y.com"]
