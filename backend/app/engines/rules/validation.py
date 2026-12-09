"""Generic validation checks (VAL-*): ``positive`` and ``compare_fields``. No per-field logic."""

from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal
from pathlib import Path

from app.engines.mds.display import value_display
from app.engines.rules.config import (
    CompareFieldsParams,
    PositiveParams,
    RuleDef,
    load_rule_set,
    param_fields,
    parse_params,
)
from app.engines.schema import FieldSchema
from app.engines.types import FieldValue, RuleResult

_OPS: dict[str, tuple[Callable[[Decimal, Decimal], bool], str, str]] = {
    # operator: (test, symbol, words)
    ">=": (lambda a, b: a >= b, "≥", "at least"),
    "<=": (lambda a, b: a <= b, "≤", "at most"),
    ">": (lambda a, b: a > b, ">", "above"),
    "<": (lambda a, b: a < b, "<", "below"),
}


def _result(
    rule: RuleDef,
    outcome: str,
    field_keys: list[str],
    message: str,
    expected: str | None = None,
    actual: str | None = None,
) -> RuleResult:
    return RuleResult(
        rule_id=rule.id,
        rule_version=rule.version,
        severity=rule.severity,
        outcome=outcome,  # type: ignore[arg-type]
        field_keys=field_keys,
        message=message,
        expected=expected,
        actual=actual,
        approval_status=rule.approval_status,
        reference=rule.reference,
    )


def _check_positive(
    rule: RuleDef, params: PositiveParams, values: dict[str, FieldValue], schema: FieldSchema
) -> list[RuleResult]:
    results: list[RuleResult] = []
    for key in params.fields:
        if key not in values:
            continue  # "when present": absent fields are reported by the required-field gate
        field = schema.field(key)
        value = values[key]
        if value.normalised_value is None:
            results.append(
                _result(
                    rule,
                    "not_evaluable",
                    [key],
                    f"Not evaluated: {field.name} has no normalised numeric value.",
                    expected="> 0",
                    actual=value_display(value, field),
                )
            )
            continue
        shown = value_display(value, field) or ""
        if value.normalised_value > 0:
            message = f"{field.name} ({shown}) is greater than zero."
            results.append(_result(rule, "pass", [key], message, "> 0", shown))
        else:
            message = f"{field.name} ({shown}) must be greater than zero."
            results.append(_result(rule, "fail", [key], message, "> 0", shown))
    return results


def _first_present(keys: list[str], values: dict[str, FieldValue]) -> str | None:
    return next((key for key in keys if key in values), None)


def _check_compare(
    rule: RuleDef,
    params: CompareFieldsParams,
    values: dict[str, FieldValue],
    schema: FieldSchema,
) -> list[RuleResult]:
    left_key = _first_present(params.left, values)
    right_key = _first_present(params.right, values)
    involved = [k for k in (left_key, right_key) if k] or [*params.left, *params.right]
    for side_keys, key in ((params.left, left_key), (params.right, right_key)):
        if key is None:
            names = " or ".join(schema.field(k).name for k in side_keys)
            msg = f"Not evaluated: {names} has no value."
            return [_result(rule, "not_evaluable", [*params.left, *params.right], msg)]
    assert left_key is not None and right_key is not None
    left_field, right_field = schema.field(left_key), schema.field(right_key)
    left, right = values[left_key], values[right_key]
    for field, value in ((left_field, left), (right_field, right)):
        if value.normalised_value is None:
            msg = f"Not evaluated: {field.name} has no normalised numeric value."
            return [_result(rule, "not_evaluable", involved, msg)]
    left_shown = value_display(left, left_field) or ""
    right_shown = value_display(right, right_field) or ""
    same_basis = (left.pressure_basis or None) == (right.pressure_basis or None)
    if params.require_same_basis and not same_basis:
        msg = (
            f"Not evaluated: {left_field.name} ({left_shown}) and {right_field.name} "
            f"({right_shown}) use different pressure bases and no atmospheric reference is "
            "configured."
        )
        return [_result(rule, "not_evaluable", involved, msg)]
    if left.normalised_unit != right.normalised_unit:
        msg = (
            f"Not evaluated: {left_field.name} ({left_shown}) and {right_field.name} "
            f"({right_shown}) are not in the same canonical unit."
        )
        return [_result(rule, "not_evaluable", involved, msg)]
    test, symbol, words = _OPS[params.operator]
    assert left.normalised_value is not None and right.normalised_value is not None
    expected = f"{symbol} {right_shown}"
    if test(left.normalised_value, right.normalised_value):
        msg = f"{left_field.name} ({left_shown}) is {words} {right_field.name} ({right_shown})."
        return [_result(rule, "pass", involved, msg, expected, left_shown)]
    msg = f"{left_field.name} ({left_shown}) must be {words} {right_field.name} ({right_shown})."
    return [_result(rule, "fail", involved, msg, expected, left_shown)]


def run_validation_rules(
    values: dict[str, FieldValue], schema: FieldSchema, config_dir: Path
) -> list[RuleResult]:
    rule_set = load_rule_set(config_dir, "validation")
    known = schema.by_key()
    results: list[RuleResult] = []
    for rule in rule_set.rules:
        params = parse_params("validation", rule)
        unknown = [key for key in param_fields(params) if key not in known]
        if unknown:
            raise ValueError(f"{rule.id}: unknown field keys {unknown}")
        if not rule.runnable:
            continue
        if isinstance(params, PositiveParams):
            results.extend(_check_positive(rule, params, values, schema))
        elif isinstance(params, CompareFieldsParams):
            results.extend(_check_compare(rule, params, values, schema))
    return results
