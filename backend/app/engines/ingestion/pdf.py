"""Text PDF -> rows (pdfplumber tables + text lines outside tables). OCR is deferred (MVP)."""

from __future__ import annotations

import io
from decimal import Decimal

import pdfplumber

from app.engines.types import Cell, DocumentContent, Row, SourceLocation

BBox = tuple[Decimal, Decimal, Decimal, Decimal]
_Q = Decimal("0.01")


def _num(value: object) -> Decimal:
    return Decimal(str(value)).quantize(_Q)


def _bbox(x0: object, top: object, x1: object, bottom: object) -> BBox:
    return (_num(x0), _num(top), _num(x1), _num(bottom))


def _inside(line: dict, table_bbox: tuple[float, float, float, float]) -> bool:
    """A text line belongs to a table when its centre lies inside the table bbox."""
    cx = (line["x0"] + line["x1"]) / 2
    cy = (line["top"] + line["bottom"]) / 2
    x0, top, x1, bottom = table_bbox
    return x0 <= cx <= x1 and top <= cy <= bottom


def _cell_text(text: str | None) -> str:
    return " ".join((text or "").split())


def read_pdf(data: bytes) -> DocumentContent:
    rows: list[Row] = []
    scanned: list[int] = []
    warnings: list[str] = []
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        page_count = len(pdf.pages)
        for page_no, page in enumerate(pdf.pages, start=1):
            if not page.chars:
                scanned.append(page_no)
                warnings.append(
                    f"Page {page_no} has no text layer (scanned). OCR is not available in the MVP."
                )
                continue
            rows.extend(_page_rows(page, page_no))
    return DocumentContent(
        file_kind="pdf", rows=rows, page_count=page_count, scanned_pages=scanned, warnings=warnings
    )


def _page_rows(page: pdfplumber.page.Page, page_no: int) -> list[Row]:
    keyed: list[tuple[Decimal, Decimal, Row]] = []
    tables = page.find_tables()
    for table_index, table in enumerate(tables):
        texts = table.extract()
        for row_index, table_row in enumerate(table.rows):
            cells: list[Cell] = []
            row_texts = texts[row_index] if row_index < len(texts) else []
            for col_index, cell_box in enumerate(table_row.cells):
                if cell_box is None or col_index >= len(row_texts):
                    continue
                text = _cell_text(row_texts[col_index])
                if not text:
                    continue
                location = SourceLocation(
                    kind="pdf_table_cell",
                    page=page_no,
                    bbox=_bbox(*cell_box),
                    table_index=table_index,
                    row_index=row_index,
                    col_index=col_index,
                )
                cells.append(Cell(text=text, location=location))
            if cells:
                row = Row(cells=cells, text=" | ".join(c.text for c in cells), page=page_no)
                keyed.append((_num(table_row.bbox[1]), _num(table_row.bbox[0]), row))
    table_boxes = [t.bbox for t in tables]
    lines = [
        line
        for line in page.extract_text_lines()
        if line["text"].strip() and not any(_inside(line, box) for box in table_boxes)
    ]
    lines.sort(key=lambda ln: (ln["top"], ln["x0"]))
    for line_index, line in enumerate(lines):
        text = line["text"].strip()
        location = SourceLocation(
            kind="pdf_text_line",
            page=page_no,
            bbox=_bbox(line["x0"], line["top"], line["x1"], line["bottom"]),
            line_index=line_index,
        )
        row = Row(cells=[Cell(text=text, location=location)], text=text, page=page_no)
        keyed.append((location.bbox[1], location.bbox[0], row))  # type: ignore[index]
    keyed.sort(key=lambda item: (item[0], item[1]))
    return [row for _, _, row in keyed]
