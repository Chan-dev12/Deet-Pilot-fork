"""TBE configuration loading, validation and scoring (D16, DA-010). Decimal only."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

import yaml

from app.engines.formatting import plain, round_half_up
from app.engines.types import TbeConfig, TbeItemInput, TbeScoreResult

SEVERITIES = ("minor", "major", "critical")
CLASSES = ("compliant", "deviating", "unclear", "missing")
HUNDRED = Decimal(100)


def _dec(value: Any, where: str) -> Decimal:
    if isinstance(value, bool) or value is None:
        raise ValueError(f"{where}: expected a number, got {value!r}")
    try:
        # str() keeps YAML ints/strings exact; floats go through their shortest repr.
        return Decimal(str(value))
    except InvalidOperation as exc:
        raise ValueError(f"{where}: not a number: {value!r}") from exc


def _dec_map(data: dict[str, Any], where: str) -> dict[str, Decimal]:
    return {key: _dec(val, f"{where}.{key}") for key, val in data.items()}


def load_config_file(path: Path) -> TbeConfig:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    weights = _dec_map(data["weights"], "weights")
    expected = {"technical_compliance", "deviation", "completeness"}
    if set(weights) != expected:
        raise ValueError(f"weights must have exactly the keys {sorted(expected)}")
    config = TbeConfig(
        weight_technical_compliance=weights["technical_compliance"],
        weight_deviation=weights["deviation"],
        weight_completeness=weights["completeness"],
        severity_weights=_dec_map(data["severity_weights"], "severity_weights"),
        completeness_credit=_dec_map(data["completeness_credit"], "completeness_credit"),
    )
    errors = validate(config)
    if errors:
        raise ValueError(f"{Path(path).name}: " + "; ".join(errors))
    return config


def validate(config: TbeConfig) -> list[str]:
    errors: list[str] = []
    weights = {
        "technical_compliance": config.weight_technical_compliance,
        "deviation": config.weight_deviation,
        "completeness": config.weight_completeness,
    }
    for name, value in weights.items():
        if value < 0 or value > HUNDRED:
            errors.append(f"Weight {name} must be between 0 and 100 (got {plain(value)}).")
    total = sum(weights.values(), Decimal(0))
    if total != HUNDRED:
        errors.append(f"Weights must sum to 100 (got {plain(total)}).")
    if set(config.severity_weights) != set(SEVERITIES):
        errors.append(f"Severity weights must have exactly the keys {', '.join(SEVERITIES)}.")
    for name, value in config.severity_weights.items():
        if value < 0 or value > 1:
            errors.append(f"Severity weight {name} must be between 0 and 1 (got {plain(value)}).")
    if set(config.completeness_credit) != set(CLASSES):
        errors.append(f"Completeness credits must have exactly the keys {', '.join(CLASSES)}.")
    for name, value in config.completeness_credit.items():
        if value < 0 or value > 1:
            errors.append(
                f"Completeness credit {name} must be between 0 and 1 (got {plain(value)})."
            )
    return errors


def _not_evaluable(reasons: list[str]) -> TbeScoreResult:
    return TbeScoreResult(
        evaluable=False,
        technical_compliance=None,
        deviation_score=None,
        completeness=None,
        total=None,
        explanation=reasons,
    )


def _term(weight: Decimal, value: Decimal) -> str:
    return plain(value) if weight == 1 else f"{plain(weight)}×{plain(value)}"


def _q(value: Decimal) -> Decimal:
    return round_half_up(value, 2)


def _total_line(
    weights: tuple[Decimal, Decimal, Decimal],
    components: tuple[Decimal, Decimal, Decimal],
    total: Decimal,
) -> str:
    """The TOTAL line, printed so that its own arithmetic gives the stored (rounded) total.

    TOTAL is computed from the unrounded TC, DS and CO. When every component is exact at 2 dp
    they are printed at 2 dp; otherwise the inexact ones are printed with as many decimals as
    needed for the printed arithmetic to round to the same total, and the line says so.
    """

    def line(shown: list[Decimal], note: str) -> str:
        terms = " + ".join(f"{plain(w)} × {v}" for w, v in zip(weights, shown, strict=True))
        return f"TOTAL = ({terms})/100 = {total}{note}"

    if all(_q(c) == c for c in components):
        return line([_q(c) for c in components], "")
    for digits in range(4, 25):
        shown = [_q(c) if _q(c) == c else round_half_up(c, digits) for c in components]
        printed = sum((w * v for w, v in zip(weights, shown, strict=True)), Decimal(0))
        if _q(printed / HUNDRED) == total:
            break
    return line(shown, f" [TC, DS, CO enter the total unrounded; shown to {digits} dp]")


def compute(items: list[TbeItemInput], config: TbeConfig) -> TbeScoreResult:
    errors = validate(config)
    if errors:
        return _not_evaluable(["Configuration invalid: " + " ".join(errors)])
    big_w = sum((item.importance for item in items), Decimal(0))
    if big_w <= 0:
        return _not_evaluable(["No scored items (W = 0): the score is not evaluable."])
    unsevered = [i.item_key for i in items if i.classification == "deviating" and not i.severity]
    if unsevered:
        return _not_evaluable(
            [f"Deviating items without a severity: {', '.join(unsevered)}; not evaluable."]
        )

    compliant = [i for i in items if i.classification == "compliant"]
    deviating = [i for i in items if i.classification == "deviating"]
    tc_num = sum((i.importance for i in compliant), Decimal(0))
    tc = HUNDRED * tc_num / big_w

    dev_terms = [(i.importance, config.severity_weights[str(i.severity)]) for i in deviating]
    dev_sum = sum((w * s for w, s in dev_terms), Decimal(0))
    ds = HUNDRED * (1 - dev_sum / big_w)

    co_terms = [(i.importance, config.completeness_credit[i.classification]) for i in items]
    co = HUNDRED * sum((w * c for w, c in co_terms), Decimal(0)) / big_w

    w_tc, w_ds, w_co = (
        config.weight_technical_compliance,
        config.weight_deviation,
        config.weight_completeness,
    )
    total = (w_tc * tc + w_ds * ds + w_co * co) / HUNDRED

    w_text = plain(big_w)
    dev_text = " + ".join(_term(w, s) for w, s in dev_terms) or "0"
    if len(dev_terms) > 1:
        dev_text = f"({dev_text})"
    co_text = " + ".join(_term(w, c) for w, c in co_terms)
    names_c = ", ".join(i.item_key for i in compliant) or "none"
    names_d = ", ".join(f"{i.item_key} {i.severity}" for i in deviating) or "none"
    explanation = [
        f"W = Σ item importance = {w_text}",
        f"TC = 100 × {plain(tc_num)}/{w_text} = {_q(tc)} [compliant: {names_c}]",
        f"DS = 100 × (1 − {dev_text}/{w_text}) = {_q(ds)} [deviating: {names_d}]",
        f"CO = 100 × ({co_text})/{w_text} = {_q(co)}",
        _total_line((w_tc, w_ds, w_co), (tc, ds, co), _q(total)),
    ]
    return TbeScoreResult(
        evaluable=True,
        technical_compliance=_q(tc),
        deviation_score=_q(ds),
        completeness=_q(co),
        total=_q(total),
        explanation=explanation,
    )
