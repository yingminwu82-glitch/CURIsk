"""Phase 13A — AI Risk Change Explanation (grounded narrative only).

The deterministic analysis (``change_intelligence``) computes every number.
This module only turns it into narrative. The LLM (when configured) receives the
deterministic analysis as context and its output is rejected if it cites any
snapshot / event / evidence identifier that does not exist in the analysis
(grounding check). A deterministic rule-based grounded explanation is always
available and is used as the fallback.
"""
from __future__ import annotations

import re
from typing import Any

SECTIONS = [
    "executive_summary",
    "what_changed",
    "why_it_changed",
    "key_risk_drivers",
    "evidence_supporting_change",
    "positive_developments",
    "data_quality_and_limitations",
    "recommended_investigation",
]
LIST_SECTIONS = SECTIONS[1:]

ID_PATTERN = re.compile(
    r"\b(?:snap-[0-9a-fA-F]{6,}|(?:mon|mock|hyp)-evt-[A-Za-z0-9_-]+|(?:mon|mock|hyp)-evid-[A-Za-z0-9_-]+|evt-[A-Za-z0-9_-]+|evid-[A-Za-z0-9_-]+)",
    re.IGNORECASE,
)


def _delta(value: float | None) -> str:
    if value is None:
        return "N/A"
    if abs(value) < 0.005:
        return "0.00"
    return f"{value:+.2f}"


def _text_of(explanation: dict) -> str:
    parts = [str(explanation.get("executive_summary") or "")]
    for key in LIST_SECTIONS:
        parts.extend(str(x) for x in (explanation.get(key) or []))
    return " ".join(parts)


def _collect_citations(explanation: dict) -> dict[str, list[str]]:
    tokens = set(ID_PATTERN.findall(_text_of(explanation)))
    snap = sorted(t for t in tokens if t.lower().startswith("snap-"))
    evid = sorted(t for t in tokens if "evid-" in t.lower())
    evt = sorted(t for t in tokens if "evt-" in t.lower() and "evid-" not in t.lower())
    return {"snapshot_ids": snap, "event_ids": evt, "evidence_ids": evid}


def allowed_ids(analysis: dict) -> dict[str, set[str]]:
    snapshots = {
        (analysis.get("previous_snapshot") or {}).get("snapshot_id"),
        (analysis.get("current_snapshot") or {}).get("snapshot_id"),
    }
    events: set[str] = set()
    evidence: set[str] = set()
    ev = analysis.get("events") or {}
    for key in ("added", "removed", "status_changed"):
        for item in ev.get(key) or []:
            if item.get("event_id"):
                events.add(item["event_id"])
    for m in ev.get("uncertain_matches") or []:
        for k in ("previous_event_id", "current_event_id"):
            if m.get(k):
                events.add(m[k])
    for key in ("newly_added", "status_upgraded", "status_downgraded", "newly_contradicted", "contradiction_resolved",
                "source_changed", "no_longer_referenced", "unchanged"):
        for item in (analysis.get("evidence") or {}).get(key) or []:
            if item.get("evidence_id"):
                evidence.add(item["evidence_id"])
            if item.get("event_id"):
                events.add(item["event_id"])
    for d in analysis.get("drivers") or []:
        events.update(d.get("related_event_ids") or [])
        evidence.update(d.get("related_evidence_ids") or [])
    return {
        "snapshot_ids": {s for s in snapshots if s},
        "event_ids": {e for e in events if e},
        "evidence_ids": {e for e in evidence if e},
    }


def check_grounding(explanation: dict, allowed: dict[str, set[str]]) -> dict:
    """Every identifier mentioned or cited must exist in the deterministic analysis."""
    tokens = set(ID_PATTERN.findall(_text_of(explanation)))
    cites = explanation.get("citations") or {}
    allowed_lower = {k: {v.lower() for v in vals} for k, vals in allowed.items()}
    invalid: list[str] = []
    checked: set[str] = set()
    for tok in tokens:
        checked.add(tok)
        if not any(tok.lower() in s for s in allowed_lower.values()):
            invalid.append(tok)
    for key in ("snapshot_ids", "event_ids", "evidence_ids"):
        for tok in cites.get(key) or []:
            checked.add(tok)
            if tok.lower() not in allowed_lower[key]:
                invalid.append(tok)
    return {"valid": len(invalid) == 0, "checked_ids": sorted(checked), "invalid_citations": sorted(set(invalid))}


# --- deterministic grounded narrative -------------------------------------------
def build_rule_based_change_explanation(analysis: dict) -> dict:
    prev = analysis["previous_snapshot"]
    curr = analysis["current_snapshot"]
    prev_id, curr_id = prev["snapshot_id"], curr["snapshot_id"]
    entity = analysis["entity_id"]
    nature = analysis.get("data_nature", "REAL")
    overall = analysis["overall"]
    dec = analysis["decomposition"]
    dims = analysis["dimensions"]
    drivers = analysis.get("drivers") or []
    events = analysis["events"]
    evidence = analysis["evidence"]
    missing = analysis["missing_information"]
    ec = analysis["evidence_confidence"]

    nature_note = {
        "HYPOTHETICAL": " [HYPOTHETICAL scenario data — not observed company data]",
        "MOCK": " [MOCK demo entity — not a real company]",
    }.get(nature, "")

    what_changed: list[str] = []
    why_it_changed: list[str] = []
    key_risk_drivers: list[str] = []
    evidence_supporting: list[str] = []
    positives: list[str] = []
    limitations: list[str] = list(analysis.get("limitations") or [])
    recommendations: list[str] = []

    # ---- executive summary / why_it_changed --------------------------------
    if not overall["comparable"]:
        summary = (
            f"For {entity}{nature_note}, the risk change between snapshot {prev_id} and snapshot {curr_id} cannot be quantified: "
            "at least one snapshot has no computable risk score. No change or driver is inferred."
        )
        why_it_changed.append("Not computable — at least one of the compared snapshots has no available dimension scores.")
    else:
        direction_word = {"INCREASED": "increased", "DECREASED": "decreased", "UNCHANGED": "was unchanged"}.get(overall["change_direction"], overall["change_direction"].lower())
        summary = (
            f"For {entity}{nature_note}, the corporate risk score {direction_word} from {prev['risk_score']} "
            f"(snapshot {prev_id}, {prev['created_at']}) to {curr['risk_score']} (snapshot {curr_id}, {curr['created_at']}), "
            f"a change of {_delta(overall['absolute_change'])} points."
        )
        if overall["weights_changed"]:
            if dec["data_effect_present"] and dec["weight_effect_present"]:
                summary += (
                    f" Both risk data and weights changed: the risk-data effect is {_delta(dec['data_only'])} points, the weight effect is "
                    f"{_delta(dec['weight_only'])} points and the interaction term is {_delta(dec['interaction'])} points."
                )
            elif dec["weight_effect_present"]:
                summary += (
                    f" The dimension scores and availability are unchanged; the entire change ({_delta(dec['weight_only'])} points) comes from "
                    "a change in weights — a methodology/preference change, not an observed change in the company's risk."
                )
            else:
                summary += " Weights changed but had no measurable effect on the score."
        elif dec["comparable"]:
            if overall["change_direction"] == "UNCHANGED":
                summary += " Weights were identical and no dimension contribution changed between the snapshots."
            else:
                summary += " Weights were identical in both snapshots, so the change comes entirely from risk data (dimension scores / availability)."

        top_dims = [d for d in dims if d["contribution_change"] is not None and abs(d["contribution_change"]) > 1e-9]
        top_dims.sort(key=lambda d: -abs(d["contribution_change"]))
        if top_dims:
            summary += " Largest contributors: " + "; ".join(
                f"{d['dimension_name']} ({_delta(d['contribution_change'])} points)" for d in top_dims[:3]
            ) + "."

        if dec["comparable"]:
            why_it_changed.append(
                f"Risk-data effect (dimension scores and availability changed, weights held at the previous snapshot): {_delta(dec['data_only'])} points "
                f"({dec['previous_score_recomputed']} → {dec['counterfactual_current_data_previous_weights']})."
            )
            why_it_changed.append(
                f"Weight effect (weights changed, dimension scores held at the previous snapshot): {_delta(dec['weight_only'])} points "
                f"({dec['previous_score_recomputed']} → {dec['counterfactual_previous_data_current_weights']})."
            )
            why_it_changed.append(
                f"Interaction (present only when data and weights change together): {_delta(dec['interaction'])} points. "
                f"Attributed split: data {_delta(dec['data_attributed'])}, weights {_delta(dec['weight_attributed'])}; "
                f"sum = total change {_delta(dec['total_change'])} points."
            )
        for d in top_dims[:4]:
            explain = next((x["attribution_explanation"] for x in drivers if x["driver_id"] == f"dim-{d['dimension_id']}"), None)
            why_it_changed.append(f"{d['dimension_name']}: contribution {_delta(d['contribution_change'])} points" + (f" — {explain}" if explain else "."))

    # ---- what changed -----------------------------------------------------------
    what_changed.append(
        f"Risk score: {prev['risk_score']} → {curr['risk_score']} (Δ {_delta(overall['absolute_change'])}), direction {overall['change_direction']} "
        f"(snapshot {prev_id} at {prev['created_at']} → snapshot {curr_id} at {curr['created_at']})."
    )
    for d in dims:
        p, c = d["previous"], d["current"]
        if d["availability_status"] == "available_in_both" and d["contribution_change"] is not None:
            if abs(d["contribution_change"]) <= 1e-9 and abs(d["score_change"] or 0) <= 1e-9 and abs(d["effective_weight_change"] or 0) <= 1e-9:
                continue
            what_changed.append(
                f"{d['dimension_name']}: score {p['score']} → {c['score']}; effective weight {p['effective_weight']} → {c['effective_weight']}; "
                f"contribution {p['weighted_contribution']} → {c['weighted_contribution']} (Δ {_delta(d['contribution_change'])} points)."
            )
        elif d["availability_status"] == "newly_available":
            what_changed.append(
                f"{d['dimension_name']}: newly available — no previous score (missing data is not treated as zero); "
                f"contribution 0 → {c['weighted_contribution']} at effective weight {c['effective_weight']}."
            )
        elif d["availability_status"] == "no_longer_available":
            what_changed.append(
                f"{d['dimension_name']}: no longer available — previous score {p['score']} (contribution {p['weighted_contribution']}); "
                "excluded from the current score, not set to zero."
            )
    if dec.get("weights_changed"):
        what_changed.append(
            "Weights changed: " + "; ".join(f"{w['dimension_name']} {w['previous_weight']} → {w['current_weight']}" for w in dec["weights_changed"]) + "."
        )
    else:
        what_changed.append("Weights were identical in both snapshots.")
    if missing["completeness_changed"] or missing["newly_available_dimensions"] or missing["newly_missing_dimensions"]:
        what_changed.append(
            f"Data completeness: {missing['previous_completeness']} → {missing['current_completeness']}; "
            f"newly available: {', '.join(missing['newly_available_dimensions']) or 'none'}; "
            f"newly missing: {', '.join(missing['newly_missing_dimensions']) or 'none'}."
        )
    what_changed.append(
        f"Events: {len(events['added'])} added, {len(events['removed'])} removed, {len(events['status_changed'])} status changed "
        f"({events['previous_count']} → {events['current_count']} events; previous basis {events['previous_basis']}, current basis {events['current_basis']})."
    )
    if evidence["status_comparison_available"]:
        what_changed.append(
            f"Evidence: {len(evidence['newly_added'])} newly added, {len(evidence['status_upgraded'])} upgraded, {len(evidence['status_downgraded'])} downgraded, "
            f"{len(evidence['newly_contradicted'])} newly contradicted, {len(evidence['contradiction_resolved'])} contradiction resolved, "
            f"{len(evidence['no_longer_referenced'])} no longer referenced, {evidence['unchanged_count']} unchanged."
        )
    else:
        what_changed.append(
            f"Evidence: {len(evidence['newly_added'])} newly added by creation timestamp; status transitions not available (Historical Evidence Not Available)."
        )
    if ec["confidence_score_change"] is not None:
        what_changed.append(
            f"Evidence confidence (independent of the risk score): {ec['previous'].get('confidence_score')} → {ec['current'].get('confidence_score')} "
            f"(Δ {ec['confidence_score_change']:+.4f})."
        )

    # ---- key drivers ---------------------------------------------------------------
    numeric = [d for d in drivers if d.get("impact_value") is not None]
    for d in numeric[:6]:
        refs = []
        if d.get("related_event_ids"):
            refs.append("events: " + ", ".join(d["related_event_ids"]))
        if d.get("related_evidence_ids"):
            refs.append("evidence: " + ", ".join(d["related_evidence_ids"]))
        key_risk_drivers.append(
            f"[{d.get('evidence_tier')} / attribution {d.get('attribution_tier')}] {d['driver_name']}: {d['impact_direction']} {d['impact_value']:+.4f} points"
            + (f" ({'; '.join(refs)})" if refs else "")
            + f". {d['attribution_explanation']}"
        )
    qualitative = [d for d in drivers if d.get("impact_value") is None and d["driver_type"] in
                   ("NEW_EVENT", "EVENT_REMOVED", "EVENT_STATUS_CHANGE", "EVIDENCE_STATUS_CHANGE", "NEW_EVIDENCE",
                    "EVIDENCE_CONTRADICTED", "EVIDENCE_CONTRADICTION_RESOLVED", "EVIDENCE_NO_LONGER_REFERENCED")]
    for d in qualitative[:8]:
        refs = []
        if d.get("related_event_ids"):
            refs.append("events: " + ", ".join(d["related_event_ids"]))
        if d.get("related_evidence_ids"):
            refs.append("evidence: " + ", ".join(d["related_evidence_ids"]))
        key_risk_drivers.append(
            f"[{d.get('evidence_tier')} / attribution {d.get('attribution_tier')}] {d['driver_name']}: {d['previous_status']} → {d['current_status']}"
            + (f" ({'; '.join(refs)})" if refs else "")
            + f". {d['attribution_explanation']}"
        )
    if not key_risk_drivers:
        key_risk_drivers.append("No risk drivers were identified between the two snapshots.")

    # ---- evidence supporting the change ------------------------------------------------
    for it in evidence["newly_added"]:
        evidence_supporting.append(
            f"New evidence {it['evidence_id']} ({it.get('source')}, status {it.get('current_status')}) relates to event "
            f"{it.get('event_id')}" + (f" ({it.get('event_type')})" if it.get("event_type") else "") + "."
        )
    for it in evidence["status_upgraded"]:
        evidence_supporting.append(f"Evidence {it['evidence_id']} upgraded {it['previous_status']} → {it['current_status']} (event {it.get('event_id')}).")
    for it in evidence["status_downgraded"]:
        evidence_supporting.append(f"Evidence {it['evidence_id']} downgraded {it['previous_status']} → {it['current_status']} (event {it.get('event_id')}).")
    for it in evidence["newly_contradicted"]:
        evidence_supporting.append(f"Evidence {it['evidence_id']} became contradicted (was {it['previous_status']}; event {it.get('event_id')}).")
    for it in evidence["contradiction_resolved"]:
        evidence_supporting.append(f"Evidence {it['evidence_id']} is no longer contradicted (now {it['current_status']}; event {it.get('event_id')}).")
    for it in evidence["source_changed"]:
        evidence_supporting.append(f"Source metadata changed for evidence {it['evidence_id']} (status {it['current_status']}, unchanged).")
    for it in evidence["no_longer_referenced"]:
        evidence_supporting.append(
            f"Evidence {it['evidence_id']} (previous status {it['previous_status']}) is no longer referenced by the current snapshot — "
            "not interpreted as the evidence or the risk disappearing."
        )
    for e in events["added"]:
        evidence_supporting.append(f"Event {e['event_id']} ({e.get('event_type')}) was added; dimension {e.get('dimension_id')}.")
    for e in events["removed"]:
        evidence_supporting.append(
            f"Event {e['event_id']} ({e.get('event_type')}) is no longer present in the current event set — this does not by itself mean the risk disappeared."
        )
    for s in events["status_changed"]:
        evidence_supporting.append(f"Event {s['event_id']} evidence status {s['previous_status']} → {s['current_status']}.")
    for m in events["uncertain_matches"]:
        evidence_supporting.append(
            f"Uncertain match: previous event {m['previous_event_id']} and current event {m['current_event_id']} share an event cluster id — not treated as the same event."
        )
    if not evidence_supporting:
        if evidence["status_comparison_available"]:
            evidence_supporting.append("No new or changed events/evidence were recorded between the two snapshots.")
        else:
            evidence_supporting.append(
                "Historical Evidence Not Available: no per-evidence status snapshot exists for at least one of the compared snapshots, "
                "so no evidence status change can be cited. Current evidence state is not used to infer past status."
            )

    # ---- positive developments -----------------------------------------------------------
    for d in dims:
        if d["contribution_change"] is not None and d["contribution_change"] < -1e-9:
            positives.append(
                f"{d['dimension_name']} contribution decreased by {_delta(d['contribution_change'])} points "
                f"({d['previous_status_text']} → {d['current_status_text']}; effect: {d['effect_type']})."
            )
    for it in evidence["status_downgraded"]:
        positives.append(f"Evidence {it['evidence_id']} was downgraded {it['previous_status']} → {it['current_status']} (less support for the related event {it.get('event_id')}).")
    for it in evidence["contradiction_resolved"]:
        positives.append(f"Contradiction resolved for evidence {it['evidence_id']} (now {it['current_status']}).")
    for e in events["removed"]:
        positives.append(f"Event {e['event_id']} is no longer present in the current event set — noted, but not counted as a risk reduction by itself.")
    if not positives:
        positives.append("No risk-reducing developments were observed between the two snapshots.")

    # ---- recommendations -------------------------------------------------------------------
    for d in dims:
        driver = next((x for x in drivers if x["driver_id"] == f"dim-{d['dimension_id']}"), None)
        if driver and driver["impact_direction"] == "INCREASE" and driver["related_event_ids"]:
            recommendations.append(
                f"Investigate {d['dimension_name']}: review the evidence behind event(s) {', '.join(driver['related_event_ids'])} "
                f"and confirm the {driver['impact_value']:+.4f} point contribution change."
            )
        elif driver and driver["impact_direction"] == "INCREASE" and not driver["related_event_ids"]:
            recommendations.append(
                f"Investigate why the {d['dimension_name']} score changed ({d['previous']['score']} → {d['current']['score']}) — no new event was recorded in this window."
            )
    weak = [it for it in evidence["newly_added"] if it.get("current_status") in ("pending", "partially_supported")]
    weak += [it for it in evidence["status_downgraded"] if it.get("current_status") in ("pending", "partially_supported")]
    if weak:
        recommendations.append(
            "Obtain independent corroboration for: " + ", ".join(f"{it['evidence_id']} ({it['current_status']})" for it in weak[:5]) + "."
        )
    if dec.get("weights_changed"):
        recommendations.append(
            "Confirm that the weight change was intentional (methodology/preference change). It is reported separately and is not evidence that the company's risk changed."
        )
    if missing["newly_missing_dimensions"]:
        recommendations.append("Collect data for the dimension(s) no longer available: " + ", ".join(missing["newly_missing_dimensions"]) + ".")
    if missing["current_missing_dimensions"]:
        recommendations.append("Missing dimensions remain excluded from the score (never zero): " + ", ".join(missing["current_missing_dimensions"]) + ".")
    if not evidence["status_comparison_available"]:
        recommendations.append(
            "Create a new snapshot via a fresh assessment to record the snapshot context, so future comparisons can include per-evidence status transitions."
        )
    if ec["confidence_score_change"] not in (None, 0.0):
        recommendations.append("Review why evidence confidence changed — it is computed separately and does not change the risk score by itself.")
    if overall["comparable"] and overall["change_direction"] == "UNCHANGED":
        recommendations.append("No score change was detected; confirm that no new events or evidence were collected for this entity since the previous snapshot.")
    if not recommendations:
        recommendations.append("No specific follow-up is required for this comparison; continue routine monitoring.")

    # ---- limitations -------------------------------------------------------------------------
    limitations.append(
        f"Missing dimensions — previous snapshot: {', '.join(missing['previous_missing_dimensions']) or 'none'}; "
        f"current snapshot: {', '.join(missing['current_missing_dimensions']) or 'none'} (excluded from the score, never zero)."
    )
    limitations.append(ec["note"])
    limitations.append(
        "This narrative is generated from the deterministic change analysis; it contains no independent scoring. "
        "Event/evidence → score links are rule-based (INFERRED) and are not isolated causal effects."
    )

    fields = {
        "executive_summary": summary,
        "what_changed": what_changed,
        "why_it_changed": why_it_changed,
        "key_risk_drivers": key_risk_drivers,
        "evidence_supporting_change": evidence_supporting,
        "positive_developments": positives,
        "data_quality_and_limitations": limitations,
        "recommended_investigation": recommendations,
    }
    return fields


def build_insufficient_history_explanation(insufficient: dict) -> dict:
    n = insufficient.get("snapshot_count", 0)
    snap_ids = [s.get("snapshot_id") for s in (insufficient.get("snapshots") or []) if s.get("snapshot_id")]
    entity = insufficient.get("entity_id")
    fields = {
        "executive_summary": (
            f"No risk change analysis is generated for {entity}: only {n} assessment snapshot(s) are recorded and at least 2 are required "
            "to compare a previous and a current assessment. No historical data has been fabricated or inferred."
        ),
        "what_changed": [f"Snapshots available: {n}" + (f" ({', '.join(snap_ids)})" if snap_ids else "") + "."],
        "why_it_changed": [],
        "key_risk_drivers": [],
        "evidence_supporting_change": [],
        "positive_developments": [],
        "data_quality_and_limitations": list(insufficient.get("limitations") or []) + [
            "Insufficient historical data: at least two real Assessment Snapshots of the same entity are required for a comparison."
        ],
        "recommended_investigation": [
            "Run another assessment for this entity (for example after new events or evidence arrive) to create a second real snapshot; the comparison will then become available."
        ],
    }
    allowed = {"snapshot_ids": set(snap_ids), "event_ids": set(), "evidence_ids": set()}
    citations = _collect_citations(fields)
    return {
        "generation_mode": "RULE_BASED_GROUNDED",
        "explanation": fields,
        "citations": citations,
        "grounding": check_grounding({**fields, "citations": citations}, allowed),
    }


def build_llm_context(analysis: dict) -> dict:
    allowed = allowed_ids(analysis)
    return {
        "instruction": (
            "Explain the risk change between the two snapshots using ONLY the facts in this analysis. "
            "Cite snapshots, events and evidence only by the identifiers that appear in the analysis. "
            "Do not invent identifiers, times, scores or drivers. Do not recalculate or override any number. "
            "Distinguish OBSERVED data from INFERRED attribution."
        ),
        "entity_id": analysis["entity_id"],
        "data_nature": analysis["data_nature"],
        "previous_snapshot": analysis["previous_snapshot"],
        "current_snapshot": analysis["current_snapshot"],
        "overall": analysis["overall"],
        "decomposition": analysis["decomposition"],
        "dimensions": analysis["dimensions"],
        "missing_information": analysis["missing_information"],
        "evidence_confidence": analysis["evidence_confidence"],
        "events": analysis["events"],
        "evidence": analysis["evidence"],
        "drivers": analysis["drivers"],
        "limitations": analysis["limitations"],
        "allowed_citations": {k: sorted(v) for k, v in allowed.items()},
    }


async def explain_risk_change(analysis: dict, llm: Any = None) -> dict:
    allowed = allowed_ids(analysis)
    rule_fields = build_rule_based_change_explanation(analysis)
    rule_citations = _collect_citations(rule_fields)
    rule_result = {
        "generation_mode": "RULE_BASED_GROUNDED",
        "explanation": rule_fields,
        "citations": rule_citations,
        "grounding": check_grounding({**rule_fields, "citations": rule_citations}, allowed),
    }
    if llm is None:
        return rule_result

    try:
        context = build_llm_context(analysis)
        raw = await llm.generate_change_explanation(context)
        exp = raw.model_dump() if hasattr(raw, "model_dump") else dict(raw)
        grounding = check_grounding(exp, allowed)
        if not grounding["valid"]:
            rule_result["generation_mode"] = "RULE_BASED_FALLBACK"
            rule_result["fallback_reason"] = "LLM explanation cited identifiers that do not exist in the analysis (grounding check failed)."
            rule_result["rejected_citations"] = grounding["invalid_citations"]
            return rule_result
        explanation = {k: exp.get(k) for k in SECTIONS}
        citations = exp.get("citations") or rule_citations
        return {
            "generation_mode": "AI_GENERATED",
            "explanation": explanation,
            "citations": citations,
            "grounding": grounding,
        }
    except Exception:
        rule_result["generation_mode"] = "RULE_BASED_FALLBACK"
        rule_result["fallback_reason"] = "LLM call failed; the deterministic grounded explanation was returned instead."
        return rule_result
