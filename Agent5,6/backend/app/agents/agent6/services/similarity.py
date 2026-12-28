"""Agent 6 — Module 4 Similar Alert Detection & Relationship Intelligence (A6-02).

Deterministic, explainable, read-only similarity between alerts **within the same enterprise**.
The matching concepts are independently adapted from DFIR-IRIS research
(``AlertSimilarity`` / ``SimilarAlertsCache`` / ``register_related_alerts`` /
``_build_related_alerts_graph`` / ``alerts_get_related``) documented in
``docs/agent6/open_source_research`` — no IRIS code is copied or imported.

Design rules:
- matching uses only structured references already stored on Agent 6 alert rows:
  shared event IDs, shared evidence IDs, shared facility IDs, same impact assessment /
  assessment snapshot, same trigger rule ID, plus same-enterprise context;
- shared references are validated against existing Agent 5 / Agent 6 records (read-only)
  and scoped to the source alert's enterprise — missing or cross-enterprise references never
  create a relationship;
- no LLM, no semantic text similarity, no opaque score; every relationship carries the actual
  shared references and neutral, non-causal correlation reasons;
- no database writes / schema changes; results are computed on demand per request (no cache
  table), so results can never be stale after alert changes;
- deterministic ordering and deduplicated shared references.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.agents.agent5.models.corporate_entities import (
    AssessmentSnapshot,
    CorporateRiskEvent,
    Evidence,
)
from app.agents.agent6.models import (
    A6Alert,
    A6AlertRule,
    A6CreditFacility,
    A6ImpactAssessment,
)
from app.agents.agent6.services import alerts as alerts_mod
from app.agents.agent6.services import core

# ---------------------------------------------------------------------------------------------
# Matching signal constants
# ---------------------------------------------------------------------------------------------
SIGNAL_EVENT_MATCH = "EVENT_MATCH"
SIGNAL_EVIDENCE_MATCH = "EVIDENCE_MATCH"
SIGNAL_FACILITY_MATCH = "FACILITY_MATCH"
SIGNAL_SAME_IMPACT = "SAME_IMPACT"
SIGNAL_SAME_TRIGGER_RULE = "SAME_TRIGGER_RULE"
SIGNAL_SAME_ENTERPRISE = "SAME_ENTERPRISE"

# Canonical signal order used for matching_signals, correlation_reasons and graph edges.
SIGNAL_ORDER = [
    SIGNAL_EVENT_MATCH,
    SIGNAL_EVIDENCE_MATCH,
    SIGNAL_FACILITY_MATCH,
    SIGNAL_SAME_IMPACT,
    SIGNAL_SAME_TRIGGER_RULE,
    SIGNAL_SAME_ENTERPRISE,
]
DIRECT_SIGNAL_ORDER = [SIGNAL_EVENT_MATCH, SIGNAL_EVIDENCE_MATCH, SIGNAL_FACILITY_MATCH, SIGNAL_SAME_IMPACT, SIGNAL_SAME_TRIGGER_RULE]
CONTEXTUAL_SIGNALS = {SIGNAL_SAME_ENTERPRISE}
STRONG_SIGNALS = {SIGNAL_EVENT_MATCH, SIGNAL_EVIDENCE_MATCH, SIGNAL_FACILITY_MATCH, SIGNAL_SAME_IMPACT}
MODERATE_SIGNALS = {SIGNAL_SAME_TRIGGER_RULE}

CLASS_STRONG = "STRONG"
CLASS_MODERATE = "MODERATE"
CLASS_CONTEXTUAL = "CONTEXTUAL"
CLASSIFICATION_ORDER = [CLASS_STRONG, CLASS_MODERATE, CLASS_CONTEXTUAL]
CLASSIFICATION_RANK = {CLASS_STRONG: 0, CLASS_MODERATE: 1, CLASS_CONTEXTUAL: 2}

DIRECT_CLASSIFICATION = "DIRECT"
CONTEXTUAL_CLASSIFICATION = "CONTEXTUAL"

DEFAULT_LIMIT = 50
MAX_LIMIT = 200

# Keys used for shared reference aggregation (all values are sorted unique id lists).
REF_KEYS = [
    "event_ids",
    "evidence_ids",
    "facility_ids",
    "impact_ids",
    "assessment_snapshot_ids",
    "trigger_rule_ids",
]


# ---------------------------------------------------------------------------------------------
# Reference extraction helpers
# ---------------------------------------------------------------------------------------------
def _clean_ids(values: Any) -> list[str]:
    """Return sorted unique non-empty string IDs from a stored reference list (defensive)."""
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


def _rule_ids(alert: A6Alert) -> list[str]:
    """Non-empty trigger ``rule_id`` values from ``trigger_rules`` (defensive; rule_type alone is not an ID)."""
    rules = getattr(alert, "trigger_rules", None) or []
    if not isinstance(rules, (list, tuple)):
        return []
    out: set[str] = set()
    for r in rules:
        if isinstance(r, dict):
            rid = r.get("rule_id")
            if rid is not None and str(rid).strip():
                out.add(str(rid).strip())
    return sorted(out)


def _single_id(alert: A6Alert, attr: str) -> list[str]:
    v = getattr(alert, attr, None)
    if v is None:
        return []
    s = str(v).strip()
    return [s] if s else []


def _entity_id(alert: A6Alert) -> str:
    v = getattr(alert, "entity_id", None)
    return str(v).strip() if v is not None and str(v).strip() else ""


def _alert_id(alert: A6Alert) -> str:
    v = getattr(alert, "alert_id", None)
    return str(v).strip() if v is not None and str(v).strip() else ""


def reference_sets(alert: A6Alert) -> dict[str, list[str]]:
    """Normalised reference sets recorded on one alert (deduplicated, sorted, missing ignored)."""
    return {
        "event_ids": _clean_ids(getattr(alert, "linked_event_ids", None)),
        "evidence_ids": _clean_ids(getattr(alert, "linked_evidence_ids", None)),
        "facility_ids": _clean_ids(getattr(alert, "linked_facility_ids", None)),
        "impact_ids": _single_id(alert, "impact_id"),
        "assessment_snapshot_ids": _single_id(alert, "assessment_snapshot_id"),
        "trigger_rule_ids": _rule_ids(alert),
    }


def _shared_raw(source: A6Alert, candidate: A6Alert) -> dict[str, list[str]]:
    s = reference_sets(source)
    c = reference_sets(candidate)
    return {key: sorted(set(s[key]) & set(c[key])) for key in REF_KEYS}


def collect_shared_ids(source: A6Alert, candidates: list[A6Alert]) -> dict[str, set[str]]:
    """Union of all shared reference IDs across same-enterprise candidates (for batched validation)."""
    agg: dict[str, set[str]] = {key: set() for key in REF_KEYS}
    for c in candidates:
        for key, values in _shared_raw(source, c).items():
            agg[key].update(values)
    return agg


def existing_reference_ids(db: Session, entity_id: str, shared: dict[str, set[str]]) -> dict[str, set[str]]:
    """Validate shared reference IDs against existing records (read-only, batched, enterprise-scoped).

    Events, evidence (via its event), facilities, impact assessments and assessment snapshots
    must exist *and* belong to the source alert's enterprise. Trigger rules must exist in
    ``a6_alert_rules`` (global Agent 6 rule table). IDs that do not resolve to an existing
    record are dropped and can never create a relationship.
    """
    out: dict[str, set[str]] = {key: set() for key in REF_KEYS}
    if not entity_id:
        return out

    if shared.get("event_ids"):
        rows = (
            db.query(CorporateRiskEvent.event_id)
            .filter(CorporateRiskEvent.event_id.in_(sorted(shared["event_ids"])), CorporateRiskEvent.entity_id == entity_id)
            .all()
        )
        out["event_ids"] = {r[0] for r in rows}
    if shared.get("evidence_ids"):
        rows = (
            db.query(Evidence.evidence_id)
            .join(CorporateRiskEvent, Evidence.event_id == CorporateRiskEvent.event_id)
            .filter(Evidence.evidence_id.in_(sorted(shared["evidence_ids"])), CorporateRiskEvent.entity_id == entity_id)
            .all()
        )
        out["evidence_ids"] = {r[0] for r in rows}
    if shared.get("facility_ids"):
        rows = (
            db.query(A6CreditFacility.facility_id)
            .filter(A6CreditFacility.facility_id.in_(sorted(shared["facility_ids"])), A6CreditFacility.entity_id == entity_id)
            .all()
        )
        out["facility_ids"] = {r[0] for r in rows}
    if shared.get("impact_ids"):
        rows = (
            db.query(A6ImpactAssessment.impact_id)
            .filter(A6ImpactAssessment.impact_id.in_(sorted(shared["impact_ids"])), A6ImpactAssessment.entity_id == entity_id)
            .all()
        )
        out["impact_ids"] = {r[0] for r in rows}
    if shared.get("assessment_snapshot_ids"):
        rows = (
            db.query(AssessmentSnapshot.snapshot_id)
            .filter(AssessmentSnapshot.snapshot_id.in_(sorted(shared["assessment_snapshot_ids"])), AssessmentSnapshot.entity_id == entity_id)
            .all()
        )
        out["assessment_snapshot_ids"] = {r[0] for r in rows}
    if shared.get("trigger_rule_ids"):
        rows = db.query(A6AlertRule.rule_id).filter(A6AlertRule.rule_id.in_(sorted(shared["trigger_rule_ids"]))).all()
        out["trigger_rule_ids"] = {r[0] for r in rows}
    return out


# ---------------------------------------------------------------------------------------------
# Deterministic pair evaluation
# ---------------------------------------------------------------------------------------------
def _ref(ref_type: str, ref_id: str) -> dict:
    return {"ref_type": ref_type, "ref_id": ref_id}


def _reason(signal: str, classification: str, references: list[dict], message: str) -> dict:
    return {
        "signal": signal,
        "classification": classification,
        "references": references,
        "reference_count": len(references),
        "message": message,
    }


def _created_ts(value: Any) -> float:
    if isinstance(value, datetime):
        dt = alerts_mod.aware(value)
        return dt.timestamp() if dt is not None else 0.0
    if value is None:
        return 0.0
    try:
        s = str(value).strip()
        if not s:
            return 0.0
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.timestamp()
    except Exception:
        return 0.0


def evaluate_pair(source: A6Alert, candidate: A6Alert, existing_refs: dict[str, set[str]],
                  *, include_contextual_matches: bool = True) -> dict | None:
    """Evaluate one same-enterprise alert pair deterministically.

    Returns a related-alert record or ``None`` when the pair is not related (different
    enterprise, self, or only same-enterprise context when contextual matches are excluded).
    ``existing_refs`` contains validated existing reference IDs (see ``existing_reference_ids``).
    """
    source_entity = _entity_id(source)
    candidate_entity = _entity_id(candidate)
    source_id = _alert_id(source)
    candidate_id = _alert_id(candidate)
    # Fail closed: enterprise isolation, self-exclusion and missing identifiers.
    if not source_entity or not candidate_entity or source_entity != candidate_entity:
        return None
    if not source_id or not candidate_id or candidate_id == source_id:
        return None

    def existing(key: str, values: list[str]) -> list[str]:
        allowed = existing_refs.get(key) or set()
        return sorted({v for v in values if v in allowed})

    raw = _shared_raw(source, candidate)
    event_ids = existing("event_ids", raw["event_ids"])
    evidence_ids = existing("evidence_ids", raw["evidence_ids"])
    facility_ids = existing("facility_ids", raw["facility_ids"])
    impact_ids = existing("impact_ids", raw["impact_ids"])
    snapshot_ids = existing("assessment_snapshot_ids", raw["assessment_snapshot_ids"])
    rule_ids = existing("trigger_rule_ids", raw["trigger_rule_ids"])

    matching_signals: list[str] = []
    reasons: list[dict] = []

    if event_ids:
        matching_signals.append(SIGNAL_EVENT_MATCH)
        reasons.append(_reason(
            SIGNAL_EVENT_MATCH, DIRECT_CLASSIFICATION,
            [_ref("EVENT", i) for i in event_ids],
            f"Both alerts reference shared risk event(s): {', '.join(event_ids)}.",
        ))
    if evidence_ids:
        matching_signals.append(SIGNAL_EVIDENCE_MATCH)
        reasons.append(_reason(
            SIGNAL_EVIDENCE_MATCH, DIRECT_CLASSIFICATION,
            [_ref("EVIDENCE", i) for i in evidence_ids],
            f"Both alerts reference shared evidence record(s): {', '.join(evidence_ids)}.",
        ))
    if facility_ids:
        matching_signals.append(SIGNAL_FACILITY_MATCH)
        reasons.append(_reason(
            SIGNAL_FACILITY_MATCH, DIRECT_CLASSIFICATION,
            [_ref("FACILITY", i) for i in facility_ids],
            f"Both alerts concern shared banking facility record(s): {', '.join(facility_ids)}.",
        ))
    if impact_ids or snapshot_ids:
        matching_signals.append(SIGNAL_SAME_IMPACT)
        impact_reasons: list[str] = []
        refs: list[dict] = []
        if impact_ids:
            impact_reasons.append(f"same Agent 6 impact assessment: {', '.join(impact_ids)}")
            refs.extend(_ref("IMPACT", i) for i in impact_ids)
        if snapshot_ids:
            impact_reasons.append(f"same assessment snapshot: {', '.join(snapshot_ids)}")
            refs.extend(_ref("ASSESSMENT_SNAPSHOT", i) for i in snapshot_ids)
        reasons.append(_reason(
            SIGNAL_SAME_IMPACT, DIRECT_CLASSIFICATION, refs,
            f"Both alerts reference the {' and the '.join(impact_reasons)}.",
        ))
    if rule_ids:
        matching_signals.append(SIGNAL_SAME_TRIGGER_RULE)
        reasons.append(_reason(
            SIGNAL_SAME_TRIGGER_RULE, DIRECT_CLASSIFICATION,
            [_ref("TRIGGER_RULE", i) for i in rule_ids],
            f"Both alerts were generated by the same alert trigger rule: {', '.join(rule_ids)}.",
        ))

    direct_signals = list(matching_signals)

    # SAME_ENTERPRISE is always recorded as contextual supporting information for same-enterprise
    # pairs; it is never counted as a shared reference and never implies similarity by itself.
    matching_signals.append(SIGNAL_SAME_ENTERPRISE)
    reasons.append(_reason(
        SIGNAL_SAME_ENTERPRISE, CONTEXTUAL_CLASSIFICATION,
        [_ref("ENTERPRISE", source_entity)],
        f"Both alerts concern the same enterprise ({source_entity}) — contextual information only, "
        "not a direct shared-reference match.",
    ))

    if not direct_signals and not include_contextual_matches:
        return None

    if any(s in STRONG_SIGNALS for s in direct_signals):
        classification = CLASS_STRONG
    elif any(s in MODERATE_SIGNALS for s in direct_signals):
        classification = CLASS_MODERATE
    else:
        classification = CLASS_CONTEXTUAL

    shared_reference_count = sum(r["reference_count"] for r in reasons if r["signal"] in DIRECT_SIGNAL_ORDER)
    direct_signal_count = len(direct_signals)

    priority = str(getattr(candidate, "priority", "") or "")
    return {
        "alert_id": candidate_id,
        "alert_reference": candidate_id,
        "entity_id": candidate_entity,
        "enterprise_id": candidate_entity,
        "title": str(getattr(candidate, "title", "") or ""),
        "severity": str(getattr(candidate, "severity", "") or "UNKNOWN"),
        "priority": priority,
        "priority_label": alerts_mod.PRIORITY_LABELS.get(priority, priority),
        "urgency": str(getattr(candidate, "urgency", "") or ""),
        "status": str(getattr(candidate, "status", "") or ""),
        "impact_level": str(getattr(candidate, "impact_level", "") or "UNKNOWN"),
        "created_at": core.iso(getattr(candidate, "created_at", None)),
        "matching_signals": matching_signals,
        "correlation_reasons": reasons,
        "shared_reference_count": shared_reference_count,
        "direct_signal_count": direct_signal_count,
        "matching_signal_count": len(matching_signals),
        "match_classification": classification,
        "direct_match": direct_signal_count > 0,
        "contextual_only": direct_signal_count == 0,
        "shared_references": {
            "event_ids": event_ids,
            "evidence_ids": evidence_ids,
            "facility_ids": facility_ids,
            "impact_ids": impact_ids,
            "assessment_snapshot_ids": snapshot_ids,
            "trigger_rule_ids": rule_ids,
        },
        # Internal sort helper; removed from the public payload by the caller.
        "_created_ts": _created_ts(getattr(candidate, "created_at", None)),
    }


def _sort_key(item: dict) -> tuple:
    return (
        CLASSIFICATION_RANK.get(item["match_classification"], 9),
        -int(item["shared_reference_count"]),
        -int(item["direct_signal_count"]),
        -float(item.get("_created_ts") or 0.0),
        str(item["alert_id"]),
    )


def sort_related(items: list[dict]) -> list[dict]:
    """Deterministic ordering: classification (STRONG→MODERATE→CONTEXTUAL), shared refs desc,
    direct signals desc, created_at desc, alert_id asc. Strips internal fields."""
    ordered = sorted(items, key=_sort_key)
    for it in ordered:
        it.pop("_created_ts", None)
    return ordered


def build_similarity_items(source: A6Alert, candidates: list[A6Alert], existing_refs: dict[str, set[str]],
                           *, include_contextual_matches: bool = True) -> list[dict]:
    """Pure matching: evaluate all candidates against source, deduplicate by alert_id and sort."""
    by_id: dict[str, dict] = {}
    for c in candidates:
        item = evaluate_pair(source, c, existing_refs, include_contextual_matches=include_contextual_matches)
        if item is None:
            continue
        cid = item["alert_id"]
        if cid not in by_id:
            by_id[cid] = item
    return sort_related(list(by_id.values()))


# ---------------------------------------------------------------------------------------------
# Relationship graph payload (IRIS _build_related_alerts_graph / alerts_get_related concept)
# ---------------------------------------------------------------------------------------------
def _alert_node(alert: A6Alert, *, role: str, entity_id: str) -> dict:
    aid = _alert_id(alert)
    priority = str(getattr(alert, "priority", "") or "")
    return {
        "id": f"alert:{aid}",
        "node_type": "ALERT",
        "alert_id": aid,
        "role": role,
        "title": str(getattr(alert, "title", "") or ""),
        "severity": str(getattr(alert, "severity", "") or "UNKNOWN"),
        "status": str(getattr(alert, "status", "") or ""),
        "priority": priority,
        "priority_label": alerts_mod.PRIORITY_LABELS.get(priority, priority),
        "impact_level": str(getattr(alert, "impact_level", "") or "UNKNOWN"),
        "created_at": core.iso(getattr(alert, "created_at", None)),
        "entity_id": entity_id,
    }


def build_relationship_graph(source: A6Alert, related_items: list[dict], entity_id: str) -> dict:
    """Build a deterministic nodes/edges payload from real related-alert records.

    Nodes: the source alert (role SOURCE) + one node per returned related alert (role RELATED).
    Edges: one edge per matching signal actually recorded on each related alert, connecting the
    source alert to that related alert, carrying the actual shared references. No edge exists
    without a corresponding backend correlation reason.
    """
    nodes: list[dict] = [_alert_node(source, role="SOURCE", entity_id=entity_id)]
    edges: list[dict] = []
    signal_edge_counts: dict[str, int] = {}
    for item in related_items:
        aid = item["alert_id"]
        node = {
            "id": f"alert:{aid}",
            "node_type": "ALERT",
            "alert_id": aid,
            "role": "RELATED",
            "title": item.get("title") or "",
            "severity": item.get("severity") or "UNKNOWN",
            "status": item.get("status") or "",
            "priority": item.get("priority") or "",
            "priority_label": item.get("priority_label") or "",
            "impact_level": item.get("impact_level") or "UNKNOWN",
            "created_at": item.get("created_at"),
            "entity_id": item.get("entity_id") or entity_id,
            "match_classification": item.get("match_classification"),
            "matching_signals": list(item.get("matching_signals") or []),
            "shared_reference_count": item.get("shared_reference_count", 0),
        }
        nodes.append(node)
        for reason in item.get("correlation_reasons") or []:
            source_node = f"alert:{_alert_id(source)}"
            target_node = f"alert:{aid}"
            signal = reason["signal"]
            edges.append({
                "id": f"{source_node}->{target_node}:{signal}",
                "source": source_node,
                "target": target_node,
                "source_alert_id": _alert_id(source),
                "target_alert_id": aid,
                "signal": signal,
                "classification": reason.get("classification"),
                "is_contextual": reason.get("classification") == CONTEXTUAL_CLASSIFICATION,
                "references": reason.get("references") or [],
                "reference_count": reason.get("reference_count", 0),
            })
            signal_edge_counts[signal] = signal_edge_counts.get(signal, 0) + 1
    return {
        "nodes": nodes,
        "edges": edges,
        "node_count": len(nodes),
        "edge_count": len(edges),
        "signal_edge_counts": signal_edge_counts,
        "basis": "Graph nodes are the source alert and returned related alerts; every edge corresponds to a "
                 "matching signal returned by the deterministic similarity engine. Same-enterprise edges are "
                 "contextual only. No inferred, decorative or causal connections are added.",
    }


# ---------------------------------------------------------------------------------------------
# Public payload
# ---------------------------------------------------------------------------------------------
def _source_reference(source: A6Alert, entity_label: str) -> dict:
    aid = _alert_id(source)
    entity_id = _entity_id(source)
    priority = str(getattr(source, "priority", "") or "")
    return {
        "alert_id": aid,
        "alert_reference": aid,
        "entity_id": entity_id,
        "enterprise_id": entity_id,
        "entity_label": entity_label,
        "title": str(getattr(source, "title", "") or ""),
        "severity": str(getattr(source, "severity", "") or "UNKNOWN"),
        "priority": priority,
        "priority_label": alerts_mod.PRIORITY_LABELS.get(priority, priority),
        "urgency": str(getattr(source, "urgency", "") or ""),
        "status": str(getattr(source, "status", "") or ""),
        "impact_level": str(getattr(source, "impact_level", "") or "UNKNOWN"),
        "created_at": core.iso(getattr(source, "created_at", None)),
        "data_nature": core.data_nature(entity_id) if entity_id else "REAL",
    }


def similar_alerts(db: Session, alert_id: str, limit: int = DEFAULT_LIMIT,
                   include_contextual_matches: bool = True) -> dict:
    """Return deterministic related alerts for ``alert_id`` (read-only, same enterprise only)."""
    if isinstance(limit, bool) or not isinstance(limit, int):
        raise ValueError("limit must be an integer")
    if limit < 1 or limit > MAX_LIMIT:
        raise ValueError(f"limit must be between 1 and {MAX_LIMIT}")
    source = db.query(A6Alert).filter(A6Alert.alert_id == alert_id).first()
    if source is None:
        raise LookupError(f"alert not found: {alert_id}")

    entity_id = _entity_id(source)
    entity_label = core.entity_label(db, entity_id) if entity_id else alert_id
    items: list[dict] = []
    if entity_id:
        # Enterprise isolation is applied in the query itself; the source alert is excluded.
        rows = (
            db.query(A6Alert)
            .filter(A6Alert.entity_id == entity_id, A6Alert.alert_id != source.alert_id)
            .order_by(A6Alert.id.asc())
            .all()
        )
        candidates: list[A6Alert] = []
        seen: set[str] = set()
        for row in rows:
            cid = _alert_id(row)
            if not cid or cid == _alert_id(source) or cid in seen:
                continue
            seen.add(cid)
            candidates.append(row)
        candidates.sort(key=lambda c: _alert_id(c))
        if candidates:
            shared = collect_shared_ids(source, candidates)
            existing = existing_reference_ids(db, entity_id, shared)
            items = build_similarity_items(source, candidates, existing, include_contextual_matches=include_contextual_matches)

    total = len(items)
    limited = items[:limit]
    graph = build_relationship_graph(source, limited, entity_id)
    signal_counts: dict[str, int] = {}
    classification_counts = {c: 0 for c in CLASSIFICATION_ORDER}
    for item in limited:
        classification_counts[item["match_classification"]] = classification_counts.get(item["match_classification"], 0) + 1
        for sig in item["matching_signals"]:
            signal_counts[sig] = signal_counts.get(sig, 0) + 1
    return {
        "source_alert_id": _alert_id(source),
        "source_alert": _source_reference(source, entity_label),
        "entity_id": entity_id,
        "entity_label": entity_label,
        "generated_at": core.iso(core.now_utc()),
        "limit": limit,
        "include_contextual_matches": bool(include_contextual_matches),
        "total": total,
        "returned": len(limited),
        "truncated": total > len(limited),
        "related_alerts": limited,
        "graph": graph,
        "signal_counts": signal_counts,
        "classification_counts": classification_counts,
        "cache": {
            "used": False,
            "strategy": "ON_DEMAND",
            "note": "Similarity is recomputed per request from stored alert records; no persistent cache table is used, so results cannot be stale after alert changes.",
        },
        "basis": (
            "Deterministic similarity computed on read from structured references stored on Agent 6 alert records "
            "within the same enterprise only (shared event / evidence / facility IDs, same impact assessment or "
            "assessment snapshot, same trigger rule ID, plus same-enterprise context). References are validated "
            "against existing records, deduplicated and ordered deterministically: classification "
            "(STRONG → MODERATE → CONTEXTUAL), shared reference count desc, direct signal count desc, created_at desc, "
            "alert_id asc. No LLM, semantic text similarity, causal inference or clustering is used; results are read-only."
        ),
    }
