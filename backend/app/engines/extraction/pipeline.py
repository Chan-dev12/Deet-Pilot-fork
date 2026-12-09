"""Extraction pipeline for one document.

matcher -> (grounded LLM | pattern fallback) -> detection.
"""

from __future__ import annotations

from pathlib import Path

from app.engines.extraction.config import confidence_config, matching_config
from app.engines.extraction.detection import conflict_groups
from app.engines.extraction.fallback import run_fallback
from app.engines.extraction.grounding import run_llm
from app.engines.extraction.labels import LabelIndex, fields_for_role, normalise_label
from app.engines.extraction.matcher import match_row
from app.engines.extraction.values import build_candidate, is_clean
from app.engines.schema import FieldDef, FieldSchema
from app.engines.types import (
    DocumentContent,
    DocumentRole,
    ExtractedCandidate,
    ExtractionResult,
    LlmProvider,
    UnitPolicy,
)

NO_AI_NOTE = (
    "Rule-based extraction (no AI): pattern fallback used for fields the matcher did not find."
)


def _deterministic(
    content: DocumentContent, index: LabelIndex, policy: UnitPolicy, config_dir: Path
) -> tuple[list[ExtractedCandidate], dict[int, set[str]]]:
    """Candidates plus, per row, the normalised labels the matcher already used."""
    confidence = confidence_config(config_dir)
    candidates: list[ExtractedCandidate] = []
    used_labels: dict[int, set[str]] = {}
    for row_index, row in enumerate(content.rows):
        for match in match_row(row, index):
            used_labels.setdefault(row_index, set()).add(
                normalise_label(match.label_text, index.table)[0]
            )
            built = [
                build_candidate(
                    fdef, method=match.method, value_text=match.value_text,
                    unit_text=match.unit_text, unit_hint=match.unit_hint, quote=match.quote,
                    label_text=match.label_text, location=match.location, policy=policy,
                    config_dir=config_dir, confidence=confidence,
                )
                for fdef in match.fields
            ]
            if len(built) > 1:
                # a label shared by several fields: keep the fields whose value reads cleanly
                clean = [c for c in built if is_clean(c)]
                built = clean or built
            candidates.extend(built)
    return candidates, used_labels


def extract_document(
    content: DocumentContent,
    schema: FieldSchema,
    role: DocumentRole,
    policy: UnitPolicy,
    provider: LlmProvider | None,
    config_dir: Path,
) -> ExtractionResult:
    fields = fields_for_role(schema, role)
    matching = matching_config(config_dir)
    confidence = confidence_config(config_dir)
    index = LabelIndex.build(fields, config_dir, matching)
    candidates, used_labels = _deterministic(content, index, policy, config_dir)
    notes: list[str] = []
    if content.scanned_pages:
        pages = ", ".join(str(p) for p in content.scanned_pages)
        notes.append(
            f"Pages without a text layer were not read (OCR not available in MVP): {pages}"
        )

    found = {c.field_key for c in candidates}
    missing: list[FieldDef] = [f for f in fields if f.key not in found]
    llm_used = False
    run_pattern = provider is None
    if provider is not None and missing:
        try:
            llm_candidates, llm_notes = run_llm(
                content, missing, provider, policy, config_dir, confidence
            )
            llm_used = True
            candidates.extend(llm_candidates)
            notes.extend(llm_notes)
        except Exception as exc:  # provider down / bad output: fall back, labelled honestly
            notes.append(f"Local AI extraction failed ({type(exc).__name__}); pattern check used.")
            run_pattern = True
    if run_pattern and missing:
        candidates.extend(
            run_fallback(content, missing, policy, config_dir, matching, confidence, used_labels)
        )
        notes.append(NO_AI_NOTE)

    found = {c.field_key for c in candidates}
    missing_required = [f.key for f in fields if f.required and f.key not in found]
    return ExtractionResult(
        candidates=candidates,
        missing_required=missing_required,
        conflicts=conflict_groups(candidates, schema),
        llm_used=llm_used,
        notes=notes,
    )
