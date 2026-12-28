"""Phase 13C — AI Claim Evolution Explanation (grounded narrative only).

The deterministic Claim Intelligence service produces every observation, change and
evidence snapshot; this module turns them into narrative and validates the narrative
before returning it. The AI never creates persistent claims, decides identity matching,
lifecycle or verification status, nor changes evidence status / risk score / confidence.

Grounding checks: claim ids exist, assessment ids exist, evidence ids exist, event ids
exist, entity ownership (all ids belong to the entity scope), numbers are grounded in
the deterministic analysis, status tokens are among the statuses in the analysis, and
legacy/current-state observations are honestly flagged.
"""
from __future__ import annotations

import re
from typing import Any

from app.agents.agent5.services.evidence_explainer import DATE_PATTERN, NUMBER_PATTERN, _number_grounded, collect_numbers

SECTIONS = ["summary", "claim_changes", "evidence_evolution", "risk_score_independence", "unresolved_or_uncertain", "open_questions"]
LIST_SECTIONS = SECTIONS[1:]

ID_PATTERN = re.compile(
    r"\b(?:pclaim-[0-9a-fA-F]{6,}|cobs-[0-9a-fA-F]{6,}|claim-[0-9a-fA-F]{6,}|snap-[0-9a-fA-F]{6,}|src-[0-9a-fA-F]{6,}"
    r"|[A-Za-z0-9]+-evid-[A-Za-z0-9_-]+|[A-Za-z0-9]+-evt-[A-Za-z0-9_-]+|evt-[A-Za-z0-9_-]+|evid-[A-Za-z0-9_-]+)\b",
    re.IGNORECASE,
)
STATUS_TOKEN = re.compile(r"\b[A-Z][A-Z_]{3,}\b")
KNOWN_STATUS_VOCAB = {
    "SUPPORTED", "PARTIALLY_SUPPORTED", "PENDING_VERIFICATION", "CONTRADICTED", "INSUFFICIENT_EVIDENCE",
    "RESOLVED", "INACTIVE", "NOT_OBSERVED", "UNCERTAIN", "NEW", "PENDING",
    "NEW_CLAIM", "CONTINUING_CLAIM", "STATUS_UPGRADED", "STATUS_DOWNGRADED", "CONTRADICTION_ADDED",
    "CONTRADICTION_REMOVED", "CONFLICT_RESOLVED", "EVIDENCE_CHANGED", "UNCERTAIN_MATCH", "INSUFFICIENT_COVERAGE",
}
KIND_BY_PREFIX = (("pclaim-", "persistent_claim_ids"), ("cobs-", "observation_ids"), ("claim-", "claim_ids"), ("snap-", "assessment_ids"), ("src-", "source_ids"))


def _text_of(exp: dict) -> str:
    parts = [str(exp.get("summary") or "")]
    for k in LIST_SECTIONS:
        parts.extend(str(x) for x in (exp.get(k) or []))
    return " ".join(parts)


def _kind(token: str) -> str:
    tl = token.lower()
    for prefix, kind in KIND_BY_PREFIX:
        if tl.startswith(prefix):
            return kind
    return "evidence_ids" if "evid" in tl else "event_ids"


def extract_tokens(text: str) -> list[str]:
    return ID_PATTERN.findall(text)


def extract_numbers(text: str) -> list[str]:
    stripped = ID_PATTERN.sub(" ", text)
    stripped = DATE_PATTERN.sub(" ", stripped)
    return NUMBER_PATTERN.findall(stripped)


def _collect_statuses(obj: Any, out: set[str] | None = None) -> set[str]:
    out = set() if out is None else out
    if isinstance(obj, str):
        for tok in STATUS_TOKEN.findall(obj):
            if tok in KNOWN_STATUS_VOCAB:
                out.add(tok)
    elif isinstance(obj, dict):
        for k, v in obj.items():
            if k in ("allowed", "entity_all_ids"):
                continue
            _collect_statuses(v, out)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            _collect_statuses(v, out)
    return out


def _collect_citations(explanation: dict) -> dict[str, list[str]]:
    tokens = set(extract_tokens(_text_of(explanation)))
    out = {k: [] for k in ("persistent_claim_ids", "claim_ids", "assessment_ids", "event_ids", "evidence_ids", "observation_ids", "source_ids")}
    for t in tokens:
        out[_kind(t)].append(t)
    return {k: sorted(set(v)) for k, v in out.items()}


def validate_grounding(explanation: dict, scope_ids: dict[str, set[str]], entity_ids: dict[str, set[str]], context: dict, numeric_values: set[float]) -> dict:
    scope_lower = {k: {v.lower() for v in vals} for k, vals in scope_ids.items()}
    entity_lower = {k: {v.lower() for v in vals} for k, vals in entity_ids.items()}
    text = _text_of(explanation)
    tokens = extract_tokens(text)
    citations = explanation.get("citations") or {}

    unknown: list[str] = []
    out_of_scope: list[str] = []
    for tok in set(tokens):
        kind = _kind(tok)
        tl = tok.lower()
        if tl not in entity_lower.get(kind, set()):
            unknown.append(tok)
        elif tl not in scope_lower.get(kind, set()):
            out_of_scope.append(tok)
    invalid_citations: list[str] = []
    cited: set[str] = set()
    for kind, vals in citations.items():
        for tok in vals or []:
            cited.add(tok)
            if kind not in scope_lower or str(tok).lower() not in scope_lower[kind]:
                (invalid_citations if kind in scope_lower else out_of_scope).append(tok)

    numbers = extract_numbers(text)
    ungrounded = [raw for raw in numbers if not _number_grounded(float(raw), numeric_values)]

    allowed_statuses = _collect_statuses({k: v for k, v in context.items() if k not in ("allowed", "entity_all_ids")})
    used_statuses = {t for t in STATUS_TOKEN.findall(text) if t in KNOWN_STATUS_VOCAB}
    invalid_statuses = sorted(used_statuses - allowed_statuses)

    legacy_involved = bool(context.get("legacy_involved"))
    low = text.lower()
    legacy_honest = (not legacy_involved) or ("legacy" in low) or ("current_recorded_state" in low)

    checks = [
        {"name": "CLAIM_IDS_EXIST", "passed": not any(_kind(t) == "persistent_claim_ids" and t in unknown for t in unknown), "detail": "persistent claim ids exist in the entity data"},
        {"name": "ASSESSMENT_IDS_EXIST", "passed": not any(_kind(t) == "assessment_ids" for t in unknown), "detail": "assessment snapshot ids exist"},
        {"name": "EVIDENCE_IDS_EXIST", "passed": not any(_kind(t) == "evidence_ids" for t in unknown), "detail": "evidence ids exist in the entity data"},
        {"name": "EVENT_IDS_EXIST", "passed": not any(_kind(t) == "event_ids" for t in unknown), "detail": "event ids exist in the entity data"},
        {"name": "ENTITY_OWNERSHIP", "passed": not unknown, "detail": "all referenced identifiers belong to this entity" if not unknown else f"unknown/foreign identifiers: {sorted(set(unknown))}"},
        {"name": "BELONGS_TO_SCOPE", "passed": not (out_of_scope or invalid_citations), "detail": "all identifiers belong to the explained scope" if not (out_of_scope or invalid_citations) else f"out-of-scope: {sorted(set(out_of_scope + invalid_citations))}"},
        {"name": "NUMBERS_GROUNDED", "passed": not ungrounded, "detail": f"{len(numbers)} numeric value(s) checked against the deterministic analysis" if not ungrounded else f"ungrounded numbers: {sorted(set(ungrounded))}"},
        {"name": "STATUS_VALUES_VALID", "passed": not invalid_statuses, "detail": "all status tokens occur in the deterministic analysis" if not invalid_statuses else f"status tokens not in the analysis: {invalid_statuses}"},
        {"name": "HISTORICAL_CONTEXT_HONESTY", "passed": legacy_honest, "detail": "legacy/current-recorded-state observations are explicitly flagged" if legacy_honest else "legacy observations present but not flagged as legacy/CURRENT_RECORDED_STATE"},
    ]
    valid = all(c["passed"] for c in checks)
    return {
        "valid": valid, "checks": checks, "checked_ids": sorted(set(tokens) | cited),
        "unknown_ids": sorted(set(unknown)), "out_of_scope_ids": sorted(set(out_of_scope) | set(invalid_citations)),
        "numbers_checked": len(numbers), "ungrounded_numbers": sorted(set(ungrounded)), "invalid_statuses": invalid_statuses,
    }


# --- deterministic grounded narrative ----------------------------------------------
def build_rule_based_explanation(context: dict) -> dict:
    entity_label = context.get("entity_label") or context.get("entity_id")
    nature = context.get("data_nature", "REAL")
    nature_note = " [HYPOTHETICAL scenario data — not observed company data]" if nature == "HYPOTHETICAL" else (" [MOCK demo data]" if nature == "MOCK" else "")
    scope = context.get("scope") or {}
    rc = context.get("risk_change") or {}
    changes = context.get("changes") or []
    counts = context.get("counts") or {}
    ev_sum = context.get("evidence_summary") or {}
    legacy = bool(context.get("legacy_involved"))
    legacy_note = " LEGACY/CURRENT_RECORDED_STATE: at least one assessment was a legacy snapshot without a recorded evidence context; its observation uses the current recorded evidence state, not a historical status." if legacy else ""

    summary_parts: list[str] = []
    claim_changes: list[str] = []
    evidence_evolution: list[str] = []
    independence: list[str] = []
    unresolved: list[str] = []
    questions: list[str] = []

    if scope.get("type") == "PERSISTENT_CLAIM":
        pc = context.get("persistent_claim") or {}
        obs = context.get("observations") or []
        summary_parts.append(
            f"Persistent claim {pc.get('persistent_claim_id')} for {entity_label}{nature_note}: {pc.get('canonical_proposition')} "
            f"(dimension {pc.get('risk_dimension')}, event type {pc.get('event_type')}). Current lifecycle: {pc.get('current_lifecycle_status')}; "
            f"latest verification status: {pc.get('latest_verification_status')}; observations: {counts.get('observations', len(obs))}."
        )
        for o in obs:
            if o.get("observation_result") == "NOT_OBSERVED":
                claim_changes.append(
                    f"Observation {o.get('observation_id')} at assessment {o.get('assessment_id')}: NOT_OBSERVED (coverage {o.get('coverage_status')}); lifecycle {o.get('lifecycle_status_before')} → {o.get('lifecycle_status_after')} ({o.get('lifecycle_transition')})."
                )
            else:
                claim_changes.append(
                    f"Observation {o.get('observation_id')} at assessment {o.get('assessment_id')}: verification {o.get('verification_status')}; lifecycle {o.get('lifecycle_status_before')} → {o.get('lifecycle_status_after')}; change types: {', '.join(o.get('change_types') or [])}; {o.get('change_explanation', '')}"
                )
        for e in context.get("evidence_evolution") or []:
            states = "; ".join(f"{x.get('assessment_id')}: {x.get('status')} ({x.get('relationship')})" for x in (e.get("observations") or []))
            evidence_evolution.append(
                f"Evidence {e.get('evidence_id')} (source {e.get('source_name') or 'unknown'}): {states}"
                + (f"; no longer associated from assessment {e.get('no_longer_associated_at')} (not interpreted as revoked)." if e.get("no_longer_associated_at") else ".")
            )
        if not evidence_evolution:
            evidence_evolution.append("No evidence snapshot recorded for this claim's observations.")
        independence.append(
            "Claim lifecycle is a projection over immutable observations; the Risk Score is computed by the deterministic Risk Engine only and is not changed by lifecycle or evidence evolution."
        )
    else:
        direction = rc.get("change_direction")
        summary_parts.append(
            f"For {entity_label}{nature_note}, comparing assessment {scope.get('previous_assessment_id')} → {scope.get('current_assessment_id')}: "
            f"risk score {rc.get('previous_score')} → {rc.get('current_score')} ({direction}, Δ {rc.get('absolute_change')}); "
            f"claim changes in scope: {counts.get('changes', len(changes))} (new {counts.get('new_claims', 0)}, status changes {counts.get('status_changed', 0)}, "
            f"newly supported {counts.get('newly_supported', 0)}, newly contradicted {counts.get('newly_contradicted', 0)}, resolved {counts.get('resolved', 0)}, "
            f"inactive {counts.get('inactive', 0)}, not observed {counts.get('not_observed', 0)})."
        )
        primary_types = list(dict.fromkeys(c.get("change_type") for c in changes if c.get("change_type")))
        if primary_types:
            summary_parts.append("Primary change types: " + ", ".join(primary_types) + ".")
        for c in changes:
            line = (
                f"[{c.get('change_type')}] {c.get('persistent_claim_id')} ({c.get('dimension')}): verification {c.get('previous_status') or 'not observed'} → {c.get('current_status') or 'not observed'}; "
                f"lifecycle {c.get('previous_lifecycle') or '—'} → {c.get('current_lifecycle')}; change types: {', '.join(c.get('change_types') or [])}. {c.get('change_explanation', '')}"
            )
            claim_changes.append(line)
            if c.get("change_type") in ("UNCERTAIN_MATCH",) or c.get("match_result") in ("POSSIBLE_MATCH", "UNCERTAIN"):
                unresolved.append(
                    f"Persistent claim {c.get('persistent_claim_id')} was created as an independent record with identity match {c.get('match_result')} (candidate retained, not auto-merged); review the candidate."
                )
            if "NOT_OBSERVED" in (c.get("change_types") or []):
                unresolved.append(
                    f"Persistent claim {c.get('persistent_claim_id')} was not observed at {scope.get('current_assessment_id')} (coverage {c.get('coverage_status')}); this is NOT treated as RESOLVED."
                )
        if not claim_changes:
            claim_changes.append("No persistent-claim changes were recorded between the two assessments.")
        for label, key in (("New evidence", "new"), ("Evidence no longer associated (not revoked)", "removed"), ("Contradiction added", "contradiction_added"), ("Contradiction removed", "contradiction_removed"), ("Conflict resolved", "conflict_resolved")):
            vals = ev_sum.get(key) or []
            if vals:
                evidence_evolution.append(f"{label}: {', '.join(str(v if isinstance(v, str) else v.get('evidence_id')) for v in vals)}.")
        for ch in ev_sum.get("status_changed") or []:
            evidence_evolution.append(f"Evidence {ch.get('evidence_id')} status {ch.get('from')} → {ch.get('to')}.")
        if not evidence_evolution:
            evidence_evolution.append("No aggregate evidence changes between the two assessments.")

        if rc.get("risk_score_changed"):
            independence.append(
                f"Risk score changed {rc.get('previous_score')} → {rc.get('current_score')} ({rc.get('change_direction')}); this change comes from the recorded Risk Engine snapshot scores, not from the claim lifecycle. "
                "Claim lifecycle and evidence snapshots are computed independently of the risk score."
            )
        else:
            independence.append(
                f"Risk score is UNCHANGED ({rc.get('previous_score')} → {rc.get('current_score')}). Claim verification / lifecycle and evidence evolution are reported separately and never modify the risk score."
            )
            if context.get("risk_score_unchanged_but_claims_changed"):
                independence.append(
                    "The risk score is unchanged, yet claim/evidence intelligence changed between the two assessments (substantive intelligence change without a score change): see the claim changes and evidence evolution above."
                )
        opened = [c for c in changes if c.get("change_type") == "CONTRADICTION_REMOVED"]
        for c in opened:
            unresolved.append(
                f"Persistent claim {c.get('persistent_claim_id')}: contradiction removed but not resolved — no explicit resolution evidence/result was recorded (CONTRADICTION_REMOVED is not CONFLICT_RESOLVED)."
            )
        for c in changes:
            if c.get("current_status") == "CONTRADICTED":
                unresolved.append(f"Persistent claim {c.get('persistent_claim_id')} has unresolved contradicting evidence at {scope.get('current_assessment_id')}.")
            if c.get("current_lifecycle") == "UNCERTAIN":
                unresolved.append(f"Persistent claim {c.get('persistent_claim_id')} is UNCERTAIN (insufficient evidence) at {scope.get('current_assessment_id')}.")

    if legacy:
        unresolved.append("One or more observations are LEGACY/CURRENT_RECORDED_STATE: the per-evidence status at assessment time was not recorded and is not inferred.")

    # open questions
    for c in (context.get("questions_from_changes") or []):
        questions.append(c)
    if not questions:
        questions.append("No open verification questions were generated from the recorded changes; confirm whether new evidence has arrived since the latest assessment.")

    return {
        "summary": " ".join(summary_parts) + legacy_note,
        "claim_changes": claim_changes,
        "evidence_evolution": evidence_evolution,
        "risk_score_independence": independence,
        "unresolved_or_uncertain": unresolved or ["No unresolved or uncertain items were identified in this scope."],
        "open_questions": questions,
    }


LLM_SYSTEM_PROMPT = (
    "You are the Corporate Claim Evolution explanation assistant. Explain only the deterministic claim-lifecycle analysis supplied in the "
    "JSON context (observations, changes, evidence snapshots). Never create claims or identifiers, never change statuses, risk scores or "
    "confidence, never invent history. Cite only identifiers from allowed_ids. Every number must appear in the context. If legacy/current-"
    "recorded-state observations are present, say so explicitly. Return only a JSON object matching the requested schema."
)

LLM_SCHEMA = {
    "summary": "string", "claim_changes": ["string"], "evidence_evolution": ["string"],
    "risk_score_independence": ["string"], "unresolved_or_uncertain": ["string"], "open_questions": ["string"],
    "citations": {k: ["string"] for k in ("persistent_claim_ids", "claim_ids", "assessment_ids", "event_ids", "evidence_ids", "observation_ids", "source_ids")},
}


def build_llm_context(context: dict) -> dict:
    return {
        "instruction": "Explain the claim lifecycle changes, evidence evolution and risk-score independence using only the context facts and identifiers from allowed_ids.",
        "entity_id": context.get("entity_id"), "entity_label": context.get("entity_label"), "data_nature": context.get("data_nature"),
        "scope": context.get("scope"), "risk_change": context.get("risk_change"), "counts": context.get("counts"),
        "changes": context.get("changes"), "evidence_summary": context.get("evidence_summary"),
        "persistent_claim": context.get("persistent_claim"), "observations": context.get("observations"),
        "evidence_evolution": context.get("evidence_evolution"), "legacy_involved": context.get("legacy_involved"),
        "allowed_ids": {k: sorted(v) for k, v in (context.get("allowed") or {}).items()},
    }


async def explain_claim_evolution(context: dict, llm: Any = None) -> dict:
    keys = ("persistent_claim_ids", "claim_ids", "assessment_ids", "event_ids", "evidence_ids", "observation_ids", "source_ids")
    scope_ids = {k: set((context.get("allowed") or {}).get(k) or []) for k in keys}
    entity_ids = {k: set((context.get("entity_all_ids") or {}).get(k) or scope_ids[k]) for k in keys}
    numeric_values = collect_numbers({k: v for k, v in context.items() if k not in ("allowed", "entity_all_ids")})

    rule = build_rule_based_explanation(context)
    rule_cites = _collect_citations(rule)
    rule_result = {
        "generation_mode": "RULE_BASED_GROUNDED", "explanation": rule, "citations": rule_cites,
        "grounding": validate_grounding({**rule, "citations": rule_cites}, scope_ids, entity_ids, context, numeric_values),
    }
    if llm is None:
        return rule_result
    try:
        raw = await llm.generate_claim_evolution_explanation(build_llm_context(context))
        exp = raw.model_dump() if hasattr(raw, "model_dump") else dict(raw)
        grounding = validate_grounding(exp, scope_ids, entity_ids, context, numeric_values)
        if not grounding["valid"]:
            failed = [c["name"] for c in grounding["checks"] if not c["passed"]]
            rule_result["generation_mode"] = "RULE_BASED_FALLBACK"
            rule_result["fallback_reason"] = f"LLM claim-evolution explanation failed grounding validation ({', '.join(failed)}); deterministic grounded explanation returned."
            rule_result["rejected_citations"] = grounding["unknown_ids"] + grounding["out_of_scope_ids"]
            rule_result["rejected_numbers"] = grounding["ungrounded_numbers"]
            rule_result["rejected_statuses"] = grounding["invalid_statuses"]
            return rule_result
        return {"generation_mode": "AI_GENERATED", "explanation": {k: exp.get(k) for k in SECTIONS}, "citations": exp.get("citations") or rule_cites, "grounding": grounding}
    except Exception:
        rule_result["generation_mode"] = "RULE_BASED_FALLBACK"
        rule_result["fallback_reason"] = "LLM call failed; the deterministic grounded explanation was returned instead."
        return rule_result
