"""Deterministic response scoring and bounded, unsigned weight planning."""

from __future__ import annotations

import hashlib
import json
from decimal import Decimal, InvalidOperation, ROUND_DOWN, localcontext
from typing import Any

from fettle.core.contracts import ContractError, canonical_json

EVALUATION_POLICY = "exact-json-match-v1"
WEIGHT_POLICY = "bounded-proportional-v1"
WEIGHT_SCALE = Decimal("0.000000000000000001")
MAX_JSON_BYTES = 65_536
MAX_SCORE_ENTRIES = 4096


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ContractError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def parse_json(payload: str | bytes) -> Any:
    raw = payload.encode("utf-8") if isinstance(payload, str) else payload
    if not isinstance(raw, bytes) or len(raw) > MAX_JSON_BYTES:
        raise ContractError(f"JSON input must be at most {MAX_JSON_BYTES} bytes")
    try:
        return json.loads(
            raw,
            parse_float=Decimal,
            parse_constant=lambda value: (_ for _ in ()).throw(ContractError(f"invalid JSON number: {value}")),
            object_pairs_hook=_unique_object,
        )
    except (json.JSONDecodeError, UnicodeError, InvalidOperation) as exc:
        raise ContractError(f"invalid JSON input: {exc}") from exc


def _decimal_text(value: Decimal) -> str:
    if value.is_zero():
        return "0"
    with localcontext() as context:
        context.prec = max(50, len(value.as_tuple().digits) + 4)
        return format(value.normalize(context), "f")


def _typed_json(value: Any) -> Any:
    if value is None:
        return ["null"]
    if isinstance(value, bool):
        return ["boolean", value]
    if isinstance(value, str):
        return ["string", value]
    if isinstance(value, int):
        return ["number", str(value)]
    if isinstance(value, Decimal):
        if not value.is_finite() or value.adjusted() < -1000 or value.adjusted() > 1000:
            raise ContractError("JSON number is outside supported bounds")
        return ["number", _decimal_text(value)]
    if isinstance(value, list):
        return ["array", [_typed_json(child) for child in value]]
    if isinstance(value, dict) and all(isinstance(key, str) for key in value):
        return ["object", [[key, _typed_json(value[key])] for key in sorted(value)]]
    raise ContractError("evaluation accepts only JSON values")


def _json_equal(left: Any, right: Any) -> bool:
    numeric = (int, Decimal)
    left_number = isinstance(left, numeric) and not isinstance(left, bool)
    right_number = isinstance(right, numeric) and not isinstance(right, bool)
    if left_number or right_number:
        return left_number and right_number and Decimal(left) == Decimal(right)
    if type(left) is not type(right):
        return False
    if isinstance(left, dict):
        return left.keys() == right.keys() and all(_json_equal(left[key], right[key]) for key in left)
    if isinstance(left, list):
        return len(left) == len(right) and all(_json_equal(a, b) for a, b in zip(left, right, strict=True))
    return left == right


def evaluate_exact_json(expected: Any, actual: Any) -> dict[str, Any]:
    """Compare two parsed JSON values, returning digests and an exact 0/1 score."""
    expected_bytes = canonical_json(_typed_json(expected))
    actual_bytes = canonical_json(_typed_json(actual))
    matched = _json_equal(expected, actual)
    return {
        "policy": EVALUATION_POLICY,
        "score": "1" if matched else "0",
        "matched": matched,
        "expected_digest": "sha256:" + hashlib.sha256(expected_bytes).hexdigest(),
        "actual_digest": "sha256:" + hashlib.sha256(actual_bytes).hexdigest(),
    }


def _as_decimal(value: object, field: str) -> Decimal:
    if isinstance(value, bool) or isinstance(value, float):
        raise ContractError(f"{field} must be an exact JSON number or decimal string")
    try:
        result = value if isinstance(value, Decimal) else Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ContractError(f"{field} must be an exact JSON number or decimal string") from exc
    if not result.is_finite() or result.adjusted() < -1000 or result.adjusted() > 1000:
        raise ContractError(f"{field} is outside supported decimal bounds")
    return result


def plan_bounded_weights(scores: object, *, max_weight: object) -> dict[str, Any]:
    """Produce a normalized bounded plan; it never submits a chain operation."""
    if not isinstance(scores, dict) or not 1 <= len(scores) <= MAX_SCORE_ENTRIES:
        raise ContractError(f"scores must be an object containing 1 to {MAX_SCORE_ENTRIES} UIDs")
    cap = _as_decimal(max_weight, "max_weight")
    if not Decimal(0) < cap <= Decimal(1):
        raise ContractError("max_weight must be greater than 0 and at most 1")

    normalized_scores: dict[int, Decimal] = {}
    for raw_uid, raw_score in scores.items():
        if not isinstance(raw_uid, str) or not raw_uid.isascii() or not raw_uid.isdecimal():
            raise ContractError("UID keys must be canonical non-negative decimal strings")
        uid = int(raw_uid)
        if str(uid) != raw_uid or uid > 65535 or uid in normalized_scores:
            raise ContractError(f"invalid or duplicate UID: {raw_uid}")
        score = _as_decimal(raw_score, f"score for UID {uid}")
        if not Decimal(0) <= score <= Decimal(1):
            raise ContractError(f"score for UID {uid} must be between 0 and 1")
        normalized_scores[uid] = score

    active = [uid for uid in sorted(normalized_scores) if normalized_scores[uid] > 0]
    if not active:
        raise ContractError("no positive evaluation scores are available for weight planning")
    if cap * len(active) < Decimal(1):
        raise ContractError("max_weight is too small to normalize across the positive-score UIDs")

    with localcontext() as context:
        context.prec = max(60, max(len(score.as_tuple().digits) for score in normalized_scores.values()) + 40)
        remaining = Decimal(1)
        raw_weights = {uid: Decimal(0) for uid in normalized_scores}
        pending = active.copy()
        while pending:
            total_score = sum((normalized_scores[uid] for uid in pending), Decimal(0))
            proposals = {uid: remaining * normalized_scores[uid] / total_score for uid in pending}
            saturated = [uid for uid in pending if proposals[uid] > cap]
            if not saturated:
                raw_weights.update(proposals)
                break
            for uid in saturated:
                raw_weights[uid] = cap
                remaining -= cap
            pending = [uid for uid in pending if uid not in set(saturated)]
            if remaining < 0:
                raise ContractError("weight cap cannot produce a normalized plan")

        weights = {uid: value.quantize(WEIGHT_SCALE, rounding=ROUND_DOWN) for uid, value in raw_weights.items()}
        residual = Decimal(1) - sum(weights.values(), Decimal(0))
        if residual < 0:
            raise ContractError("weight rounding exceeded the normalized total")
        candidates = sorted(
            active,
            key=lambda uid: (-(cap - weights[uid]), -normalized_scores[uid], uid),
        )
        for uid in candidates:
            available = max(Decimal(0), cap - weights[uid])
            adjustment = min(residual, available)
            weights[uid] += adjustment
            residual -= adjustment
            if residual == 0:
                break
        if residual != 0:
            raise ContractError("weight rounding could not satisfy both the cap and normalized total")

    rows = [
        {
            "uid": uid,
            "score": _decimal_text(normalized_scores[uid]),
            "weight": format(weights[uid], ".18f"),
        }
        for uid in sorted(normalized_scores)
    ]
    return {
        "policy": WEIGHT_POLICY,
        "max_weight": _decimal_text(cap),
        "sum": "1.000000000000000000",
        "weights": rows,
        "network_scope": "not-selected",
        "dispatch": "not-submitted",
    }


def evaluate_and_plan(expected: Any, actual: Any, *, uid: int | str, max_weight: object) -> dict[str, Any]:
    evaluation = evaluate_exact_json(expected, actual)
    plan = plan_bounded_weights({str(uid): evaluation["score"]}, max_weight=max_weight)
    return {"evaluation": evaluation, "weight_plan": plan}
