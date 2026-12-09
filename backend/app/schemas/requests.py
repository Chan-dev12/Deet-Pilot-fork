"""Request bodies (extra fields forbidden)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class _Req(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Login(_Req):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)


class ProjectSettings(_Req):
    hp_means: Literal["mechanical", "electrical", "metric"] | None = None


class ProjectCreate(_Req):
    code: str
    name: str
    client: str | None = None
    description: str | None = None
    settings: ProjectSettings | None = None


class ProjectUpdate(_Req):
    name: str | None = None
    client: str | None = None
    description: str | None = None
    settings: ProjectSettings | None = None


class EquipmentCreate(_Req):
    tag: str
    service: str | None = None


class Reason(_Req):
    reason: str


class ConflictResolve(_Req):
    chosen_extracted_field_id: str
    reason: str


class FieldAction(_Req):
    action: Literal[
        "mark_reviewed",
        "correct",
        "mark_na",
        "accept_derivation",
        "reject_derivation",
        "choose_source",
    ]
    value: str | None = None
    unit: str | None = None
    reason: str | None = None
    extracted_field_id: str | None = None


class Comment(_Req):
    comment: str | None = None


class Approve(_Req):
    content_sha256: str
    comment: str | None = None


class VendorCreate(_Req):
    name: str


class Override(_Req):
    classification: Literal["compliant", "deviating", "unclear", "missing"]
    reason: str


class ClarificationUpdate(_Req):
    status: Literal["draft", "issued", "closed"]


class SeverityConfirm(_Req):
    severity: Literal["minor", "major", "critical"]
    comment: str | None = None


class TbeConfigBody(_Req):
    name: str
    weights: dict[str, str | int | float]
    severity_weights: dict[str, str | int | float]
    completeness_credit: dict[str, str | int | float]


class TbeCreate(_Req):
    configuration_id: str


class TbeText(_Req):
    engineer_comments: str | None = None
    technical_summary: str | None = None


class CommentCreate(_Req):
    entity_type: str
    entity_id: str
    body: str = Field(min_length=1, max_length=4000)
