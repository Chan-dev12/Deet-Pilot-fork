"""MDS documents, revisions, field values, reviews, approvals, validation results."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import JSON, Boolean, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, DecimalText, Timestamps, UTCDateTime, UUIDPk, utcnow


class MdsDocument(UUIDPk, Timestamps, Base):
    __tablename__ = "mds_documents"
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), index=True)
    equipment_id: Mapped[str] = mapped_column(ForeignKey("equipment.id"), unique=True)


class MdsRevision(UUIDPk, Timestamps, Base):
    """Approved revisions are immutable (ORM guard in ``app.audit``)."""

    __tablename__ = "mds_revisions"
    __table_args__ = (UniqueConstraint("mds_document_id", "number"),)
    mds_document_id: Mapped[str] = mapped_column(ForeignKey("mds_documents.id"), index=True)
    number: Mapped[int] = mapped_column(Integer)
    # draft | in_review | approved | superseded | discarded
    state: Mapped[str] = mapped_column(String(16), default="draft")
    schema_version: Mapped[str] = mapped_column(String(16))
    template_key: Mapped[str] = mapped_column(String(64), default="demo_builtin_v1")
    based_on_revision_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    content_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    submitted_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    submitted_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    approved_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    issued_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    issued_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    discard_reason: Mapped[str | None] = mapped_column(Text, nullable=True)


class MdsFieldValue(UUIDPk, Timestamps, Base):
    __tablename__ = "mds_field_values"
    __table_args__ = (UniqueConstraint("revision_id", "field_key"),)
    revision_id: Mapped[str] = mapped_column(ForeignKey("mds_revisions.id"), index=True)
    field_key: Mapped[str] = mapped_column(String(64))
    group_key: Mapped[str] = mapped_column(String(64))
    display_name: Mapped[str] = mapped_column(String(200))
    value_type: Mapped[str] = mapped_column(String(16))
    required: Mapped[bool] = mapped_column(Boolean, default=False)
    original_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    original_unit: Mapped[str | None] = mapped_column(String(64), nullable=True)
    normalised_value: Mapped[Decimal | None] = mapped_column(DecimalText(), nullable=True)
    normalised_unit: Mapped[str | None] = mapped_column(String(32), nullable=True)
    pressure_basis: Mapped[str | None] = mapped_column(String(16), nullable=True)
    text_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    expression_multiplier: Mapped[Decimal | None] = mapped_column(DecimalText(), nullable=True)
    precision: Mapped[int | None] = mapped_column(Integer, nullable=True)
    display_value: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # populated | missing | not_applicable | conflict
    status: Mapped[str] = mapped_column(String(16), default="missing")
    source_extracted_field_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    source_document_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    source_location: Mapped[str | None] = mapped_column(String(128), nullable=True)
    extraction_method: Mapped[str | None] = mapped_column(String(24), nullable=True)
    confidence: Mapped[Decimal | None] = mapped_column(DecimalText(), nullable=True)
    attention_reasons: Mapped[list] = mapped_column(JSON, default=list)
    reviewed: Mapped[bool] = mapped_column(Boolean, default=False)
    reviewed_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    na_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    manual_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    # {"rule_id", "proposed_value", "proposed_display", "precision", "explanation",
    #  "decision": pending|accepted|rejected, "decided_by", "decided_at", "assumption"}
    derivation: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    demo_assumptions: Mapped[list] = mapped_column(JSON, default=list)


class ValidationResult(UUIDPk, Base):
    __tablename__ = "validation_results"
    revision_id: Mapped[str] = mapped_column(ForeignKey("mds_revisions.id"), index=True)
    rule_id: Mapped[str] = mapped_column(String(32))
    rule_version: Mapped[int] = mapped_column(Integer, default=1)
    field_keys: Mapped[list] = mapped_column(JSON, default=list)
    outcome: Mapped[str] = mapped_column(String(16))  # pass | fail | not_evaluable
    severity: Mapped[str] = mapped_column(String(16))  # error | warning | info
    message: Mapped[str] = mapped_column(Text)
    expected: Mapped[str | None] = mapped_column(Text, nullable=True)
    actual: Mapped[str | None] = mapped_column(Text, nullable=True)
    approval_status: Mapped[str] = mapped_column(String(24))
    reference: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)


class EngineerReview(UUIDPk, Base):
    __tablename__ = "engineer_reviews"
    revision_id: Mapped[str] = mapped_column(ForeignKey("mds_revisions.id"), index=True)
    field_value_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    field_key: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # accept | correct | mark_na | accept_derivation | reject_derivation | choose_source
    action: Mapped[str] = mapped_column(String(32))
    before: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    after: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)


class Approval(UUIDPk, Base):
    __tablename__ = "approvals"
    entity_type: Mapped[str] = mapped_column(String(32))  # mds_revision | tbe_evaluation
    entity_id: Mapped[str] = mapped_column(String(36), index=True)
    action: Mapped[str] = mapped_column(String(16))  # submit | approve | return | issue
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    content_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
