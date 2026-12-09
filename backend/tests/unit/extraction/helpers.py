"""Shared helpers for extraction tests (synthetic documents only)."""

from __future__ import annotations

from pathlib import Path

from app.engines.extraction import extract
from app.engines.ingestion import read_document
from app.engines.schema import default_field_schema
from app.engines.types import (
    Cell,
    DocumentContent,
    ExtractedCandidate,
    ExtractionResult,
    Row,
    SourceLocation,
    UnitPolicy,
)
from tests.unit.ingestion.builders import pdf_bytes, xlsx_bytes

CONFIG = Path(__file__).resolve().parents[3] / "config"
SCHEMA = default_field_schema(str(CONFIG))


def run_xlsx(rows: list[list[object]], role: str = "pds", provider=None,
             policy: UnitPolicy | None = None) -> ExtractionResult:
    doc = read_document(xlsx_bytes(rows), "xlsx")
    return extract(doc, SCHEMA, role, policy or UnitPolicy(), provider, CONFIG)


def run_pdf(lines: list[str], table: list[list[str]] | None = None, role: str = "pds",
            provider=None) -> ExtractionResult:
    doc = read_document(pdf_bytes(lines, table=table), "pdf")
    return extract(doc, SCHEMA, role, UnitPolicy(), provider, CONFIG)


def text_doc(lines: list[str]) -> DocumentContent:
    """A text-PDF-like document without rendering (exact unicode, e.g. '×', '³')."""
    rows = []
    for i, line in enumerate(lines):
        loc = SourceLocation(kind="pdf_text_line", page=1, line_index=i)
        rows.append(Row(cells=[Cell(text=line, location=loc)], text=line, page=1))
    return DocumentContent(file_kind="pdf", rows=rows, page_count=1)


def run_text(lines: list[str], role: str = "pds", provider=None,
             policy: UnitPolicy | None = None) -> ExtractionResult:
    return extract(text_doc(lines), SCHEMA, role, policy or UnitPolicy(), provider, CONFIG)


def by_key(result: ExtractionResult, key: str) -> list[ExtractedCandidate]:
    return [c for c in result.candidates if c.field_key == key]


def one(result: ExtractionResult, key: str) -> ExtractedCandidate:
    found = by_key(result, key)
    assert len(found) == 1, f"{key}: {found}"
    return found[0]
