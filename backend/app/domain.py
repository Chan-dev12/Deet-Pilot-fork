"""Access to domain configuration (field schema, YAML configs) and project unit policy."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import yaml

from app.engines.schema import FieldSchema, default_field_schema
from app.engines.types import UnitPolicy
from app.models import Project
from app.settings import get_settings

EXTRACTION_METHOD_LABELS = {
    "excel_cell": "Excel cell",
    "pdf_table_cell": "PDF table cell",
    "pdf_text_line": "PDF text line",
    "llm_structured": "Local AI (model)",
    "pattern_fallback": "Rule-based extraction (no AI)",
    "rule_derivation": "Rule derivation",
    "manual_entry": "Manual entry",
}

CLASS_LABELS = {
    "compliant": "Compliant",
    "deviating": "Deviating",
    "unclear": "Unclear",
    "missing": "Missing",
}

DEMO_ASSUMPTIONS_FILE = "demo_assumptions.yaml"


def config_dir() -> Path:
    return Path(get_settings().config_dir)


def schema() -> FieldSchema:
    return default_field_schema(str(config_dir()))


def unit_policy(project: Project | None) -> UnitPolicy:
    hp = (project.settings or {}).get("hp_means") if project else None
    return UnitPolicy(hp_means=hp) if hp else UnitPolicy()


def method_label(method: str | None, model: str | None = None) -> str | None:
    if method is None:
        return None
    if method == "llm_structured" and model:
        return f"Local AI ({model})"
    return EXTRACTION_METHOD_LABELS.get(method, method)


@lru_cache
def _yaml(rel: str) -> dict | list:
    path = config_dir() / rel
    if not path.exists():
        return {}
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def load_yaml(rel: str) -> dict | list:
    return _yaml(rel)


def demo_assumptions() -> list[dict]:
    data = _yaml(DEMO_ASSUMPTIONS_FILE)
    return list(data.get("assumptions", [])) if isinstance(data, dict) else []


def field_demo_assumptions(field_key: str) -> list[str]:
    """DA codes that apply to a field (from config/demo_assumptions.yaml `fields`)."""
    codes = []
    for da in demo_assumptions():
        if field_key in (da.get("fields") or []):
            codes.append(da["code"])
    return codes
