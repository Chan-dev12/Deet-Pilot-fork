"""Extraction configuration: confidence factors (DA-006) and generic matching settings."""

from __future__ import annotations

from decimal import Decimal
from functools import lru_cache
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ConfidenceConfig(_Strict):
    version: str
    assumption: str | None = None
    low_confidence_threshold: Decimal
    method_base: dict[str, Decimal]
    unit_status: dict[str, Decimal]
    value_not_recognised: Decimal
    multiple_values: Decimal


class MatchingConfig(_Strict):
    version: str
    label_value_separators: list[str] = Field(default_factory=lambda: [":"])
    split_on_multiple_spaces: bool = True
    fallback_connectors: list[str] = Field(default_factory=list)
    fallback_explicit_separators: list[str] = Field(default_factory=lambda: [":", "="])


def _load(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


@lru_cache(maxsize=8)
def _confidence(config_dir: str) -> ConfidenceConfig:
    return ConfidenceConfig.model_validate(
        _load(Path(config_dir) / "extraction" / "confidence.yaml")
    )


@lru_cache(maxsize=8)
def _matching(config_dir: str) -> MatchingConfig:
    return MatchingConfig.model_validate(_load(Path(config_dir) / "extraction" / "matching.yaml"))


def confidence_config(config_dir: Path) -> ConfidenceConfig:
    return _confidence(str(Path(config_dir).resolve()))


def matching_config(config_dir: Path) -> MatchingConfig:
    return _matching(str(Path(config_dir).resolve()))
