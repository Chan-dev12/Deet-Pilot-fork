"""Where each field ended up in a generated document (used to write gold locators)."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal


@dataclass(frozen=True)
class FieldRef:
    """Locator of one field value, in the same terms as ``app.engines.types.SourceLocation``."""

    kind: str  # excel_cell | pdf_table_cell | pdf_text_line
    location: str  # human label: 'Sheet1!C14', 'p.1 table 1 r15 c2', 'p.1 line 7'
    quote: str  # row text (cells joined with ' | ') or the PDF text line
    details: dict[str, object] = field(default_factory=dict)

    def as_json(self, document: str) -> dict[str, object]:
        return {
            "document": document,
            "location": self.location,
            "display_ref": f"{document} {self.location}",
            "extraction_method": self.kind,
            "quote": self.quote,
            **self.details,
        }


def to_cell_number(text: str) -> int | Decimal:
    """Exact numeric cell value from scenario text: integers stay int, others stay Decimal."""
    value = Decimal(text)
    if value == value.to_integral_value() and "." not in text:
        return int(value)
    return value


def row_quote(*cells: str | None) -> str:
    """Row text in the ingestion row model: non-empty cells joined with ' | '."""
    return " | ".join(c for c in cells if c)
