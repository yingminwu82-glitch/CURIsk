"""Corporate risk weights: configuration, validation and normalization.

The spec formula is ``Corporate Risk Score = Σ(w_i × s_i)`` where the six
``w_i`` are user-set weights summing to exactly 1. Validation is strict: a
weight set must cover all six dimensions, stay in [0, 1] and sum to 1.
"""
from __future__ import annotations

from app.agents.agent5.services.dimensions import DIMENSION_KEYS, dimension_name

DIMENSION_KEYS: list[str] = list(DIMENSION_KEYS)

_EQUAL = 1 / len(DIMENSION_KEYS)
DEFAULT_WEIGHTS: dict[str, float] = {key: _EQUAL for key in DIMENSION_KEYS}

_SUM_TOLERANCE = 1e-6


def validate_weights(weights: dict[str, float]) -> dict[str, float]:
    """Return a normalized copy, or raise ``ValueError`` with a clear reason."""
    if not isinstance(weights, dict):
        raise ValueError("weights must be a mapping of dimension id to weight")

    expected = set(DIMENSION_KEYS)
    given = set(weights.keys())

    missing = expected - given
    if missing:
        names = ", ".join(dimension_name(k) for k in sorted(missing))
        raise ValueError(f"weights are missing dimension(s): {names}")

    unknown = given - expected
    if unknown:
        raise ValueError(f"weights contain unknown dimension(s): {sorted(unknown)}")

    for key in DIMENSION_KEYS:
        value = weights[key]
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"weight for {dimension_name(key)} must be a number")
        if not (0 <= float(value) <= 1):
            raise ValueError(f"weight for {dimension_name(key)} is out of range [0, 1]")

    total = sum(float(weights[key]) for key in DIMENSION_KEYS)
    if abs(total - 1.0) > _SUM_TOLERANCE:
        raise ValueError(f"weights must sum to 1, got {total:.6f}")

    return {key: round(float(weights[key]), 12) for key in DIMENSION_KEYS}


def normalize_weights(weights: dict[str, float]) -> dict[str, float]:
    """Lenient normalization: arbitrary non-negative values -> sum to 1.

    A zero total falls back to equal default weights. Unknown keys are dropped.
    Used for frontend previews; the scoring engine itself uses ``validate_weights``.
    """
    cleaned = {
        key: float(value)
        for key, value in weights.items()
        if key in DIMENSION_KEYS and isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0
    }
    total = sum(cleaned.values())
    if total <= 0:
        return dict(DEFAULT_WEIGHTS)
    result = {key: cleaned.get(key, 0.0) / total for key in DIMENSION_KEYS}
    return {key: round(value, 12) for key, value in result.items()}
