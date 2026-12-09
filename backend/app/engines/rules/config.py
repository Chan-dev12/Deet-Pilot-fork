"""Rule configuration models and loader (config/rules/*.yaml, validated on load)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field

ApprovalStatus = Literal["system_check", "demo_assumption", "mentor_approved", "proposed"]
RuleKind = Literal["validation", "derivation"]

_ID_PREFIX: dict[str, str] = {"validation": "VAL-", "derivation": "DRV-"}
_ID_PATTERN = re.compile(r"^(VAL|DRV)-[A-Z0-9]+-[0-9]{3}$")


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class RuleDef(_Strict):
    id: str
    version: int
    name: str
    description: str
    check: str
    params: dict[str, Any] = Field(default_factory=dict)
    severity: Literal["error", "warning", "info"]
    approval_status: ApprovalStatus
    reference: str | None = None
    enabled: bool = True

    @property
    def runnable(self) -> bool:
        """Proposed rules never execute (P9); disabled rules are skipped."""
        return self.enabled and self.approval_status != "proposed"


class RuleSet(_Strict):
    kind: RuleKind
    version: int
    rules: list[RuleDef]


# --- typed params per check type --------------------------------------------------------------


class PositiveParams(_Strict):
    fields: list[str] = Field(min_length=1)


class CompareFieldsParams(_Strict):
    left: list[str] = Field(min_length=1)
    right: list[str] = Field(min_length=1)
    operator: Literal[">=", "<=", ">", "<"]
    require_same_basis: bool = False


class RoundConvertedParams(_Strict):
    field: str
    decimals: int = Field(ge=0)
    rounding: Literal["ROUND_HALF_UP"]
    explanation_decimals: int = Field(default=2, ge=0)


PARAM_MODELS: dict[str, dict[str, type[_Strict]]] = {
    "validation": {"positive": PositiveParams, "compare_fields": CompareFieldsParams},
    "derivation": {"round_converted": RoundConvertedParams},
}


def param_fields(params: _Strict) -> list[str]:
    """Every schema field key a params object refers to (validated against the schema)."""
    if isinstance(params, PositiveParams):
        return list(params.fields)
    if isinstance(params, CompareFieldsParams):
        return [*params.left, *params.right]
    if isinstance(params, RoundConvertedParams):
        return [params.field]
    return []


def parse_params(kind: RuleKind, rule: RuleDef) -> _Strict:
    model = PARAM_MODELS[kind][rule.check]
    return model.model_validate(rule.params)


def load_rule_set(config_dir: Path, kind: RuleKind) -> RuleSet:
    path = Path(config_dir) / "rules" / f"{kind}.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    rule_set = RuleSet.model_validate(data)
    if rule_set.kind != kind:
        raise ValueError(f"{path.name}: kind is {rule_set.kind!r}, expected {kind!r}")
    seen: set[str] = set()
    for rule in rule_set.rules:
        if not _ID_PATTERN.match(rule.id) or not rule.id.startswith(_ID_PREFIX[kind]):
            raise ValueError(f"{path.name}: invalid rule id {rule.id!r} for {kind} rules")
        if rule.id in seen:
            raise ValueError(f"{path.name}: duplicate rule id {rule.id}")
        seen.add(rule.id)
        if rule.check not in PARAM_MODELS[kind]:
            raise ValueError(f"{rule.id}: unknown check type {rule.check!r}")
        parse_params(kind, rule)  # raises pydantic.ValidationError on bad params
    return rule_set
