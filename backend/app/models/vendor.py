"""Vendors, offers, compliance, clarifications, deviations, TBE."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import JSON, Boolean, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, DecimalText, Timestamps, UTCDateTime, UUIDPk, utcnow


class Vendor(UUIDPk, Timestamps, Base):
    __tablename__ = "vendors"
    __table_args__ = (UniqueConstraint("project_id", "name"),)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), index=True)
    name: Mapped[str] = mapped_column(String(200))


class VendorOffer(UUIDPk, Timestamps, Base):
    __tablename__ = "vendor_offers"
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), index=True)
    equipment_id: Mapped[str] = mapped_column(ForeignKey("equipment.id"), index=True)
    vendor_id: Mapped[str] = mapped_column(ForeignKey("vendors.id"), index=True)
    mds_revision_id: Mapped[str] = mapped_column(ForeignKey("mds_revisions.id"))
    reference: Mapped[str | None] = mapped_column(String(200), nullable=True)
    status: Mapped[str] = mapped_column(
        String(16), default="uploaded"
    )  # uploaded|extracted|evaluated
    created_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)


class ComplianceRun(UUIDPk, Timestamps, Base):
    __tablename__ = "compliance_runs"
    vendor_offer_id: Mapped[str] = mapped_column(ForeignKey("vendor_offers.id"), index=True)
    mds_revision_id: Mapped[str] = mapped_column(ForeignKey("mds_revisions.id"))
    status: Mapped[str] = mapped_column(
        String(16), default="queued"
    )  # queued|running|completed|failed
    llm_mode: Mapped[str] = mapped_column(String(16), default="no_ai")  # ai | no_ai
    # Local model used by this run (llm_mode == "ai"); stored so the label is historical (P11).
    llm_model: Mapped[str | None] = mapped_column(String(128), nullable=True)
    config_version: Mapped[str] = mapped_column(String(32), default="1")
    job_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    is_current: Mapped[bool] = mapped_column(Boolean, default=True)
    created_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)


class ComplianceResult(UUIDPk, Timestamps, Base):
    """One row per requirement item (a row of the deck's compliance matrix)."""

    __tablename__ = "compliance_results"
    run_id: Mapped[str] = mapped_column(ForeignKey("compliance_runs.id"), index=True)
    item_key: Mapped[str] = mapped_column(String(64))
    title: Mapped[str] = mapped_column(String(200))
    order: Mapped[int] = mapped_column(Integer, default=0)
    system_classification: Mapped[str] = mapped_column(String(16))
    effective_classification: Mapped[str] = mapped_column(String(16))
    required_display: Mapped[str] = mapped_column(Text, default="")
    offered_display: Mapped[str] = mapped_column(Text, default="")
    explanation: Mapped[str] = mapped_column(Text, default="")
    rule_text: Mapped[str] = mapped_column(Text, default="")
    evidence: Mapped[list] = mapped_column(JSON, default=list)
    method: Mapped[str] = mapped_column(String(32))
    review_state: Mapped[str] = mapped_column(
        String(16), default="unreviewed"
    )  # |confirmed|overridden
    reviewed_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    proposed_severity: Mapped[str | None] = mapped_column(String(16), nullable=True)


class ComplianceCheck(UUIDPk, Base):
    __tablename__ = "compliance_checks"
    result_id: Mapped[str] = mapped_column(ForeignKey("compliance_results.id"), index=True)
    check_id: Mapped[str] = mapped_column(String(32))
    field_key: Mapped[str] = mapped_column(String(64))
    classification: Mapped[str] = mapped_column(String(16))
    required_display: Mapped[str] = mapped_column(Text, default="")
    offered_display: Mapped[str] = mapped_column(Text, default="")
    explanation: Mapped[str] = mapped_column(Text, default="")
    method: Mapped[str] = mapped_column(String(32))
    evidence: Mapped[list] = mapped_column(JSON, default=list)
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)


class ComplianceOverride(UUIDPk, Base):
    __tablename__ = "compliance_overrides"
    result_id: Mapped[str] = mapped_column(ForeignKey("compliance_results.id"), index=True)
    from_classification: Mapped[str] = mapped_column(String(16))
    to_classification: Mapped[str] = mapped_column(String(16))
    reason: Mapped[str] = mapped_column(Text)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)


class ClarificationQuestion(UUIDPk, Timestamps, Base):
    __tablename__ = "clarification_questions"
    run_id: Mapped[str] = mapped_column(ForeignKey("compliance_runs.id"), index=True)
    result_id: Mapped[str] = mapped_column(ForeignKey("compliance_results.id"), index=True)
    item_key: Mapped[str] = mapped_column(String(64))
    template_id: Mapped[str] = mapped_column(String(32))
    text: Mapped[str] = mapped_column(Text)
    needed: Mapped[bool] = mapped_column(Boolean, default=True)
    status: Mapped[str] = mapped_column(String(16), default="draft")  # draft | issued | closed


class DeviationRecord(UUIDPk, Timestamps, Base):
    __tablename__ = "deviation_records"
    run_id: Mapped[str] = mapped_column(ForeignKey("compliance_runs.id"), index=True)
    result_id: Mapped[str] = mapped_column(ForeignKey("compliance_results.id"), index=True)
    vendor_offer_id: Mapped[str] = mapped_column(ForeignKey("vendor_offers.id"), index=True)
    item_key: Mapped[str] = mapped_column(String(64))
    title: Mapped[str] = mapped_column(String(200))
    required_display: Mapped[str] = mapped_column(Text, default="")
    offered_display: Mapped[str] = mapped_column(Text, default="")
    description: Mapped[str] = mapped_column(Text, default="")
    proposed_severity: Mapped[str] = mapped_column(String(16))  # minor | major | critical
    severity: Mapped[str] = mapped_column(String(16))
    severity_confirmed: Mapped[bool] = mapped_column(Boolean, default=False)
    confirmed_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    confirmed_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="open")  # open | withdrawn
    engineer_comment: Mapped[str | None] = mapped_column(Text, nullable=True)


class TbeConfiguration(UUIDPk, Timestamps, Base):
    __tablename__ = "tbe_configurations"
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    # {"technical_compliance": "50", "deviation": "30", "completeness": "20"}
    weights: Mapped[dict] = mapped_column(JSON)
    severity_weights: Mapped[dict] = mapped_column(JSON)  # {"critical": "1.0", ...}
    completeness_credit: Mapped[dict] = mapped_column(
        JSON
    )  # {"compliant": "1", "unclear": "0.5", ...}
    assumption: Mapped[str | None] = mapped_column(String(16), nullable=True)  # DA-010
    created_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)


class TbeEvaluation(UUIDPk, Timestamps, Base):
    __tablename__ = "tbe_evaluations"
    equipment_id: Mapped[str] = mapped_column(ForeignKey("equipment.id"), index=True)
    mds_revision_id: Mapped[str] = mapped_column(ForeignKey("mds_revisions.id"))
    configuration_id: Mapped[str] = mapped_column(ForeignKey("tbe_configurations.id"))
    state: Mapped[str] = mapped_column(String(16), default="draft")  # draft | submitted | approved
    provisional: Mapped[bool] = mapped_column(Boolean, default=True)
    provisional_reasons: Mapped[list] = mapped_column(JSON, default=list)
    engineer_comments: Mapped[str | None] = mapped_column(Text, nullable=True)
    technical_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    submitted_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    submitted_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    approved_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)


class TbeScore(UUIDPk, Timestamps, Base):
    __tablename__ = "tbe_scores"
    evaluation_id: Mapped[str] = mapped_column(ForeignKey("tbe_evaluations.id"), index=True)
    vendor_offer_id: Mapped[str] = mapped_column(ForeignKey("vendor_offers.id"))
    compliance_run_id: Mapped[str] = mapped_column(ForeignKey("compliance_runs.id"))
    technical_compliance: Mapped[Decimal | None] = mapped_column(DecimalText(), nullable=True)
    deviation_score: Mapped[Decimal | None] = mapped_column(DecimalText(), nullable=True)
    completeness: Mapped[Decimal | None] = mapped_column(DecimalText(), nullable=True)
    total: Mapped[Decimal | None] = mapped_column(DecimalText(), nullable=True)
    evaluable: Mapped[bool] = mapped_column(Boolean, default=True)
    breakdown: Mapped[dict] = mapped_column(JSON, default=dict)
    rank: Mapped[int | None] = mapped_column(Integer, nullable=True)


class TbeScoreOverride(UUIDPk, Base):
    __tablename__ = "tbe_score_overrides"
    score_id: Mapped[str] = mapped_column(ForeignKey("tbe_scores.id"), index=True)
    component: Mapped[str] = mapped_column(String(32))
    from_value: Mapped[str | None] = mapped_column(String(32), nullable=True)
    to_value: Mapped[str] = mapped_column(String(32))
    reason: Mapped[str] = mapped_column(Text)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
