"""Clarification template configuration and selection (config/clarifications/templates.yaml)."""

from __future__ import annotations

import re
import string
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field

from app.engines.mds.display import value_display
from app.engines.types import ClarificationText, FieldValue, ItemOutcome

ANY_ITEM = "*"
_ID = re.compile(r"^CLR-[A-Z0-9]+(?:-[0-9]{3})?$")


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class TemplateDef(_Strict):
    id: str
    item_key: str
    classification: Literal["deviating", "unclear", "missing"]
    reason: str | None = None
    text: str
    placeholders: dict[str, str] = Field(default_factory=dict)


class TemplatesConfig(_Strict):
    version: int
    compliant_id: str
    compliant_text: str
    templates: list[TemplateDef]

    def lookup(self, item_key: str, classification: str, reason: str | None) -> list[TemplateDef]:
        """Candidate templates, most specific first."""
        order: list[tuple[str, str | None]] = []
        if reason:
            order += [(item_key, reason), (ANY_ITEM, reason)]
        order += [(item_key, None), (ANY_ITEM, None)]
        found: list[TemplateDef] = []
        for key, why in order:
            found += [
                t
                for t in self.templates
                if t.item_key == key and t.classification == classification and t.reason == why
            ]
        return found


def load_templates(config_dir: Path) -> TemplatesConfig:
    path = Path(config_dir) / "clarifications" / "templates.yaml"
    config = TemplatesConfig.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
    ids = [config.compliant_id] + [t.id for t in config.templates]
    for template_id in ids:
        if not _ID.match(template_id):
            raise ValueError(f"templates.yaml: invalid template id {template_id!r}")
    if len(set(ids)) != len(ids):
        raise ValueError("templates.yaml: duplicate template id")
    keys = [(t.item_key, t.classification, t.reason) for t in config.templates]
    if len(set(keys)) != len(keys):
        raise ValueError("templates.yaml: two templates share item_key/classification/reason")
    for t in config.templates:
        names = {n for _, n, _, _ in string.Formatter().parse(t.text) if n}
        if any(not re.fullmatch(r"[a-z_][a-z0-9_]*", n) for n in names):
            raise ValueError(f"{t.id}: placeholders must be plain names")
    return config


def _values(item: ItemOutcome, requirements: dict[str, FieldValue]) -> dict[str, str]:
    """Placeholder values: requirement display at the approved precision, offered display, title,
    and the check details (the check that decided the item first)."""
    required_parts = []
    for check in item.checks:
        req = requirements.get(check.field_key)
        shown = value_display(req) if req is not None else None
        required_parts.append(shown or check.required_display)
    values: dict[str, str] = {}
    deciding = [c for c in item.checks if c.classification == item.classification]
    others = [c for c in item.checks if c.classification != item.classification]
    for check in deciding + others:
        for key, value in check.details.items():
            values.setdefault(key, value)
    values.update(
        required=", ".join(required_parts),
        offered=item.offered_display,
        title=item.title,
        title_lower=item.title.lower(),
    )
    return values


def _reason(item: ItemOutcome) -> str | None:
    for check in item.checks:
        if check.classification == item.classification:
            return check.details.get("reason")
    return None


def render(
    item: ItemOutcome, requirements: dict[str, FieldValue], config: TemplatesConfig
) -> ClarificationText:
    if item.classification == "compliant":
        return ClarificationText(
            item_key=item.item_key,
            template_id=config.compliant_id,
            text=config.compliant_text,
            needed=False,
        )
    values = _values(item, requirements)
    for template in config.lookup(item.item_key, item.classification, _reason(item)):
        mapping = dict(values)
        for name, source in template.placeholders.items():
            if source in values:
                mapping[name] = values[source]
        try:
            text = template.text.format_map(mapping)
        except KeyError:
            continue  # a placeholder has no value here: try the next, more general template
        return ClarificationText(
            item_key=item.item_key, template_id=template.id, text=text, needed=True
        )
    raise ValueError(
        f"No clarification template for item {item.item_key!r} ({item.classification})"
    )
