"""Corporate risk level thresholds (corporate_risk_v1).

Separate from the transaction engine's ``app.services.risk_engine.thresholds``.
No official values are invented here: until the team approves a threshold set,
``classify_risk`` returns ``PENDING_APPROVAL`` and the registry reports the
same status. Approved threshold sets are registered under an explicit version.
"""
from __future__ import annotations

from dataclasses import dataclass

THRESHOLD_STATUS_PENDING_APPROVAL = "PENDING_APPROVAL"
THRESHOLD_STATUS_APPROVED = "APPROVED"


@dataclass(frozen=True)
class RiskLevelThresholds:
    """Boundaries for mapping a 0-100 score to a risk level.

    A score equal to a boundary escalates to the higher band:
    ``[0, low)`` -> Low, ``[low, medium)`` -> Medium, ``[medium, high)`` -> High,
    ``[high, 100]`` -> Critical.
    """

    low: int
    medium: int
    high: int

    def __post_init__(self) -> None:
        if not (0 <= self.low < self.medium < self.high <= 99):
            raise ValueError("thresholds must satisfy 0 <= low < medium < high <= 99")


# version -> approved RiskLevelThresholds. Empty until the team approves values.
_THRESHOLD_REGISTRY: dict[int, RiskLevelThresholds] = {}


def register_approved_thresholds(thresholds: RiskLevelThresholds, version: int | None = None) -> int:
    """Record a team-approved threshold set under a version. Returns the version."""
    if not isinstance(thresholds, RiskLevelThresholds):
        raise ValueError("thresholds must be a RiskLevelThresholds instance")
    target = version if version is not None else (max(_THRESHOLD_REGISTRY) + 1 if _THRESHOLD_REGISTRY else 1)
    _THRESHOLD_REGISTRY[target] = thresholds
    return target


def reset_approved_thresholds() -> None:
    _THRESHOLD_REGISTRY.clear()


def approved_thresholds() -> RiskLevelThresholds | None:
    if not _THRESHOLD_REGISTRY:
        return None
    return _THRESHOLD_REGISTRY[max(_THRESHOLD_REGISTRY)]


def threshold_status() -> str:
    return THRESHOLD_STATUS_APPROVED if _THRESHOLD_REGISTRY else THRESHOLD_STATUS_PENDING_APPROVAL


def classify_risk(score: float) -> str:
    thresholds = approved_thresholds()
    if thresholds is None:
        return THRESHOLD_STATUS_PENDING_APPROVAL
    if score < thresholds.low:
        return "Low Risk"
    if score < thresholds.medium:
        return "Medium Risk"
    if score < thresholds.high:
        return "High Risk"
    return "Critical Risk"
