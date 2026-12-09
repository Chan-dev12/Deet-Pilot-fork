"""Vendor compliance against the approved MDS. Owner: build agent A2."""
from __future__ import annotations

from pathlib import Path

from app.engines.compliance.evaluate import evaluate, unchecked_fields
from app.engines.schema import FieldSchema
from app.engines.types import (
    DocumentContent,
    ExtractedCandidate,
    FieldValue,
    ItemOutcome,
    LlmProvider,
)


def evaluate_offer(
    requirements: dict[str, FieldValue],
    offer_candidates: list[ExtractedCandidate],
    offer_content: DocumentContent,
    document_name: str,
    schema: FieldSchema,
    config_dir: Path,
    provider: LlmProvider | None,
) -> list[ItemOutcome]:
    """One ItemOutcome per active item in config/compliance/items.yaml, in configured order."""
    return evaluate(
        requirements,
        offer_candidates,
        offer_content,
        document_name,
        schema,
        config_dir,
        provider,
    )


def not_checked_fields(schema: FieldSchema, config_dir: Path) -> list[str]:
    """MDS field keys with no active compliance check.

    Shown as "Not checked: no approved check configured".
    """
    return unchecked_fields(schema, config_dir)
