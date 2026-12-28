"""Agent 6 — Module 02: Risk contribution & decomposition engine (Wave 2B).

Conceptually inspired by the additive component-contribution idea behind Riskfolio-Lib's
``Risk_Contribution`` (``docs/agent6/open_source_research``), this module implements an independent,
deterministic, **linear-weighted** component-contribution decomposition over recorded Agent 6
exposure, read-only Agent 5 risk scores and the Module 01 relationship network:

    risk_weighted_impact_e = recorded_outstanding_e × (Agent 5 risk_score_e / 100) × path_weight_e

It is NOT an Euler/covariance marginal risk contribution, NOT Riskfolio-Lib's finite-difference
marginal-risk derivative (which requires portfolio weights plus return/covariance/factor time
series), and NOT a probability, expected loss, VaR/CVaR or causal transmission estimate. Agent 6 has
no return series, covariance matrix or factor time series, so portfolio covariance/optimisation
models are deliberately not used. This module only uses deterministic additive shares over recorded
Agent 6 exposure, read-only Agent 5 risk scores and the Module 01 relationship network.

Definitions kept strictly separate:
- Risk Score: Agent 5 authoritative corporate risk score/level (read-only, never recalculated).
- Impact: Agent 6's interpretation of what risk means for the bank (Module 02 impact assessment).
- Exposure: recorded agent 6 credit facility outstanding/limit/undrawn (never invented).
- Confidence: relationship confidence + basis annotations (not probabilities).

All contribution amounts/shares are DERIVED deterministic prioritisation indicators; they are not
probabilities, expected losses, VaR/CVaR, causal attributions or transmission claims.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.agents.agent6.services import core
from app.agents.agent6.services import relationships as rel_mod

METHODOLOGY_RISK_CONTRIBUTION = "A6_RISK_CONTRIBUTION_V1"

CONCEPT_DEFINITIONS = {
    "risk_score": "Agent 5 authoritative corporate risk score / risk level (0–100), copied read-only; Agent 6 never recalculates it.",
    "impact": "Agent 6 Module 02 banking impact assessment — what the risk result means for the bank's credit, relationship and operations; distinct from risk score and exposure.",
    "exposure": "Recorded Agent 6 credit facility outstanding / limit / undrawn amounts; missing values are unavailable and never replaced by zero or estimates.",
    "confidence": "Relationship confidence (HIGH/MEDIUM/LOW/UNKNOWN) and relation basis (CONFIRMED/INFERRED) annotate relationship evidence; they are not probabilities.",
}

EXPOSURE_BASIS = "RECORDED: sum of active facility outstanding_amount for the currency (Agent 6 recorded banking data); missing outstanding values are excluded and flagged, never zero-filled."
WEIGHTED_IMPACT_BASIS = (
    "DERIVED linear weighted component contribution (not Euler/covariance marginal risk, not Riskfolio finite-difference risk derivative): "
    "risk_weighted_impact = recorded outstanding_amount × (Agent 5 risk_score / 100) × path_weight. "
    "path_weight = minimum confidence weight × minimum relation-basis weight along the shortest recorded relationship path "
    "(confidence HIGH 1.0 / MEDIUM 0.75 / LOW 0.5 / UNKNOWN 0.25; basis CONFIRMED 1.0 / INFERRED 0.5; origin 1.0). "
    "This is a deterministic prioritisation score only — not a probability, expected loss, VaR/CVaR or causal transmission estimate."
)
DIMENSION_BASIS = (
    "DERIVED: dimension weighted_score = Σ_entity (recorded outstanding_amount in the currency × Agent 5 dimension score for that entity); "
    "contribution share = weighted_score_i / Σ_j weighted_score_j. When no exposure-recorded entity has dimension scores in a currency, the origin entity's "
    "Agent 5 dimension-score shares are reported as SCORE_ONLY_NO_EXPOSURE for that currency (no exposure weighting). "
    "When the network has no recorded exposure currency at all, the top-level dimension_decomposition reports origin score-only shares with mode SCORE_ONLY_NO_EXPOSURE."
)
DIMENSION_BASIS_SCORE_ONLY = (
    "DERIVED SCORE_ONLY_NO_EXPOSURE fallback: origin Agent 5 dimension scores only (no exposure-weighted contribution; "
    "scores are not expected loss, actual economic loss, probability or VaR/CVaR) — score share, not exposure-weighted."
)
DIMENSION_DECOMPOSITION_NOTE_NO_EXPOSURE = (
    "No recorded exposure currency exists in this network — has_recorded_exposure=false and has_exposure_weighted_contribution=false. "
    "Rows below are Agent 5 score-only dimension shares (SCORE_ONLY_NO_EXPOSURE); they do not represent exposure, expected loss or actual economic loss."
)
DIMENSION_DECOMPOSITION_NOTE_PARTIAL_EXPOSURE = (
    "One or more exposure currency slots exist but no valid recorded outstanding amount is available for exposure-weighted dimension decomposition — "
    "per-currency by_dimension entries use SCORE_ONLY_NO_EXPOSURE; no exposure amount or loss is invented."
)


def _event_time(value: Any) -> datetime | None:
    """Parse an Agent 5 snapshot event_time into an aware UTC datetime; missing/unparseable -> None."""
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        dt = value
    else:
        try:
            s = str(value).strip()
            if not s:
                return None
            dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        except (TypeError, ValueError):
            return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def event_window_bounds(reference_time: datetime, event_window_days: int) -> tuple[datetime, datetime]:
    """Derived UTC event window for a scenario/event filter: inclusive [reference_time − N days, reference_time]."""
    if isinstance(event_window_days, bool) or not isinstance(event_window_days, int) or not (1 <= event_window_days <= 3650):
        raise ValueError("event_window_days must be an integer between 1 and 3650")
    if isinstance(reference_time, str):
        ref = _event_time(reference_time)
        if ref is None:
            raise ValueError("reference_time must be a valid ISO datetime")
    elif isinstance(reference_time, datetime):
        ref = reference_time if reference_time.tzinfo else reference_time.replace(tzinfo=timezone.utc)
        ref = ref.astimezone(timezone.utc)
    else:
        raise ValueError("reference_time must be a datetime or ISO datetime string")
    return ref - timedelta(days=event_window_days), ref


def _parse_event_types(event_types: list[str] | None) -> list[str]:
    if not event_types:
        return []
    out: list[str] = []
    seen: set[str] = set()
    for x in event_types:
        s = str(x).strip().lower()
        if s and s not in seen:
            seen.add(s)
            out.append(s)
    return out


def compute_event_contributions(db: Session, entity_ids: list[str], *, event_types: list[str] | None = None,
                                event_window_days: int | None = None,
                                reference_time: datetime | str | None = None) -> tuple[list[dict], list[str], dict]:
    """Deterministic Agent 5 snapshot-event contribution for one or more scoped enterprises.

    Event inclusion requires all applicable filters:
    - entity is in the allowed scope (``entity_ids``; the caller passes only the current enterprise
      and, for scenarios, the included relationship-network enterprises);
    - event type matches ``event_types`` when supplied;
    - event_time (Agent 5 recorded ``event_time`` in the snapshot context) falls inside the
      inclusive UTC window ``[reference_time − event_window_days, reference_time]`` when a window is
      supplied. ``reference_time`` defaults to the first enterprise's latest Agent 5 snapshot
      ``created_at`` (deterministic; no wall-clock now). Events without a parseable event_time are
      never treated as inside a supplied window; they are excluded and counted. If no window is
      supplied, no time filter is applied (legacy behaviour compatible).
    """
    if event_window_days is not None:
        if isinstance(event_window_days, bool) or not isinstance(event_window_days, int) or not (1 <= event_window_days <= 3650):
            raise ValueError("event_window_days must be an integer between 1 and 3650")
    ids: list[str] = []
    for x in entity_ids or []:
        s = str(x or "").strip()
        if s and s not in ids:
            ids.append(s)
    wanted_types = _parse_event_types(event_types)
    gaps: list[str] = []
    meta: dict[str, Any] = {
        "event_types": wanted_types,
        "event_window_days": event_window_days,
        "window_applied": False,
        "time_basis": "Agent 5 snapshot context event.event_time; reference = origin latest AssessmentSnapshot.created_at (UTC); inclusive [start, end]",
        "reference_time": None,
        "window_start": None,
        "window_end": None,
        "timezone": "UTC",
        "boundary_policy": "inclusive [start, end]" if event_window_days is not None else "no window filter (all snapshot events)",
        "scoped_entity_ids": ids,
        "entities_missing_snapshot": [],
        "events_total_before_filter": 0,
        "events_excluded_by_type": 0,
        "events_excluded_by_time_window": 0,
        "events_excluded_missing_time": 0,
        "events_included": 0,
    }
    if not ids:
        gaps.append("No enterprise scope was supplied — event contribution is empty.")
        return [], gaps, meta

    ref_dt: datetime | None = None
    if reference_time is not None:
        if isinstance(reference_time, str):
            ref_dt = _event_time(reference_time)
            if ref_dt is None:
                raise ValueError("reference_time must be a valid ISO datetime")
        elif isinstance(reference_time, datetime):
            ref_dt = reference_time if reference_time.tzinfo else reference_time.replace(tzinfo=timezone.utc)
            ref_dt = ref_dt.astimezone(timezone.utc)
        else:
            raise ValueError("reference_time must be a datetime or ISO datetime string")
    else:
        first_snap = core.latest_snapshot(db, ids[0])
        if first_snap is not None:
            ref_dt = _event_time(first_snap.created_at)
    window_start: datetime | None = None
    window_end: datetime | None = None
    blocked_window = event_window_days is not None and ref_dt is None
    if event_window_days is not None and ref_dt is not None:
        window_start, window_end = event_window_bounds(ref_dt, event_window_days)
        meta["window_applied"] = True
    meta["reference_time"] = core.iso(ref_dt) if isinstance(ref_dt, datetime) else None
    meta["window_start"] = core.iso(window_start) if window_start else None
    meta["window_end"] = core.iso(window_end) if window_end else None
    if blocked_window:
        gaps.append("event_window_days could not be anchored: no Agent 5 assessment snapshot / reference_time is available for the origin enterprise — no events can be proven inside the requested window, so event contribution is empty.")

    rows: list[dict] = []
    missing_snap_entities: list[str] = []
    for eid in ids:
        snap = core.latest_snapshot(db, eid)
        if snap is None:
            missing_snap_entities.append(eid)
            continue
        inp = core.snapshot_inputs(db, snap)
        events = inp.get("events") or []
        meta["events_total_before_filter"] += len(events)
        if blocked_window:
            meta["events_excluded_by_time_window"] += len(events)
            continue
        dims = snap.dimension_scores_snapshot or {}
        ev_by_event = inp.get("evidence_ids_by_event") or {}
        evidence = inp.get("evidence") or []
        verified_ids = {str(e.get("evidence_id")) for e in evidence if str(e.get("verification_status") or "").lower() == "verified"}
        entity_label = core.entity_label(db, eid)
        for e in events:
            etype = str(e.get("event_type") or "").strip().lower()
            if wanted_types and etype not in wanted_types:
                meta["events_excluded_by_type"] += 1
                continue
            etime_raw = e.get("event_time")
            etime = _event_time(etime_raw)
            if event_window_days is not None:
                if etime is None:
                    meta["events_excluded_missing_time"] += 1
                    meta["events_excluded_by_time_window"] += 1
                    continue
                if not (window_start <= etime <= window_end):  # type: ignore[operator]
                    meta["events_excluded_by_time_window"] += 1
                    continue
            dim = e.get("dimension_id")
            score = _num(dims.get(dim)) if dim else None
            ev_ids = ev_by_event.get(e.get("event_id")) or list(e.get("evidence_ids") or [])
            rows.append({
                "entity_id": eid,
                "entity_label": entity_label,
                "event_id": e.get("event_id"),
                "event_type": e.get("event_type"),
                "dimension": dim,
                "event_time": etime_raw,
                "description": e.get("description"),
                "evidence_count": len(ev_ids),
                "verified_evidence_count": sum(1 for x in ev_ids if str(x) in verified_ids),
                "dimension_score": score,
                "dimension_weight": score,
                "basis": "DERIVED linear-weighted event contribution: event influence weight = Agent 5 dimension score of the event's dimension (read-only snapshot); event_type and event_window_days (inclusive UTC window when supplied) filter the snapshot events; not a causal attribution or an event probability.",
            })
    meta["entities_missing_snapshot"] = missing_snap_entities
    weighted = [r for r in rows if r["dimension_weight"] is not None]
    total = sum(r["dimension_weight"] for r in weighted)
    for r in rows:
        r["contribution_pct"] = (round(r["dimension_weight"] / total * 100.0, 2) if total > 0 and r["dimension_weight"] is not None else None)
    rows.sort(key=lambda r: (-(r["dimension_weight"] if r["dimension_weight"] is not None else -1.0), str(r["entity_id"]), str(r["event_id"])))
    meta["events_included"] = len(rows)
    unweighted = sum(1 for r in rows if r["dimension_weight"] is None)
    if not rows:
        if blocked_window:
            pass
        elif not ids:
            gaps.append("No Agent 5 risk events are recorded in the latest snapshot context for this entity — event contribution is empty.")
        elif meta["events_total_before_filter"] == 0:
            gaps.append("No Agent 5 risk events are recorded in the latest snapshot context for this entity — event contribution is empty.")
        else:
            gaps.append("No Agent 5 risk events match the supplied event_types/event_window_days filters — event contribution is empty.")
        if missing_snap_entities and len(missing_snap_entities) == len(ids):
            gaps.append("No Agent 5 assessment snapshot exists for the scoped enterprise(s) — event contribution cannot be derived.")
    elif unweighted:
        gaps.append(f"{unweighted} risk event(s) have no numeric dimension score in the snapshot — excluded from event contribution shares.")
    if meta["events_excluded_missing_time"]:
        gaps.append(f"{meta['events_excluded_missing_time']} event(s) without a parseable event_time were excluded by event_window_days (missing time is never treated as inside the window).")
    if rows:
        gaps.append("Event contribution is a dimension-score-weighted share of Agent 5 recorded snapshot events. It is not a causal attribution, event probability, expected loss or VaR/CVaR.")
    return rows, gaps, meta


def _event_contributions(db: Session, entity_id: str, event_types: list[str] | None = None,
                         event_window_days: int | None = None) -> tuple[list[dict], list[str], dict]:
    """Backwards-compatible single-entity wrapper around ``compute_event_contributions``."""
    return compute_event_contributions(db, [entity_id], event_types=event_types, event_window_days=event_window_days)


def _num(v: Any) -> float | None:
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    return None


def _round(v: float | None, digits: int = 2) -> float | None:
    return None if v is None else round(v, digits)


def _share(v: float | None, total: float | None, digits: int = 4) -> float | None:
    if v is None or total is None or total <= 0:
        return None
    return round(v / total, digits)


def _path_weight(node: dict) -> float:
    if node["depth"] == 0:
        return 1.0
    p = node.get("path") or {}
    w = p.get("path_weight")
    return float(w) if isinstance(w, (int, float)) else 0.0


def _dimension_weights(rows: list[dict], currency: str) -> tuple[dict[str, float], str]:
    agg: dict[str, float] = {}
    for r in rows:
        slot = next((s for s in r["exposure_by_currency"] if s["currency"] == currency), None)
        if slot is None or slot["outstanding"] is None:
            continue
        dims = r["agent5_dimension_scores"] or {}
        for d, val in dims.items():
            score = _num(val)
            if score is None:
                continue
            agg[d] = agg.get(d, 0.0) + float(slot["outstanding"]) * score
    if agg:
        return agg, DIMENSION_BASIS
    return {}, ""


def _dimension_rows_from_weights(weights: dict[str, float], basis: str) -> list[dict]:
    total = sum(weights.values())
    out = [
        {"dimension": d, "weighted_score": round(v, 2), "contribution_pct": (round(v / total * 100.0, 2) if total > 0 else None), "basis": basis}
        for d, v in weights.items()
    ]
    out.sort(key=lambda x: (-(x["weighted_score"] or 0.0), x["dimension"]))
    return out


def compute_risk_contribution(db: Session, entity_id: str, *, depth: int = rel_mod.DEFAULT_DEPTH,
                              types: Any = None, bases: Any = None, min_confidence: str | None = None,
                              as_of: Any = None, max_nodes: int = rel_mod.DEFAULT_MAX_NODES,
                              event_types: list[str] | None = None,
                              event_window_days: int | None = None) -> dict:
    """Deterministic risk contribution & decomposition (read-only; no writes)."""
    graph = rel_mod.build_relationship_graph(
        db, entity_id, depth=depth, types=types, bases=bases, min_confidence=min_confidence,
        as_of=as_of, max_nodes=max_nodes,
    )
    nodes = graph["nodes"]
    origin = next(n for n in nodes if n["depth"] == 0)

    rows: list[dict] = []
    for n in nodes:
        exp = n["recorded_exposure"]
        risk = n["agent5_risk"]
        path = n["path"]
        score = _num(risk.get("risk_score"))
        weight = _path_weight(n)
        by_cur: list[dict] = []
        for cur, slot in (exp.get("by_currency") or {}).items():
            out = _num(slot.get("outstanding"))
            weighted = (out * (score / 100.0) * weight) if (out is not None and score is not None) else None
            by_cur.append({
                "currency": cur,
                "outstanding": _round(out),
                "credit_limit": _round(_num(slot.get("credit_limit"))),
                "undrawn": _round(_num(slot.get("undrawn"))),
                "outstanding_partial": bool(slot.get("outstanding_partial")),
                "risk_weighted_impact": _round(weighted),
                "exposure_share": None,
                "risk_weighted_share": None,
            })
        missing: list[str] = list(exp.get("missing") or [])
        if not risk.get("available"):
            missing.append(risk.get("note") or "No Agent 5 assessment snapshot — risk score unavailable.")
        elif score is None:
            missing.append("Agent 5 risk score missing for this enterprise.")
        rows.append({
            "entity_id": n["entity_id"],
            "entity_label": n["entity_label"],
            "depth": n["depth"],
            "role": n["role"],
            "impact_layer": "ORIGIN" if n["depth"] == 0 else ("DIRECT" if n["depth"] == 1 else "INDIRECT"),
            "data_nature": n["data_nature"],
            "path": {
                "entity_ids": path["entity_ids"], "edge_ids": path["edge_ids"], "steps": path["steps"],
                "relationship_types": path["relationship_types"], "relation_bases": path["relation_bases"],
                "confidences": path["confidences"], "min_confidence": path["min_confidence"],
                "min_relation_basis": path["min_relation_basis"], "path_weight": path["path_weight"],
            },
            "path_weight": weight,
            "relationship_types_on_path": path["relationship_types"],
            "relation_bases_on_path": path["relation_bases"],
            "exposure_basis": exp["basis"],
            "exposure_by_currency": by_cur,
            "agent5_risk_available": bool(risk.get("available")),
            "agent5_risk_score": score,
            "agent5_risk_level": risk.get("risk_level"),
            "agent5_snapshot_id": risk.get("snapshot_id"),
            "agent5_dimension_scores": dict(risk.get("dimension_scores") or {}),
            "missing": missing,
            "basis": WEIGHTED_IMPACT_BASIS,
        })

    # Currencies across the network rows.
    currencies: list[str] = []
    for r in rows:
        for s in r["exposure_by_currency"]:
            if s["currency"] not in currencies:
                currencies.append(s["currency"])
    currencies.sort()

    breakdowns: list[dict] = []
    for cur in currencies:
        slot_rows = []
        for r in rows:
            s = next((x for x in r["exposure_by_currency"] if x["currency"] == cur), None)
            if s is not None:
                slot_rows.append((r, s))
        exposure_total = sum(float(s["outstanding"]) for _, s in slot_rows if s["outstanding"] is not None)
        exposure_total = exposure_total if any(s["outstanding"] is not None for _, s in slot_rows) else None
        weighted_total = sum(float(s["risk_weighted_impact"]) for _, s in slot_rows if s["risk_weighted_impact"] is not None)
        weighted_total = weighted_total if any(s["risk_weighted_impact"] is not None for _, s in slot_rows) else None
        for _, s in slot_rows:
            s["exposure_share"] = _share(s["outstanding"], exposure_total)
            s["risk_weighted_share"] = _share(s["risk_weighted_impact"], weighted_total)

        # Dimensions: exposure-weighted over related entities with exposure + dimensions; fallback origin score-only.
        weights, dim_basis = _dimension_weights(rows, cur)
        dim_mode = "EXPOSURE_WEIGHTED"
        if not weights:
            own_dims = rows[0]["agent5_dimension_scores"] if rows else {}
            weights = {d: float(v) for d, v in own_dims.items() if _num(v) is not None}
            dim_basis = DIMENSION_BASIS_SCORE_ONLY
            dim_mode = "SCORE_ONLY_NO_EXPOSURE"
        dim_rows = _dimension_rows_from_weights(weights, dim_basis)

        # By relationship type (related rows only; first hop relationship type on path).
        rel_agg: dict[str, dict] = {}
        for r, s in slot_rows:
            if r["depth"] == 0:
                continue
            if s["risk_weighted_impact"] is None and s["outstanding"] is None:
                continue
            # Attribute each related enterprise to the relationship edge that directly connects it on its path (last hop).
            rtype = (r["relationship_types_on_path"] or ["UNKNOWN"])[-1]
            slot = rel_agg.setdefault(rtype, {"relationship_type": rtype, "entities": 0, "outstanding": 0.0, "has_out": False,
                                              "weighted_impact": 0.0, "has_weighted": False})
            slot["entities"] += 1
            if s["outstanding"] is not None:
                slot["outstanding"] += float(s["outstanding"]); slot["has_out"] = True
            if s["risk_weighted_impact"] is not None:
                slot["weighted_impact"] += float(s["risk_weighted_impact"]); slot["has_weighted"] = True
        rel_weighted_total = sum(v["weighted_impact"] for v in rel_agg.values() if v["has_weighted"])
        by_relationship_type = []
        for rtype, v in sorted(rel_agg.items(), key=lambda kv: (-(kv[1]["weighted_impact"] or 0.0), kv[0])):
            by_relationship_type.append({
                "relationship_type": rtype,
                "entities": v["entities"],
                "outstanding": round(v["outstanding"], 2) if v["has_out"] else None,
                "risk_weighted_impact": round(v["weighted_impact"], 2) if v["has_weighted"] else None,
                "contribution_pct": (round(v["weighted_impact"] / rel_weighted_total * 100.0, 2) if rel_weighted_total > 0 and v["has_weighted"] else None),
                "basis": "DERIVED: sum of related-entity risk_weighted_impact grouped by the relationship edge that directly connects each enterprise on its shortest path (last hop); share is of total related weighted impact in this currency.",
            })

        # By relationship (per related entity attributed to the edge that directly connects it on its path).
        by_relationship = []
        for r, s in sorted([(r, s) for r, s in slot_rows if r["depth"] > 0], key=lambda rs: (-(rs[1]["risk_weighted_impact"] or 0.0), rs[0]["entity_id"])):
            last = (r["path"]["steps"] or [None])[-1]
            by_relationship.append({
                "entity_id": r["entity_id"],
                "entity_label": r["entity_label"],
                "depth": r["depth"],
                "relationship_id": last.get("relationship_id") if last else None,
                "relationship_type": last.get("relationship_type") if last else (r["relationship_types_on_path"] or [None])[-1],
                "confidence": last.get("confidence") if last else r["path"].get("min_confidence"),
                "relation_basis": last.get("relation_basis") if last else r["path"].get("min_relation_basis"),
                "outstanding": s["outstanding"],
                "risk_weighted_impact": s["risk_weighted_impact"],
                "contribution_pct": (round(s["risk_weighted_impact"] / rel_weighted_total * 100.0, 2) if rel_weighted_total > 0 and s["risk_weighted_impact"] is not None else None),
                "basis": "DERIVED: related entity risk_weighted_impact attributed to the Module 01 relationship edge that directly connects it on its shortest path; share is of total related weighted impact in this currency.",
            })

        # Direct vs indirect decomposition (origin + depth-1 = direct layer; depth >= 2 = indirect layer).
        direct_out = sum(float(s["outstanding"]) for r, s in slot_rows if r["depth"] <= 1 and s["outstanding"] is not None)
        indirect_out = sum(float(s["outstanding"]) for r, s in slot_rows if r["depth"] >= 2 and s["outstanding"] is not None)
        origin_out = sum(float(s["outstanding"]) for r, s in slot_rows if r["depth"] == 0 and s["outstanding"] is not None)
        direct_weighted = sum(float(s["risk_weighted_impact"]) for r, s in slot_rows if r["depth"] <= 1 and s["risk_weighted_impact"] is not None)
        indirect_weighted = sum(float(s["risk_weighted_impact"]) for r, s in slot_rows if r["depth"] >= 2 and s["risk_weighted_impact"] is not None)
        direct_weighted_present = any(s["risk_weighted_impact"] is not None for r, s in slot_rows if r["depth"] <= 1)
        indirect_weighted_present = any(s["risk_weighted_impact"] is not None for r, s in slot_rows if r["depth"] >= 2)

        breakdowns.append({
            "currency": cur,
            "totals": {
                "recorded_outstanding_exposure": _round(exposure_total),
                "risk_weighted_impact": _round(weighted_total),
                "entities_with_recorded_outstanding": sum(1 for _, s in slot_rows if s["outstanding"] is not None),
                "entities_missing_recorded_outstanding": sum(1 for r in rows if next((x for x in r["exposure_by_currency"] if x["currency"] == cur), None) is None or next((x for x in r["exposure_by_currency"] if x["currency"] == cur), {}).get("outstanding") is None),
            },
            "exposure_contribution": [
                {"entity_id": r["entity_id"], "entity_label": r["entity_label"], "depth": r["depth"], "impact_layer": r["impact_layer"],
                 "outstanding": s["outstanding"], "exposure_share": s["exposure_share"], "basis": EXPOSURE_BASIS}
                for r, s in sorted(slot_rows, key=lambda rs: (-(rs[1]["outstanding"] or 0.0), rs[0]["entity_id"]))
            ],
            "risk_weighted_contribution": [
                {"entity_id": r["entity_id"], "entity_label": r["entity_label"], "depth": r["depth"], "impact_layer": r["impact_layer"],
                 "outstanding": s["outstanding"], "path_weight": r["path_weight"], "agent5_risk_score": r["agent5_risk_score"],
                 "risk_weighted_impact": s["risk_weighted_impact"], "risk_weighted_share": s["risk_weighted_share"], "basis": WEIGHTED_IMPACT_BASIS}
                for r, s in sorted(slot_rows, key=lambda rs: (-(rs[1]["risk_weighted_impact"] if rs[1]["risk_weighted_impact"] is not None else -1.0), rs[0]["entity_id"]))
            ],
            "by_dimension": {
                "mode": dim_mode,
                "has_exposure_weighted_contribution": dim_mode == "EXPOSURE_WEIGHTED",
                "is_expected_loss": False,
                "is_actual_economic_loss": False,
                "rows": dim_rows,
                "basis": dim_basis,
                "note": "Dimension contribution weights each entity's Agent 5 dimension score by its recorded outstanding exposure in this currency; it is not an additive variance/covariance risk decomposition (no return series exists) and is not expected/actual economic loss.",
            },
            "by_relationship_type": by_relationship_type,
            "by_relationship": by_relationship,
            "direct_indirect": {
                "direct_layer": {
                    "definition": "Origin entity + directly related (depth 1) enterprises",
                    "recorded_outstanding_exposure": _round(direct_out) if any(s["outstanding"] is not None for r, s in slot_rows if r["depth"] <= 1) else None,
                    "risk_weighted_impact": _round(direct_weighted) if direct_weighted_present else None,
                    "origin_recorded_outstanding_exposure": _round(origin_out) if any(s["outstanding"] is not None for r, s in slot_rows if r["depth"] == 0) else None,
                },
                "indirect_layer": {
                    "definition": "Enterprises at depth >= 2 reached through recorded relationships",
                    "recorded_outstanding_exposure": _round(indirect_out) if any(s["outstanding"] is not None for r, s in slot_rows if r["depth"] >= 2) else None,
                    "risk_weighted_impact": _round(indirect_weighted) if indirect_weighted_present else None,
                },
                "basis": "DERIVED split: direct layer = origin + depth 1; indirect layer = depth >= 2. Amounts are recorded exposure / derived weighted impact in this currency; missing values are unavailable, not zero.",
            },
            "relationship_concentration": {
                "hhi": (round(sum((x["contribution_pct"] / 100.0) ** 2 for x in by_relationship if x["contribution_pct"] is not None), 4) if any(x["contribution_pct"] is not None for x in by_relationship) else None),
                "basis": "DERIVED: HHI = Σ share² over related-entity weighted-impact shares in this currency (0–1); demonstrates contribution concentration among related enterprises, not risk transmission.",
            },
        })

    event_rows, event_gaps, event_meta = _event_contributions(db, entity_id, event_types=event_types,
                                                              event_window_days=event_window_days)
    has_valid_exposure = any(s["outstanding"] is not None for r in rows for s in r["exposure_by_currency"])
    has_exposure_weighted_contribution = any(s["risk_weighted_impact"] is not None for r in rows for s in r["exposure_by_currency"])
    fallback_rows: list[dict] = []
    if not currencies:
        own_dims = rows[0]["agent5_dimension_scores"] if rows else {}
        fallback_weights = {d: float(v) for d, v in own_dims.items() if _num(v) is not None}
        fallback_rows = _dimension_rows_from_weights(fallback_weights, DIMENSION_BASIS_SCORE_ONLY)
        if not fallback_weights:
            event_gaps = list(event_gaps) + ["No Agent 5 dimension scores are available for the origin enterprise — score-only dimension decomposition is empty."]
    dim_mode_top = "SCORE_ONLY_NO_EXPOSURE" if not has_valid_exposure else "PER_CURRENCY_EXPOSURE_WEIGHTED"
    if not currencies:
        dim_note = DIMENSION_DECOMPOSITION_NOTE_NO_EXPOSURE
        dim_basis_top = DIMENSION_BASIS_SCORE_ONLY
    elif not has_valid_exposure:
        dim_note = DIMENSION_DECOMPOSITION_NOTE_PARTIAL_EXPOSURE
        dim_basis_top = DIMENSION_BASIS_SCORE_ONLY
    else:
        dim_note = "Exposure-weighted dimension decomposition is available per currency in by_currency[].by_dimension; see each currency breakdown."
        dim_basis_top = DIMENSION_BASIS

    gaps: list[str] = []
    if not any(b["totals"]["entities_with_recorded_outstanding"] for b in breakdowns):
        gaps.append("No active credit facility with a recorded outstanding amount exists in this network — exposure and weighted-impact contributions are unavailable (never invented).")
    if len(breakdowns) > 1:
        gaps.append(f"Recorded facilities use multiple currencies ({', '.join(currencies)}); contributions are calculated per currency and never summed across currencies.")
    if any(r["depth"] > 0 for r in rows) is False:
        gaps.append("No related enterprises are reachable through recorded relationships within the selected filters/depth — related-entity contributions are empty; only the origin entity is included.")
    missing_risk = [r["entity_id"] for r in rows if not r["agent5_risk_available"]]
    if missing_risk:
        gaps.append(f"Agent 5 risk score is unavailable for: {', '.join(missing_risk)} — their weighted-impact contribution is unavailable.")
    if any(r["depth"] == 0 and not r["exposure_by_currency"] for r in rows):
        gaps.append("The origin enterprise has no active recorded credit facility — exposure contribution is unavailable.")
    gaps.extend(event_gaps)
    if not currencies and fallback_rows:
        gaps.append("No recorded exposure currency exists in this network — dimension decomposition uses Agent 5 score-only shares (SCORE_ONLY_NO_EXPOSURE); it is not exposure-weighted and not an expected or actual economic loss.")

    return {
        "entity_id": graph["entity_id"],
        "entity_label": origin["entity_label"],
        "data_nature": origin["data_nature"],
        "generated_at": core.iso(core.now_utc()),
        "methodology_version": METHODOLOGY_RISK_CONTRIBUTION,
        "concepts": CONCEPT_DEFINITIONS,
        "graph": {
            "depth": graph["depth"], "max_nodes": graph["max_nodes"], "truncated": graph["truncated"],
            "node_count": graph["node_count"], "edge_count": graph["edge_count"], "filters": graph["filters"],
        },
        "currencies": currencies,
        "has_recorded_exposure": has_valid_exposure,
        "has_exposure_weighted_contribution": has_exposure_weighted_contribution,
        "dimension_decomposition": {
            "mode": dim_mode_top,
            "has_recorded_exposure": has_valid_exposure,
            "has_exposure_weighted_contribution": has_exposure_weighted_contribution,
            "is_expected_loss": False,
            "is_actual_economic_loss": False,
            "rows": fallback_rows,
            "basis": dim_basis_top,
            "note": dim_note,
        },
        "entity_contributions": rows,
        "by_currency": breakdowns,
        "by_event": {
            "rows": event_rows,
            "filter": event_meta,
            "basis": "DERIVED linear-weighted event contribution: event influence weight = Agent 5 dimension score of the event's dimension in the latest snapshot context; event_types and event_window_days (inclusive UTC window anchored to snapshot.created_at when supplied) filter the snapshot events; contribution_pct = weight / Σ weights. Not a causal attribution, event probability, expected loss or VaR/CVaR.",
        },
        "gaps": gaps,
        "causation_note": rel_mod.CAUSATION_NOTE,
        "basis": "Read-only deterministic linear-weighted component-contribution decomposition over Module 01 recorded relationship network, recorded Agent 6 credit facility exposure and read-only Agent 5 risk scores/dimension scores/events. Risk Score, Impact, Exposure and Confidence are distinct concepts. Contribution shares are additive within each currency (Σ = 100% when at least one valid value exists) and are prioritisation indicators only — not probabilities, expected losses, VaR/CVaR, Euler/covariance marginal risk contributions or causal transmission estimates.",
    }
