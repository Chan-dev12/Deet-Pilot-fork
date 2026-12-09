"""Font selection for the PDF writers.

The export text contains characters outside the PDF standard-14 fonts' reach (for example "m³/h",
"≥", "×", "–", "—", "“ ”"). A TrueType font with those glyphs is registered when one can be found on
ReportLab's TTF search path (the system font folder and ReportLab's own bundled fonts). Only when no
TrueType font is available do the writers fall back to Helvetica, replacing the characters it
cannot encode with safe ASCII spellings ("≥" -> ">=").
"""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import cache

from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFError, TTFont

REGULAR_NAME = "DSPSans"
BOLD_NAME = "DSPSans-Bold"

# (regular, bold) file names, tried in order and resolved through reportlab.rl_config.TTFSearchPath.
_CANDIDATES: tuple[tuple[str, str], ...] = (
    ("DejaVuSans.ttf", "DejaVuSans-Bold.ttf"),
    ("arial.ttf", "arialbd.ttf"),
    ("Arial.ttf", "Arial Bold.ttf"),
    ("LiberationSans-Regular.ttf", "LiberationSans-Bold.ttf"),
    ("Vera.ttf", "VeraBd.ttf"),  # bundled with ReportLab
)

# Used only for characters the active font cannot draw.
_ASCII_REPLACEMENTS: dict[str, str] = {
    "≥": ">=",
    "≤": "<=",
    "≠": "!=",
    "±": "+/-",
    "×": "x",
    "³": "3",
    "²": "2",
    "°": " deg",
    "–": "-",
    "—": "-",
    "“": '"',
    "”": '"',
    "‘": "'",
    "’": "'",
    "·": "-",
    "•": "-",
    "…": "...",
    "Σ": "Sum ",
}


@dataclass(frozen=True)
class FontSet:
    regular: str
    bold: str
    is_ttf: bool
    source: str  # file name of the TrueType font, or "Helvetica"
    _codepoints: frozenset[int] = field(default_factory=frozenset, repr=False)

    def supports(self, char: str) -> bool:
        if char in "\n\t":
            return True
        if self.is_ttf:
            return ord(char) in self._codepoints
        try:
            char.encode("cp1252")  # WinAnsiEncoding used by the standard fonts
        except UnicodeEncodeError:
            return False
        return True

    def safe(self, text: str) -> str:
        """Return ``text`` with every glyph the font cannot draw replaced by an ASCII spelling."""
        return "".join(
            ch if self.supports(ch) else _ASCII_REPLACEMENTS.get(ch, "?") for ch in text
        )


def _load(name: str, filename: str) -> TTFont | None:
    try:
        return TTFont(name, filename)
    except (TTFError, OSError):
        return None


@cache
def get_fonts() -> FontSet:
    """Register (once) and return the font pair used by every PDF writer."""
    for regular_file, bold_file in _CANDIDATES:
        regular = _load(REGULAR_NAME, regular_file)
        if regular is None:
            continue
        bold = _load(BOLD_NAME, bold_file) or TTFont(BOLD_NAME, regular_file)
        pdfmetrics.registerFont(regular)
        pdfmetrics.registerFont(bold)
        pdfmetrics.registerFontFamily(
            REGULAR_NAME, normal=REGULAR_NAME, bold=BOLD_NAME, italic=REGULAR_NAME,
            boldItalic=BOLD_NAME,
        )
        codepoints = frozenset(regular.face.charToGlyph.keys())
        return FontSet(REGULAR_NAME, BOLD_NAME, True, regular_file, codepoints)
    return FontSet("Helvetica", "Helvetica-Bold", False, "Helvetica")
