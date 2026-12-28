"""Agent 6 — Module 03: advanced scenario builder, network simulation, stress testing,
sensitivity analysis and scenario comparison (Wave 2C).

Reuses:
- Module 01 ``services.relationships`` for the recorded relationship network graph;
- Module 02 ``services.risk_contribution`` for exposure-weighted risk contribution summaries
  and relationship confidence/basis weights;
- existing deterministic scenario rules ``services.scenarios._compute`` (no duplicate exposure math).

Every scenario result is a hypothetical simulation stored separately from real assessments and
recorded exposure (``a6_exposure_scenarios`` / additive ``a6_scenario_runs``); no real risk,
exposure or Agent 5 record is modified. All user-supplied assumptions are labelled USER_ASSUMPTION.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.agents.agent6.models import A6ExposureScenario, A6ScenarioRun
from app.agents.agent6.services import core
from app.agents.agent6.services import relationships as rel_mod
from app.agents.agent6.services import risk_contribution as rc_mod
from app.agents.agent6.services import scenarios as base_scenarios

METHODOLOGY_SCENARIO_NETWORK = "AGENT6_SCENARIO_NETWORK_RULES_V1"
METHODOLOGY_STRESS_TEST = "AGENT6_SCENARIO_STRESS_TEST_V1"
METHODOLOGY_SENSITIVITY = "AGENT6_SCENARIO_SENSITIVITY_V1"
METHODOLOGY_COMPARISON = "AGENT6_SCENARIO_COMPARISON_V1"

SEVERITIES = ["LOW", "MEDIUM", "HIGH", "CRITICAL"]
SEVERITY_SHOCK = {"LOW": -10.0, "MEDIUM": 0.0, "HIGH": 10.0, "CRITICAL": 20.0}
SEVERITY_SHOCK_BASIS = "USER_ASSUMPTION: severity mapping LOW -10 / MEDIUM 0 / HIGH +10 / CRITICAL +20 applied as a dimension score shock for this scenario only; Agent 5 scores are not modified."

SCENARIO_INPUT_KEYS = [
    "dimension_threshold", "affected_fraction", "loss_rate", "score_shock", "thresholds", "scenario_type",
    "network_depth", "network_types", "network_basis", "network_min_confidence", "affected_entities",
    "exposure_change_pct", "duration_months", "confidence_scale", "severity", "event_types",
    "event_window_days", "user_assumptions",
]
PARAMETER_LABELS = {
    "dimension_threshold": "Dimension score threshold", "affected_fraction": "Affected fraction",
    "loss_rate": "Loss rate", "score_shock": "Score shock", "exposure_change_pct": "Exposure change (%)",
    "confidence_scale": "Relationship confidence scale", "duration_months": "Duration (months)",
    "network_depth": "Network depth",
}
SUPPORTED_SENSITIVITY_PARAMETERS = ["dimension_threshold", "affected_fraction", "score_shock", "loss_rate",
                                    "exposure_change_pct", "confidence_scale", "duration_months", "network_depth"]

CAUSATION_SCENARIO_NOTE = (
    "Scenario results are deterministic hypothetical calculations (DERIVED / ASSUMPTION_BASED) and are separate from real "
    "recorded exposure and real Agent 5 / Agent 6 assessments; no real records are modified. Relationship association is not "
    "causation and the network weighting does not model risk transmission probabilities. Sensitivity results are one-at-a-time "
    "parameter variations, not statistical correlation or causal inference."
)

# PATCH/run update semantics (Wave 2D-04 / SV-05): a field present with null is explicit, not "omitted".
# - required calculation inputs cannot be nulled (422);
# - network_depth null resets to its default 0;
# - nullable optional parameters / lists are cleared (removed from stored parameters so defaults apply).
NULL_REJECT_SCENARIO_FIELDS = {"dimension_threshold", "affected_fraction", "scenario_type"}
NULL_RESET_SCENARIO_DEFAULTS = {"network_depth": 0}


def _apply_scenario_param_updates(merged: dict, data: dict) -> None:
    """Apply explicitly supplied scenario parameters, distinguishing omitted (absent) from null (clear/reject)."""
    for k in SCENARIO_INPUT_KEYS:
        if k not in data:
            continue
        value = data[k]
        if value is None:
            if k in NULL_REJECT_SCENARIO_FIELDS:
                raise ValueError(f"{k} cannot be null")
            if k in NULL_RESET_SCENARIO_DEFAULTS:
                merged[k] = NULL_RESET_SCENARIO_DEFAULTS[k]
            else:
                # Nullable value / optional list: explicit null clears the stored override so defaults apply.
                merged.pop(k, None)
            continue
        merged[k] = value


def _num_or_none(v: Any) -> float | None:
    if v is None or v == "":
        return None
    if isinstance(v, bool):
        raise ValueError("numeric value expected, not boolean")
    try:
        return float(v)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"numeric value expected, got {v!r}") from exc


def _int_or_none(v: Any, name: str) -> int | None:
    if v is None or v == "":
        return None
    if isinstance(v, bool) or not isinstance(v, int):
        raise ValueError(f"{name} must be an integer")
    return v


def _clean_string_list(value: Any, name: str, *, lower: bool = False, max_items: int = 50, max_len: int = 200) -> list[str] | None:
    if value is None or value == "":
        return None
    if isinstance(value, str):
        raw = [x.strip() for x in value.split(",") if x.strip()]
    elif isinstance(value, (list, tuple)):
        raw = [str(x).strip() for x in value if x is not None and str(x).strip()]
    else:
        raise ValueError(f"{name} must be a list or comma-separated string")
    out: list[str] = []
    seen: set[str] = set()
    for x in raw:
        if len(x) > max_len:
            raise ValueError(f"{name} entries must be at most {max_len} characters")
        val = x.lower() if lower else x
        if val not in seen:
            seen.add(val)
            out.append(val)
    if len(out) > max_items:
        raise ValueError(f"{name} must contain at most {max_items} values")
    return out or None


def _expand_extra(payload: dict) -> dict:
    depth = payload.get("network_depth", 0)
    if depth is None or depth == "":
        depth = 0
    if isinstance(depth, bool) or not isinstance(depth, int) or depth < 0 or depth > 3:
        raise ValueError("network_depth must be an integer between 0 and 3")
    raw_types = _clean_string_list(payload.get("network_types"), "network_types")
    net_types = sorted({rel_mod._choice(x, "network_types", rel_mod.RELATIONSHIP_TYPES) for x in raw_types}) if raw_types else None
    raw_basis = _clean_string_list(payload.get("network_basis"), "network_basis")
    net_basis = sorted({rel_mod._choice(x, "network_basis", rel_mod.RELATION_BASES) for x in raw_basis}) if raw_basis else None
    min_conf = payload.get("network_min_confidence")
    min_conf = rel_mod._choice(min_conf, "network_min_confidence", rel_mod.CONFIDENCES) if min_conf else None
    affected = _clean_string_list(payload.get("affected_entities"), "affected_entities", max_items=100, max_len=120)
    exp_pct = _num_or_none(payload.get("exposure_change_pct"))
    if exp_pct is not None and not (-100 <= exp_pct <= 100):
        raise ValueError("exposure_change_pct must be between -100 and 100")
    duration = _num_or_none(payload.get("duration_months"))
    if duration is not None and not (0.25 <= duration <= 120):
        raise ValueError("duration_months must be between 0.25 and 120")
    conf_scale = _num_or_none(payload.get("confidence_scale"))
    if conf_scale is not None and not (0 <= conf_scale <= 1.5):
        raise ValueError("confidence_scale must be between 0 and 1.5")
    sev = payload.get("severity")
    severity = None
    if sev is not None and str(sev).strip():
        severity = rel_mod._choice(sev, "severity", SEVERITIES)
    event_types = _clean_string_list(payload.get("event_types"), "event_types", lower=True, max_items=50, max_len=80)
    window_days = _int_or_none(payload.get("event_window_days"), "event_window_days")
    if window_days is not None and not (1 <= window_days <= 3650):
        raise ValueError("event_window_days must be between 1 and 3650")
    assumptions = _clean_string_list(payload.get("user_assumptions"), "user_assumptions", max_items=20, max_len=500) or []
    return {
        "network_depth": depth, "network_types": net_types, "network_basis": net_basis,
        "network_min_confidence": min_conf, "affected_entities": affected,
        "exposure_change_pct": exp_pct, "duration_months": duration, "confidence_scale": conf_scale,
        "severity": severity, "event_types": event_types, "event_window_days": window_days,
        "user_assumptions": assumptions,
    }


def _scenario_param_subset(source: dict) -> dict:
    return {k: source.get(k) for k in SCENARIO_INPUT_KEYS if k in source and source.get(k) is not None}


def _risk_contribution_summary(db: Session, entity_id: str, extra: dict) -> dict:
    rc = rc_mod.compute_risk_contribution(
        db, entity_id, depth=max(1, extra["network_depth"]), types=extra["network_types"],
        bases=extra["network_basis"], min_confidence=extra["network_min_confidence"],
        event_types=extra["event_types"], event_window_days=extra["event_window_days"],
    )
    return {
        "methodology_version": rc["methodology_version"],
        "concepts": rc["concepts"],
        "currencies": rc["currencies"],
        "by_currency": [
            {
                "currency": b["currency"],
                "totals": b["totals"],
                "by_dimension": b["by_dimension"]["rows"],
                "dimension_mode": b["by_dimension"]["mode"],
                "by_relationship_type": b["by_relationship_type"],
                "direct_indirect": b["direct_indirect"],
                "top_risk_weighted": b["risk_weighted_contribution"][:5],
            }
            for b in rc["by_currency"]
        ],
        "by_event": rc["by_event"]["rows"],
        "event_filter": rc["by_event"].get("filter") or {},
        "dimension_decomposition": rc.get("dimension_decomposition") or {},
        "gaps": rc["gaps"],
        "basis": "Module 02 risk contribution engine reused over the same relationship network filters (affected_entities selection applies to the scenario exposure simulation only); event_types and event_window_days filters are passed to the Module 02 event contribution.",
    }


def _scenario_event_contribution(db: Session, entity_id: str, extra: dict, network_block: dict) -> dict:
    """Scenario-scoped Agent 5 snapshot event contribution (origin + included network enterprises).

    Applies event_types and event_window_days (inclusive UTC window anchored to the origin's latest
    Agent 5 snapshot created_at). Events of excluded/unrelated enterprises are never included.
    """
    included_ids: list[str] = [entity_id]
    depth_map: dict[str, dict] = {entity_id: {"depth": 0, "role": "ORIGIN"}}
    if network_block.get("enabled"):
        for row in network_block.get("entities") or []:
            eid = row.get("entity_id")
            if eid and eid not in depth_map:
                included_ids.append(eid)
                depth_map[eid] = {"depth": row.get("depth"), "role": row.get("role")}
    origin_snap = core.latest_snapshot(db, entity_id)
    reference_time = origin_snap.created_at if origin_snap is not None else None
    rows, gaps, meta = rc_mod.compute_event_contributions(
        db, included_ids, event_types=extra["event_types"],
        event_window_days=extra["event_window_days"], reference_time=reference_time,
    )
    for r in rows:
        info = depth_map.get(r["entity_id"], {})
        r["depth"] = info.get("depth")
        r["role"] = info.get("role")
    meta["scope_note"] = (
        "Events are limited to the origin enterprise and the included relationship-network enterprises "
        "(after depth/type/basis/affected_entities selection); unrelated or excluded enterprises are never included."
    )
    return {
        "rows": rows,
        "filter": meta,
        "gaps": gaps,
        "scoped_entity_ids": included_ids,
        "basis": "Scenario event contribution = Agent 5 snapshot events scoped to origin + included network enterprises, filtered by event_types and event_window_days (inclusive UTC window anchored to origin snapshot.created_at when supplied); weighted by the event dimension's Agent 5 dimension score. DERIVED/DETERMINISTIC; not a prediction, causal attribution, probability, expected loss or VaR/CVaR. Missing event_time is never treated as inside a time window.",
    }


def _entity_scenario_result(db: Session, entity_id: str, compute_payload: dict) -> dict:
    related_payload = {k: compute_payload[k] for k in ("dimension_threshold", "affected_fraction", "loss_rate", "score_shock", "thresholds", "scenario_type") if k in compute_payload}
    if not related_payload.get("scenario_type"):
        related_payload["scenario_type"] = "CUSTOM"
    return base_scenarios._compute(db, entity_id, related_payload)


def _entity_currency_values(res: dict) -> list[dict]:
    out: list[dict] = []
    if res.get("multi_currency"):
        for cur in sorted((res.get("by_currency") or {}).keys()):
            slot = res["by_currency"].get(cur) or {}
            out.append({"currency": cur, "actual_outstanding_exposure": slot.get("actual_outstanding_exposure"),
                        "potentially_affected_exposure": slot.get("potentially_affected_exposure"),
                        "estimated_loss": slot.get("estimated_loss")})
    else:
        cur = res.get("currency")
        if cur:
            out.append({"currency": cur, "actual_outstanding_exposure": res.get("actual_outstanding_exposure"),
                        "potentially_affected_exposure": res.get("potentially_affected_exposure"),
                        "estimated_loss": res.get("estimated_loss")})
    return out


def _network_block(db: Session, entity_id: str, compute_payload: dict, extra: dict, loss_rate: float | None,
                   base_origin_result: dict | None = None) -> dict:
    depth = extra["network_depth"]
    if depth == 0:
        return {"enabled": False, "depth": 0, "note": "Network simulation disabled (network_depth=0); only the origin entity is simulated."}
    graph = rel_mod.build_relationship_graph(
        db, entity_id, depth=depth, types=extra["network_types"], bases=extra["network_basis"],
        min_confidence=extra["network_min_confidence"],
    )
    nodes = graph["nodes"]
    origin_node = next(n for n in nodes if n["depth"] == 0)
    related_nodes = [n for n in nodes if n["depth"] > 0]
    related_ids_reachable = {n["entity_id"] for n in related_nodes}
    excluded_entities: list[str] = []
    if extra["affected_entities"]:
        wanted = set(extra["affected_entities"])
        unknown = sorted(wanted - related_ids_reachable - {entity_id})
        if unknown:
            raise ValueError(f"affected_entities must be reachable within network_depth {depth}: {unknown}")
        excluded_entities = sorted(related_ids_reachable - wanted)
        related_nodes = [n for n in related_nodes if n["entity_id"] in wanted]
    factor = 1.0 + (extra["exposure_change_pct"] or 0.0) / 100.0
    confidence_scale = extra["confidence_scale"] if extra["confidence_scale"] is not None else 1.0
    duration = extra["duration_months"] if extra["duration_months"] is not None else 1.0

    base_origin_result = base_origin_result if base_origin_result is not None else base_scenarios._compute(db, entity_id, compute_payload)

    def build_entity_row(node: dict, entity_res: dict, path_weight: float) -> dict:
        exposures: list[dict] = []
        for cv in _entity_currency_values(entity_res):
            pot = cv["potentially_affected_exposure"]
            adjusted = round(pot * factor, 2) if pot is not None else None
            weighted = round(adjusted * path_weight, 2) if adjusted is not None else None
            est = round(adjusted * loss_rate, 2) if (adjusted is not None and loss_rate is not None) else None
            w_est = round(weighted * loss_rate, 2) if (weighted is not None and loss_rate is not None) else None
            dur_est = round(w_est * duration, 2) if w_est is not None else None
            exposures.append({
                "currency": cv["currency"],
                "actual_outstanding_exposure": cv["actual_outstanding_exposure"],
                "entity_potentially_affected_exposure": pot,
                "entity_estimated_loss": cv["estimated_loss"],
                "adjusted_potentially_affected_exposure": adjusted,
                "path_weight": round(path_weight, 4),
                "weighted_potentially_affected_exposure": weighted,
                "estimated_loss": est,
                "weighted_estimated_loss": w_est,
                "duration_scaled_estimated_loss": dur_est,
            })
        path = node.get("path") or {"entity_ids": [node["entity_id"]], "edge_ids": [], "steps": [], "relationship_types": [], "relation_bases": [], "confidences": [], "min_confidence": None, "min_relation_basis": None, "path_weight": round(path_weight, 4)}
        return {
            "entity_id": node["entity_id"], "entity_label": node["entity_label"], "depth": node["depth"],
            "role": node["role"], "direct": node["depth"] <= 1, "path": path,
            "path_weight": round(path_weight, 4), "confidence_scale": confidence_scale,
            "scenario_snapshot_id": entity_res.get("snapshot_id"),
            "exposures": exposures,
            "entity_data_gaps": list(entity_res.get("data_gaps") or []),
            "basis": "Entity exposure is computed by the existing deterministic scenario rules for this entity; adjusted/weighted/loss values are DERIVED scenario assumptions using path_weight = recorded relationship path weight × confidence_scale (user assumption) and exposure_change_pct / loss_rate / duration_months scenario inputs.",
        }

    rows: list[dict] = [build_entity_row(origin_node, base_origin_result, 1.0)]
    for node in sorted(related_nodes, key=lambda n: (n["depth"], n["entity_id"])):
        entity_res = _entity_scenario_result(db, node["entity_id"], compute_payload) if node["entity_id"] != entity_id else base_origin_result
        base_path_weight = (node.get("path") or {}).get("path_weight")
        path_weight = (float(base_path_weight) if isinstance(base_path_weight, (int, float)) else 0.0) * confidence_scale
        rows.append(build_entity_row(node, entity_res, path_weight))

    # Aggregate network totals per currency (never summed across currencies).
    currency_set: list[str] = sorted({x["currency"] for r in rows for x in r["exposures"]})
    by_currency: list[dict] = []
    for cur in currency_set:
        slots = [(r, x) for r in rows for x in r["exposures"] if x["currency"] == cur]
        def ssum(field: str) -> float | None:
            vals = [x[field] for _, x in slots if x[field] is not None]
            return round(sum(vals), 2) if vals else None
        by_currency.append({
            "currency": cur,
            "entities_in_currency": len(slots),
            "actual_outstanding_exposure": ssum("actual_outstanding_exposure"),
            "scenario_potentially_affected_exposure": ssum("adjusted_potentially_affected_exposure"),
            "unweighted_entity_potentially_affected_exposure": ssum("entity_potentially_affected_exposure"),
            "weighted_potentially_affected_exposure": ssum("weighted_potentially_affected_exposure"),
            "estimated_loss": ssum("estimated_loss"),
            "weighted_estimated_loss": ssum("weighted_estimated_loss"),
            "duration_scaled_weighted_loss": ssum("duration_scaled_estimated_loss"),
            "partial": any(x["adjusted_potentially_affected_exposure"] is None for _, x in slots),
            "loss_calculated": loss_rate is not None,
            "basis": "DERIVED scenario network totals: entity scenario potentially-affected exposure × exposure factor (1 + exposure_change_pct/100) × path_weight (recorded relationship path weight × confidence_scale). Actual outstanding exposure is recorded data. Missing entity data is excluded and flagged partial, never zero-filled.",
        })
    top_by_currency: list[dict] = []
    for cur in currency_set:
        items = [{"entity_id": r["entity_id"], "entity_label": r["entity_label"], "depth": r["depth"],
                  "role": r["role"], "path_weight": r["path_weight"],
                  "weighted_potentially_affected_exposure": x["weighted_potentially_affected_exposure"],
                  "estimated_loss": x["estimated_loss"], "weighted_estimated_loss": x["weighted_estimated_loss"]}
                 for r in rows for x in r["exposures"] if x["currency"] == cur and x["weighted_potentially_affected_exposure"] is not None]
        items.sort(key=lambda it: (-float(it["weighted_potentially_affected_exposure"]), it["entity_id"]))
        top_by_currency.append({"currency": cur, "top": items[:10]})

    gaps: list[str] = []
    if len(rows) <= 1:
        gaps.append("No related enterprises are included in this scenario (none reachable within network_depth/filters or all excluded by affected_entities).")
    if any(x["weighted_potentially_affected_exposure"] is None for r in rows for x in r["exposures"]):
        gaps.append("Some scenario entity exposures are unavailable (no snapshot or no active recorded facility) — network totals are partial.")
    if loss_rate is None:
        gaps.append("No loss_rate supplied — estimated loss and duration-scaled weighted loss are not calculated.")
    if extra["affected_entities"]:
        gaps.append("affected_entities selection limits the scenario to the listed related enterprises; excluded entities are not simulated in the network total.")

    rc_summary = _risk_contribution_summary(db, entity_id, extra)
    return {
        "enabled": True,
        "depth": depth,
        "filters": graph["filters"],
        "truncated": graph["truncated"],
        "affected_entities": extra["affected_entities"] or [],
        "excluded_entities": excluded_entities,
        "confidence_scale": confidence_scale,
        "exposure_change_pct": extra["exposure_change_pct"],
        "duration_months": duration,
        "loss_rate_supplied": loss_rate,
        "origin": rows[0],
        "entities": rows,
        "included_entity_count": len(rows),
        "by_currency": by_currency,
        "top_entities_by_currency": top_by_currency,
        "risk_contribution_summary": rc_summary,
        "gaps": gaps,
        "causation_note": CAUSATION_SCENARIO_NOTE,
        "basis": "Network scenario simulation: Module 01 recorded relationship graph (depth-limited, filtered) selects related enterprises; each enterprise's exposure is evaluated with the existing Module 03 deterministic scenario rules; results are aggregated per currency using relationship path weight (confidence × basis, min along path) × user confidence_scale. Module 02 risk contribution summary is included via the shared engine. No real records are modified and no causal transmission is modelled.",
    }


def compute_full_scenario(db: Session, entity_id: str, payload: dict | None) -> dict:
    """Compute the existing base scenario plus optional network simulation and user assumptions."""
    payload = dict(payload or {})
    extra = _expand_extra(payload)
    assumption_notes: list[str] = []
    compute_payload = dict(payload)
    for k in ("network_depth", "network_types", "network_basis", "network_min_confidence", "affected_entities",
              "exposure_change_pct", "duration_months", "confidence_scale", "severity", "event_types",
              "event_window_days"):
        compute_payload.pop(k, None)
    for k in ("user_assumptions",):
        compute_payload.pop(k, None)
    raw_shock = payload.get("score_shock")
    if raw_shock in (None, "") and extra["severity"] is not None:
        shock = SEVERITY_SHOCK[extra["severity"]]
        compute_payload["score_shock"] = shock
        assumption_notes.append(SEVERITY_SHOCK_BASIS)
        assumption_notes.append(f"effective_score_shock: {shock:+g} (derived from severity {extra['severity']}).")
    elif extra["severity"] is not None:
        assumption_notes.append(f"USER_ASSUMPTION: severity label {extra['severity']} recorded; explicit score_shock {float(raw_shock):+g} used.")
    base = base_scenarios._compute(db, entity_id, compute_payload)
    loss_rate = base["parameters"].get("loss_rate")
    loss_rate = float(loss_rate) if loss_rate is not None else None
    factor = 1.0 + (extra["exposure_change_pct"] or 0.0) / 100.0
    duration = extra["duration_months"] if extra["duration_months"] is not None else 1.0
    adjusted_pot = round(base["potentially_affected_exposure"] * factor, 2) if base["potentially_affected_exposure"] is not None else None
    adjusted_loss = round(adjusted_pot * loss_rate, 2) if (adjusted_pot is not None and loss_rate is not None) else None
    duration_scaled_loss = round(adjusted_loss * duration, 2) if adjusted_loss is not None else None
    if extra["exposure_change_pct"] is not None and extra["exposure_change_pct"] != 0:
        assumption_notes.append(f"USER_ASSUMPTION: exposure_change_pct {extra['exposure_change_pct']:+g}% applied to scenario potentially-affected exposure only (factor {factor:.4f}); recorded actual outstanding exposure is unchanged.")
    if extra["duration_months"] is not None:
        assumption_notes.append(f"USER_ASSUMPTION: duration_months {duration:g} scales scenario estimated loss linearly (duration_scaled_estimated_loss = adjusted_estimated_loss × {duration:g}); no discounting or probability model is applied.")
    if extra["confidence_scale"] is not None:
        assumption_notes.append(f"USER_ASSUMPTION: confidence_scale {extra['confidence_scale']:g} multiplies related-entity path weights in the network simulation only.")
    for ua in extra["user_assumptions"]:
        assumption_notes.append(f"USER_ASSUMPTION: {ua}")

    params_out = dict(base["parameters"])
    params_out.update({
        "network_depth": extra["network_depth"],
        "network_types": extra["network_types"] or [],
        "network_basis": extra["network_basis"] or [],
        "network_min_confidence": extra["network_min_confidence"],
        "affected_entities": extra["affected_entities"] or [],
        "exposure_change_pct": extra["exposure_change_pct"],
        "duration_months": extra["duration_months"],
        "confidence_scale": extra["confidence_scale"],
        "severity": extra["severity"],
        "event_types": extra["event_types"] or [],
        "event_window_days": extra["event_window_days"],
        "user_assumptions": extra["user_assumptions"],
    })
    result = dict(base)
    result["parameters"] = params_out
    result["methodology_version"] = core.METHODOLOGY_SCENARIO
    result["scenario_builder_version"] = METHODOLOGY_SCENARIO_NETWORK
    result["scenario_builder"] = {
        "version": METHODOLOGY_SCENARIO_NETWORK,
        "risk_event_types": extra["event_types"] or [],
        "severity": extra["severity"],
        "network_depth": extra["network_depth"],
        "network_types": extra["network_types"] or [],
        "network_basis": extra["network_basis"] or [],
        "affected_entities": extra["affected_entities"] or [],
        "exposure_change_pct": extra["exposure_change_pct"],
        "duration_months": extra["duration_months"],
        "confidence_scale": extra["confidence_scale"],
        "event_window_days": extra["event_window_days"],
        "user_assumptions": extra["user_assumptions"],
        "assumptions_applied": assumption_notes,
    }
    result["exposure_change_pct"] = extra["exposure_change_pct"]
    result["adjusted_potentially_affected_exposure"] = adjusted_pot
    result["adjusted_estimated_loss"] = adjusted_loss
    result["duration_months"] = duration
    result["duration_scaled_estimated_loss"] = duration_scaled_loss
    result["user_assumptions"] = extra["user_assumptions"]
    result["assumption_notes"] = assumption_notes
    result["labels"] = dict(base["labels"])  # unchanged base contract
    result["builder_labels"] = {
        "adjusted_potentially_affected_exposure": "ASSUMPTION_BASED" if extra["exposure_change_pct"] is not None else "DERIVED",
        "adjusted_estimated_loss": "ASSUMPTION_BASED" if adjusted_loss is not None else "NOT_CALCULATED",
        "duration_scaled_estimated_loss": "ASSUMPTION_BASED" if duration_scaled_loss is not None else "NOT_CALCULATED",
        "weighted_potentially_affected_exposure": "DERIVED",
    }
    result["network_enabled"] = bool(extra["network_depth"] > 0)
    network_block = _network_block(db, entity_id, compute_payload, extra, loss_rate, base_origin_result=base)
    result["network"] = network_block
    event_block = _scenario_event_contribution(db, entity_id, extra, network_block)
    result["event_contribution"] = event_block
    event_meta = event_block.get("filter") or {}
    if extra["event_window_days"] is not None:
        if event_meta.get("window_applied"):
            assumption_notes.append(
                f"USER_ASSUMPTION: event_window_days {extra['event_window_days']} filters scoped Agent 5 snapshot events to the inclusive UTC window "
                f"[{event_meta.get('window_start')}, {event_meta.get('window_end')}] anchored to origin snapshot createdAt {event_meta.get('reference_time')}; "
                "events outside the window or without a parseable event_time are excluded (never treated as inside the window)."
            )
        else:
            assumption_notes.append(
                f"USER_ASSUMPTION: event_window_days {extra['event_window_days']} requested but could not be anchored (no origin Agent 5 snapshot reference_time); event contribution is empty."
            )
    result["causation_note"] = CAUSATION_SCENARIO_NOTE
    result["scenario_separation_note"] = "Scenario results are hypothetical simulations stored separately from real exposure and real assessments; they never modify real records."
    return result


# ---------------------------------------------------------------------------------------------
# Scenario persistence: edit / duplicate / run / history
# ---------------------------------------------------------------------------------------------
def _get_row(db: Session, scenario_id: str) -> A6ExposureScenario:
    row = db.query(A6ExposureScenario).filter(A6ExposureScenario.scenario_id == scenario_id).first()
    if row is None:
        raise LookupError(f"scenario not found: {scenario_id}")
    return row


def _add_run(db: Session, row: A6ExposureScenario, result: dict, actor: str | None) -> A6ScenarioRun:
    run = base_scenarios.new_run_row(row.scenario_id, row.entity_id, row.parameters, result, actor, base_scenarios.next_run_number(db, row.scenario_id))
    db.add(run)
    return run


def edit_scenario(db: Session, scenario_id: str, payload: dict | None) -> dict:
    row = _get_row(db, scenario_id)
    data = dict(payload or {})
    actor = data.get("actor")
    merged = dict(row.parameters or {})
    if "thresholds_used" in merged and "thresholds" not in merged:
        merged["thresholds"] = merged.get("thresholds_used")
    merged.pop("thresholds_used", None)
    if "scenario_type" in data:
        if data["scenario_type"] is None:
            raise ValueError("scenario_type cannot be null")
        merged["scenario_type"] = data["scenario_type"]
    _apply_scenario_param_updates(merged, data)
    if "name" in data:
        if data["name"] is None:
            raise ValueError("name cannot be null")
        name = str(data["name"]).strip()
        if not name or len(name) > 200:
            raise ValueError("name must be 1..200 characters")
        row.name = name
    if "description" in data:
        desc = data.get("description")
        row.description = str(desc).strip() if desc is not None and str(desc).strip() else None
    result = compute_full_scenario(db, row.entity_id, merged)
    row.scenario_type = result["scenario_type"]
    row.parameters = result["parameters"]
    row.result = result
    row.data_nature = result["data_nature"]
    run = _add_run(db, row, result, (str(actor).strip() if actor is not None and str(actor).strip() else None))
    db.commit()
    db.refresh(row)
    db.refresh(run)
    out = base_scenarios.scenario_dict(row)
    out["latest_run"] = base_scenarios.run_dict(run)
    return out


def duplicate_scenario(db: Session, scenario_id: str, payload: dict | None = None) -> dict:
    src = _get_row(db, scenario_id)
    data = dict(payload or {})
    name = str(data.get("name") or f"{src.name} (copy)").strip()[:200]
    if not name:
        raise ValueError("name is required")
    result = compute_full_scenario(db, src.entity_id, dict(src.parameters or {}))
    actor = data.get("actor") or data.get("created_by") or src.created_by
    row = A6ExposureScenario(
        scenario_id="scen-" + uuid.uuid4().hex[:10], entity_id=src.entity_id, impact_id=src.impact_id,
        name=name, description=src.description, scenario_type=result["scenario_type"],
        parameters=result["parameters"], result=result, data_nature=result["data_nature"],
        created_by=actor or "agent6",
    )
    db.add(row)
    db.flush()
    db.add(base_scenarios.new_run_row(row.scenario_id, row.entity_id, result["parameters"], result, row.created_by, 1))
    db.commit()
    db.refresh(row)
    return base_scenarios.scenario_dict(row)


def run_scenario(db: Session, scenario_id: str, payload: dict | None = None) -> dict:
    row = _get_row(db, scenario_id)
    data = dict(payload or {})
    actor = data.get("actor")
    params = dict(row.parameters or {})
    if "thresholds_used" in params and "thresholds" not in params:
        params["thresholds"] = params.get("thresholds_used")
    params.pop("thresholds_used", None)
    overrides = data.get("parameters") if isinstance(data.get("parameters"), dict) else {}
    if overrides:
        _apply_scenario_param_updates(params, overrides)
    top_updates = {k: data[k] for k in SCENARIO_INPUT_KEYS if k in data}
    if top_updates:
        _apply_scenario_param_updates(params, top_updates)
    result = compute_full_scenario(db, row.entity_id, params)
    row.scenario_type = result["scenario_type"]
    row.parameters = result["parameters"]
    row.result = result
    row.data_nature = result["data_nature"]
    run = _add_run(db, row, result, (str(actor).strip() if actor is not None and str(actor).strip() else None))
    db.commit()
    db.refresh(row)
    db.refresh(run)
    return {"scenario": base_scenarios.scenario_dict(row), "run": base_scenarios.run_dict(run)}


def list_scenario_runs(db: Session, scenario_id: str) -> dict:
    _get_row(db, scenario_id)
    runs = (
        db.query(A6ScenarioRun).filter(A6ScenarioRun.scenario_id == scenario_id)
        .order_by(A6ScenarioRun.run_number.desc(), A6ScenarioRun.id.desc()).all()
    )
    items = [base_scenarios.run_dict(r) for r in runs]
    return {
        "scenario_id": scenario_id, "items": items, "total": len(items),
        "latest_run_id": items[0]["run_id"] if items else None,
        "basis": "Append-only scenario run history for this scenario. Each run stores the inputs (parameters) and result of the simulation at that time; the scenario row holds the latest result. Scenario results are hypothetical simulations and never modify real exposure/risk records.",
    }


# ---------------------------------------------------------------------------------------------
# Stress testing / sensitivity / comparison
# ---------------------------------------------------------------------------------------------
def _summary_for_result(result: dict) -> dict:
    net = result.get("network") or {}
    enabled = bool(net.get("enabled"))
    return {
        "currency": result.get("currency"), "currencies": result.get("currencies"),
        "multi_currency": result.get("multi_currency"),
        "actual_outstanding_exposure": result.get("actual_outstanding_exposure"),
        "potentially_affected_exposure": result.get("potentially_affected_exposure"),
        "estimated_loss": result.get("estimated_loss"),
        "adjusted_potentially_affected_exposure": result.get("adjusted_potentially_affected_exposure"),
        "adjusted_estimated_loss": result.get("adjusted_estimated_loss"),
        "duration_scaled_estimated_loss": result.get("duration_scaled_estimated_loss"),
        "network_enabled": enabled,
        "network_by_currency": [
            {"currency": x.get("currency"), "weighted_potentially_affected_exposure": x.get("weighted_potentially_affected_exposure"),
             "weighted_estimated_loss": x.get("weighted_estimated_loss"), "duration_scaled_weighted_loss": x.get("duration_scaled_weighted_loss"),
             "partial": x.get("partial")}
            for x in (net.get("by_currency") or [])
        ] if enabled else [],
        "top_entity_by_currency": [
            {"currency": t.get("currency"), "top": (t.get("top") or [None])[0]}
            for t in (net.get("top_entities_by_currency") or [])
        ] if enabled else [],
        "assumption_notes": list(result.get("assumption_notes") or []),
        "data_gaps": list(result.get("data_gaps") or []),
        "event_contribution_summary": {
            "events_included": (result.get("event_contribution") or {}).get("filter", {}).get("events_included"),
            "events_excluded_by_type": (result.get("event_contribution") or {}).get("filter", {}).get("events_excluded_by_type"),
            "events_excluded_by_time_window": (result.get("event_contribution") or {}).get("filter", {}).get("events_excluded_by_time_window"),
            "events_excluded_missing_time": (result.get("event_contribution") or {}).get("filter", {}).get("events_excluded_missing_time"),
            "event_window_days": (result.get("event_contribution") or {}).get("filter", {}).get("event_window_days"),
            "window_applied": (result.get("event_contribution") or {}).get("filter", {}).get("window_applied"),
            "window_start": (result.get("event_contribution") or {}).get("filter", {}).get("window_start"),
            "window_end": (result.get("event_contribution") or {}).get("filter", {}).get("window_end"),
            "reference_time": (result.get("event_contribution") or {}).get("filter", {}).get("reference_time"),
        },
    }


def _base_params_from_payload(payload: dict) -> dict:
    base = payload.get("base_parameters") if isinstance(payload.get("base_parameters"), dict) else {}
    out = _scenario_param_subset(base)
    for k in SCENARIO_INPUT_KEYS:
        if k in payload and payload[k] is not None and k not in out:
            out[k] = payload[k]
    if "scenario_type" not in out:
        out["scenario_type"] = "CUSTOM"
    return out


def stress_test(db: Session, entity_id: str, payload: dict | None = None) -> dict:
    payload = dict(payload or {})
    base_params = _base_params_from_payload(payload)
    extra = _expand_extra(base_params)
    if "network_depth" not in payload and "base_parameters" not in payload:
        base_params["network_depth"] = 1  # stress testing defaults to a one-hop recorded relationship network
    base_params.setdefault("network_depth", 1 if "network_depth" not in (payload.get("base_parameters") or {}) else 0)
    threshold = float(base_params.get("dimension_threshold", 40.0))
    fraction = float(base_params.get("affected_fraction", 1.0))
    raw_shock = base_params.get("score_shock")
    shock_present = raw_shock is not None and raw_shock != ""
    shock = float(raw_shock) if shock_present else 0.0
    best = dict(base_params)
    best.update({
        "dimension_threshold": min(100.0, threshold + 10.0),
        "affected_fraction": round(fraction * 0.5, 4),
        "score_shock": max(-100.0, shock - 10.0),
    })
    base_case = dict(base_params)
    if shock_present:
        base_case["score_shock"] = shock
    worst = dict(base_params)
    worst.update({
        "dimension_threshold": max(0.0, threshold - 10.0),
        "affected_fraction": min(1.0, round(fraction + 0.25, 4)),
        "score_shock": min(100.0, shock + 10.0),
    })
    specs: list[tuple[str, str, str, dict]] = [
        ("best", "Best Case", "BEST_CASE", best),
        ("base", "Base Case", "BASE_CASE", base_case),
        ("worst", "Worst Case", "WORST_CASE", worst),
    ]
    raw_custom = payload.get("custom_cases")
    if raw_custom is not None:
        if not isinstance(raw_custom, list) or len(raw_custom) > 10:
            raise ValueError("custom_cases must be a list of at most 10 stress cases")
        for i, item in enumerate(raw_custom, start=1):
            if not isinstance(item, dict):
                raise ValueError("each custom case must be an object")
            label = str(item.get("label") or f"Custom stress case {i}").strip()[:120]
            overrides = item.get("parameters") if isinstance(item.get("parameters"), dict) else {}
            unknown_keys = sorted(set(overrides.keys()) - set(SCENARIO_INPUT_KEYS))
            if unknown_keys:
                raise ValueError(f"unsupported custom stress case parameter(s): {unknown_keys}")
            case = dict(base_params)
            case.update({k: v for k, v in overrides.items() if v is not None})
            specs.append((f"custom-{i}", label, "CUSTOM_STRESS", case))

    notes = [
        "Best/Base/Worst cases are deterministic rule-based stress variations around the supplied base parameters: Best raises the dimension threshold by +10, halves the affected fraction and applies a -10 score shock; Worst lowers the threshold by -10, raises the affected fraction by +0.25 (capped at 1) and applies a +10 score shock relative to the base score shock.",
        "All stress cases are hypothetical simulations (DERIVED / ASSUMPTION_BASED) and do not modify real exposure, Agent 5 snapshots or Agent 6 assessments. No loss is calculated unless a loss_rate is supplied.",
    ]
    cases: list[dict] = []
    for case_id, label, case_type, case_params in specs:
        case_params = dict(case_params)
        case_params["scenario_type"] = case_params.get("scenario_type") or "CUSTOM"
        result = compute_full_scenario(db, entity_id, case_params)
        cases.append({
            "case_id": case_id, "label": label, "case_type": case_type,
            "parameters": result["parameters"], "summary": _summary_for_result(result),
            "assumption_notes": result.get("assumption_notes") or [],
            "result": result,
        })
    return {
        "entity_id": entity_id, "entity_label": core.entity_label(db, entity_id),
        "data_nature": core.data_nature(entity_id),
        "methodology_version": METHODOLOGY_STRESS_TEST,
        "base_parameters": set_ordered(base_params),
        "cases": cases,
        "case_count": len(cases),
        "read_only": True,
        "causation_note": CAUSATION_SCENARIO_NOTE,
        "notes": notes,
        "basis": "Stress cases are user-labelled assumption sets evaluated by the same deterministic scenario engine (base scenario rules + optional Module 01 network / Module 02 risk contribution). Cases are independent and read-only; nothing is persisted.",
    }


def set_ordered(d: dict) -> dict:
    return {k: d[k] for k in sorted(d.keys())}


def _default_sensitivity_values(parameter: str, base_params: dict) -> list:
    if parameter == "dimension_threshold":
        t = float(base_params.get("dimension_threshold", 40.0))
        return sorted({max(0.0, min(100.0, t + d)) for d in (-20.0, -10.0, 0.0, 10.0, 20.0)})
    if parameter == "affected_fraction":
        return [0.0, 0.25, 0.5, 0.75, 1.0]
    if parameter == "score_shock":
        raw = base_params.get("score_shock")
        s = float(raw) if raw not in (None, "") else 0.0
        return sorted({max(-100.0, min(100.0, s + d)) for d in (-20.0, -10.0, 0.0, 10.0, 20.0)})
    if parameter == "loss_rate":
        return [0.0, 0.05, 0.1, 0.25, 0.5]
    if parameter == "exposure_change_pct":
        return [-20.0, -10.0, 0.0, 10.0, 20.0]
    if parameter == "confidence_scale":
        return [0.25, 0.5, 0.75, 1.0]
    if parameter == "duration_months":
        return [0.25, 0.5, 1.0, 3.0, 6.0, 12.0]
    if parameter == "network_depth":
        return [0, 1, 2, 3]
    raise ValueError(f"unsupported sensitivity parameter: {parameter}")


def sensitivity_analysis(db: Session, entity_id: str, payload: dict | None = None) -> dict:
    payload = dict(payload or {})
    parameter = str(payload.get("parameter") or "dimension_threshold").strip()
    if parameter not in SUPPORTED_SENSITIVITY_PARAMETERS:
        raise ValueError(f"parameter must be one of {SUPPORTED_SENSITIVITY_PARAMETERS}")
    base_params = _base_params_from_payload(payload)
    # network-dependent parameters should exercise the network when no network_depth is configured
    if parameter in ("confidence_scale",) and not base_params.get("network_depth"):
        base_params["network_depth"] = 1
    raw_values = payload.get("values")
    if raw_values is not None:
        if not isinstance(raw_values, list) or not raw_values or len(raw_values) > 20:
            raise ValueError("values must be a non-empty list of at most 20 numbers")
        values = []
        for v in raw_values:
            if parameter in ("network_depth",):
                if isinstance(v, bool) or not isinstance(v, int):
                    raise ValueError("network_depth sensitivity values must be integers")
                values.append(v)
            else:
                values.append(_num_or_none(v))
                if values[-1] is None:
                    raise ValueError("sensitivity values must be numeric")
    else:
        values = _default_sensitivity_values(parameter, base_params)
    rows: list[dict] = []
    for val in values:
        case_params = dict(base_params)
        case_params[parameter] = val
        result = compute_full_scenario(db, entity_id, case_params)
        summary = _summary_for_result(result)
        rows.append({
            "parameter": parameter, "value": val, "parameters": result["parameters"],
            "result_summary": summary,
            "potentially_affected_exposure": summary["potentially_affected_exposure"],
            "adjusted_potentially_affected_exposure": summary["adjusted_potentially_affected_exposure"],
            "estimated_loss": summary["estimated_loss"],
            "adjusted_estimated_loss": summary["adjusted_estimated_loss"],
            "duration_scaled_estimated_loss": summary["duration_scaled_estimated_loss"],
            "network_by_currency": summary["network_by_currency"],
            "top_entity_by_currency": summary["top_entity_by_currency"],
            "assumption_notes": summary["assumption_notes"],
            "data_gaps": summary["data_gaps"],
        })
    extra = _expand_extra(base_params)
    return {
        "entity_id": entity_id, "entity_label": core.entity_label(db, entity_id),
        "data_nature": core.data_nature(entity_id),
        "methodology_version": METHODOLOGY_SENSITIVITY,
        "parameter": parameter, "parameter_label": PARAMETER_LABELS.get(parameter, parameter),
        "base_parameters": set_ordered(base_params),
        "values": values,
        "rows": rows,
        "row_count": len(rows),
        "network_depth_used": extra["network_depth"],
        "read_only": True,
        "notes": [
            "One-at-a-time deterministic parameter sensitivity: each row re-runs the scenario engine with the same base inputs and only the listed parameter changed. Rows are not correlated observations and do not imply statistical correlation or causation.",
            "Scenario results are hypothetical simulations (DERIVED / ASSUMPTION_BASED) and do not modify real exposure, Agent 5 snapshots or Agent 6 assessments.",
            "Relationship confidence scale affects only related-entity path weights; it requires network_depth >= 1 to change network results.",
        ],
        "causation_note": CAUSATION_SCENARIO_NOTE,
    }


def _scenario_entity_impacts(result: dict) -> list[dict]:
    net = result.get("network") or {}
    if not net.get("enabled"):
        return []
    out: list[dict] = []
    for e in net.get("entities") or []:
        exps = {}
        for x in e.get("exposures") or []:
            exps[x["currency"]] = {
                "weighted_potentially_affected_exposure": x.get("weighted_potentially_affected_exposure"),
                "estimated_loss": x.get("estimated_loss"),
                "weighted_estimated_loss": x.get("weighted_estimated_loss"),
                "duration_scaled_estimated_loss": x.get("duration_scaled_estimated_loss"),
                "path_weight": x.get("path_weight"),
            }
        out.append({"entity_id": e["entity_id"], "entity_label": e["entity_label"], "depth": e["depth"], "exposures": exps})
    return out


def compare_scenarios(db: Session, entity_id: str, scenario_ids: list[str]) -> dict:
    if not isinstance(scenario_ids, list) or len(scenario_ids) < 2 or len(scenario_ids) > 6:
        raise ValueError("scenario_ids must contain between 2 and 6 scenario ids")
    ids: list[str] = []
    for sid in scenario_ids:
        s = str(sid or "").strip()
        if not s:
            raise ValueError("scenario_ids must contain non-empty scenario ids")
        if s not in ids:
            ids.append(s)
    if len(ids) < 2:
        raise ValueError("scenario_ids must contain at least 2 distinct scenario ids")
    rows: list[A6ExposureScenario] = []
    for sid in ids:
        r = db.query(A6ExposureScenario).filter(A6ExposureScenario.scenario_id == sid).first()
        if r is None:
            raise LookupError(f"scenario not found: {sid}")
        if r.entity_id != entity_id:
            raise ValueError(f"scenario {sid} does not belong to entity {entity_id}")
        rows.append(r)
    scenarios_out: list[dict] = []
    entity_union: dict[str, dict] = {}
    param_values: dict[str, dict] = {}
    for r in rows:
        d = base_scenarios.scenario_dict(r)
        sid = r.scenario_id
        summary = _summary_for_result(d)
        params = dict(d.get("parameters") or {})
        for k, v in params.items():
            if k in ("network_types", "network_basis", "affected_entities", "event_types", "user_assumptions", "thresholds_used"):
                continue
            param_values.setdefault(k, {})[sid] = v
        for ent in _scenario_entity_impacts(d):
            slot = entity_union.setdefault(ent["entity_id"], {"entity_id": ent["entity_id"], "entity_label": ent["entity_label"], "scenarios": {}})
            slot["scenarios"][sid] = ent["exposures"]
        rc = ((d.get("network") or {}).get("risk_contribution_summary") or {}) if (d.get("network") or {}).get("enabled") else None
        scenarios_out.append({
            "scenario_id": sid, "name": r.name, "description": r.description, "scenario_type": r.scenario_type,
            "created_at": core.iso(r.created_at), "created_by": r.created_by,
            "parameters": params,
            "summary": summary,
            "risk_contribution": [
                {"currency": b.get("currency"), "totals": b.get("totals"), "by_dimension": b.get("by_dimension"),
                 "by_relationship_type": b.get("by_relationship_type"), "direct_indirect": b.get("direct_indirect")}
                for b in (rc or {}).get("by_currency", [])
            ] if rc else [],
        })
    base_sid = rows[0].scenario_id
    base_summary = scenarios_out[0]["summary"]
    delta_fields = ["actual_outstanding_exposure", "potentially_affected_exposure", "adjusted_potentially_affected_exposure",
                    "estimated_loss", "adjusted_estimated_loss", "duration_scaled_estimated_loss"]
    for item in scenarios_out:
        s = item["summary"]
        deltas: dict[str, Any] = {}
        for f in delta_fields:
            a, b = s.get(f), base_summary.get(f)
            deltas[f] = round(float(a) - float(b), 2) if isinstance(a, (int, float)) and isinstance(b, (int, float)) else None
        # Network weighted impact deltas per currency relative to baseline scenario.
        base_net = {x["currency"]: x for x in base_summary.get("network_by_currency", [])}
        net_deltas = []
        for x in s.get("network_by_currency", []):
            b = base_net.get(x["currency"], {})
            bv = b.get("weighted_potentially_affected_exposure")
            cv = x.get("weighted_potentially_affected_exposure")
            net_deltas.append({
                "currency": x["currency"],
                "weighted_potentially_affected_exposure": cv,
                "weighted_potentially_affected_exposure_delta_vs_baseline": round(float(cv) - float(bv), 2) if isinstance(cv, (int, float)) and isinstance(bv, (int, float)) else None,
                "weighted_estimated_loss": x.get("weighted_estimated_loss"),
            })
        item["deltas_vs_baseline"] = deltas
        item["network_deltas_vs_baseline"] = net_deltas
    parameter_diff = []
    for k in sorted(param_values.keys()):
        vals = param_values[k]
        distinct = {repr(vals.get(sid)) for sid in ids}
        parameter_diff.append({
            "parameter": k, "label": PARAMETER_LABELS.get(k, k), "values": {sid: vals.get(sid) for sid in ids},
            "differs": len(distinct) > 1,
            "baseline_value": vals.get(base_sid),
        })
    entity_comparison = sorted(entity_union.values(), key=lambda e: (
        -(float((e["scenarios"].get(base_sid, {}).get(next(iter(e["scenarios"].get(base_sid, {})), ""), {}) or {}).get("weighted_potentially_affected_exposure") or -1.0))
        if e["scenarios"].get(base_sid) else 1.0, e["entity_id"]))
    return {
        "entity_id": entity_id, "entity_label": core.entity_label(db, entity_id),
        "data_nature": core.data_nature(entity_id),
        "methodology_version": METHODOLOGY_COMPARISON,
        "scenario_ids": ids, "baseline_scenario_id": base_sid,
        "scenarios": scenarios_out,
        "parameter_diff": parameter_diff,
        "entity_comparison": entity_comparison,
        "notes": [
            "Comparison is between stored hypothetical scenario simulations of the same entity; scenario results are DERIVED / ASSUMPTION_BASED and separate from real exposure and real assessments.",
            "Parameter differences describe input differences only and do not imply causal effects; entity comparison shows scenario-weighted impacts per currency without summing across currencies.",
            "Risk contribution comparison is produced by the Module 02 risk contribution engine over each scenario's relationship network filters.",
        ],
        "causation_note": CAUSATION_SCENARIO_NOTE,
        "basis": "Deterministic side-by-side comparison of stored Agent 6 scenarios (parameters, per-currency exposure/estimated loss, network-weighted impact, related-entity impacts and risk contribution decomposition).",
    }
