"""In-test document builders (synthetic; openpyxl / reportlab)."""

from __future__ import annotations

import io
import zipfile

from openpyxl import Workbook
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from reportlab.platypus import Table, TableStyle


def xlsx_bytes(rows: list[list[object]], merges: tuple[str, ...] = (), title: str = "PDS") -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = title
    for row in rows:
        ws.append(row)
    for merge in merges:
        ws.merge_cells(merge)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def pdf_bytes(
    lines: list[str], table: list[list[str]] | None = None, blank_pages: int = 0,
    lines_after: list[str] | None = None,
) -> bytes:
    """Page 1: text lines, then an optional ruled table, then more lines; plus blank pages."""
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    y = 800
    for line in lines:
        c.drawString(72, y, line)
        y -= 20
    if table:
        t = Table(table)
        t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.black)]))
        _, height = t.wrapOn(c, 450, 600)
        t.drawOn(c, 72, y - height)
        y -= height + 30
    for line in lines_after or []:
        c.drawString(72, y, line)
        y -= 20
    c.showPage()
    for _ in range(blank_pages):
        c.showPage()
    c.save()
    return buf.getvalue()


def zip_bytes(entries: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as archive:
        for name, data in entries.items():
            archive.writestr(name, data)
    return buf.getvalue()
