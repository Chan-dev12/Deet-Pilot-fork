"""Document ingestion into the unified row model. Owner: build agent A1."""
from __future__ import annotations

from typing import Literal

from app.engines.ingestion import detect as _detect
from app.engines.ingestion.detect import UnsupportedDocument
from app.engines.types import DocumentContent

__all__ = ["UnsupportedDocument", "detect_file_kind", "read_document"]


def detect_file_kind(data: bytes, filename: str) -> Literal["xlsx", "pdf"]:
    """Magic-byte check. Rejects .xls, macro-enabled workbooks (.xlsm / vbaProject.bin),
    encrypted PDFs/workbooks, and anything else, raising UnsupportedDocument."""
    return _detect.detect_file_kind(data, filename)


def read_document(data: bytes, file_kind: Literal["xlsx", "pdf"]) -> DocumentContent:
    """xlsx: one Row per non-empty sheet row (cells with A1 refs, merged ranges resolved to the
    top-left cell). pdf: one Row per table row (pdf_table_cell cells) plus one Row per text
    line that is not inside a table (single pdf_text_line cell, bbox). Pages without a text
    layer -> scanned_pages."""
    if file_kind == "xlsx":
        from app.engines.ingestion.xlsx import read_xlsx

        try:
            return read_xlsx(data)
        except UnsupportedDocument:
            raise
        except Exception as exc:  # openpyxl raises many types on damaged files
            raise UnsupportedDocument(
                f"The workbook could not be read ({type(exc).__name__})."
            ) from exc
    if file_kind == "pdf":
        from app.engines.ingestion.pdf import read_pdf

        try:
            return read_pdf(data)
        except Exception as exc:  # pdfminer raises many types on damaged / encrypted files
            raise UnsupportedDocument(f"The PDF could not be read ({type(exc).__name__}).") from exc
    raise UnsupportedDocument(f"Unsupported file kind {file_kind!r}.")
