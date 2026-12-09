from __future__ import annotations

import pytest

from app.engines.ingestion import UnsupportedDocument, detect_file_kind
from tests.unit.ingestion.builders import pdf_bytes, xlsx_bytes, zip_bytes


def test_detects_xlsx_and_pdf() -> None:
    assert detect_file_kind(xlsx_bytes([["a", 1]]), "a.xlsx") == "xlsx"
    assert detect_file_kind(pdf_bytes(["hello"]), "a.pdf") == "pdf"


def test_content_wins_over_extension() -> None:
    assert detect_file_kind(pdf_bytes(["hello"]), "named-wrongly.xlsx") == "pdf"


def test_rejects_xls_ole2() -> None:
    fake_xls = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 512
    with pytest.raises(UnsupportedDocument, match=r"\.xls or encrypted Office files"):
        detect_file_kind(fake_xls, "old.xls")


def test_rejects_macro_enabled_workbook() -> None:
    fake_xlsm = zip_bytes(
        {
            "[Content_Types].xml": b"<Types/>",
            "xl/workbook.xml": b"<workbook/>",
            "xl/vbaProject.bin": b"\x00\x01",
        }
    )
    with pytest.raises(UnsupportedDocument, match="macro-enabled"):
        detect_file_kind(fake_xlsm, "m.xlsm")


def test_rejects_macro_content_type() -> None:
    data = zip_bytes(
        {
            "[Content_Types].xml": b'<Types><Override ContentType="application/vnd.ms-excel.'
            b'sheet.macroEnabled.main+xml"/></Types>',
            "xl/workbook.xml": b"<workbook/>",
        }
    )
    with pytest.raises(UnsupportedDocument, match="macro-enabled"):
        detect_file_kind(data, "m.xlsx")


def test_rejects_other_zip_and_unknown_and_empty() -> None:
    with pytest.raises(UnsupportedDocument, match="not an .xlsx"):
        detect_file_kind(zip_bytes({"word/document.xml": b"x"}), "a.docx")
    with pytest.raises(UnsupportedDocument, match="not a supported file"):
        detect_file_kind(b"hello world", "a.txt")
    with pytest.raises(UnsupportedDocument, match="empty"):
        detect_file_kind(b"", "a.pdf")
    with pytest.raises(UnsupportedDocument, match="damaged"):
        detect_file_kind(b"PK\x03\x04garbage", "a.xlsx")


def test_rejects_encrypted_pdf() -> None:
    data = b"%PDF-1.7\n1 0 obj<<>>endobj\ntrailer<</Root 1 0 R/Encrypt 5 0 R>>\n%%EOF"
    with pytest.raises(UnsupportedDocument, match="encrypted"):
        detect_file_kind(data, "locked.pdf")
