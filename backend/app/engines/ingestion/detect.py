"""Magic-byte file type detection with rejection of unsupported or unsafe files (D20)."""

from __future__ import annotations

import io
import re
import zipfile
from typing import Literal


class UnsupportedDocument(ValueError):
    """Raised for unsupported / unsafe files (message is shown to the user)."""


PDF_MAGIC = b"%PDF-"
ZIP_MAGIC = b"PK\x03\x04"
OLE2_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
_PDF_ENCRYPT = re.compile(rb"/Encrypt\s*[\d<\[/]")

# Resource caps for .xlsx archives (zip-bomb guard). Not engineering values: they bound memory
# and CPU when openpyxl decompresses a workbook. A legitimate data sheet is far below both.
MAX_XLSX_UNCOMPRESSED_BYTES = 200 * 1024 * 1024
MAX_XLSX_ENTRIES = 10_000


def check_xlsx_archive(data: bytes, filename: str) -> None:
    """Reject archives whose declared uncompressed size or entry count exceeds the caps.

    ``zipfile`` never yields more bytes than an entry declares (and fails the CRC check if the
    data disagrees), so the declared sizes bound what openpyxl can decompress."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            infos = archive.infolist()
    except zipfile.BadZipFile as exc:
        raise UnsupportedDocument(f"'{filename}' is a damaged ZIP/.xlsx file.") from exc
    if len(infos) > MAX_XLSX_ENTRIES:
        raise UnsupportedDocument(
            f"'{filename}' contains too many parts ({len(infos)}) to be a data sheet workbook."
        )
    total = sum(info.file_size for info in infos)
    if total > MAX_XLSX_UNCOMPRESSED_BYTES:
        raise UnsupportedDocument(
            f"'{filename}' expands to more than {MAX_XLSX_UNCOMPRESSED_BYTES // (1024 * 1024)} MB "
            "when unpacked, which is not accepted."
        )


def detect_file_kind(data: bytes, filename: str) -> Literal["xlsx", "pdf"]:
    """Classify by content (never by file name alone)."""
    if not data:
        raise UnsupportedDocument(f"'{filename}' is empty.")
    if data.startswith(PDF_MAGIC):
        if _PDF_ENCRYPT.search(data):
            raise UnsupportedDocument(
                f"'{filename}' is an encrypted or password-protected PDF, which is not supported."
            )
        return "pdf"
    if data.startswith(OLE2_MAGIC):
        raise UnsupportedDocument(
            f"'{filename}': .xls or encrypted Office files are not supported in the MVP. "
            "Save the workbook as an unprotected .xlsx and upload it again."
        )
    if data.startswith(ZIP_MAGIC):
        return _check_xlsx(data, filename)
    raise UnsupportedDocument(
        f"'{filename}' is not a supported file. Upload an .xlsx workbook or a text-based PDF."
    )


def _check_xlsx(data: bytes, filename: str) -> Literal["xlsx"]:
    check_xlsx_archive(data, filename)
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            names = set(archive.namelist())
            if "[Content_Types].xml" not in names or "xl/workbook.xml" not in names:
                raise UnsupportedDocument(
                    f"'{filename}' is a ZIP archive but not an .xlsx workbook."
                )
            content_types = archive.read("[Content_Types].xml").decode("utf-8", errors="replace")
    except zipfile.BadZipFile as exc:
        raise UnsupportedDocument(f"'{filename}' is a damaged ZIP/.xlsx file.") from exc
    if "xl/vbaProject.bin" in names or "macroenabled" in content_types.casefold():
        raise UnsupportedDocument(
            f"'{filename}' is a macro-enabled workbook, which is not accepted. "
            "Save it as a plain .xlsx (without macros) and upload it again."
        )
    return "xlsx"
