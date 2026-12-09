"""Font selection and the Helvetica fallback replacements."""

from __future__ import annotations

from app.exports._fonts import FontSet, get_fonts

SAMPLE = "120 m³/h · 1.5 × MAWP · offered ≥ required – “Plan 53A” — ok"


def test_helvetica_fallback_replaces_only_unencodable_characters() -> None:
    helvetica = FontSet("Helvetica", "Helvetica-Bold", False, "Helvetica")
    assert helvetica.safe("offered ≥ required") == "offered >= required"
    assert helvetica.safe("≤ ≠ ±") == "<= != ±"  # ± is in WinAnsi, kept
    # characters WinAnsi can encode are kept unchanged
    assert helvetica.safe("m³/h × – — “ ”") == "m³/h × – — “ ”"
    assert helvetica.safe("ok\nnext") == "ok\nnext"
    assert helvetica.safe("漢") == "?"


def test_registered_font_draws_the_export_characters() -> None:
    fonts = get_fonts()
    if fonts.is_ttf:
        assert fonts.safe(SAMPLE) == SAMPLE
    else:
        assert "≥" not in fonts.safe(SAMPLE)


def test_bundled_reportlab_font_guarantees_a_ttf() -> None:
    # ReportLab ships Vera.ttf, the last candidate, so a TrueType font is always found.
    assert get_fonts().is_ttf


def test_pdf_falls_back_to_helvetica_with_safe_replacements(
    monkeypatch, mds_issued, pdf_pages
) -> None:
    import app.exports._pdf as pdf_module
    from app.exports import mds_pdf

    helvetica = FontSet("Helvetica", "Helvetica-Bold", False, "Helvetica")
    monkeypatch.setattr(pdf_module, "get_fonts", lambda: helvetica)
    text = "\n".join(pdf_pages(mds_pdf(mds_issued)))
    assert "Design pressure >= rated discharge pressure" in text
    assert "Page 1 of" in text
