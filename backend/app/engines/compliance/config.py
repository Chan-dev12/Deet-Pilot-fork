"""Compliance configuration (config/compliance/*.yaml): items, lexicons, material grades."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field

from app.engines.schema import FieldSchema
from app.engines.types import Severity

CheckMethod = Literal[
    "numeric_min", "numeric_equal", "designation_match", "material_match", "expression_ratio"
]
ApprovalStatus = Literal["system_check", "demo_assumption", "mentor_approved", "proposed"]
_CHECK_ID = re.compile(r"^CMP-[A-Z0-9]+-[0-9]{3}$")


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class EvidencePredicate(_Strict):
    subjects: list[str] = Field(min_length=1)
    attributes: list[str] = Field(default_factory=list)  # empty: the subject alone is enough


class CheckDef(_Strict):
    id: str
    field_key: str
    method: CheckMethod
    params: dict[str, Any] = Field(default_factory=dict)
    evidence: EvidencePredicate


class ItemDef(_Strict):
    key: str
    title: str
    order: int
    enabled: bool = True
    approval_status: ApprovalStatus
    references: list[str] = Field(default_factory=list)
    proposed_severity: Severity
    checks: list[CheckDef] = Field(min_length=1)

    @property
    def active(self) -> bool:
        return self.enabled and self.approval_status != "proposed"


class ItemsConfig(_Strict):
    version: int
    items: list[ItemDef]

    def active_items(self) -> list[ItemDef]:
        return sorted((i for i in self.items if i.active), key=lambda i: i.order)


class PhrasesConfig(_Strict):
    version: int
    approval_status: ApprovalStatus
    reference: str | None = None
    hedges: list[str]
    negations: list[str]
    blanket_statements: list[str]


class GradeDef(_Strict):
    canonical: str
    aliases: list[str] = Field(min_length=1)


class MaterialsConfig(_Strict):
    version: int
    approval_status: ApprovalStatus
    reference: str | None = None
    grades: list[GradeDef]
    vague_terms: list[str] = Field(default_factory=list)
    # Regexes (case-sensitive) for text that looks like a material grade. Text matching one of them
    # that is not a listed alias is an unlisted grade, which makes the check UNCLEAR (review R1).
    unlisted_grade_patterns: list[str] = Field(default_factory=list)


@dataclass(frozen=True)
class ComplianceConfig:
    items: ItemsConfig
    phrases: PhrasesConfig
    materials: MaterialsConfig


def _load(path: Path) -> Any:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def load_compliance_config(config_dir: Path) -> ComplianceConfig:
    base = Path(config_dir) / "compliance"
    items = ItemsConfig.model_validate(_load(base / "items.yaml"))
    phrases = PhrasesConfig.model_validate(_load(base / "phrases.yaml"))
    materials = MaterialsConfig.model_validate(_load(base / "materials.yaml"))
    item_keys: set[str] = set()
    check_ids: set[str] = set()
    for item in items.items:
        if item.key in item_keys:
            raise ValueError(f"items.yaml: duplicate item key {item.key}")
        item_keys.add(item.key)
        for check in item.checks:
            if not _CHECK_ID.match(check.id):
                raise ValueError(f"items.yaml: invalid check id {check.id!r}")
            if check.id in check_ids:
                raise ValueError(f"items.yaml: duplicate check id {check.id}")
            check_ids.add(check.id)
    for pattern in materials.unlisted_grade_patterns:
        try:
            re.compile(pattern)
        except re.error as exc:
            raise ValueError(
                f"materials.yaml: invalid unlisted_grade_patterns entry: {exc}"
            ) from exc
    aliases: dict[str, str] = {}
    for grade in materials.grades:
        for alias in grade.aliases:
            folded = " ".join(alias.casefold().split())
            if aliases.setdefault(folded, grade.canonical) != grade.canonical:
                raise ValueError(f"materials.yaml: alias {alias!r} maps to two grades")
    return ComplianceConfig(items=items, phrases=phrases, materials=materials)


def referenced_fields(check: CheckDef, schema: FieldSchema) -> list[str]:
    """The check's field plus every schema field named in its params (e.g. hydrotest_pressure)."""
    keys = schema.by_key()
    found = [check.field_key]
    for value in check.params.values():
        if isinstance(value, str) and value in keys and value not in found:
            found.append(value)
    return found
