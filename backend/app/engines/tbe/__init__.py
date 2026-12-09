"""Configurable TBE scoring (DA-010). Owner: build agent A2."""
from __future__ import annotations

from pathlib import Path

from app.engines.tbe.scoring import compute, load_config_file, validate
from app.engines.types import TbeConfig, TbeItemInput, TbeScoreResult


def load_default_config(config_dir: Path) -> TbeConfig:
    return load_config_file(Path(config_dir) / "tbe" / "default.yaml")


def validate_config(config: TbeConfig) -> list[str]:
    """Errors (weights must sum to 100, non-negative, severity weights in [0,1],
    credits in [0,1])."""
    return validate(config)


def score(items: list[TbeItemInput], config: TbeConfig) -> TbeScoreResult:
    """TC = 100·Σw[C]/W; DS = 100·(1 − Σ_dev w·sev/W); CO = 100·Σw·credit/W;
    TOTAL = (wTC·TC + wDS·DS + wCO·CO)/100; W = Σ importance; W = 0 -> not evaluable.
    Results quantized to 2 dp ROUND_HALF_UP."""
    return compute(items, config)
