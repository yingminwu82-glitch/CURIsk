"""Agent 6 — Module 04 Alert Clustering Engine (A6-03).

Deterministic, rule-driven alert clustering with persistent cluster membership, explainability,
lifecycle management and a relationship graph.  Concepts are independently adapted from the
DFIR-IRIS cluster-rule research (``ClusterRule`` / ``_rule_matches_alert`` / ``_group_by_value`` /
``_dedupe_key`` / ``_apply_create_cluster`` / ``evaluate_rules_for_alert`` / ``rule_dry_run`` /
``backfill_rule`` / ``AlertCluster`` / ``alert_cluster_open_matching`` /
``alert_cluster_open_for_rule_alert`` / ``alert_cluster_correlation_graph``) documented in
``docs/agent6/open_source_research``.  No IRIS code is copied or imported and no external
dependency is added.

Design rules:
- grouping is driven only by whitelisted, validated fields actually present on Agent 6 alerts;
- the time bucket is derived from the alert's own UTC ``created_at`` (epoch-aligned fixed UTC
  windows) so cluster identity is deterministic and independent of when evaluation runs;
- an alert can belong to at most one cluster per cluster rule (database unique constraint);
- clustering never deletes alerts, never changes alert lifecycle status and never modifies Agent 5;
- clusters are enterprise-scoped (``entity_id``); no cross-enterprise cluster can be formed or read;
- membership is append-only and explainable (rule, group values, time window, why joined);
- escalated/closed clusters are frozen: later alerts form a follow-on cluster instead of mutating
  historical cluster membership or investigation scope.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import date, datetime, time, timedelta, timezone
from typing import Any

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.agents.agent6.models import (
    A6Alert,
    A6AlertCluster,
    A6AlertClusterEscalation,
    A6AlertClusterEscalationAttempt,
    A6AlertClusterMembership,
    A6AlertClusterRule,
    A6InvestigationCase,
)
from app.agents.agent6.services import alerts as alerts_mod
from app.agents.agent6.services import cases as cases_mod
from app.agents.agent6.services import core
from app.agents.agent6.services import similarity as similarity_mod

# ---------------------------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------------------------
CLUSTER_STATUSES = ["OPEN", "ACTIVE", "ESCALATED", "CLOSED"]
OPEN_CLUSTER_STATUSES = ["OPEN", "ACTIVE"]
CLOSED_CLUSTER_STATUSES = ["CLOSED"]
FROZEN_CLUSTER_STATUSES = ["ESCALATED", "CLOSED"]

CLUSTER_RULE_ID_RE = r"^[a-z0-9][a-z0-9_-]{2,79}$"

# Whitelisted group_by fields (all backed by actual A6Alert fields). `entity_id` is always part of
# enterprise isolation but cannot be the only grouping field (a shared enterprise alone is not a
# clustering justification).
GROUP_BY_FIELDS = [
    "event_id",
    "evidence_id",
    "facility_id",
    "impact_id",
    "assessment_snapshot_id",
    "trigger_rule_id",
    "trigger_rule_type",
    "severity",
    "priority",
    "impact_level",
    "risk_dimension",
]
GROUP_BY_FIELD_LABELS = {
    "event_id": "Linked event ID",
    "evidence_id": "Linked evidence ID",
    "facility_id": "Linked facility ID",
    "impact_id": "Impact assessment ID",
    "assessment_snapshot_id": "Assessment snapshot ID",
    "trigger_rule_id": "Alert trigger rule ID",
    "trigger_rule_type": "Alert trigger rule type",
    "severity": "Severity",
    "priority": "Priority",
    "impact_level": "Impact level",
    "risk_dimension": "Risk dimension",
}
# Reference-backed group fields validated against existing records (read-only; same enterprise).
REFERENCE_FIELD_TO_KEY = {
    "event_id": "event_ids",
    "evidence_id": "evidence_ids",
    "facility_id": "facility_ids",
    "impact_id": "impact_ids",
    "assessment_snapshot_id": "assessment_snapshot_ids",
    "trigger_rule_id": "trigger_rule_ids",
}
MATCH_CRITERIA_KEYS = {"severities", "priorities", "impact_levels", "statuses", "trigger_rule_ids"}
MATCH_CRITERIA_ALLOWED = {
    "severities": alerts_mod.SEVERITIES,
    "priorities": alerts_mod.PRIORITIES,
    "impact_levels": ["LOW", "MEDIUM", "HIGH", "CRITICAL", "UNKNOWN"],
    "statuses": alerts_mod.STATUSES,
}
MIN_TIME_WINDOW_HOURS = 1
MAX_TIME_WINDOW_HOURS = 720  # 30 days
DEFAULT_TIME_WINDOW_HOURS = 24
MAX_LIST_LIMIT = 200
DEFAULT_LIST_LIMIT = 50

DEFAULT_CLUSTER_RULES = [
    {
        "rule_id": "a6-crule-shared-event",
        "name": "Shared risk event clustering",
        "description": "Cluster alerts that reference the same linked risk event(s) within the time window.",
        "enabled": True,
        "priority": 10,
        "group_by": ["event_id"],
        "match_criteria": {},
        "severity_filter": [],
        "time_window_hours": 168,
    },
    {
        "rule_id": "a6-crule-shared-evidence",
        "name": "Shared evidence clustering",
        "description": "Cluster alerts that reference the same linked evidence record(s) within the time window.",
        "enabled": True,
        "priority": 20,
        "group_by": ["evidence_id"],
        "match_criteria": {},
        "severity_filter": [],
        "time_window_hours": 168,
    },
    {
        "rule_id": "a6-crule-shared-facility",
        "name": "Shared facility clustering",
        "description": "Cluster alerts that concern the same linked banking facility within the time window.",
        "enabled": True,
        "priority": 30,
        "group_by": ["facility_id"],
        "match_criteria": {},
        "severity_filter": [],
        "time_window_hours": 168,
    },
]

SEVERITY_RANK = {"CRITICAL": 4, "HIGH": 3, "MEDIUM": 2, "LOW": 1, "UNKNOWN": 0}
PRIORITY_ORDER = ["P1", "P2", "P3", "P4"]


def _aware(dt: datetime | None) -> datetime | None:
    return alerts_mod.aware(dt)


def _iso(dt: datetime | None) -> str | None:
    return core.iso(dt)


def _now() -> datetime:
    return core.now_utc()


# ---------------------------------------------------------------------------------------------
# Rule validation, serialization and CRUD
# ---------------------------------------------------------------------------------------------
def _str_list(value: Any, name: str, *, allowed: list[str] | None = None, allow_empty: bool = True,
              max_items: int = 50, max_len: int = 120) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, (list, tuple)):
        raise ValueError(f"{name} must be a list of strings")
    out: list[str] = []
    seen: set[str] = set()
    for item in value:
        if not isinstance(item, str):
            raise ValueError(f"{name} must contain only strings")
        s = item.strip()
        if not s:
            continue
        if len(s) > max_len:
            raise ValueError(f"{name} entries must be at most {max_len} characters")
        if allowed is not None and s not in allowed:
            raise ValueError(f"{name} entries must be one of {allowed}")
        if s not in seen:
            seen.add(s)
            out.append(s)
    if not allow_empty and not out:
        raise ValueError(f"{name} must contain at least one value")
    if len(out) > max_items:
        raise ValueError(f"{name} must contain at most {max_items} values")
    return out


def validate_group_by(group_by: Any) -> list[str]:
    fields = _str_list(group_by, "group_by", allow_empty=False, max_items=6, max_len=64)
    for field in fields:
        if field not in GROUP_BY_FIELDS:
            raise ValueError(f"unsupported group_by field: {field!r}; allowed fields are {GROUP_BY_FIELDS}")
    if len(fields) != len(set(fields)):
        raise ValueError("group_by fields must be unique")
    # Enterprise is the isolation boundary, never a sufficient grouping criterion on its own.
    if not any(f != "entity_id" for f in fields):
        raise ValueError("group_by must include at least one alert attribute besides the enterprise; grouping by entity alone is not allowed")
    # Field order has no effect on which alerts group together; normalise it so equal configurations
    # always produce the same fingerprint, dedupe key and stored representation.
    return sorted(fields)


def validate_match_criteria(criteria: Any) -> dict:
    if criteria is None:
        return {}
    if not isinstance(criteria, dict):
        raise ValueError("match_criteria must be an object")
    unknown = sorted(set(criteria.keys()) - MATCH_CRITERIA_KEYS)
    if unknown:
        raise ValueError(f"unsupported match_criteria keys: {unknown}; allowed keys are {sorted(MATCH_CRITERIA_KEYS)}")
    out: dict[str, list[str]] = {}
    for key, value in criteria.items():
        if value is None:
            continue
        allowed = MATCH_CRITERIA_ALLOWED.get(key)
        vals = _str_list(value, f"match_criteria.{key}", allowed=allowed, allow_empty=True, max_items=50, max_len=120)
        if vals:
            out[key] = vals
    return out


def validate_time_window_hours(value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError("time_window_hours must be an integer")
    if value < MIN_TIME_WINDOW_HOURS or value > MAX_TIME_WINDOW_HOURS:
        raise ValueError(f"time_window_hours must be between {MIN_TIME_WINDOW_HOURS} and {MAX_TIME_WINDOW_HOURS}")
    return value


def _validate_priority(value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError("priority must be an integer")
    if value < 1 or value > 1000:
        raise ValueError("priority must be between 1 and 1000")
    return value


def _normalized_match_criteria(criteria: Any) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    if not isinstance(criteria, dict):
        return out
    for key in sorted(criteria.keys()):
        value = criteria.get(key)
        if not isinstance(value, (list, tuple, set)):
            continue
        vals = sorted({str(v).strip() for v in value if v is not None and str(v).strip()})
        if vals:
            out[str(key)] = vals
    return out


def rule_config_fingerprint(config: Any) -> str:
    """Stable fingerprint of the rule configuration that actually affects clustering outcomes.

    Included: group_by fields, time_window_hours, severity_filter and match_criteria (order-insensitive).
    Excluded: rule_id, name, description, priority and enabled (display/scheduling only; they do not change
    which alerts match a cluster or how groups/time windows are computed).
    """
    if isinstance(config, A6AlertClusterRule):
        payload = {
            "group_by": sorted(str(f) for f in (config.group_by or [])),
            "time_window_hours": int(config.time_window_hours or DEFAULT_TIME_WINDOW_HOURS),
            "severity_filter": sorted(str(s) for s in (config.severity_filter or [])),
            "match_criteria": _normalized_match_criteria(config.match_criteria or {}),
        }
    else:
        cfg = config if isinstance(config, dict) else {}
        payload = {
            "group_by": sorted(str(f) for f in (cfg.get("group_by") or [])),
            "time_window_hours": int(cfg.get("time_window_hours") or DEFAULT_TIME_WINDOW_HOURS),
            "severity_filter": sorted(str(s) for s in (cfg.get("severity_filter") or [])),
            "match_criteria": _normalized_match_criteria(cfg.get("match_criteria") or {}),
        }
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def rule_fingerprint_from_snapshot(snapshot: Any) -> str | None:
    """Fingerprint of a stored cluster rule snapshot; legacy snapshots without a stored fingerprint are supported."""
    if not isinstance(snapshot, dict):
        return None
    if not any(k in snapshot for k in ("group_by", "time_window_hours", "severity_filter", "match_criteria")):
        return None
    stored = snapshot.get("rule_fingerprint")
    if isinstance(stored, str) and len(stored) == 64:
        return stored
    return rule_config_fingerprint(snapshot)


def _rule_snapshot(r: A6AlertClusterRule) -> dict:
    return {
        "rule_id": r.rule_id,
        "name": r.name,
        "description": r.description or "",
        "priority": int(r.priority or 100),
        "group_by": list(r.group_by or []),
        "match_criteria": dict(r.match_criteria or {}),
        "severity_filter": list(r.severity_filter or []),
        "time_window_hours": int(r.time_window_hours or DEFAULT_TIME_WINDOW_HOURS),
        "rule_fingerprint": rule_config_fingerprint(r),
    }


def cluster_rule_dict(r: A6AlertClusterRule) -> dict:
    return {
        "rule_id": r.rule_id,
        "name": r.name,
        "description": r.description or "",
        "enabled": bool(r.enabled),
        "priority": int(r.priority or 100),
        "group_by": list(r.group_by or []),
        "match_criteria": dict(r.match_criteria or {}),
        "severity_filter": list(r.severity_filter or []),
        "time_window_hours": int(r.time_window_hours or DEFAULT_TIME_WINDOW_HOURS),
        "rule_fingerprint": rule_config_fingerprint(r),
        "created_by": r.created_by,
        "created_at": _iso(r.created_at),
        "updated_at": _iso(r.updated_at),
    }


def ensure_default_cluster_rules(db: Session) -> None:
    existing = {r.rule_id for r in db.query(A6AlertClusterRule).all()}
    changed = False
    now = _now()
    for spec in DEFAULT_CLUSTER_RULES:
        if spec["rule_id"] in existing:
            continue
        db.add(A6AlertClusterRule(
            rule_id=spec["rule_id"], name=spec["name"], description=spec["description"],
            enabled=spec["enabled"], priority=spec["priority"], group_by=spec["group_by"],
            match_criteria=spec["match_criteria"], severity_filter=spec["severity_filter"],
            time_window_hours=spec["time_window_hours"], created_by="agent6-cluster-engine",
            created_at=now, updated_at=now,
        ))
        changed = True
    if changed:
        db.commit()


def list_cluster_rules(db: Session) -> list[dict]:
    ensure_default_cluster_rules(db)
    rows = db.query(A6AlertClusterRule).order_by(A6AlertClusterRule.priority.asc(), A6AlertClusterRule.rule_id.asc()).all()
    return [cluster_rule_dict(r) for r in rows]


def create_cluster_rule(db: Session, payload: dict, actor: str | None = None) -> dict:
    ensure_default_cluster_rules(db)
    data = payload or {}
    name = str(data.get("name") or "").strip()
    if not name:
        raise ValueError("name is required")
    if len(name) > 160:
        raise ValueError("name must be at most 160 characters")
    rule_id = data.get("rule_id")
    if rule_id:
        rule_id = str(rule_id).strip()
        import re
        if not re.match(CLUSTER_RULE_ID_RE, rule_id):
            raise ValueError("rule_id must match ^[a-z0-9][a-z0-9_-]{2,79}$")
        if db.query(A6AlertClusterRule).filter(A6AlertClusterRule.rule_id == rule_id).first() is not None:
            raise RuntimeError(f"cluster rule already exists: {rule_id}")
    else:
        rule_id = "a6-crule-" + uuid.uuid4().hex[:10]
    description = str(data.get("description") or "")
    if len(description) > 4000:
        raise ValueError("description must be at most 4000 characters")
    enabled = bool(data.get("enabled", True))
    priority = _validate_priority(data.get("priority", 100))
    group_by = validate_group_by(data.get("group_by"))
    match_criteria = validate_match_criteria(data.get("match_criteria"))
    severity_filter = _str_list(data.get("severity_filter"), "severity_filter", allowed=alerts_mod.SEVERITIES, allow_empty=True)
    time_window = validate_time_window_hours(data.get("time_window_hours", DEFAULT_TIME_WINDOW_HOURS))
    now = _now()
    r = A6AlertClusterRule(
        rule_id=rule_id, name=name, description=description, enabled=enabled, priority=priority,
        group_by=group_by, match_criteria=match_criteria, severity_filter=severity_filter,
        time_window_hours=time_window, created_by=actor, created_at=now, updated_at=now,
    )
    db.add(r)
    db.commit()
    db.refresh(r)
    return cluster_rule_dict(r)


def update_cluster_rule(db: Session, rule_id: str, payload: dict) -> dict:
    ensure_default_cluster_rules(db)
    r = db.query(A6AlertClusterRule).filter(A6AlertClusterRule.rule_id == rule_id).first()
    if r is None:
        raise LookupError(f"cluster rule not found: {rule_id}")
    data = payload or {}
    if "name" in data and data["name"] is not None:
        name = str(data["name"]).strip()
        if not name or len(name) > 160:
            raise ValueError("name must be 1..160 characters")
        r.name = name
    if "description" in data and data["description"] is not None:
        description = str(data["description"])
        if len(description) > 4000:
            raise ValueError("description must be at most 4000 characters")
        r.description = description
    if "enabled" in data and data["enabled"] is not None:
        r.enabled = bool(data["enabled"])
    if "priority" in data and data["priority"] is not None:
        r.priority = _validate_priority(data["priority"])
    if "group_by" in data and data["group_by"] is not None:
        r.group_by = validate_group_by(data["group_by"])
    if "match_criteria" in data:
        r.match_criteria = validate_match_criteria(data.get("match_criteria"))
    if "severity_filter" in data:
        r.severity_filter = _str_list(data.get("severity_filter"), "severity_filter", allowed=alerts_mod.SEVERITIES, allow_empty=True)
    if "time_window_hours" in data and data["time_window_hours"] is not None:
        r.time_window_hours = validate_time_window_hours(data["time_window_hours"])
    r.updated_at = _now()
    db.commit()
    db.refresh(r)
    return cluster_rule_dict(r)


# ---------------------------------------------------------------------------------------------
# Alert field extraction and reference validation
# ---------------------------------------------------------------------------------------------
def _clean_list(values: Any) -> list[str]:
    if not isinstance(values, (list, tuple, set)):
        return []
    out: set[str] = set()
    for v in values:
        if v is None:
            continue
        s = str(v).strip()
        if s:
            out.add(s)
    return sorted(out)


def _alert_rule_ids(alert: A6Alert) -> list[str]:
    rules = alert.trigger_rules if isinstance(alert.trigger_rules, list) else []
    ids: set[str] = set()
    for r in rules:
        if isinstance(r, dict):
            rid = r.get("rule_id")
            if rid is not None and str(rid).strip():
                ids.add(str(rid).strip())
    return sorted(ids)


def _alert_rule_types(alert: A6Alert) -> list[str]:
    rules = alert.trigger_rules if isinstance(alert.trigger_rules, list) else []
    types: set[str] = set()
    for r in rules:
        if isinstance(r, dict):
            rt = r.get("rule_type")
            if rt is not None and str(rt).strip():
                types.add(str(rt).strip())
    return sorted(types)


def _alert_dimensions(alert: A6Alert) -> list[str]:
    signals = alert.early_warning_signals if isinstance(alert.early_warning_signals, list) else []
    dims: set[str] = set()
    for s in signals:
        if isinstance(s, dict):
            d = s.get("dimension")
            if d is not None and str(d).strip():
                dims.add(str(d).strip())
    return sorted(dims)


def raw_alert_field_values(alert: A6Alert) -> dict[str, list[str]]:
    """All whitelisted field values derived from actual A6Alert fields (deduplicated, sorted)."""
    def single(v: Any) -> list[str]:
        if v is None:
            return []
        s = str(v).strip()
        return [s] if s else []

    return {
        "event_id": _clean_list(alert.linked_event_ids),
        "evidence_id": _clean_list(alert.linked_evidence_ids),
        "facility_id": _clean_list(alert.linked_facility_ids),
        "impact_id": single(alert.impact_id),
        "assessment_snapshot_id": single(alert.assessment_snapshot_id),
        "trigger_rule_id": _alert_rule_ids(alert),
        "trigger_rule_type": _alert_rule_types(alert),
        "severity": single(alert.severity),
        "priority": single(alert.priority),
        "impact_level": single(alert.impact_level),
        "risk_dimension": _alert_dimensions(alert),
    }


def alert_field_values(alert: A6Alert, existing_refs: dict[str, set[str]] | None = None) -> dict[str, list[str]]:
    """Field values with reference-backed fields filtered to existing, enterprise-scoped records."""
    vals = raw_alert_field_values(alert)
    if existing_refs is None:
        return vals
    for field, key in REFERENCE_FIELD_TO_KEY.items():
        allowed = existing_refs.get(key) or set()
        vals[field] = [v for v in vals[field] if v in allowed]
    return vals


def _collect_existing_refs(db: Session, entity_id: str, alerts: list[A6Alert]) -> dict[str, set[str]]:
    agg: dict[str, set[str]] = {key: set() for key in similarity_mod.REF_KEYS}
    for a in alerts:
        vals = raw_alert_field_values(a)
        agg["event_ids"].update(vals["event_id"])
        agg["evidence_ids"].update(vals["evidence_id"])
        agg["facility_ids"].update(vals["facility_id"])
        agg["impact_ids"].update(vals["impact_id"])
        agg["assessment_snapshot_ids"].update(vals["assessment_snapshot_id"])
        agg["trigger_rule_ids"].update(vals["trigger_rule_id"])
    return similarity_mod.existing_reference_ids(db, entity_id, agg)


# ---------------------------------------------------------------------------------------------
# Rule matching + deterministic time bucket / dedupe key
# ---------------------------------------------------------------------------------------------
def rule_matches_alert(rule: A6AlertClusterRule, alert: A6Alert, values: dict[str, list[str]]) -> tuple[bool, str | None]:
    """Apply whitelisted rule filters. Returns (matches, skip_reason)."""
    if rule.severity_filter and alert.severity not in (rule.severity_filter or []):
        return False, "SEVERITY_FILTER"
    criteria = rule.match_criteria or {}
    if criteria.get("severities") and alert.severity not in criteria["severities"]:
        return False, "MATCH_CRITERIA_SEVERITY"
    if criteria.get("priorities") and alert.priority not in criteria["priorities"]:
        return False, "MATCH_CRITERIA_PRIORITY"
    if criteria.get("impact_levels") and alert.impact_level not in criteria["impact_levels"]:
        return False, "MATCH_CRITERIA_IMPACT_LEVEL"
    if criteria.get("statuses") and alert.status not in criteria["statuses"]:
        return False, "MATCH_CRITERIA_STATUS"
    if criteria.get("trigger_rule_ids"):
        if not set(values.get("trigger_rule_id") or []).intersection(criteria["trigger_rule_ids"]):
            return False, "MATCH_CRITERIA_TRIGGER_RULE"
    for field in (rule.group_by or []):
        if not values.get(field):
            return False, f"MISSING_GROUP_VALUE:{field}"
    return True, None


def time_bucket(created_at: datetime, window_hours: int) -> tuple[datetime, datetime]:
    """Epoch-aligned UTC fixed window containing ``created_at``: [start, end)."""
    aware = _aware(created_at)
    seconds = int(window_hours) * 3600
    bucket = int(aware.timestamp() // seconds)
    start = datetime.fromtimestamp(bucket * seconds, tz=timezone.utc)
    end = start + timedelta(seconds=seconds)
    return start, end


def group_key_for(values: dict[str, list[str]], group_by: list[str]) -> tuple[str, dict[str, list[str]]]:
    matched: dict[str, list[str]] = {}
    parts: list[str] = []
    for field in group_by:
        vals = sorted(values.get(field) or [])
        matched[field] = vals
        parts.append(f"{field}=" + ",".join(vals))
    return " | ".join(parts), matched


def dedupe_key_for(entity_id: str, rule_id: str, group_by: list[str], matched: dict[str, list[str]],
                   bucket_start: datetime) -> str:
    payload = {
        "entity_id": entity_id,
        "rule_id": rule_id,
        "group_by": [[field, matched[field]] for field in sorted(group_by)],
        "time_bucket_start": _aware(bucket_start).isoformat(),
    }
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _cluster_title(rule: A6AlertClusterRule, group_key: str, entity_id: str) -> str:
    title = f"{rule.name} — {group_key} ({entity_id})"
    return title[:300]


# ---------------------------------------------------------------------------------------------
# Membership / summary helpers
# ---------------------------------------------------------------------------------------------
def _alert_summary(a: A6Alert | None, membership: A6AlertClusterMembership, entity_label: str) -> dict:
    if a is None:
        return {
            "alert_id": membership.alert_id,
            "alert_missing": True,
            "entity_id": membership.entity_id,
            "entity_label": entity_label,
            "membership_id": membership.membership_id,
            "joined_at": _iso(membership.joined_at),
            "alert_created_at": _iso(membership.alert_created_at),
            "rule_id": membership.rule_id,
            "matched_fields": dict(membership.matched_fields or {}),
            "reason": membership.reason or {},
            "source": membership.source,
        }
    priority = str(a.priority or "")
    return {
        "alert_id": a.alert_id,
        "alert_missing": False,
        "alert_reference": a.alert_id,
        "entity_id": a.entity_id,
        "entity_label": entity_label,
        "title": a.title or "",
        "summary": a.summary or "",
        "severity": a.severity or "UNKNOWN",
        "priority": priority,
        "priority_label": alerts_mod.PRIORITY_LABELS.get(priority, priority),
        "urgency": a.urgency or "",
        "status": a.status or "",
        "impact_level": a.impact_level or "UNKNOWN",
        "created_at": _iso(a.created_at),
        "updated_at": _iso(a.updated_at),
        "impact_id": a.impact_id,
        "assessment_snapshot_id": a.assessment_snapshot_id,
        "trigger_rules": list(a.trigger_rules or []) if isinstance(a.trigger_rules, list) else [],
        "linked_event_ids": list(a.linked_event_ids or []) if isinstance(a.linked_event_ids, list) else [],
        "linked_evidence_ids": list(a.linked_evidence_ids or []) if isinstance(a.linked_evidence_ids, list) else [],
        "linked_facility_ids": list(a.linked_facility_ids or []) if isinstance(a.linked_facility_ids, list) else [],
        "membership_id": membership.membership_id,
        "joined_at": _iso(membership.joined_at),
        "alert_created_at": _iso(membership.alert_created_at),
        "rule_id": membership.rule_id,
        "matched_fields": dict(membership.matched_fields or {}),
        "reason": _membership_reason_from_membership(a, membership),
        "source": membership.source,
    }


def _membership_reason_from_membership(a: A6Alert, membership: A6AlertClusterMembership) -> dict:
    r = membership.reason or {}
    return {
        "rule_id": membership.rule_id,
        "rule_name": r.get("rule_name") or "",
        "group_by": r.get("group_by") or [],
        "matched_fields": dict(membership.matched_fields or {}),
        "time_window_hours": r.get("time_window_hours"),
        "time_bucket_start": r.get("time_bucket_start"),
        "time_bucket_end": r.get("time_bucket_end"),
        "dedupe_key": r.get("dedupe_key"),
        "match_criteria": r.get("match_criteria") or {},
        "severity_filter": r.get("severity_filter") or [],
        "rule_fingerprint": r.get("rule_fingerprint"),
        "basis": r.get("basis") or "",
    }


def _severity_distribution(alerts: list[A6Alert]) -> dict[str, int]:
    dist = {s: 0 for s in alerts_mod.SEVERITIES}
    for a in alerts:
        sev = a.severity if a.severity in dist else (a.severity or "UNKNOWN")
        dist[sev] = dist.get(sev, 0) + 1
    return dist


def _priority_summary(alerts: list[A6Alert]) -> dict:
    counts = {p: 0 for p in PRIORITY_ORDER}
    for a in alerts:
        if a.priority in counts:
            counts[a.priority] += 1
    highest = next((p for p in PRIORITY_ORDER if counts[p] > 0), None)
    return {"counts": counts, "highest_priority": highest}


def _load_memberships(db: Session, cluster_ids: list[str]) -> dict[str, list[A6AlertClusterMembership]]:
    if not cluster_ids:
        return {}
    rows = (
        db.query(A6AlertClusterMembership)
        .filter(A6AlertClusterMembership.cluster_id.in_(cluster_ids))
        .order_by(A6AlertClusterMembership.id.asc())
        .all()
    )
    out: dict[str, list[A6AlertClusterMembership]] = {cid: [] for cid in cluster_ids}
    for r in rows:
        out.setdefault(r.cluster_id, []).append(r)
    return out


def _load_cluster_alerts(db: Session, memberships_by_cluster: dict[str, list[A6AlertClusterMembership]]) -> dict[str, A6Alert]:
    alert_ids: set[str] = set()
    for rows in memberships_by_cluster.values():
        for m in rows:
            alert_ids.add(m.alert_id)
    if not alert_ids:
        return {}
    alerts = db.query(A6Alert).filter(A6Alert.alert_id.in_(sorted(alert_ids))).all()
    return {a.alert_id: a for a in alerts}


def _load_escalations(db: Session, cluster_ids: list[str]) -> dict[str, A6AlertClusterEscalation]:
    if not cluster_ids:
        return {}
    rows = db.query(A6AlertClusterEscalation).filter(A6AlertClusterEscalation.cluster_id.in_(cluster_ids)).all()
    return {r.cluster_id: r for r in rows}


def _load_cases(db: Session, escalations: list[A6AlertClusterEscalation]) -> dict[str, A6InvestigationCase]:
    case_ids = [e.case_id for e in escalations if e.case_id]
    if not case_ids:
        return {}
    rows = db.query(A6InvestigationCase).filter(A6InvestigationCase.case_id.in_(case_ids)).all()
    return {c.case_id: c for c in rows}


def case_association_dict(cluster: A6AlertCluster, esc: A6AlertClusterEscalation | None,
                         case: A6InvestigationCase | None, latest_attempt: A6AlertClusterEscalationAttempt | None = None) -> dict:
    if esc is None:
        return {
            "escalated": False,
            "case_id": None,
            "case_status": None,
            "case_title": None,
            "case_priority": None,
            "case_severity": None,
            "case_assigned_to": None,
            "case_due_date": None,
            "case_outcome": None,
            "escalated_at": None,
            "escalation_id": None,
            "reason": None,
            "actor": None,
            "idempotency_key": None,
            "rule_id": cluster.rule_id,
            "selected_alert_ids": [],
            "selected_alert_count": 0,
            "cluster_member_snapshot": [],
            "source_evidence_refs": {},
            "latest_attempt": latest_attempt_dict(latest_attempt) if latest_attempt else None,
            "case_missing": False,
        }
    return {
        "escalated": True,
        "case_id": esc.case_id,
        "case_status": case.status if case else None,
        "case_title": case.title if case else None,
        "case_priority": case.priority if case else None,
        "case_severity": case.severity if case else None,
        "case_assigned_to": case.assigned_to if case else None,
        "case_due_date": _iso(case.due_date) if case else None,
        "case_outcome": case.outcome if case else None,
        "case_completed_at": _iso(case.completed_at) if case else None,
        "escalated_at": _iso(esc.created_at),
        "escalation_id": esc.escalation_id,
        "reason": esc.reason,
        "actor": esc.actor,
        "idempotency_key": esc.idempotency_key,
        "rule_id": esc.rule_id,
        "selected_alert_ids": list(esc.selected_alert_ids or []),
        "selected_alert_count": len(esc.selected_alert_ids or []),
        "cluster_member_snapshot": list(esc.cluster_member_snapshot or []),
        "source_evidence_refs": dict(esc.source_evidence_refs or {}),
        "latest_attempt": latest_attempt_dict(latest_attempt) if latest_attempt else None,
        "case_missing": case is None,
    }


def latest_attempt_dict(attempt: A6AlertClusterEscalationAttempt | None) -> dict | None:
    if attempt is None:
        return None
    return {
        "attempt_id": attempt.attempt_id,
        "cluster_id": attempt.cluster_id,
        "entity_id": attempt.entity_id,
        "idempotency_key": attempt.idempotency_key,
        "case_id": attempt.case_id,
        "selected_alert_ids": list(attempt.selected_alert_ids or []),
        "selected_alert_count": len(attempt.selected_alert_ids or []),
        "reason": attempt.reason,
        "actor": attempt.actor,
        "outcome": attempt.outcome,
        "failure_reason": attempt.failure_reason,
        "details": dict(attempt.details or {}),
        "created_at": _iso(attempt.created_at),
    }


def _cluster_summary(cluster: A6AlertCluster, memberships: list[A6AlertClusterMembership],
                     alerts_by_id: dict[str, A6Alert], entity_label: str,
                     esc: A6AlertClusterEscalation | None, case: A6InvestigationCase | None) -> dict:
    alerts = [alerts_by_id[m.alert_id] for m in memberships if m.alert_id in alerts_by_id]
    return {
        "cluster_id": cluster.cluster_id,
        "entity_id": cluster.entity_id,
        "entity_label": entity_label,
        "title": cluster.title or "",
        "status": cluster.status,
        "rule_id": cluster.rule_id,
        "rule_name": cluster.rule_name,
        "rule_fingerprint": rule_fingerprint_from_snapshot(cluster.rule_snapshot),
        "group_by": list(cluster.group_by or []),
        "group_key": cluster.group_key or "",
        "group_values": dict(cluster.group_values or {}),
        "dedupe_key": cluster.dedupe_key,
        "time_window_hours": cluster.time_window_hours,
        "time_bucket_start": _iso(cluster.time_bucket_start),
        "time_bucket_end": _iso(cluster.time_bucket_end),
        "previous_cluster_id": cluster.previous_cluster_id,
        "member_count": len(memberships),
        "alerts_present_count": len(alerts),
        "severity_distribution": _severity_distribution(alerts),
        "priority_summary": _priority_summary(alerts),
        "first_alert_at": _iso(cluster.first_alert_at),
        "latest_alert_at": _iso(cluster.latest_alert_at),
        "escalated_at": _iso(cluster.escalated_at),
        "associated_case_id": esc.case_id if esc else None,
        "associated_case_status": case.status if case else (None if not esc else "MISSING"),
        "closed_at": _iso(cluster.closed_at),
        "closed_by": cluster.closed_by,
        "close_reason": cluster.close_reason,
        "created_by": cluster.created_by,
        "created_at": _iso(cluster.created_at),
        "updated_at": _iso(cluster.updated_at),
    }


def _cluster_entity_label(db: Session, entity_id: str) -> str:
    return core.entity_label(db, entity_id) if entity_id else entity_id


# ---------------------------------------------------------------------------------------------
# Evaluation engine
# ---------------------------------------------------------------------------------------------
def _alert_skip_basic(alert: A6Alert, entity_id: str, now: datetime) -> str | None:
    if not getattr(alert, "alert_id", None):
        return "MISSING_ALERT_ID"
    if alert.entity_id != entity_id:
        return "CROSS_ENTERPRISE"
    created = _aware(alert.created_at)
    if created is None:
        return "INVALID_CREATED_AT"
    if created > now:
        return "FUTURE_DATED"
    return None


def _evaluate(db: Session, entity_id: str, rules: list[A6AlertClusterRule], actor: str | None,
              alert_ids: list[str] | None, now: datetime) -> dict:
    entity_label = _cluster_entity_label(db, entity_id)
    q = db.query(A6Alert).filter(A6Alert.entity_id == entity_id)
    if alert_ids is not None:
        if not alert_ids:
            return {"entity_id": entity_id, "entity_label": entity_label, "evaluated_at": _iso(now),
                    "rules_evaluated": [], "clusters_created": 0, "memberships_added": 0,
                    "clusters_updated": 0, "skipped": [], "actor": actor}
        q = q.filter(A6Alert.alert_id.in_(sorted(set(alert_ids))))
    alerts = q.order_by(A6Alert.created_at.asc(), A6Alert.id.asc()).all()
    existing_refs = _collect_existing_refs(db, entity_id, alerts) if alerts else {k: set() for k in similarity_mod.REF_KEYS}
    value_cache = {a.alert_id: alert_field_values(a, existing_refs) for a in alerts if getattr(a, "alert_id", None)}

    rule_results: list[dict] = []
    total_created = 0
    total_added = 0
    total_updated = 0
    top_skipped: list[dict] = []
    clusters_created_ids: list[str] = []
    memberships_added_ids: list[str] = []

    for rule in rules:
        rule_fp = rule_config_fingerprint(rule)
        res = {
            "rule_id": rule.rule_id, "rule_name": rule.name, "enabled": bool(rule.enabled),
            "priority": rule.priority, "group_by": list(rule.group_by or []),
            "time_window_hours": rule.time_window_hours,
            "alerts_evaluated": 0, "matched_alerts": 0, "clusters_created": 0, "joined_memberships": 0,
            "skipped": [], "actions": [],
        }
        for alert in alerts:
            aid = getattr(alert, "alert_id", None)
            basic_skip = _alert_skip_basic(alert, entity_id, now)
            if basic_skip:
                if aid:
                    item = {"rule_id": rule.rule_id, "alert_id": aid, "reason": basic_skip}
                    res["skipped"].append(item)
                    top_skipped.append(item)
                continue
            res["alerts_evaluated"] += 1
            # One alert can belong to at most one cluster per rule (also protected by DB unique constraint).
            existing_membership = (
                db.query(A6AlertClusterMembership)
                .filter(A6AlertClusterMembership.alert_id == aid, A6AlertClusterMembership.rule_id == rule.rule_id)
                .order_by(A6AlertClusterMembership.id.asc()).first()
            )
            if existing_membership is not None:
                item = {"rule_id": rule.rule_id, "alert_id": aid, "reason": "ALREADY_CLUSTERED",
                        "cluster_id": existing_membership.cluster_id}
                res["skipped"].append(item)
                top_skipped.append(item)
                continue
            values = value_cache.get(aid) or alert_field_values(alert, existing_refs)
            matched, skip_reason = rule_matches_alert(rule, alert, values)
            if not matched:
                item = {"rule_id": rule.rule_id, "alert_id": aid, "reason": skip_reason or "NOT_MATCHED"}
                res["skipped"].append(item)
                top_skipped.append(item)
                continue
            group_key, matched_values = group_key_for(values, list(rule.group_by or []))
            created_at = _aware(alert.created_at)
            window_hours = int(rule.time_window_hours or DEFAULT_TIME_WINDOW_HOURS)
            start, end = time_bucket(created_at, window_hours)
            dedupe_key = dedupe_key_for(entity_id, rule.rule_id, list(rule.group_by or []), matched_values, start)

            # A cluster only accepts new members while it is OPEN/ACTIVE AND its creation-time rule
            # configuration fingerprint equals the current rule configuration. After a rule change, new
            # alerts form a separate cluster version instead of mutating the old cluster's scope.
            open_candidates = (
                db.query(A6AlertCluster)
                .filter(
                    A6AlertCluster.entity_id == entity_id,
                    A6AlertCluster.rule_id == rule.rule_id,
                    A6AlertCluster.dedupe_key == dedupe_key,
                    A6AlertCluster.status.in_(OPEN_CLUSTER_STATUSES),
                )
                .order_by(A6AlertCluster.id.asc()).all()
            )
            cluster = next(
                (c for c in open_candidates if rule_fingerprint_from_snapshot(c.rule_snapshot) == rule_fp), None
            )
            action = "JOINED"
            if cluster is None:
                # Follow-on predecessor: the latest cluster for the same logical group (same entity, rule,
                # dedupe key) created under a different rule configuration or already frozen (ESCALATED/CLOSED).
                prior_candidates = (
                    db.query(A6AlertCluster)
                    .filter(
                        A6AlertCluster.entity_id == entity_id,
                        A6AlertCluster.rule_id == rule.rule_id,
                        A6AlertCluster.dedupe_key == dedupe_key,
                    )
                    .order_by(A6AlertCluster.id.desc()).all()
                )
                prior = next(
                    (c for c in prior_candidates
                     if rule_fingerprint_from_snapshot(c.rule_snapshot) != rule_fp or c.status in FROZEN_CLUSTER_STATUSES),
                    None,
                )
                cluster = A6AlertCluster(
                    cluster_id="a6cluster-" + uuid.uuid4().hex[:10],
                    entity_id=entity_id,
                    title=_cluster_title(rule, group_key, entity_id),
                    status="OPEN",
                    rule_id=rule.rule_id,
                    rule_name=rule.name,
                    rule_snapshot=_rule_snapshot(rule),
                    dedupe_key=dedupe_key,
                    group_key=group_key,
                    group_by=list(rule.group_by or []),
                    group_values=matched_values,
                    time_window_hours=window_hours,
                    time_bucket_start=start,
                    time_bucket_end=end,
                    previous_cluster_id=prior.cluster_id if prior is not None else None,
                    first_alert_at=created_at,
                    latest_alert_at=created_at,
                    created_by=actor or "agent6-cluster-engine",
                    created_at=now,
                    updated_at=now,
                )
                db.add(cluster)
                db.flush()
                action = "CREATED"
                res["clusters_created"] += 1
                total_created += 1
                clusters_created_ids.append(cluster.cluster_id)
            # Add immutable membership record. Rule fields come from the cluster's creation-time
            # snapshot so every membership (including joins after a display-only rename) is explained
            # consistently with the cluster snapshot; configuration fingerprint proves equivalence.
            snapshot = cluster.rule_snapshot or {}
            reason = {
                "rule_id": rule.rule_id,
                "rule_name": cluster.rule_name or rule.name,
                "group_by": list(cluster.group_by or []),
                "matched_fields": matched_values,
                "time_window_hours": window_hours,
                "time_bucket_start": _iso(start),
                "time_bucket_end": _iso(end),
                "dedupe_key": dedupe_key,
                "match_criteria": dict(snapshot.get("match_criteria") or {}),
                "severity_filter": list(snapshot.get("severity_filter") or []),
                "rule_fingerprint": rule_fp,
                "basis": "Alert satisfies the cluster rule filters, shares identical configured group_by values with every cluster member, uses validated same-enterprise reference values, and its created_at falls inside the UTC time-window bucket [start, end).",
            }
            membership = A6AlertClusterMembership(
                membership_id="a6cm-" + uuid.uuid4().hex[:10],
                cluster_id=cluster.cluster_id,
                alert_id=aid,
                entity_id=entity_id,
                rule_id=rule.rule_id,
                joined_at=now,
                alert_created_at=created_at,
                reason=reason,
                matched_fields=matched_values,
                source="RULE_EVALUATION",
            )
            db.add(membership)
            db.flush()
            member_count = db.query(func.count(A6AlertClusterMembership.id)).filter(
                A6AlertClusterMembership.cluster_id == cluster.cluster_id
            ).scalar() or 0
            if cluster.first_alert_at is None or created_at < _aware(cluster.first_alert_at):
                cluster.first_alert_at = created_at
            if cluster.latest_alert_at is None or created_at > _aware(cluster.latest_alert_at):
                cluster.latest_alert_at = created_at
            if cluster.status == "OPEN" and member_count >= 2:
                cluster.status = "ACTIVE"
            cluster.updated_at = now
            res["matched_alerts"] += 1
            res["joined_memberships"] += 1
            total_added += 1
            total_updated += 1
            memberships_added_ids.append(membership.membership_id)
            res["actions"].append({
                "action": action, "alert_id": aid, "cluster_id": cluster.cluster_id,
                "membership_id": membership.membership_id, "matched_fields": matched_values,
                "dedupe_key": dedupe_key, "time_bucket_start": _iso(start), "time_bucket_end": _iso(end),
            })
        rule_results.append(res)

    return {
        "entity_id": entity_id,
        "entity_label": entity_label,
        "evaluated_at": _iso(now),
        "rules_evaluated": rule_results,
        "clusters_created": total_created,
        "memberships_added": total_added,
        "clusters_updated": total_updated,
        "skipped": top_skipped,
        "created_cluster_ids": sorted(clusters_created_ids),
        "membership_ids": sorted(memberships_added_ids),
        "actor": actor,
        "basis": "Deterministic cluster evaluation: enabled rules are applied in priority order to same-enterprise alerts. Each alert can join at most one cluster per rule; alerts are never deleted or status-changed by clustering.",
    }


def evaluate_clusters(db: Session, entity_id: str, payload: dict | None = None) -> dict:
    entity_id = str(entity_id or "").strip()
    if not entity_id:
        raise ValueError("entity_id is required")
    data = payload or {}
    actor = data.get("actor")
    actor = str(actor).strip() if actor is not None and str(actor).strip() else None
    rule_ids = data.get("rule_ids")
    if rule_ids is not None:
        if not isinstance(rule_ids, list) or not all(isinstance(x, str) and x.strip() for x in rule_ids):
            raise ValueError("rule_ids must be a list of rule ids")
        rule_ids = [x.strip() for x in rule_ids]
    ensure_default_cluster_rules(db)
    q = db.query(A6AlertClusterRule)
    if rule_ids is not None:
        rows = q.filter(A6AlertClusterRule.rule_id.in_(rule_ids)).all() if rule_ids else []
        found = {r.rule_id for r in rows}
        missing = sorted(set(rule_ids) - found)
        if missing:
            raise LookupError(f"cluster rule(s) not found: {', '.join(missing)}")
        rules = sorted([r for r in rows if r.enabled], key=lambda r: (int(r.priority or 100), r.rule_id))
    else:
        rules = q.filter(A6AlertClusterRule.enabled == True).order_by(  # noqa: E712
            A6AlertClusterRule.priority.asc(), A6AlertClusterRule.rule_id.asc()
        ).all()
    now = _now()
    try:
        result = _evaluate(db, entity_id, rules, actor, data.get("alert_ids"), now)
        db.commit()
        return result
    except IntegrityError as exc:
        db.rollback()
        raise RuntimeError("cluster evaluation conflicted with a concurrent update; retry the evaluation") from exc
    except Exception:
        db.rollback()
        raise


def backfill_rule(db: Session, rule_id: str, payload: dict | None = None) -> dict:
    data = payload or {}
    entity_id = str(data.get("entity_id") or "").strip()
    if not entity_id:
        raise ValueError("entity_id is required")
    ensure_default_cluster_rules(db)
    rule = db.query(A6AlertClusterRule).filter(A6AlertClusterRule.rule_id == rule_id).first()
    if rule is None:
        raise LookupError(f"cluster rule not found: {rule_id}")
    if not rule.enabled:
        raise ValueError(f"cluster rule {rule_id} is disabled; enable it before backfill")
    actor = data.get("actor")
    actor = str(actor).strip() if actor is not None and str(actor).strip() else None
    now = _now()
    try:
        result = _evaluate(db, entity_id, [rule], actor, None, now)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise RuntimeError("cluster backfill conflicted with a concurrent update; retry") from exc
    except Exception:
        db.rollback()
        raise
    r = result["rules_evaluated"][0] if result["rules_evaluated"] else {"skipped": []}
    already = sum(1 for s in r.get("skipped", []) if s.get("reason") == "ALREADY_CLUSTERED")
    return {
        "rule_id": rule_id,
        "rule_name": rule.name,
        "entity_id": entity_id,
        "entity_label": result["entity_label"],
        "evaluated_at": result["evaluated_at"],
        "attached": result["memberships_added"],
        "memberships_added": result["memberships_added"],
        "clusters_created": result["clusters_created"],
        "skipped_already_in_cluster": already,
        "skipped": r.get("skipped", []),
        "actions": r.get("actions", []),
        "actor": actor,
        "basis": "Backfill applies the rule to historical alerts of the entity; the one-alert-per-rule membership uniqueness makes re-running safe and idempotent.",
    }


def dry_run_rule(db: Session, rule_id: str, payload: dict | None = None) -> dict:
    data = payload or {}
    entity_id = str(data.get("entity_id") or "").strip()
    if not entity_id:
        raise ValueError("entity_id is required")
    limit = data.get("limit", 50)
    if isinstance(limit, bool) or not isinstance(limit, int):
        raise ValueError("limit must be an integer")
    if limit < 1 or limit > MAX_LIST_LIMIT:
        raise ValueError(f"limit must be between 1 and {MAX_LIST_LIMIT}")
    ensure_default_cluster_rules(db)
    rule = db.query(A6AlertClusterRule).filter(A6AlertClusterRule.rule_id == rule_id).first()
    if rule is None:
        raise LookupError(f"cluster rule not found: {rule_id}")
    alerts = (
        db.query(A6Alert)
        .filter(A6Alert.entity_id == entity_id)
        .order_by(A6Alert.created_at.asc(), A6Alert.id.asc()).all()
    )
    existing_refs = _collect_existing_refs(db, entity_id, alerts) if alerts else {k: set() for k in similarity_mod.REF_KEYS}
    value_cache = {a.alert_id: alert_field_values(a, existing_refs) for a in alerts if getattr(a, "alert_id", None)}
    # Prefetch existing state once for this entity + rule (read-only; no per-alert queries).
    clustered_ids = {
        row[0] for row in db.query(A6AlertClusterMembership.alert_id).filter(
            A6AlertClusterMembership.entity_id == entity_id,
            A6AlertClusterMembership.rule_id == rule.rule_id,
        ).all()
    }
    open_by_key_fp: dict[tuple[str, str | None], str] = {}
    for c in (
        db.query(A6AlertCluster)
        .filter(
            A6AlertCluster.entity_id == entity_id,
            A6AlertCluster.rule_id == rule.rule_id,
            A6AlertCluster.status.in_(OPEN_CLUSTER_STATUSES),
        )
        .order_by(A6AlertCluster.id.asc()).all()
    ):
        open_by_key_fp.setdefault((c.dedupe_key, rule_fingerprint_from_snapshot(c.rule_snapshot)), c.cluster_id)

    now = _now()
    rule_fp = rule_config_fingerprint(rule)
    window_hours = int(rule.time_window_hours or DEFAULT_TIME_WINDOW_HOURS)
    group_by = list(rule.group_by or [])
    groups: dict[str, dict] = {}
    already_clustered: list[str] = []
    skipped: list[dict] = []
    matched_ids: list[str] = []
    matched_dedupe_keys: set[str] = set()
    total_matched = 0

    for alert in alerts:
        aid = getattr(alert, "alert_id", None)
        if not aid:
            continue
        basic_skip = _alert_skip_basic(alert, entity_id, now)
        if basic_skip:
            skipped.append({"alert_id": aid, "reason": basic_skip})
            continue
        if aid in clustered_ids:
            already_clustered.append(aid)
            continue
        values = value_cache.get(aid) or alert_field_values(alert, existing_refs)
        matched, reason = rule_matches_alert(rule, alert, values)
        if not matched:
            skipped.append({"alert_id": aid, "reason": reason or "NOT_MATCHED"})
            continue
        # Lightweight full matching pass: the preview limit never truncates these totals.
        total_matched += 1
        group_key, matched_values = group_key_for(values, group_by)
        created = _aware(alert.created_at)
        start, end = time_bucket(created, window_hours)
        dedupe_key = dedupe_key_for(entity_id, rule.rule_id, group_by, matched_values, start)
        matched_dedupe_keys.add(dedupe_key)
        if len(matched_ids) >= limit:
            continue
        # Detailed preview objects are built only for the first `limit` matched alerts.
        matched_ids.append(aid)
        existing_open_id = open_by_key_fp.get((dedupe_key, rule_fp))
        g = groups.setdefault(dedupe_key, {
            "dedupe_key": dedupe_key, "group_key": group_key, "group_values": matched_values,
            "time_bucket_start": _iso(start), "time_bucket_end": _iso(end),
            "alert_ids": [], "would_create_cluster": existing_open_id is None,
            "existing_open_cluster_id": existing_open_id,
        })
        g["alert_ids"].append(aid)

    would_create_total = sum(1 for key in matched_dedupe_keys if (key, rule_fp) not in open_by_key_fp)
    returned_count = len(matched_ids)
    return {
        "rule_id": rule.rule_id,
        "rule_name": rule.name,
        "rule_enabled": bool(rule.enabled),
        "entity_id": entity_id,
        "entity_label": _cluster_entity_label(db, entity_id),
        "dry_run_at": _iso(now),
        "limit": limit,
        "total_matched": total_matched,
        "returned_count": returned_count,
        "truncated": total_matched > returned_count,
        "matched_alert_ids": matched_ids,
        "groups": sorted(groups.values(), key=lambda g: (g["time_bucket_start"] or "", g["group_key"], g["dedupe_key"])),
        "total_groups": len(matched_dedupe_keys),
        "would_create_clusters": would_create_total,
        "already_clustered_alert_ids": sorted(already_clustered),
        "already_clustered_count": len(already_clustered),
        "skipped": skipped,
        "skipped_count": len(skipped),
        "read_only": True,
        "basis": "Read-only preview of matching alerts and deterministic groups for this rule; no cluster or membership rows are written. total_matched, skipped_count and already_clustered_count are computed by scanning every candidate alert of the entity; matched_alert_ids and groups are limited to `limit` (truncated=true when total_matched exceeds returned_count); total_groups and would_create_clusters cover all matched alerts under the rule's current configuration fingerprint.",
    }


# ---------------------------------------------------------------------------------------------
# Explainability + graph
# ---------------------------------------------------------------------------------------------
def _build_explainability(cluster: A6AlertCluster, memberships: list[A6AlertClusterMembership],
                          alerts_by_id: dict[str, A6Alert], entity_label: str,
                          current_rule: A6AlertClusterRule | None = None) -> dict:
    base_reason = memberships[0].reason if memberships else {}
    rule_snapshot = cluster.rule_snapshot or {}
    snapshot_fp = rule_fingerprint_from_snapshot(rule_snapshot)
    current_fp = rule_config_fingerprint(current_rule) if current_rule is not None else None
    rule_changed = bool(current_fp is not None and snapshot_fp is not None and current_fp != snapshot_fp)
    membership_items: list[dict] = []
    for m in memberships:
        raw_reason = m.reason if isinstance(m.reason, dict) else {}
        member_fp = raw_reason.get("rule_fingerprint")
        member_fp = member_fp if isinstance(member_fp, str) and member_fp else None
        membership_items.append({
            "alert_id": m.alert_id,
            "alert_present": m.alert_id in alerts_by_id,
            "alert_created_at": _iso(m.alert_created_at),
            "joined_at": _iso(m.joined_at),
            "rule_id": m.rule_id,
            "rule_fingerprint": member_fp,
            "rule_version_matches_cluster": (None if member_fp is None or snapshot_fp is None else member_fp == snapshot_fp),
            "matched_fields": dict(m.matched_fields or {}),
            "reason": _membership_reason_from_membership(alerts_by_id.get(m.alert_id), m) if m.alert_id in alerts_by_id else (m.reason or {}),
            "why": f"Alert {m.alert_id} satisfies rule {m.rule_id} with {', '.join(f'{k}={v}' for k, v in (m.matched_fields or {}).items())} and created_at {_iso(m.alert_created_at)} inside time bucket [{_iso(cluster.time_bucket_start)}, {_iso(cluster.time_bucket_end)}).",
        })
    return {
        "cluster_id": cluster.cluster_id,
        "entity_id": cluster.entity_id,
        "entity_label": entity_label,
        "matched_rule": {
            "rule_id": cluster.rule_id,
            "rule_name": cluster.rule_name,
            "rule_snapshot": rule_snapshot,
            "rule_fingerprint": snapshot_fp,
            "rule_changed_since_creation": rule_changed,
            "current_rule_fingerprint": current_fp,
            "current_rule_name": current_rule.name if current_rule is not None else None,
            "current_rule_updated_at": _iso(current_rule.updated_at) if current_rule is not None else None,
            "group_by": list(cluster.group_by or []),
            "match_criteria": base_reason.get("match_criteria") or rule_snapshot.get("match_criteria") or {},
            "severity_filter": base_reason.get("severity_filter") or rule_snapshot.get("severity_filter") or [],
        },
        "group_by": list(cluster.group_by or []),
        "shared_fields": {
            field: {"field": field, "values": list(values), "display": f"{field}=" + ", ".join(values)}
            for field, values in (cluster.group_values or {}).items()
        },
        "matching_values": {field: list(values) for field, values in (cluster.group_values or {}).items()},
        "time_window": {
            "hours": cluster.time_window_hours,
            "start": _iso(cluster.time_bucket_start),
            "end": _iso(cluster.time_bucket_end),
            "timezone": "UTC",
            "boundary_policy": "half-open [start, end); epoch-aligned UTC fixed window derived from alert.created_at",
        },
        "dedupe_key": cluster.dedupe_key,
        "group_key": cluster.group_key,
        "memberships": membership_items,
        "causal_inference": False,
        "llm_used": False,
        "basis": "Deterministic explanation derived from stored cluster rule snapshot, matched group_by values, validated alert reference fields and the UTC time-window bucket. The cluster's rule configuration fingerprint identifies the configuration version captured when the cluster was created; the current rule configuration is compared read-only and does not alter historical clusters. Each membership stores the configuration fingerprint it joined under. No LLM, semantic inference or causal claim is used.",
    }


def _build_cluster_graph(cluster: A6AlertCluster, memberships: list[A6AlertClusterMembership],
                         alerts_by_id: dict[str, A6Alert]) -> dict:
    member_alerts = [(m, alerts_by_id[m.alert_id]) for m in memberships if m.alert_id in alerts_by_id]
    nodes: list[dict] = []
    edges: list[dict] = []
    if not member_alerts:
        return {"nodes": [], "edges": [], "node_count": 0, "edge_count": 0,
                "signal_edge_counts": {}, "basis": "No present member alerts to display."}
    anchor_m, anchor = member_alerts[0]
    anchor_node_id = f"alert:{anchor.alert_id}"
    for idx, (m, a) in enumerate(member_alerts):
        priority = str(a.priority or "")
        nodes.append({
            "id": f"alert:{a.alert_id}",
            "node_type": "ALERT",
            "alert_id": a.alert_id,
            "role": "SOURCE" if idx == 0 else "RELATED",
            "title": a.title or "",
            "severity": a.severity or "UNKNOWN",
            "status": a.status or "",
            "priority": priority,
            "priority_label": alerts_mod.PRIORITY_LABELS.get(priority, priority),
            "impact_level": a.impact_level or "UNKNOWN",
            "created_at": _iso(a.created_at),
            "entity_id": cluster.entity_id,
            "match_classification": "CLUSTER_MEMBERSHIP",
            "matching_signals": ["CLUSTER_MEMBERSHIP"],
            "shared_reference_count": len(cluster.group_by or []),
        })
    refs = [{"ref_type": "CLUSTER_RULE", "ref_id": cluster.rule_id}] + [
        {"ref_type": "CLUSTER_GROUP_FIELD", "ref_id": f"{field}=" + ",".join(values)}
        for field, values in (cluster.group_values or {}).items()
    ]
    for m, a in member_alerts[1:]:
        edges.append({
            "id": f"{anchor_node_id}->alert:{a.alert_id}:CLUSTER_MEMBERSHIP",
            "source": anchor_node_id,
            "target": f"alert:{a.alert_id}",
            "source_alert_id": anchor.alert_id,
            "target_alert_id": a.alert_id,
            "signal": "CLUSTER_MEMBERSHIP",
            "classification": "CLUSTER_MEMBERSHIP",
            "is_contextual": False,
            "references": refs,
            "reference_count": len(refs),
        })
    return {
        "nodes": nodes,
        "edges": edges,
        "node_count": len(nodes),
        "edge_count": len(edges),
        "signal_edge_counts": {"CLUSTER_MEMBERSHIP": len(edges)} if edges else {},
        "anchor_alert_id": anchor.alert_id,
        "rule_id": cluster.rule_id,
        "group_by": list(cluster.group_by or []),
        "group_values": dict(cluster.group_values or {}),
        "basis": "Graph nodes are actual member alerts of this cluster (enterprise-scoped); every edge represents a persisted A6AlertClusterMembership row from the anchor member to another member and carries the matched cluster rule/group fields. No inferred or decorative edges are added.",
    }


def _build_timeline(cluster: A6AlertCluster, memberships: list[A6AlertClusterMembership],
                    alerts_by_id: dict[str, A6Alert], esc: A6AlertClusterEscalation | None) -> list[dict]:
    events: list[tuple[float, int, str, dict]] = []

    def add(at: datetime | None, rank: int, event_type: str, data: dict) -> None:
        aware = _aware(at)
        if aware is None:
            return
        events.append((aware.timestamp(), rank, f"{event_type}:{data.get('alert_id') or data.get('case_id') or data.get('cluster_id') or ''}", {
            "event_type": event_type, "at": _iso(aware), **data,
        }))

    add(cluster.created_at, 0, "CLUSTER_CREATED", {
        "cluster_id": cluster.cluster_id, "rule_id": cluster.rule_id, "rule_name": cluster.rule_name,
        "actor": cluster.created_by,
        "note": f"Cluster created by rule {cluster.rule_id} for {cluster.group_key} in window {_iso(cluster.time_bucket_start)} → {_iso(cluster.time_bucket_end)}.",
    })
    for m in memberships:
        a = alerts_by_id.get(m.alert_id)
        add(m.joined_at, 1, "ALERT_JOINED", {
            "alert_id": m.alert_id,
            "title": a.title if a else None,
            "matched_fields": dict(m.matched_fields or {}),
            "alert_created_at": _iso(m.alert_created_at),
            "note": "Alert joined cluster: matches rule and identical group values inside the UTC time-window bucket.",
        })
    if esc is not None:
        add(esc.created_at, 2, "CLUSTER_ESCALATED", {
            "case_id": esc.case_id, "escalation_id": esc.escalation_id, "actor": esc.actor,
            "reason": esc.reason, "selected_alert_ids": list(esc.selected_alert_ids or []),
            "note": f"Cluster escalated to investigation case {esc.case_id}.",
        })
    if cluster.closed_at is not None:
        add(cluster.closed_at, 3, "CLUSTER_CLOSED", {
            "actor": cluster.closed_by, "reason": cluster.close_reason,
            "note": cluster.close_reason or "Cluster closed.",
        })
    events.sort(key=lambda x: (x[0], x[1], x[2]))
    return [e[3] for e in events]


# ---------------------------------------------------------------------------------------------
# Cluster reads / list / detail / graph / explainability
# ---------------------------------------------------------------------------------------------
def _get_cluster_row(db: Session, cluster_id: str) -> A6AlertCluster:
    c = db.query(A6AlertCluster).filter(A6AlertCluster.cluster_id == cluster_id).first()
    if c is None:
        raise LookupError(f"alert cluster not found: {cluster_id}")
    return c


def list_clusters(db: Session, entity_id: str | None = None, status: str | None = None,
                  rule_id: str | None = None, severity: str | None = None, q: str | None = None,
                  from_date: str | None = None, to_date: str | None = None, sort: str = "latest_desc",
                  limit: int = DEFAULT_LIST_LIMIT, offset: int = 0) -> dict:
    if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1 or limit > MAX_LIST_LIMIT:
        raise ValueError(f"limit must be an integer between 1 and {MAX_LIST_LIMIT}")
    if isinstance(offset, bool) or not isinstance(offset, int) or offset < 0:
        raise ValueError("offset must be a non-negative integer")
    if status:
        status = status.strip().upper()
        if status not in CLUSTER_STATUSES:
            raise ValueError(f"status must be one of {CLUSTER_STATUSES}")
    if severity:
        severity = severity.strip().upper()
        if severity not in alerts_mod.SEVERITIES:
            raise ValueError(f"severity must be one of {alerts_mod.SEVERITIES}")
    if sort not in ("latest_desc", "first_asc", "severity_desc", "member_count_desc", "updated_desc"):
        raise ValueError("sort must be one of ['latest_desc', 'first_asc', 'severity_desc', 'member_count_desc', 'updated_desc']")
    from_d = core.parse_date(from_date) if from_date else None
    to_d = core.parse_date(to_date) if to_date else None
    if from_d and to_d and from_d > to_d:
        raise ValueError("from_date must not be after to_date")
    ql = (q or "").strip().lower()

    query = db.query(A6AlertCluster)
    if entity_id:
        query = query.filter(A6AlertCluster.entity_id == entity_id)
    if rule_id:
        query = query.filter(A6AlertCluster.rule_id == rule_id)
    clusters = query.order_by(A6AlertCluster.id.asc()).all()
    memberships_by = _load_memberships(db, [c.cluster_id for c in clusters])
    alerts_by = _load_cluster_alerts(db, memberships_by)
    escalations = _load_escalations(db, [c.cluster_id for c in clusters])
    cases_by = _load_cases(db, list(escalations.values()))
    entity_labels: dict[str, str] = {}

    def label_for(eid: str) -> str:
        if eid not in entity_labels:
            entity_labels[eid] = _cluster_entity_label(db, eid)
        return entity_labels[eid]

    summaries: list[dict] = []
    for c in clusters:
        ms = memberships_by.get(c.cluster_id, [])
        alerts = [alerts_by[m.alert_id] for m in ms if m.alert_id in alerts_by]
        # Date range: cluster's alert activity overlaps [from_date, to_date]
        if from_d or to_d:
            first = _aware(c.first_alert_at) or _aware(c.created_at)
            latest = _aware(c.latest_alert_at) or _aware(c.created_at)
            if from_d:
                start_dt = datetime.combine(from_d, time.min, tzinfo=timezone.utc)
                if latest is not None and latest < start_dt:
                    continue
            if to_d:
                end_dt = datetime.combine(to_d, time.max, tzinfo=timezone.utc)
                if first is not None and first > end_dt:
                    continue
        if severity and not any((a.severity or "").upper() == severity for a in alerts):
            continue
        if ql:
            hay = " ".join([
                c.cluster_id, c.entity_id, c.title or "", c.rule_id, c.rule_name or "",
                c.group_key or "", c.dedupe_key,
                *[m.alert_id for m in ms],
                *[(a.title or "") for a in alerts],
            ]).lower()
            if ql not in hay:
                continue
        esc = escalations.get(c.cluster_id)
        case = cases_by.get(esc.case_id) if esc else None
        summaries.append(_cluster_summary(c, ms, alerts_by, label_for(c.entity_id), esc, case))

    # Status counts over the entity/rule/search/date/severity filtered set (before status filter).
    status_counts = {s: 0 for s in CLUSTER_STATUSES}
    for s in summaries:
        status_counts[s["status"]] = status_counts.get(s["status"], 0) + 1
    filtered = [s for s in summaries if not status or s["status"] == status]

    def ts(v: Any) -> float:
        if not v:
            return 0.0
        try:
            dt = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.timestamp()
        except Exception:
            return 0.0

    def max_sev(s: dict) -> int:
        vals = [SEVERITY_RANK.get(k, 0) for k, n in (s.get("severity_distribution") or {}).items() if n]
        return max(vals) if vals else 0

    if sort == "latest_desc":
        filtered.sort(key=lambda s: (-ts(s.get("latest_alert_at")), s["cluster_id"]))
    elif sort == "first_asc":
        filtered.sort(key=lambda s: (ts(s.get("first_alert_at")), s["cluster_id"]))
    elif sort == "severity_desc":
        filtered.sort(key=lambda s: (-max_sev(s), -ts(s.get("latest_alert_at")), s["cluster_id"]))
    elif sort == "member_count_desc":
        filtered.sort(key=lambda s: (-int(s.get("member_count") or 0), -ts(s.get("latest_alert_at")), s["cluster_id"]))
    else:  # updated_desc
        filtered.sort(key=lambda s: (-ts(s.get("updated_at")), s["cluster_id"]))

    total = len(filtered)
    page = filtered[offset:offset + limit]
    return {
        "items": page,
        "total": total,
        "limit": limit,
        "offset": offset,
        "returned": len(page),
        "has_more": offset + len(page) < total,
        "statuses": CLUSTER_STATUSES,
        "status_counts": status_counts,
        "filters": {"entity_id": entity_id, "status": status, "rule_id": rule_id, "severity": severity,
                    "q": q or None, "from_date": from_date, "to_date": to_date, "sort": sort},
        "basis": "Persisted Agent 6 alert clusters only. Member counts, severity distribution, priority summary and case association are derived from stored cluster membership, alert and escalation rows; nothing is fabricated.",
    }


def _cluster_detail_bundle(db: Session, cluster: A6AlertCluster) -> dict:
    memberships = (
        db.query(A6AlertClusterMembership)
        .filter(A6AlertClusterMembership.cluster_id == cluster.cluster_id)
        .order_by(A6AlertClusterMembership.joined_at.asc(), A6AlertClusterMembership.id.asc()).all()
    )
    alerts_by = _load_cluster_alerts(db, {cluster.cluster_id: memberships})
    esc = db.query(A6AlertClusterEscalation).filter(A6AlertClusterEscalation.cluster_id == cluster.cluster_id).first()
    case = db.query(A6InvestigationCase).filter(A6InvestigationCase.case_id == esc.case_id).first() if esc else None
    latest_attempt = (
        db.query(A6AlertClusterEscalationAttempt)
        .filter(A6AlertClusterEscalationAttempt.cluster_id == cluster.cluster_id)
        .order_by(A6AlertClusterEscalationAttempt.id.desc()).first()
    )
    current_rule = db.query(A6AlertClusterRule).filter(A6AlertClusterRule.rule_id == cluster.rule_id).first()
    entity_label = _cluster_entity_label(db, cluster.entity_id)
    members = [_alert_summary(alerts_by.get(m.alert_id), m, entity_label) for m in memberships]
    alerts_present = [a for a in alerts_by.values()]
    summary = _cluster_summary(cluster, memberships, alerts_by, entity_label, esc, case)
    explainability = _build_explainability(cluster, memberships, alerts_by, entity_label, current_rule)
    graph = _build_cluster_graph(cluster, memberships, alerts_by)
    timeline = _build_timeline(cluster, memberships, alerts_by, esc)
    return {
        "cluster": summary,
        "cluster_id": cluster.cluster_id,
        "entity_id": cluster.entity_id,
        "entity_label": entity_label,
        "status": cluster.status,
        "rule": {
            "rule_id": cluster.rule_id,
            "rule_name": cluster.rule_name,
            "rule_snapshot": cluster.rule_snapshot or {},
            "rule_fingerprint": explainability["matched_rule"].get("rule_fingerprint"),
            "rule_changed_since_creation": explainability["matched_rule"].get("rule_changed_since_creation", False),
            "current_rule": ({
                "rule_id": current_rule.rule_id,
                "rule_name": current_rule.name,
                "rule_fingerprint": rule_config_fingerprint(current_rule),
                "updated_at": _iso(current_rule.updated_at),
            } if current_rule is not None else None),
        },
        "member_count": len(memberships),
        "severity_distribution": _severity_distribution(alerts_present),
        "priority_summary": _priority_summary(alerts_present),
        "shared_attributes": explainability["shared_fields"],
        "matching_values": explainability["matching_values"],
        "time_window": explainability["time_window"],
        "dedupe_key": cluster.dedupe_key,
        "group_key": cluster.group_key,
        "group_by": list(cluster.group_by or []),
        "previous_cluster_id": cluster.previous_cluster_id,
        "members": members,
        "explainability": explainability,
        "graph": graph,
        "timeline": timeline,
        "case_association": case_association_dict(cluster, esc, case, latest_attempt),
        "basis": "Cluster detail is derived from stored Agent 6 cluster, membership, alert, escalation/audit and case association records (read-only). Original alerts remain independent and unchanged by clustering.",
    }


def get_cluster(db: Session, cluster_id: str) -> dict:
    cluster = _get_cluster_row(db, cluster_id)
    return _cluster_detail_bundle(db, cluster)


def cluster_members(db: Session, cluster_id: str) -> dict:
    cluster = _get_cluster_row(db, cluster_id)
    memberships = (
        db.query(A6AlertClusterMembership)
        .filter(A6AlertClusterMembership.cluster_id == cluster.cluster_id)
        .order_by(A6AlertClusterMembership.joined_at.asc(), A6AlertClusterMembership.id.asc()).all()
    )
    alerts_by = _load_cluster_alerts(db, {cluster.cluster_id: memberships})
    label = _cluster_entity_label(db, cluster.entity_id)
    items = [_alert_summary(alerts_by.get(m.alert_id), m, label) for m in memberships]
    return {"cluster_id": cluster.cluster_id, "entity_id": cluster.entity_id, "entity_label": label,
            "items": items, "total": len(items),
            "basis": "Member alerts are the original stored Agent 6 alerts linked through persisted cluster membership rows; clustering does not delete or modify them."}


def cluster_graph(db: Session, cluster_id: str) -> dict:
    cluster = _get_cluster_row(db, cluster_id)
    memberships = (
        db.query(A6AlertClusterMembership)
        .filter(A6AlertClusterMembership.cluster_id == cluster.cluster_id)
        .order_by(A6AlertClusterMembership.joined_at.asc(), A6AlertClusterMembership.id.asc()).all()
    )
    alerts_by = _load_cluster_alerts(db, {cluster.cluster_id: memberships})
    return {"cluster_id": cluster.cluster_id, "entity_id": cluster.entity_id,
            "graph": _build_cluster_graph(cluster, memberships, alerts_by)}


def cluster_explainability(db: Session, cluster_id: str) -> dict:
    cluster = _get_cluster_row(db, cluster_id)
    memberships = (
        db.query(A6AlertClusterMembership)
        .filter(A6AlertClusterMembership.cluster_id == cluster.cluster_id)
        .order_by(A6AlertClusterMembership.joined_at.asc(), A6AlertClusterMembership.id.asc()).all()
    )
    alerts_by = _load_cluster_alerts(db, {cluster.cluster_id: memberships})
    current_rule = db.query(A6AlertClusterRule).filter(A6AlertClusterRule.rule_id == cluster.rule_id).first()
    return _build_explainability(cluster, memberships, alerts_by, _cluster_entity_label(db, cluster.entity_id), current_rule)


def close_cluster(db: Session, cluster_id: str, payload: dict | None = None) -> dict:
    cluster = _get_cluster_row(db, cluster_id)
    data = payload or {}
    if cluster.status == "CLOSED":
        raise RuntimeError(f"alert cluster {cluster_id} is already closed")
    reason = data.get("reason")
    reason = str(reason).strip() if reason is not None and str(reason).strip() else None
    if reason and len(reason) > 2000:
        raise ValueError("reason must be at most 2000 characters")
    actor = data.get("actor")
    actor = str(actor).strip() if actor is not None and str(actor).strip() else None
    if cluster.status == "ESCALATED":
        esc = db.query(A6AlertClusterEscalation).filter(A6AlertClusterEscalation.cluster_id == cluster_id).first()
        case = db.query(A6InvestigationCase).filter(A6InvestigationCase.case_id == esc.case_id).first() if esc else None
        if case is None:
            raise RuntimeError(f"alert cluster {cluster_id} is ESCALATED but its linked case is missing; cannot close safely")
        if case.status not in ("COMPLETED", "CANCELLED"):
            raise RuntimeError(f"alert cluster {cluster_id} is ESCALATED; it can be closed only after linked case {case.case_id} is COMPLETED or CANCELLED (current case status: {case.status})")
    now = _now()
    cluster.status = "CLOSED"
    cluster.closed_at = now
    cluster.closed_by = actor
    cluster.close_reason = reason
    cluster.updated_at = now
    db.commit()
    db.refresh(cluster)
    return get_cluster(db, cluster_id)
