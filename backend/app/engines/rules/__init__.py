"""Validation and derivation rules from config/rules/*.yaml. Owner: build agent A2."""
from __future__ import annotations

from pathlib import Path

from app.engines.rules.derivation import run_derivation_rules
from app.engines.rules.validation import run_validation_rules
from app.engines.schema import FieldSchema
from app.engines.types import DerivationProposal, FieldValue, RuleResult


def run_validation(
    values: dict[str, FieldValue], schema: FieldSchema, config_dir: Path
) -> list[RuleResult]:
    """Run enabled, non-proposed validation rules (VAL-*). Missing inputs -> not_evaluable."""
    return run_validation_rules(values, schema, config_dir)


def propose_derivations(
    values: dict[str, FieldValue], schema: FieldSchema, config_dir: Path
) -> list[DerivationProposal]:
    """Run enabled derivation rules (DRV-*). Proposals only; the engineer accepts or rejects."""
    return run_derivation_rules(values, schema, config_dir)
