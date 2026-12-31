"""Phase 13A — Risk Change Intelligence (Agent 5).

Deterministic comparison of two real Assessment Snapshots of the same entity:
overall change, exact contribution decomposition (data vs weight vs interaction),
dimension-level changes, event/evidence changes, risk drivers and limitations.

The scoring rule is NOT redefined here: the recomputation mirrors
``scoring.compute_corporate_risk_score`` exactly
(effective_weight_i = w_i / Σ w over available dimensions; score = Σ ew_i · s_i;
missing dimensions are excluded, never treated as zero).

All functions in this module are pure: they operate on snapshot bundles prepared
by ``change_service`` (snapshot rows + recorded/derived event & evidence state).
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlparse

from app.agents.agent5.services.dimensions import DIMENSION_KEYS, dimension_name

CHANGE_SCHEMA_VERSION = "1.0"
DISPLAY_EPS = 0.005
EPS = 1e-9
EVIDENCE_STATUS_RANK = {"pending": 0, "partially_supported": 1, "verified": 2}
EVIDENCE_STATUSES = ("verified", "partially_supported", "pending", "contradicted")

METHOD_NOTE = (
    "Exact additive form of the engine rule: risk_score = Σ_i effective_weight_i × score_i. "
    "data_only = score(current dimension scores, previous weights) − previous score; "
    "weight_only = score(previous dimension scores, current weights) − previous score; "
    "interaction = remainder when data and weights change together; "
    "data_attributed / weight_attributed split the interaction equally (2-factor Shapley). "
    "Per-dimension: contribution_change = c_curr − c_prev with c = effective_weight × score; "
    "score_effect = mean(ew_prev, ew_curr) × Δscore; weight_effect = mean(score_prev, score_curr) × Δew "
    "(availability changes are reported as availability_effect)."
)


# --- small helpers -----------------------------------------------------------
def as_utc(value: Any) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
    if not isinstance(value, datetime):
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def iso(value: Any) -> str | None:
    dt = as_utc(value)
    return dt.isoformat() if dt else None


def num(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def rnd(value: float | None, digits: int = 4) -> float | None:
    return None if value is None else round(float(value), digits)


def classify_data_nature(entity_id: str) -> str:
    eid = (entity_id or "").upper()
    if eid.startswith("HYPOTHETICAL-"):
        return "HYPOTHETICAL"
    if eid.startswith("MOCK"):
        return "MOCK"
    # The ABC case is a seeded demonstration dataset, not a real bank customer.
    if eid.startswith("ENT-ABC"):
        return "SYNTHETIC"
    return "REAL"


def source_label(notes: str | None, url: str | None) -> str:
    """Human-readable source name: parsed from verification_notes, else the URL host."""
    if notes:
        m = re.search(r"source=([^;]+)", notes)
        if m and m.group(1).strip():
            return m.group(1).strip()
    if url:
        try:
            host = urlparse(url).netloc
            if host:
                return host
        except ValueError:
            pass
        return url
    return "unknown"


# --- scoring mirror (no rounding) -------------------------------------------
def distribution(scores: dict[str, float | None], weights: dict[str, float]) -> tuple[dict[str, float | None], float, list[str]]:
    available = [k for k in DIMENSION_KEYS if scores.get(k) is not None]
    total = sum(weights.get(k, 0.0) for k in available)
    effective = {k: (weights.get(k, 0.0) / total if k in available and total > 0 else None) for k in DIMENSION_KEYS}
    return effective, total, available


def weighted_score(scores: dict[str, float | None], weights: dict[str, float]) -> float | None:
    effective, total, available = distribution(scores, weights)
    if not available or total <= 0:
        return None
    return sum(effective[k] * scores[k] for k in available)


def snapshot_scores(snapshot: dict) -> dict[str, float | None]:
    raw = snapshot.get("dimension_scores_snapshot") or {}
    return {k: num(raw.get(k)) for k in DIMENSION_KEYS}


def snapshot_weights(snapshot: dict) -> dict[str, float]:
    raw = snapshot.get("weights_snapshot") or {}
    return {k: (num(raw.get(k)) or 0.0) for k in DIMENSION_KEYS}


def completeness_of(scores: dict[str, float | None]) -> str:
    available = sum(1 for k in DIMENSION_KEYS if scores.get(k) is not None)
    if available == 0:
        return "EMPTY"
    return "COMPLETE" if available == len(DIMENSION_KEYS) else "PARTIAL"


def direction_of(delta: float | None) -> str:
    if delta is None:
        return "NOT_COMPARABLE"
    if delta > DISPLAY_EPS:
        return "INCREASED"
    if delta < -DISPLAY_EPS:
        return "DECREASED"
    return "UNCHANGED"


def _dim_direction(value: float | None) -> str:
    if value is None:
        return "unavailable"
    if value > 1e-6:
        return "increase"
    if value < -1e-6:
        return "decrease"
    return "unchanged"


def snapshot_meta(snapshot: dict) -> dict:
    scores = snapshot_scores(snapshot)
    missing = [k for k in DIMENSION_KEYS if scores[k] is None]
    available = [k for k in DIMENSION_KEYS if scores[k] is not None]
    _, coverage, _ = distribution(scores, snapshot_weights(snapshot))
    return {
        "snapshot_id": snapshot.get("snapshot_id"),
        "entity_id": snapshot.get("entity_id"),
        "risk_score": num(snapshot.get("risk_score")),
        "risk_level": snapshot.get("risk_level"),
        "created_at": iso(snapshot.get("created_at")),
        "completeness_status": completeness_of(scores),
        "available_dimensions": available,
        "missing_dimensions": missing,
        "weight_coverage": rnd(coverage, 6),
        "weights": {k: rnd(snapshot_weights(snapshot)[k], 6) for k in DIMENSION_KEYS},
        "dimension_scores": {k: rnd(scores[k], 2) for k in DIMENSION_KEYS},
        "model_version": snapshot.get("model_version"),
        "schema_version": snapshot.get("schema_version"),
        "snapshot_reason": snapshot.get("snapshot_reason"),
        "task_id": snapshot.get("task_id"),
    }


def _event_brief(e: dict) -> dict:
    return {
        "event_id": e.get("event_id"),
        "event_type": e.get("event_type"),
        "dimension_id": e.get("dimension_id"),
        "event_time": iso(e.get("event_time")),
        "description": e.get("description"),
        "event_cluster_id": e.get("event_cluster_id"),
        "evidence_ids": list(e.get("evidence_ids") or []),
    }


def _evidence_base(ev: dict) -> dict:
    return {
        "evidence_id": ev.get("evidence_id"),
        "event_id": ev.get("event_id"),
        "source": ev.get("source") or source_label(ev.get("verification_notes"), ev.get("source_url")),
        "source_url": ev.get("source_url"),
        "source_reliability": num(ev.get("source_reliability")),
        "published_at": iso(ev.get("published_at")),
        "collected_at": iso(ev.get("created_at")),
    }


# --- main analysis ------------------------------------------------------------
def analyze_snapshot_change(previous: dict, current: dict) -> dict:
    """Compare two snapshot bundles. ``previous``/``current`` = {snapshot, events, evidence}."""
    prev_s = previous["snapshot"]
    curr_s = current["snapshot"]
    entity_id = curr_s.get("entity_id") or prev_s.get("entity_id") or ""
    data_nature = classify_data_nature(entity_id)

    sP, sC = snapshot_scores(prev_s), snapshot_scores(curr_s)
    wP, wC = snapshot_weights(prev_s), snapshot_weights(curr_s)
    effP, totalP, availP = distribution(sP, wP)
    effC, totalC, availC = distribution(sC, wC)

    prev_score = num(prev_s.get("risk_score"))
    curr_score = num(curr_s.get("risk_score"))
    prev_recomputed = weighted_score(sP, wP)
    curr_recomputed = weighted_score(sC, wC)
    f_cp = weighted_score(sC, wP)  # current data under previous weights
    f_pc = weighted_score(sP, wC)  # previous data under current weights
    comparable = prev_recomputed is not None and curr_recomputed is not None and f_cp is not None and f_pc is not None

    limitations: list[str] = []
    engine_delta = (curr_score - prev_score) if (prev_score is not None and curr_score is not None) else None
    total_change = (curr_recomputed - prev_recomputed) if comparable else None
    consistency_prev = prev_score is not None and prev_recomputed is not None and abs(round(prev_recomputed, 2) - prev_score) <= 0.01
    consistency_curr = curr_score is not None and curr_recomputed is not None and abs(round(curr_recomputed, 2) - curr_score) <= 0.01
    exact_consistency = bool(consistency_prev and consistency_curr)

    if not comparable:
        limitations.append(
            "At least one of the compared snapshots has no computable risk score (no available dimension scores). "
            "Absolute score change and contribution decomposition are not available."
        )
    else:
        if not consistency_prev:
            limitations.append(
                f"Previous snapshot risk_score ({prev_score}) differs from the score recomputed from its dimension scores and weights "
                f"({round(prev_recomputed, 2)}); the decomposition uses recomputed values."
            )
        if not consistency_curr:
            limitations.append(
                f"Current snapshot risk_score ({curr_score}) differs from the score recomputed from its dimension scores and weights "
                f"({round(curr_recomputed, 2)}); the decomposition uses recomputed values."
            )

    # --- decomposition --------------------------------------------------------
    if comparable:
        data_only = f_cp - prev_recomputed
        weight_only = f_pc - prev_recomputed
        interaction = total_change - data_only - weight_only
        data_attributed = data_only + interaction / 2
        weight_attributed = weight_only + interaction / 2
        data_effect_nonzero = abs(data_only) > DISPLAY_EPS or abs(interaction) > DISPLAY_EPS
        weight_effect_nonzero = abs(weight_only) > DISPLAY_EPS or abs(interaction) > DISPLAY_EPS
    else:
        data_only = weight_only = interaction = data_attributed = weight_attributed = None
        data_effect_nonzero = weight_effect_nonzero = False

    weights_changed = [
        {
            "dimension_id": k,
            "dimension_name": dimension_name(k),
            "previous_weight": rnd(wP[k], 6),
            "current_weight": rnd(wC[k], 6),
            "change": rnd(wC[k] - wP[k], 6),
        }
        for k in DIMENSION_KEYS
        if abs(wC[k] - wP[k]) > EPS
    ]

    decomposition = {
        "method": "EXACT_ADDITIVE_CONTRIBUTION + 2_FACTOR_SHAPLEY(data, weights)",
        "method_note": METHOD_NOTE,
        "comparable": comparable,
        "exact_consistency": exact_consistency,
        "previous_score_engine": rnd(prev_score, 2),
        "current_score_engine": rnd(curr_score, 2),
        "previous_score_recomputed": rnd(prev_recomputed, 4),
        "current_score_recomputed": rnd(curr_recomputed, 4),
        "counterfactual_current_data_previous_weights": rnd(f_cp, 4),
        "counterfactual_previous_data_current_weights": rnd(f_pc, 4),
        "total_change": rnd(total_change, 4),
        "engine_delta": rnd(engine_delta, 2),
        "decomposition_vs_engine_delta": rnd((total_change - engine_delta), 4) if (total_change is not None and engine_delta is not None) else None,
        "data_only": rnd(data_only, 4),
        "weight_only": rnd(weight_only, 4),
        "interaction": rnd(interaction, 4),
        "data_attributed": rnd(data_attributed, 4),
        "weight_attributed": rnd(weight_attributed, 4),
        "data_effect_present": data_effect_nonzero,
        "weight_effect_present": weight_effect_nonzero,
        "weights_changed": weights_changed,
        "weights_identical": len(weights_changed) == 0,
        "availability_changed": [k for k in DIMENSION_KEYS if (sP[k] is None) != (sC[k] is None)],
        "limitations": [],
    }
    if comparable and not exact_consistency:
        decomposition["limitations"].append("Recomputed score does not match the stored snapshot risk_score within rounding; treat decomposition values as approximate.")

    # --- dimension-level decomposition ------------------------------------------
    dimensions: list[dict] = []
    raw_changes: dict[str, float] = {}
    for k in DIMENSION_KEYS:
        p_score, c_score = sP[k], sC[k]
        p_av, c_av = p_score is not None, c_score is not None
        ewp, ewc = effP[k], effC[k]
        p_contrib = ewp * p_score if p_av and ewp is not None else None
        c_contrib = ewc * c_score if c_av and ewc is not None else None

        row: dict = {
            "dimension_id": k,
            "dimension_name": dimension_name(k),
            "previous": {
                "score": rnd(p_score, 2),
                "available": p_av,
                "weight": rnd(wP[k], 6),
                "effective_weight": rnd(ewp, 6),
                "weighted_contribution": rnd(p_contrib, 4),
            },
            "current": {
                "score": rnd(c_score, 2),
                "available": c_av,
                "weight": rnd(wC[k], 6),
                "effective_weight": rnd(ewc, 6),
                "weighted_contribution": rnd(c_contrib, 4),
            },
            "score_change": None,
            "weight_change": rnd(wC[k] - wP[k], 6),
            "effective_weight_change": None,
            "contribution_change": None,
            "score_effect": None,
            "weight_effect": None,
            "availability_effect": None,
            "effect_type": "none",
            "direction": "unavailable",
            "availability_status": "unavailable_in_both",
            "previous_status_text": f"score {rnd(p_score, 2)}" if p_av else "unavailable (no data)",
            "current_status_text": f"score {rnd(c_score, 2)}" if c_av else "unavailable (no data)",
        }
        cc_raw: float | None = None
        if p_av and c_av and ewp is not None and ewc is not None:
            row["availability_status"] = "available_in_both"
            score_change = c_score - p_score
            ew_change = ewc - ewp
            cc_raw = c_contrib - p_contrib
            score_effect = ((ewp + ewc) / 2.0) * score_change
            weight_effect = ((p_score + c_score) / 2.0) * ew_change
            row["score_change"] = rnd(score_change, 2)
            row["effective_weight_change"] = rnd(ew_change, 6)
            row["score_effect"] = rnd(score_effect, 4)
            row["weight_effect"] = rnd(weight_effect, 4)
            row["availability_effect"] = 0.0
            has_s = abs(score_effect) > 1e-6
            has_w = abs(weight_effect) > 1e-6
            row["effect_type"] = "score_and_weight" if (has_s and has_w) else "score" if has_s else "weight" if has_w else "none"
        elif c_av and not p_av and ewc is not None:
            row["availability_status"] = "newly_available"
            cc_raw = c_contrib
            row["score_effect"] = 0.0
            row["weight_effect"] = 0.0
            row["availability_effect"] = rnd(cc_raw, 4)
            row["effect_type"] = "availability_added"
        elif p_av and not c_av and ewp is not None:
            row["availability_status"] = "no_longer_available"
            cc_raw = -p_contrib
            row["score_effect"] = 0.0
            row["weight_effect"] = 0.0
            row["availability_effect"] = rnd(cc_raw, 4)
            row["effect_type"] = "availability_removed"
        if cc_raw is not None:
            raw_changes[k] = cc_raw
            row["contribution_change"] = rnd(cc_raw, 4)
            row["direction"] = _dim_direction(cc_raw)
        dimensions.append(row)

    # --- waterfall ---------------------------------------------------------------
    steps = [
        {
            "dimension_id": d["dimension_id"],
            "dimension_name": d["dimension_name"],
            "from_contribution": d["previous"]["weighted_contribution"],
            "to_contribution": d["current"]["weighted_contribution"],
            "contribution_change": d["contribution_change"],
            "direction": d["direction"],
            "effect_type": d["effect_type"],
            "availability_status": d["availability_status"],
        }
        for d in dimensions
        if d["contribution_change"] is not None
    ]
    sum_changes = sum(raw_changes.values()) if raw_changes else None
    waterfall = {
        "start_score": rnd(prev_score, 2),
        "end_score": rnd(curr_score, 2),
        "steps": steps,
        "sum_of_step_changes": rnd(sum_changes, 4),
        "total_change": rnd(total_change, 4),
        "rounding_residual": rnd((total_change - sum_changes), 6) if (total_change is not None and sum_changes is not None) else None,
        "engine_delta_vs_sum_of_steps": rnd((engine_delta - sum_changes), 4) if (engine_delta is not None and sum_changes is not None) else None,
        "note": "Floating bars show each dimension's contribution change (effective_weight × score). Unavailable dimensions have no bar (never zero).",
    }

    # --- missing information -------------------------------------------------------
    missP = [k for k in DIMENSION_KEYS if sP[k] is None]
    missC = [k for k in DIMENSION_KEYS if sC[k] is None]
    missing_information = {
        "previous_missing_dimensions": missP,
        "current_missing_dimensions": missC,
        "newly_available_dimensions": [k for k in missP if k not in missC],
        "newly_missing_dimensions": [k for k in missC if k not in missP],
        "previous_completeness": completeness_of(sP),
        "current_completeness": completeness_of(sC),
        "completeness_changed": completeness_of(sP) != completeness_of(sC),
        "previous_weight_coverage": rnd(totalP, 6),
        "current_weight_coverage": rnd(totalC, 6),
    }

    # --- evidence confidence (independent of the risk score) -----------------------
    ecP = prev_s.get("evidence_confidence_snapshot") or {}
    ecC = curr_s.get("evidence_confidence_snapshot") or {}
    conf_p, conf_c = num(ecP.get("confidence_score")), num(ecC.get("confidence_score"))
    evidence_confidence = {
        "previous": ecP or None,
        "current": ecC or None,
        "confidence_score_change": rnd(conf_c - conf_p, 4) if (conf_p is not None and conf_c is not None) else None,
        "note": (
            "Evidence confidence is produced by a separate formula over verified evidence; it is independent of the risk score. "
            "A change in evidence confidence is not a risk score change by itself."
        ),
    }

    # --- events ------------------------------------------------------------------
    prev_events_list = [e for e in (previous.get("events") or {}).get("items", []) if e.get("event_id")]
    curr_events_list = [e for e in (current.get("events") or {}).get("items", []) if e.get("event_id")]
    prev_events = {e["event_id"]: e for e in prev_events_list}
    curr_events = {e["event_id"]: e for e in curr_events_list}
    events_basis_prev = (previous.get("events") or {}).get("basis", "UNKNOWN")
    events_basis_curr = (current.get("events") or {}).get("basis", "UNKNOWN")

    added_events = [_event_brief(curr_events[i]) for i in curr_events if i not in prev_events]
    removed_events = [_event_brief(prev_events[i]) for i in prev_events if i not in curr_events]
    uncertain_matches = []
    for rem in removed_events:
        for add in added_events:
            if rem.get("event_cluster_id") and rem.get("event_cluster_id") == add.get("event_cluster_id") and rem.get("event_type") == add.get("event_type"):
                uncertain_matches.append({
                    "previous_event_id": rem["event_id"],
                    "current_event_id": add["event_id"],
                    "event_type": add["event_type"],
                    "basis": "EVENT_CLUSTER_ID",
                    "status": "UNCERTAIN_MATCH",
                    "note": "Same event cluster id and type, but different event IDs — the events are NOT treated as the same event.",
                })

    # --- evidence ----------------------------------------------------------------
    ev_state_prev = previous.get("evidence") or {}
    ev_state_curr = current.get("evidence") or {}
    prev_status_available = ev_state_prev.get("status_basis") == "RECORDED_CONTEXT"
    curr_status_available = ev_state_curr.get("status_basis") == "RECORDED_CONTEXT"
    status_comparison_available = bool(prev_status_available and curr_status_available)
    status_basis = "RECORDED_CONTEXT" if status_comparison_available else "NOT_AVAILABLE"

    prev_ev_items = {e["evidence_id"]: e for e in (ev_state_prev.get("items") or []) if e.get("evidence_id")}
    curr_ev_items = {e["evidence_id"]: e for e in (ev_state_curr.get("items") or []) if e.get("evidence_id")}
    prev_presence = {e["evidence_id"]: e for e in (ev_state_prev.get("presence") or []) if e.get("evidence_id")}
    curr_presence = {e["evidence_id"]: e for e in (ev_state_curr.get("presence") or []) if e.get("evidence_id")}

    events_lookup: dict[str, dict] = {**prev_events, **curr_events}

    def _evidence_item(ev_id: str, event_id: str | None, base: dict, prev_status, curr_status, change_type: str,
                       explanation: str, status_basis_label: str, extra: dict | None = None) -> dict:
        event = events_lookup.get(event_id or "") or {}
        item = {
            "evidence_id": ev_id,
            "event_id": event_id,
            "event_type": event.get("event_type"),
            "dimension_id": event.get("dimension_id"),
            "change_type": change_type,
            "previous_status": prev_status,
            "current_status": curr_status,
            "status_basis": status_basis_label,
            "explanation": explanation,
            **base,
        }
        if extra:
            item.update(extra)
        return item

    newly_added_evidence: list[dict] = []
    for eid in curr_presence:
        if eid in prev_presence:
            continue
        if curr_status_available and eid in curr_ev_items:
            rec = curr_ev_items[eid]
            base = _evidence_base({**rec, "created_at": rec.get("created_at") or curr_presence[eid].get("created_at")})
            status = rec.get("verification_status")
            basis = "RECORDED_CONTEXT"
        else:
            rec = curr_presence[eid]
            base = _evidence_base(rec)
            status = rec.get("verification_status")
            basis = "CURRENT_ROW_STATE"
        newly_added_evidence.append(_evidence_item(
            eid, rec.get("event_id"), base, None, status, "newly_added",
            f"Evidence {eid} first appears at the current snapshot (status at recording: {status}; basis: {basis}).",
            basis,
        ))

    status_upgraded: list[dict] = []
    status_downgraded: list[dict] = []
    newly_contradicted: list[dict] = []
    contradiction_resolved: list[dict] = []
    source_changed: list[dict] = []
    no_longer_referenced: list[dict] = []
    unchanged_evidence: list[dict] = []

    if status_comparison_available:
        for eid, prev_rec in prev_ev_items.items():
            if eid not in curr_ev_items:
                base = _evidence_base(prev_rec)
                no_longer_referenced.append(_evidence_item(
                    eid, prev_rec.get("event_id"), base, prev_rec.get("verification_status"), None, "no_longer_referenced",
                    "Evidence was present in the previous snapshot's recorded context but is not referenced by the current snapshot. "
                    "This does not by itself mean the evidence or the risk disappeared.",
                    "RECORDED_CONTEXT",
                ))
        for eid, curr_rec in curr_ev_items.items():
            if eid not in prev_ev_items:
                # already reported as newly_added (recorded context) — keep single source of truth
                continue
            prev_rec = prev_ev_items[eid]
            base = _evidence_base({**curr_rec, "created_at": curr_rec.get("created_at") or (curr_presence.get(eid) or {}).get("created_at")})
            pa, ca = prev_rec.get("verification_status"), curr_rec.get("verification_status")
            if pa != ca:
                if ca == "contradicted" and pa != "contradicted":
                    newly_contradicted.append(_evidence_item(
                        eid, curr_rec.get("event_id"), base, pa, ca, "newly_contradicted",
                        f"Evidence status moved {pa} → contradicted between the recorded snapshots: contradicting evidence appeared for the related event.",
                        "RECORDED_CONTEXT",
                    ))
                elif pa == "contradicted" and ca != "contradicted":
                    contradiction_resolved.append(_evidence_item(
                        eid, curr_rec.get("event_id"), base, pa, ca, "contradiction_resolved",
                        f"Evidence status moved contradicted → {ca}: the contradiction recorded at the previous snapshot is no longer present.",
                        "RECORDED_CONTEXT",
                    ))
                elif pa in EVIDENCE_STATUS_RANK and ca in EVIDENCE_STATUS_RANK:
                    if EVIDENCE_STATUS_RANK[ca] > EVIDENCE_STATUS_RANK[pa]:
                        status_upgraded.append(_evidence_item(
                            eid, curr_rec.get("event_id"), base, pa, ca, "status_upgraded",
                            f"Evidence status upgraded {pa} → {ca} between the recorded snapshots.",
                            "RECORDED_CONTEXT",
                        ))
                    else:
                        status_downgraded.append(_evidence_item(
                            eid, curr_rec.get("event_id"), base, pa, ca, "status_downgraded",
                            f"Evidence status downgraded {pa} → {ca} between the recorded snapshots.",
                            "RECORDED_CONTEXT",
                        ))
                else:
                    status_downgraded.append(_evidence_item(
                        eid, curr_rec.get("event_id"), base, pa, ca, "status_changed_other",
                        f"Evidence status changed {pa} → {ca} between the recorded snapshots.",
                        "RECORDED_CONTEXT",
                    ))
            elif (prev_rec.get("source_url") != curr_rec.get("source_url")
                  or num(prev_rec.get("source_reliability")) != num(curr_rec.get("source_reliability"))):
                source_changed.append(_evidence_item(
                    eid, curr_rec.get("event_id"), base, pa, ca, "source_changed",
                    "Evidence source metadata (URL or reliability) changed between the recorded snapshots; status unchanged.",
                    "RECORDED_CONTEXT",
                    {"previous_source_url": prev_rec.get("source_url"), "previous_source_reliability": num(prev_rec.get("source_reliability"))},
                ))
            else:
                unchanged_evidence.append({
                    "evidence_id": eid, "event_id": curr_rec.get("event_id"),
                    "status": ca, "source": base["source"], "source_url": base["source_url"],
                    "published_at": base["published_at"], "collected_at": base["collected_at"],
                })
        historical_evidence_note = None
    else:
        historical_evidence_note = (
            "Historical Evidence Not Available: at least one of the compared snapshots was created before snapshot-context "
            "recording existed and does not store per-evidence status. Evidence status transitions (upgraded / downgraded / "
            "newly contradicted / contradiction resolved / source changed / no longer referenced) cannot be determined. "
            "The current evidence state is NOT used to infer past statuses."
        )
        limitations.append(historical_evidence_note)

    evidence_diff = {
        "status_comparison_available": status_comparison_available,
        "status_basis": status_basis,
        "previous_status_basis": ev_state_prev.get("status_basis"),
        "current_status_basis": ev_state_curr.get("status_basis"),
        "historical_evidence_note": historical_evidence_note,
        "newly_added": newly_added_evidence,
        "status_upgraded": status_upgraded,
        "status_downgraded": status_downgraded,
        "newly_contradicted": newly_contradicted,
        "contradiction_resolved": contradiction_resolved,
        "source_changed": source_changed,
        "no_longer_referenced": no_longer_referenced,
        "unchanged": unchanged_evidence,
        "unchanged_count": len(unchanged_evidence) if status_comparison_available else None,
        "previous_presence_count": len(prev_presence),
        "current_presence_count": len(curr_presence),
        "newly_added_basis": "RECORDED_CONTEXT" if curr_status_available else "CREATION_TIMESTAMP",
    }

    # --- event status (derived from recorded evidence statuses) ---------------------
    def _evidence_by_event(items_map: dict[str, dict]) -> dict[str, list[dict]]:
        out: dict[str, list[dict]] = {}
        for ev in items_map.values():
            out.setdefault(ev.get("event_id") or "", []).append(ev)
        return out

    prev_ev_by_event = _evidence_by_event(prev_ev_items) if prev_status_available else {}
    curr_ev_by_event = _evidence_by_event(curr_ev_items) if curr_status_available else {}

    def _event_status(event_id: str, by_event: dict[str, list[dict]], available: bool) -> str:
        if not available:
            return "unknown"
        statuses = [e.get("verification_status") for e in by_event.get(event_id, [])]
        if not statuses:
            return "no_evidence"
        if "contradicted" in statuses:
            return "contradicted"
        if "verified" in statuses:
            return "verified"
        if "partially_supported" in statuses:
            return "partially_supported"
        if "pending" in statuses:
            return "pending"
        return "unknown"

    prev_event_status = {eid: _event_status(eid, prev_ev_by_event, prev_status_available) for eid in prev_events}
    curr_event_status = {eid: _event_status(eid, curr_ev_by_event, curr_status_available) for eid in curr_events}
    event_status_changed = []
    if status_comparison_available:
        for eid in prev_events:
            if eid in curr_events and prev_event_status[eid] != curr_event_status[eid]:
                event_status_changed.append({
                    "event_id": eid, "event_type": curr_events[eid].get("event_type"),
                    "dimension_id": curr_events[eid].get("dimension_id"),
                    "previous_status": prev_event_status[eid], "current_status": curr_event_status[eid],
                    "basis": "EVIDENCE_STATUS_AT_SNAPSHOTS",
                })

    events_diff = {
        "previous_basis": events_basis_prev,
        "current_basis": events_basis_curr,
        "previous_count": len(prev_events),
        "current_count": len(curr_events),
        "added": added_events,
        "removed": removed_events,
        "status_changed": event_status_changed,
        "uncertain_matches": uncertain_matches,
        "unchanged_count": len([i for i in curr_events if i in prev_events]) - len(event_status_changed),
        "status_basis": status_basis,
    }

    # --- risk drivers ---------------------------------------------------------------
    dim_by_id = {d["dimension_id"]: d for d in dimensions}
    ev_change_by_dim: dict[str, list[str]] = {}
    for group in (newly_added_evidence, status_upgraded, status_downgraded, newly_contradicted, contradiction_resolved, source_changed, no_longer_referenced):
        for it in group:
            dim = it.get("dimension_id")
            if dim:
                ev_change_by_dim.setdefault(dim, []).append(it["evidence_id"])
    new_events_by_dim: dict[str, list[str]] = {}
    for e in added_events:
        if e.get("dimension_id"):
            new_events_by_dim.setdefault(e["dimension_id"], []).append(e["event_id"])

    drivers: list[dict] = []

    def add_driver(driver: dict) -> None:
        driver.setdefault("related_event_ids", [])
        driver.setdefault("related_evidence_ids", [])
        driver.setdefault("source_reference", [])
        driver.setdefault("impact_value", None)
        driver.setdefault("impact_unit", "score_points")
        driver.setdefault("driver_subtype", None)
        obs_tier = driver.pop("_observation_tier", "OBSERVED")
        base_tier = "HYPOTHETICAL" if data_nature == "HYPOTHETICAL" else obs_tier
        driver.setdefault("evidence_tier", base_tier)
        drivers.append(driver)

    # 1) dimension contribution drivers
    for d in dimensions:
        k = d["dimension_id"]
        if d["contribution_change"] is None:
            continue
        cc = d["contribution_change"]
        if abs(cc) <= 1e-9 and d["availability_status"] == "available_in_both":
            continue
        prev_p, curr_p = d["previous"], d["current"]
        parts = []
        if d["availability_status"] == "newly_available":
            parts.append(f"dimension became available (previous snapshot: no data; missing data is not treated as zero) and contributes {curr_p['weighted_contribution']} at effective weight {curr_p['effective_weight']}")
        elif d["availability_status"] == "no_longer_available":
            parts.append(f"dimension is no longer available (previous contribution {prev_p['weighted_contribution']} at effective weight {prev_p['effective_weight']}); it is excluded from the current score, not set to zero")
        else:
            parts.append(f"score {prev_p['score']} → {curr_p['score']} (score effect {d['score_effect']:+.4f})")
            parts.append(f"effective weight {prev_p['effective_weight']} → {curr_p['effective_weight']} (weight/renormalization effect {d['weight_effect']:+.4f})")
        parts.append(f"contribution {prev_p['weighted_contribution']} → {curr_p['weighted_contribution']} (Δ {cc:+.4f})")
        direction = "INCREASE" if cc > 1e-9 else "DECREASE" if cc < -1e-9 else "NEUTRAL"
        add_driver({
            "driver_id": f"dim-{k}",
            "driver_name": f"{d['dimension_name']} contribution change",
            "driver_type": "DIMENSION_CONTRIBUTION",
            "driver_subtype": d["effect_type"],
            "related_dimension": k,
            "related_event_ids": sorted(set(new_events_by_dim.get(k, []) + [s["event_id"] for s in event_status_changed if s.get("dimension_id") == k])),
            "related_evidence_ids": sorted(set(ev_change_by_dim.get(k, []))),
            "first_observed_at": iso(prev_s.get("created_at")),
            "latest_observed_at": iso(curr_s.get("created_at")),
            "previous_status": d["previous_status_text"],
            "current_status": d["current_status_text"],
            "impact_direction": direction,
            "impact_value": rnd(cc, 4),
            "attribution_explanation": "; ".join(parts) + ".",
            "source_reference": [prev_s.get("snapshot_id"), curr_s.get("snapshot_id")],
            "observation_tier": "OBSERVED",
            "_observation_tier": "OBSERVED",
            "attribution_tier": "OBSERVED",
        })

    # 2) new events
    for e in added_events:
        k = e.get("dimension_id")
        d = dim_by_id.get(k or "")
        dim_cc = d["contribution_change"] if d and d["contribution_change"] is not None else None
        dim_sc = d["score_change"] if d else None
        if dim_cc is not None and dim_cc > 1e-9:
            direction = "INCREASE"
            explain = (f"Event {e['event_id']} ({e.get('event_type')}) was not present in the previous snapshot's event set and appears in the current one. "
                       f"It belongs to {dimension_name(k) if k in DIMENSION_KEYS else 'an unclassified dimension'}, whose contribution changed by {dim_cc:+.4f} "
                       f"in the same window. Linking this event to the dimension change is a rule-based attribution (INFERRED); the isolated score effect of the event is not recorded.")
        elif dim_cc is not None and dim_cc < -1e-9:
            direction = "INCREASE"
            explain = (f"Event {e['event_id']} ({e.get('event_type')}) was added since the previous snapshot. Its dimension's contribution actually decreased ({dim_cc:+.4f}) "
                       f"in the same window (for example due to re-weighting), so no score increase is attributed to this event.")
        else:
            direction = "INCREASE"
            explain = (f"Event {e['event_id']} ({e.get('event_type')}) was not present in the previous snapshot and is present now. "
                       f"Its dimension's dimension score did not change in this window (score change: {dim_sc}); no score impact is attributed.")
        ev_ids = [x.get("evidence_id") for x in curr_ev_items.values() if x.get("event_id") == e["event_id"]] if curr_ev_items else list(e.get("evidence_ids") or [])
        sources = [x.get("source_url") for x in curr_ev_items.values() if x.get("event_id") == e["event_id"] and x.get("source_url")] if curr_ev_items else []
        add_driver({
            "driver_id": f"evt-new-{e['event_id']}",
            "driver_name": f"New event: {str(e.get('event_type')).replace('_', ' ')}",
            "driver_type": "NEW_EVENT",
            "related_dimension": k,
            "related_event_ids": [e["event_id"]],
            "related_evidence_ids": [i for i in ev_ids if i],
            "first_observed_at": e.get("event_time") or iso(curr_s.get("created_at")),
            "latest_observed_at": iso(curr_s.get("created_at")),
            "previous_status": "not present in previous snapshot event set",
            "current_status": f"present; evidence status: {curr_event_status.get(e['event_id'], 'unknown')}",
            "impact_direction": direction,
            "impact_value": None,
            "attribution_explanation": explain,
            "source_reference": [prev_s.get("snapshot_id"), curr_s.get("snapshot_id")] + sources,
            "observation_tier": "OBSERVED",
            "_observation_tier": "OBSERVED",
            "attribution_tier": "INFERRED",
        })

    # 3) removed events
    for e in removed_events:
        add_driver({
            "driver_id": f"evt-removed-{e['event_id']}",
            "driver_name": f"Event no longer present: {str(e.get('event_type')).replace('_', ' ')}",
            "driver_type": "EVENT_REMOVED",
            "related_dimension": e.get("dimension_id"),
            "related_event_ids": [e["event_id"]],
            "first_observed_at": iso(prev_s.get("created_at")),
            "latest_observed_at": e.get("event_time") or iso(prev_s.get("created_at")),
            "previous_status": f"present; evidence status: {prev_event_status.get(e['event_id'], 'unknown')}",
            "current_status": "not present in current snapshot event set",
            "impact_direction": "UNKNOWN",
            "impact_value": None,
            "attribution_explanation": (
                f"Event {e['event_id']} was present in the previous snapshot's event set but is not present in the current one. "
                "An event no longer appearing does not by itself mean the risk disappeared — it may reflect a data or collection change. "
                "No risk-reducing effect is assumed."
            ),
            "source_reference": [prev_s.get("snapshot_id"), curr_s.get("snapshot_id")],
            "observation_tier": "OBSERVED",
            "_observation_tier": "OBSERVED",
            "attribution_tier": "INFERRED",
        })

    # 4) event status changes
    for s in event_status_changed:
        prev_rank = EVIDENCE_STATUS_RANK.get(s["previous_status"], -1)
        curr_rank = EVIDENCE_STATUS_RANK.get(s["current_status"], -1)
        if s["current_status"] == "contradicted" or (curr_rank < prev_rank):
            direction = "DECREASE"
        elif curr_rank > prev_rank:
            direction = "INCREASE"
        else:
            direction = "UNKNOWN"
        add_driver({
            "driver_id": f"evt-status-{s['event_id']}",
            "driver_name": f"Event evidence status changed: {str(s.get('event_type')).replace('_', ' ')}",
            "driver_type": "EVENT_STATUS_CHANGE",
            "related_dimension": s.get("dimension_id"),
            "related_event_ids": [s["event_id"]],
            "related_evidence_ids": sorted({e.get("evidence_id") for e in curr_ev_by_event.get(s["event_id"], []) if e.get("evidence_id")}),
            "first_observed_at": iso(prev_s.get("created_at")),
            "latest_observed_at": iso(curr_s.get("created_at")),
            "previous_status": s["previous_status"],
            "current_status": s["current_status"],
            "impact_direction": direction,
            "impact_value": None,
            "attribution_explanation": (
                f"The evidence supporting event {s['event_id']} moved from {s['previous_status']} to {s['current_status']} between the recorded snapshots "
                "(derived from the per-evidence statuses recorded at each snapshot). The event-level status is a rule-based derivation from its evidence (INFERRED); "
                "no isolated score impact is claimed."
            ),
            "source_reference": [prev_s.get("snapshot_id"), curr_s.get("snapshot_id")],
            "observation_tier": "OBSERVED",
            "_observation_tier": "OBSERVED",
            "attribution_tier": "INFERRED",
        })

    # 5) evidence drivers
    def _ev_driver(item: dict, driver_type: str, subtype: str, direction: str, explanation: str) -> None:
        k = item.get("dimension_id")
        add_driver({
            "driver_id": f"evd-{subtype}-{item['evidence_id']}",
            "driver_name": f"{subtype.replace('_', ' ').capitalize()}: evidence {item['evidence_id']}",
            "driver_type": driver_type,
            "driver_subtype": subtype,
            "related_dimension": k,
            "related_event_ids": [item["event_id"]] if item.get("event_id") else [],
            "related_evidence_ids": [item["evidence_id"]],
            "first_observed_at": item.get("collected_at") or item.get("published_at") or iso(curr_s.get("created_at")),
            "latest_observed_at": iso(curr_s.get("created_at")),
            "previous_status": item.get("previous_status"),
            "current_status": item.get("current_status"),
            "impact_direction": direction,
            "impact_value": None,
            "attribution_explanation": explanation,
            "source_reference": [item.get("source_url")] if item.get("source_url") else [curr_s.get("snapshot_id")],
            "observation_tier": "OBSERVED",
            "_observation_tier": item.get("status_basis") == "RECORDED_CONTEXT" and "OBSERVED" or "INFERRED",
            "attribution_tier": "INFERRED",
        })

    status_note = "Evidence status alone does not change the risk score (risk_score is computed from dimension scores); no direct score change is claimed."
    for it in newly_added_evidence:
        direction = "INCREASE" if it.get("current_status") in ("verified", "partially_supported") else ("DECREASE" if it.get("current_status") == "contradicted" else "NEUTRAL")
        _ev_driver(it, "NEW_EVIDENCE", "newly_added",
                   direction,
                   f"New evidence {it['evidence_id']} (status: {it.get('current_status')}) appeared at the current snapshot. {status_note}")
    for it in status_upgraded:
        _ev_driver(it, "EVIDENCE_STATUS_CHANGE", "status_upgraded", "INCREASE",
                   f"Evidence {it['evidence_id']} was upgraded {it.get('previous_status')} → {it.get('current_status')}. {status_note}")
    for it in status_downgraded:
        _ev_driver(it, "EVIDENCE_STATUS_CHANGE", "status_downgraded", "DECREASE",
                   f"Evidence {it['evidence_id']} was downgraded {it.get('previous_status')} → {it.get('current_status')}. {status_note}")
    for it in newly_contradicted:
        _ev_driver(it, "EVIDENCE_CONTRADICTED", "newly_contradicted", "DECREASE",
                   f"Evidence {it['evidence_id']} became contradicted (was {it.get('previous_status')}). {status_note}")
    for it in contradiction_resolved:
        _ev_driver(it, "EVIDENCE_CONTRADICTION_RESOLVED", "contradiction_resolved", "INCREASE",
                   f"Evidence {it['evidence_id']} is no longer contradicted (now {it.get('current_status')}; previously contradicted). {status_note}")
    for it in source_changed:
        _ev_driver(it, "EVIDENCE_SOURCE_CHANGE", "source_changed", "NEUTRAL",
                   f"Source metadata changed for evidence {it['evidence_id']} (status unchanged: {it.get('current_status')}). {status_note}")
    for it in no_longer_referenced:
        _ev_driver(it, "EVIDENCE_NO_LONGER_REFERENCED", "no_longer_referenced", "UNKNOWN",
                   f"Evidence {it['evidence_id']} was present in the previous recorded context but is not referenced now. "
                   "This is not interpreted as the evidence or risk disappearing. " + status_note)

    # 6) weight change drivers
    for wc in weights_changed:
        k = wc["dimension_id"]
        d = dim_by_id.get(k)
        we = d["weight_effect"] if d else None
        direction = "NEUTRAL" if we is None else ("INCREASE" if we > 1e-9 else "DECREASE" if we < -1e-9 else "NEUTRAL")
        add_driver({
            "driver_id": f"weight-{k}",
            "driver_name": f"Weight change: {wc['dimension_name']}",
            "driver_type": "WEIGHT_CHANGE",
            "driver_subtype": "preference_weight",
            "related_dimension": k,
            "first_observed_at": iso(prev_s.get("created_at")),
            "latest_observed_at": iso(curr_s.get("created_at")),
            "previous_status": f"weight {wc['previous_weight']}",
            "current_status": f"weight {wc['current_weight']}",
            "impact_direction": direction,
            "impact_value": rnd(we, 4) if we is not None else None,
            "attribution_explanation": (
                f"Weight for {wc['dimension_name']} changed {wc['previous_weight']} → {wc['current_weight']}. "
                "This is a methodology/preference change, not an observed change in the company's risk. "
                + (f"Its weight/renormalization effect on this dimension's contribution is {we:+.4f}." if we is not None else "The dimension is unavailable in at least one snapshot, so this weight change has no effect on the score.")
            ),
            "source_reference": [prev_s.get("snapshot_id"), curr_s.get("snapshot_id")],
            "observation_tier": "OBSERVED",
            "_observation_tier": "OBSERVED",
            "attribution_tier": "OBSERVED",
        })

    # 7) data completeness driver
    if missing_information["newly_available_dimensions"] or missing_information["newly_missing_dimensions"]:
        avail_effect = sum((d["availability_effect"] or 0.0) for d in dimensions if d["availability_status"] in ("newly_available", "no_longer_available"))
        add_driver({
            "driver_id": "completeness",
            "driver_name": "Data completeness / availability change",
            "driver_type": "DATA_COMPLETENESS",
            "related_dimension": None,
            "related_event_ids": [],
            "related_evidence_ids": [],
            "first_observed_at": iso(prev_s.get("created_at")),
            "latest_observed_at": iso(curr_s.get("created_at")),
            "previous_status": f"{missing_information['previous_completeness']} (missing: {', '.join(missP) or 'none'})",
            "current_status": f"{missing_information['current_completeness']} (missing: {', '.join(missC) or 'none'})",
            "impact_direction": "INCREASE" if avail_effect > 1e-9 else "DECREASE" if avail_effect < -1e-9 else "NEUTRAL",
            "impact_value": rnd(avail_effect, 4),
            "attribution_explanation": (
                f"Newly available: {', '.join(missing_information['newly_available_dimensions']) or 'none'}; "
                f"newly missing: {', '.join(missing_information['newly_missing_dimensions']) or 'none'}. "
                "Missing dimensions are excluded from the score and weights are renormalized over available dimensions — they are never treated as zero. "
                "The availability effect is part of the dimension contribution changes listed above."
            ),
            "source_reference": [prev_s.get("snapshot_id"), curr_s.get("snapshot_id")],
            "observation_tier": "OBSERVED",
            "_observation_tier": "OBSERVED",
            "attribution_tier": "OBSERVED",
        })

    # 8) evidence confidence driver (independent of the risk score)
    if evidence_confidence["confidence_score_change"] not in (None, 0.0) or (
        ecP and ecC and any(ecP.get(k) != ecC.get(k) for k in ("verified_count", "unverified_count", "contradictory_count", "coverage_ratio"))
    ):
        add_driver({
            "driver_id": "evidence-confidence",
            "driver_name": "Evidence confidence change",
            "driver_type": "EVIDENCE_CONFIDENCE_CHANGE",
            "related_dimension": None,
            "first_observed_at": iso(prev_s.get("created_at")),
            "latest_observed_at": iso(curr_s.get("created_at")),
            "previous_status": f"confidence_score {conf_p}",
            "current_status": f"confidence_score {conf_c}",
            "impact_direction": "NEUTRAL",
            "impact_value": None,
            "impact_unit": "not_a_score_component",
            "attribution_explanation": (
                "Evidence confidence changed between the snapshots, but evidence confidence is computed by a separate formula over verified evidence "
                "and is independent of the risk score. It is not attributed as a risk score driver."
            ),
            "source_reference": [prev_s.get("snapshot_id"), curr_s.get("snapshot_id")],
            "observation_tier": "OBSERVED",
            "_observation_tier": "OBSERVED",
            "attribution_tier": "INDEPENDENT",
        })

    # sort: numeric drivers first by |impact|, then others by type priority
    type_order = ["DIMENSION_CONTRIBUTION", "WEIGHT_CHANGE", "DATA_COMPLETENESS", "NEW_EVENT", "EVENT_REMOVED", "EVENT_STATUS_CHANGE",
                  "EVIDENCE_STATUS_CHANGE", "NEW_EVIDENCE", "EVIDENCE_CONTRADICTED", "EVIDENCE_CONTRADICTION_RESOLVED",
                  "EVIDENCE_SOURCE_CHANGE", "EVIDENCE_NO_LONGER_REFERENCED", "EVIDENCE_CONFIDENCE_CHANGE"]

    def _sort_key(dr: dict):
        val = dr.get("impact_value")
        if val is not None:
            return (0, -abs(val), type_order.index(dr["driver_type"]) if dr["driver_type"] in type_order else 99, dr["driver_id"])
        return (1, 0.0, type_order.index(dr["driver_type"]) if dr["driver_type"] in type_order else 99, dr["driver_id"])

    drivers.sort(key=_sort_key)
    for i, dr in enumerate(drivers, start=1):
        dr["rank"] = i

    # --- limitations / notes ---------------------------------------------------------
    if any((e.get("event_id") or "").startswith("mon-evt-") for e in list(prev_events.values()) + list(curr_events.values())):
        limitations.append(
            "Monitoring-derived dimension scores are PROVISIONAL (Phase 11 verification-state points: verified 30 / partially_supported 15 / pending 5 / contradicted 0); "
            "the event severity mapping remains PENDING_APPROVAL."
        )
    if prev_s.get("risk_level") == "PENDING_APPROVAL" or curr_s.get("risk_level") == "PENDING_APPROVAL":
        limitations.append("Risk level thresholds are PENDING_APPROVAL; risk_level is reported as PENDING_APPROVAL and is not a validated classification.")
    if events_basis_prev == "TIME_WINDOW_RECONSTRUCTED" or events_basis_curr == "TIME_WINDOW_RECONSTRUCTED":
        limitations.append(
            "Event presence for legacy snapshots (created before snapshot-context recording) is reconstructed from event created_at timestamps "
            "(time-window basis, INFERRED) rather than from a recorded event list. Events are matched only by stable event_id; no title-similarity matching is used."
        )
    if weights_changed:
        limitations.append(
            "The weights differ between the two snapshots. The weight effect is reported separately from the risk-data effect (see decomposition); "
            "a weight change is a methodology change, not an observed change in the company's risk."
        )
    if data_nature == "HYPOTHETICAL":
        limitations.append("Data nature: HYPOTHETICAL — this comparison uses a clearly-labelled hypothetical demo scenario, not observed company data.")
    elif data_nature == "MOCK":
        limitations.append("Data nature: MOCK — the compared snapshots belong to the labelled MOCK-CO demo entity, not a real company.")

    return {
        "change_schema_version": CHANGE_SCHEMA_VERSION,
        "entity_id": entity_id,
        "data_nature": data_nature,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "previous_snapshot": snapshot_meta(prev_s),
        "current_snapshot": snapshot_meta(curr_s),
        "overall": {
            "previous_score": rnd(prev_score, 2),
            "current_score": rnd(curr_score, 2),
            "absolute_change": rnd(engine_delta, 2),
            "change_direction": direction_of(engine_delta),
            "previous_risk_level": prev_s.get("risk_level"),
            "current_risk_level": curr_s.get("risk_level"),
            "previous_created_at": iso(prev_s.get("created_at")),
            "current_created_at": iso(curr_s.get("created_at")),
            "weights_changed": bool(weights_changed),
            "comparable": comparable,
        },
        "decomposition": decomposition,
        "dimensions": dimensions,
        "waterfall": waterfall,
        "missing_information": missing_information,
        "evidence_confidence": evidence_confidence,
        "events": events_diff,
        "evidence": evidence_diff,
        "drivers": drivers,
        "limitations": limitations,
    }
