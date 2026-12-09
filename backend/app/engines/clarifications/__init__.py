"""Template-only clarification questions (no LLM rephrasing). Owner: build agent A2."""
from __future__ import annotations

from pathlib import Path

from app.engines.clarifications.templates import load_templates, render
from app.engines.types import ClarificationText, FieldValue, ItemOutcome


def generate(
    item: ItemOutcome, requirements: dict[str, FieldValue], config_dir: Path
) -> ClarificationText:
    """Compliant -> needed=False, text 'No clarification needed.'; otherwise the configured template
    for (item, classification) filled with approved-precision display values."""
    return render(item, requirements, load_templates(config_dir))
