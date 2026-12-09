"""Display strings for MDS / requirement field values (pure; shared by rules and compliance)."""

from __future__ import annotations

from app.engines.formatting import display_unit, format_display
from app.engines.schema import FieldDef
from app.engines.types import FieldValue


def value_display(value: FieldValue, field: FieldDef | None = None) -> str | None:
    """The value as the engineer sees it, at the approved precision.

    Order: the stored ``display_value``; the normalised quantity formatted with its precision
    (FieldValue.precision, else the schema precision) and display unit (with pressure basis);
    the canonical text; the original text. ``None`` when the value is empty.
    """
    if value.display_value:
        return value.display_value
    if value.normalised_value is not None:
        precision = value.precision
        if precision is None and field is not None:
            precision = field.precision
        unit = display_unit(value.normalised_unit, value.pressure_basis)
        return format_display(value.normalised_value, unit, precision)
    if value.text_value:
        return value.text_value
    if value.original_value:
        return " ".join(part for part in (value.original_value, value.original_unit) if part)
    return None
