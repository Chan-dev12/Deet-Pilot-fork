"""Field extraction: deterministic matcher, grounded LLM, no-AI pattern fallback, confidence,
conflict / missing detection. Owner: build agent A1."""
from __future__ import annotations

from pathlib import Path

from app.engines.extraction.detection import conflict_groups, values_agree
from app.engines.extraction.pipeline import extract_document
from app.engines.schema import FieldSchema
from app.engines.types import (
    ConflictGroup,
    DocumentContent,
    DocumentRole,
    ExtractedCandidate,
    ExtractionResult,
    LlmProvider,
    UnitPolicy,
)

__all__ = ["detect_conflicts", "extract", "values_agree"]


def extract(
    content: DocumentContent,
    schema: FieldSchema,
    role: DocumentRole,
    policy: UnitPolicy,
    provider: LlmProvider | None,
    config_dir: Path,
) -> ExtractionResult:
    """Extract candidates for the schema fields relevant to ``role``
    (vendor_offer: party vendor|both; otherwise purchaser|both).
    ``conflicts`` covers conflicts *within this document* only."""
    return extract_document(content, schema, role, policy, provider, config_dir)


def detect_conflicts(
    candidates: list[ExtractedCandidate], schema: FieldSchema
) -> list[ConflictGroup]:
    """Across documents: group candidates per field; values agree when their stated-precision
    intervals overlap after normalisation (DA-008); text fields agree when canonical text is equal
    (case/space-insensitive). Never resolves."""
    return conflict_groups(candidates, schema)
