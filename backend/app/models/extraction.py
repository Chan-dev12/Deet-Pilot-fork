"""Extracted values (purchaser documents and vendor offers) and conflicts."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import JSON, Boolean, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, DecimalText, Timestamps, UTCDateTime, UUIDPk


class _ExtractedFieldColumns:
    """Columns shared by purchaser-side and vendor-side extracted fields (brief names)."""

    field_key: Mapped[str] = mapped_column(String(64), index=True)
    display_name: Mapped[str] = mapped_column(String(200))
    original_value: Mapped[str] = mapped_column(Text)  # verbatim as written in the source
    original_unit: Mapped[str | None] = mapped_column(String(64), nullable=True)
    normalised_value: Mapped[Decimal | None] = mapped_column(DecimalText(), nullable=True)
    normalised_unit: Mapped[str | None] = mapped_column(String(32), nullable=True)
    pressure_basis: Mapped[str | None] = mapped_column(String(16), nullable=True)
    text_value: Mapped[str | None] = mapped_column(
        Text, nullable=True
    )  # canonical text/designation
    expression_multiplier: Mapped[Decimal | None] = mapped_column(DecimalText(), nullable=True)
    label_text: Mapped[str | None] = mapped_column(Text, nullable=True)  # label as written
    # ok | ambiguous | unknown_unit | incompatible | not_numeric | not_applicable
    normalisation_status: Mapped[str] = mapped_column(String(16), default="not_applicable")
    normalisation_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Full NormalisedQuantity (incl. ConversionRecord and stated_decimals) for quantity fields
    conversion: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    source_document_id: Mapped[str] = mapped_column(ForeignKey("documents.id"), index=True)
    source_reference_id: Mapped[str] = mapped_column(ForeignKey("source_references.id"))
    source_location: Mapped[str] = mapped_column(String(128))  # human label, e.g. "Sheet1!C14"
    extraction_method: Mapped[str] = mapped_column(String(24))
    # Local model that produced the value (llm_structured only), recorded at extraction time so
    # labels never depend on the model configured or reachable now (P11). NULL otherwise.
    llm_model: Mapped[str | None] = mapped_column(String(128), nullable=True)
    confidence: Mapped[Decimal] = mapped_column(DecimalText())
    confidence_factors: Mapped[dict] = mapped_column(JSON, default=dict)
    # extracted | needs_review | superseded
    status: Mapped[str] = mapped_column(String(16), default="extracted")
    conflict: Mapped[bool] = mapped_column(Boolean, default=False)
    flags: Mapped[list] = mapped_column(JSON, default=list)
    job_id: Mapped[str | None] = mapped_column(String(36), nullable=True)


class ExtractedField(UUIDPk, Timestamps, _ExtractedFieldColumns, Base):
    __tablename__ = "extracted_fields"
    equipment_id: Mapped[str] = mapped_column(ForeignKey("equipment.id"), index=True)


class VendorExtractedField(UUIDPk, Timestamps, _ExtractedFieldColumns, Base):
    __tablename__ = "vendor_extracted_fields"
    vendor_offer_id: Mapped[str] = mapped_column(ForeignKey("vendor_offers.id"), index=True)


class FieldConflict(UUIDPk, Timestamps, Base):
    __tablename__ = "field_conflicts"
    equipment_id: Mapped[str] = mapped_column(ForeignKey("equipment.id"), index=True)
    field_key: Mapped[str] = mapped_column(String(64))
    candidate_ids: Mapped[list] = mapped_column(JSON, default=list)  # extracted_fields ids
    summary: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(16), default="open")  # open | resolved
    chosen_extracted_field_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    resolved_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    resolution_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
