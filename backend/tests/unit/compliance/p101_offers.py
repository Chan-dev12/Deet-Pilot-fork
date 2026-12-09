"""Hand-built P-101 requirements and vendor offers (as the extraction engine would produce them).

Built directly from the DTOs so these tests do not depend on the ingestion / extraction engines.
"""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

from app.engines.schema import FieldSchema, load_field_schema
from app.engines.types import (
    Cell,
    ConversionRecord,
    DocumentContent,
    ExtractedCandidate,
    FieldValue,
    NormalisedQuantity,
    Row,
    SourceLocation,
)

CONFIG_DIR = Path(__file__).resolve().parents[3] / "config"
DOC = "Vendor_Offer.pdf"


def schema() -> FieldSchema:
    return load_field_schema(CONFIG_DIR / "field_schema" / "centrifugal_pump.v1.yaml")


def loc(line: int) -> SourceLocation:
    return SourceLocation(kind="pdf_text_line", page=1, line_index=line)


def row(text: str, line: int) -> Row:
    return Row(cells=[Cell(text=text, location=loc(line))], text=text, page=1)


def qty(
    value: str,
    unit: str,
    normalised: str,
    canonical: str,
    basis: str | None = None,
    factor_text: str | None = None,
) -> NormalisedQuantity:
    decimals = len(value.split(".", 1)[1]) if "." in value else 0
    conversion = None
    if factor_text is not None:
        conversion = ConversionRecord(
            from_value=Decimal(value),
            from_unit=unit,
            to_unit=canonical,
            factor_text=factor_text,
            method="pint_factor",
            pint_version="test",
            result_full=Decimal(normalised),
        )
    return NormalisedQuantity(
        status="ok",
        original_value=value,
        original_unit=unit,
        value=Decimal(value),
        normalised_value=Decimal(normalised),
        normalised_unit=canonical,
        pressure_basis=basis,  # type: ignore[arg-type]
        stated_decimals=decimals,
        conversion=conversion,
    )


def cand(
    field_key: str,
    original: str,
    quote: str,
    line: int,
    unit: str | None = None,
    norm: NormalisedQuantity | None = None,
    text_value: str | None = None,
    multiplier: str | None = None,
) -> ExtractedCandidate:
    return ExtractedCandidate(
        field_key=field_key,
        display_name=field_key,
        original_value=original,
        original_unit=unit,
        quote=quote,
        location=loc(line),
        extraction_method="pdf_text_line",
        normalisation=norm,
        text_value=text_value,
        expression_multiplier=Decimal(multiplier) if multiplier else None,
        confidence=Decimal("0.90"),
        confidence_factors={},
    )


def content(candidates: list[ExtractedCandidate], extra_rows: list[str] = ()) -> DocumentContent:
    """Rows of the offer: every candidate quote (at its line) plus extra lines after them."""
    rows: dict[int, Row] = {}
    for c in candidates:
        line = c.location.line_index or 0
        rows.setdefault(line, row(c.quote, line))
    start = max(rows, default=0) + 1
    for i, text in enumerate(extra_rows):
        rows[start + i] = row(text, start + i)
    return DocumentContent(file_kind="pdf", rows=[rows[k] for k in sorted(rows)], page_count=1)


def requirements() -> dict[str, FieldValue]:
    return {
        "rated_flow": FieldValue(
            field_key="rated_flow",
            value_type="quantity",
            normalised_value=Decimal("120"),
            normalised_unit="m³/h",
            original_value="528",
            original_unit="USgpm",
            precision=0,
            display_value="120 m³/h",
        ),
        "seal_plan": FieldValue(
            field_key="seal_plan",
            value_type="designation",
            text_value="Plan 53B",
            original_value="53B",
            display_value="Plan 53B",
        ),
        "casing_material": FieldValue(
            field_key="casing_material",
            value_type="text",
            text_value="ASTM A216 Gr. WCB",
            original_value="ASTM A216 Gr. WCB",
            display_value="ASTM A216 Gr. WCB",
        ),
        "hydrotest_requirement": FieldValue(
            field_key="hydrotest_requirement",
            value_type="expression",
            expression_multiplier=Decimal("1.5"),
            text_value="1.5 × MAWP",
            original_value="Hydrostatic test pressure shall be 1.5 × MAWP.",
            display_value="1.5 × MAWP",
        ),
        "motor_rated_power": FieldValue(
            field_key="motor_rated_power",
            value_type="quantity",
            normalised_value=Decimal("30"),
            normalised_unit="kW",
            original_value="30",
            original_unit="kW",
            precision=0,
            display_value="30 kW",
        ),
        "motor_enclosure_ip": FieldValue(
            field_key="motor_enclosure_ip",
            value_type="designation",
            text_value="IP55",
            original_value="IP55",
            display_value="IP55",
        ),
    }


def flow(value: str, unit: str, normalised: str, line: int = 1, quote: str | None = None,
         factor_text: str | None = None) -> ExtractedCandidate:
    return cand(
        "rated_flow",
        value,
        quote or f"Rated flow at rated head: {value} {unit}",
        line,
        unit=unit,
        norm=qty(value, unit, normalised, "m³/h", factor_text=factor_text),
    )


def seal(text: str, line: int = 2, quote: str | None = None) -> ExtractedCandidate:
    return cand("seal_plan", text, quote or f"Seal plan: {text}", line, text_value=text)


def casing(text: str, line: int = 3) -> ExtractedCandidate:
    return cand("casing_material", text, f"Casing material: {text}", line, text_value=text)


def motor(kw: str = "30", ip: str = "IP55", line: int = 5) -> list[ExtractedCandidate]:
    quote = f"Motor: {kw} kW, {ip}"
    return [
        cand("motor_rated_power", kw, quote, line, unit="kW", norm=qty(kw, "kW", kw, "kW")),
        cand("motor_enclosure_ip", ip, quote, line, text_value=ip),
    ]


def vendor_a() -> list[ExtractedCandidate]:
    return [
        flow("115", "m³/h", "115"),
        seal("Plan 53A"),
        cand("casing_split", "radially split", "Casing design: radially split", 3,
             text_value="radially split"),
        cand("hydrotest_requirement", "As per manufacturer's standard",
             "Hydrotest: As per manufacturer's standard", 4),
        *motor("30", "IP55"),
    ]


def vendor_b() -> list[ExtractedCandidate]:
    return [
        flow("120", "m³/h", "120"),
        seal("Plan 53B"),
        casing("ASTM A216 Gr. WCB"),
        cand("hydrotest_requirement", "1.5 × MAWP", "Hydrotest: 1.5 × MAWP", 4,
             text_value="1.5 × MAWP", multiplier="1.5"),
        *motor("30", "IP54"),
    ]


def vendor_c() -> list[ExtractedCandidate]:
    return [
        flow("530", "USgpm", "120.376094731", factor_text="1 USgpm = 0.22712470704 m³/h"),
        seal("Plan 53B"),
        casing("ASTM A351 Gr. CF8M"),
        cand("hydrotest_pressure", "30", "Hydrotest pressure: 30 bar g", 4, unit="bar g",
             norm=qty("30", "bar g", "30", "bar", basis="gauge")),
        *motor("30", "IP55"),
    ]


def vendor_d() -> list[ExtractedCandidate]:
    return [
        flow("120", "m³/h", "120", quote="Rated flow: 120 m³/h approx."),
        seal("Plan 53B", quote="Seal plan: Plan 53B or equivalent"),
        casing("cast steel"),
        cand("hydrotest_requirement", "1.5 × MAWP", "Hydrotest: 1.5 × MAWP", 4,
             text_value="1.5 × MAWP", multiplier="1.5"),
        *motor("30", "IP55"),
    ]


GENERAL_ROWS = [
    "SYNTHETIC TEST DOCUMENT",
    "Pump type: OH2",
    "We confirm our offer is fully compliant with the specification.",
]
