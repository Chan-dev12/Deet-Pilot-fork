"""Field schema model + loader (pure; reads YAML from a given path)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field

ValueType = Literal["quantity", "text", "designation", "expression", "integer"]
Party = Literal["purchaser", "vendor", "both"]
PressureBasis = Literal["gauge", "absolute", "differential"]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class GroupDef(_Strict):
    key: str
    name: str
    order: int


class DesignationDef(_Strict):
    pattern: str  # regex with one capture group
    format: str  # e.g. "Plan {0}"
    upper: bool = True


class ExpressionDef(_Strict):
    pattern: str  # regex capturing the multiplier
    reference_field: str
    format: str  # e.g. "{0} × MAWP"


class FieldDef(_Strict):
    key: str
    name: str
    group: str
    value_type: ValueType
    unit_set: str | None = None
    pressure_basis: PressureBasis | None = None
    precision: int | None = None
    required: bool = False
    party: Party = "both"
    labels: list[str] = Field(default_factory=list)
    designation: DesignationDef | None = None
    expression: ExpressionDef | None = None

    @property
    def in_mds(self) -> bool:
        return self.party in ("purchaser", "both")


class FieldSchema(_Strict):
    schema_key: str
    version: str
    label: str
    groups: list[GroupDef]
    fields: list[FieldDef]

    def field(self, key: str) -> FieldDef:
        for f in self.fields:
            if f.key == key:
                return f
        raise KeyError(key)

    def by_key(self) -> dict[str, FieldDef]:
        return {f.key: f for f in self.fields}

    def mds_fields(self) -> list[FieldDef]:
        order = {g.key: g.order for g in self.groups}
        return sorted(
            (f for f in self.fields if f.in_mds),
            key=lambda f: (order[f.group], self.fields.index(f)),
        )


def load_field_schema(path: Path) -> FieldSchema:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    schema = FieldSchema.model_validate(data)
    groups = {g.key for g in schema.groups}
    keys: set[str] = set()
    for f in schema.fields:
        if f.group not in groups:
            raise ValueError(f"field {f.key}: unknown group {f.group}")
        if f.key in keys:
            raise ValueError(f"duplicate field key {f.key}")
        keys.add(f.key)
        if f.value_type == "quantity" and not f.unit_set:
            raise ValueError(f"field {f.key}: quantity needs unit_set")
        if f.value_type == "designation" and not f.designation:
            raise ValueError(f"field {f.key}: designation needs designation block")
        if f.value_type == "expression" and not f.expression:
            raise ValueError(f"field {f.key}: expression needs expression block")
    return schema


@lru_cache
def default_field_schema(config_dir: str) -> FieldSchema:
    return load_field_schema(Path(config_dir) / "field_schema" / "centrifugal_pump.v1.yaml")
