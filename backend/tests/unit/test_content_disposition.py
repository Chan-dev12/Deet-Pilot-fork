"""Review R9: downloads of files with non-Latin-1 names ("P–101") must not fail with a 500."""

from __future__ import annotations

from app.api.v1.http import content_disposition
from app.api.v1.mds import download


def test_ascii_name_is_unchanged() -> None:
    assert content_disposition("attachment", "MDS_P-101_rev1.xlsx") == (
        'attachment; filename="MDS_P-101_rev1.xlsx"'
    )


def test_non_latin1_name_gets_ascii_fallback_and_utf8_filename_star() -> None:
    value = content_disposition("inline", "Offer P–101 Pümp.pdf")
    assert value == (
        "inline; filename=\"Offer P_101 Pump.pdf\"; "
        "filename*=UTF-8''Offer%20P%E2%80%93101%20P%C3%BCmp.pdf"
    )
    value.encode("latin-1")  # header values must be Latin-1


def test_quotes_and_paths_are_neutralised() -> None:
    value = content_disposition("attachment", 'C:\\docs\\a"b.xlsx')
    assert value.startswith('attachment; filename="a_b.xlsx"')
    assert "docs" not in value


def test_download_response_with_unicode_name_does_not_raise() -> None:
    response = download(b"x", "TBE_P–101.pdf", "application/pdf")
    header = response.headers["content-disposition"]
    assert "filename*=UTF-8''TBE_P%E2%80%93101.pdf" in header
