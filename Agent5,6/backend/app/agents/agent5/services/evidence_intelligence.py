"""Phase 13B — Evidence-to-Risk Intelligence (Agent 5).

Deterministic evidence provenance, risk claim verification, evidence quality,
evidence gap detection and assessment audit trails. Read-only over the existing
Agent 5 data (corporate events / evidence / assessment snapshots / Phase 13A
snapshot contexts). It never changes the scoring formula, the evidence four-state
definitions, the evidence-confidence formula or the frozen API contract.

Evidence state basis:
- RECORDED_CONTEXT      — the snapshot has a Phase 13A context (per-evidence status recorded at assessment time)
- CURRENT_RECORDED_STATE — legacy snapshot without context: event presence reconstructed from created_at (INFERRED);
                          evidence statuses are the CURRENT recorded rows, explicitly labelled as such.
                          The historical status at assessment time is NOT inferred.
"""
from __future__ import annotations

import hashlib
import re
from datetime import datetime, timezone
from urllib.parse import urlparse

from sqlalchemy.orm import Session

from app.agents.agent5.models.corporate_entities import AssessmentContextSnapshot, AssessmentSnapshot, CorporateRiskEvent, Evidence
from app.models.monitoring_entities import MonitorTarget
from app.agents.agent5.services import change_intelligence as ci
from app.agents.agent5.services.change_service import RiskChangeService, _snapshot_dict
from app.agents.agent5.services.dimensions import DIMENSION_KEYS, dimension_name

EVIDENCE_INTELLIGENCE_VERSION = "1.0"
HIGH_RISK_DIMENSIONS = ("financial_risk", "legal_regulatory_risk", "cyber_network_risk")
SUPPORTING_STATUSES = ("verified", "partially_supported")
EVIDENCE_STATUSES = ("verified", "partially_supported", "pending", "contradicted")
SYSTEM_TEMPORAL_WINDOW_DAYS = 365

CLAIM_DEFINITIONS: dict[str, tuple[str, str]] = {
    "lawsuit": ("litigation", "is involved in litigation / a lawsuit"),
    "regulatory_investigation": ("regulatory_investigation", "is subject to a regulatory investigation"),
    "regulatory_fine": ("regulatory_penalty", "faces a regulatory fine or penalty"),
    "financial_distress": ("financial_distress", "shows signs of financial distress"),
    "default_notice": ("payment_default", "has received a default notice"),
    "credit_downgrade": ("credit_downgrade", "has been subject to a credit rating downgrade"),
    "liquidity_crisis": ("liquidity_crisis", "faces a liquidity crisis"),
    "sanctions_listing": ("sanctions", "is subject to a sanctions listing"),
    "negative_media": ("negative_media", "is the subject of negative media coverage"),
    "executive_misconduct": ("executive_misconduct", "has an executive misconduct allegation"),
    "product_recall": ("product_recall", "has a product recall"),
    "operational_disruption": ("operational_disruption", "has an operational disruption"),
    "supply_chain_failure": ("supply_chain_failure", "has a supply-chain failure"),
    "key_person_departure": ("key_person_departure", "has a key person departure"),
    "fraudulent_transaction": ("fraud_allegation", "is alleged to be involved in fraudulent transactions"),
    "money_laundering_flag": ("money_laundering", "has a money-laundering flag"),
    "counterparty_default": ("counterparty_default", "has a counterparty default"),
    "data_breach": ("data_breach", "has experienced a data breach"),
    "ransomware_attack": ("ransomware_attack", "has experienced a ransomware attack"),
    "network_intrusion": ("network_intrusion", "has experienced a network intrusion / cyberattack"),
}
DEFAULT_CLAIM = ("other_risk_event", "is associated with a reported risk event")

CLAIM_STATUS_LABELS = {
    "SUPPORTED": "Supported",
    "PARTIALLY_SUPPORTED": "Partially Supported",
    "PENDING_VERIFICATION": "Pending Verification",
    "CONTRADICTED": "Contradicted",
    "INSUFFICIENT_EVIDENCE": "Insufficient Evidence",
}
CLAIM_METHOD = "DETERMINISTIC_CLAIM_RULES_V1 (R0-R6; no LLM, no score computation)"

ROLE_BY_STATUS = {
    "verified": "SUPPORTING",
    "partially_supported": "SUPPORTING",
    "contradicted": "CONTRADICTING",
    "pending": "PENDING",
}

SEVERITY_NOTE = (
    "Descriptive attention priority produced by system gap rules (DESCRIPTIVE_HIGH / DESCRIPTIVE_MEDIUM / DESCRIPTIVE_LOW). "
    "It is NOT a risk level — risk-level thresholds remain PENDING_APPROVAL."
)
TEMPORAL_RULE_NOTE = (
    f"SYSTEM_ANALYSIS_RULE: evidence published more than {SYSTEM_TEMPORAL_WINDOW_DAYS} days before the reference time "
    "(assessment snapshot time) is flagged OLDER_THAN_WINDOW_SYSTEM_RULE. This is a system analysis rule mirroring the "
    "freshness horizon used by the evidence-confidence formula; it is not an approved evidence-staleness standard."
)


# --- stable identifiers / small helpers -----------------------------------------
def _h(*parts) -> str:
    return hashlib.sha1("|".join(str(p) for p in parts).encode("utf-8")).hexdigest()


def claim_id_for(entity_id: str, event_id: str, claim_type: str) -> str:
    return "claim-" + _h(entity_id, event_id, claim_type)[:12]


def source_id_for(key: str) -> str:
    return "src-" + _h(key)[:10]


def driver_id_for(entity_id: str, snapshot_id: str, dimension_id: str) -> str:
    return "drv-" + _h(entity_id, snapshot_id, dimension_id)[:10]


def gap_id_for(entity_id: str, snapshot_id: str, gap_type: str, key: str) -> str:
    return "gap-" + _h(entity_id, snapshot_id, gap_type, key)[:10]


def parse_verification_notes(notes: str | None) -> dict:
    """Extract the recorded provenance metadata from verification_notes (never invents values)."""
    out: dict = {"source": None, "independent_sources": None, "reprint": None, "cluster": None, "raw": notes}
    if not notes:
        return out
    m = re.search(r"source=([^;]+)", notes)
    if m and m.group(1).strip():
        out["source"] = m.group(1).strip()
    m = re.search(r"independent_sources=([^;]*)", notes)
    if m:
        vals = [s.strip() for s in m.group(1).split(",") if s.strip()]
        out["independent_sources"] = vals
    m = re.search(r"reprint=(True|False)", notes, re.IGNORECASE)
    if m:
        out["reprint"] = m.group(1).lower() == "true"
    m = re.search(r"cluster=([^;]+)", notes)
    if m and m.group(1).strip():
        out["cluster"] = m.group(1).strip()
    return out


def classify_source_type(name: str | None, url: str | None, data_nature: str) -> tuple[str, str]:
    """Heuristic source type derived from URL host / data nature. Not an approved taxonomy."""
    if data_nature == "HYPOTHETICAL":
        return "HYPOTHETICAL_SCENARIO_SOURCE", "derived from entity data nature (HYPOTHETICAL)"
    if data_nature == "MOCK":
        return "MOCK_SOURCE", "derived from entity data nature (MOCK)"
    host = ""
    if url:
        try:
            host = (urlparse(url).netloc or "").lower()
        except ValueError:
            host = ""
    rules = [
        ("prnewswire.com", "PRESS_RELEASE_WIRE"),
        ("cnbc.com", "NEWS_OUTLET"),
        ("marketwatch.com", "NEWS_OUTLET"),
        ("dowjones.io", "NEWS_OUTLET"),
    ]
    for suffix, label in rules:
        if host.endswith(suffix) or suffix in host:
            return label, f"derived from URL host ({host}) — heuristic, not an approved taxonomy"
    if host:
        return "WEB_SOURCE_UNCLASSIFIED", f"derived from URL host ({host}) — heuristic, not an approved taxonomy"
    return "UNKNOWN", "no URL host available to classify the source"


def _event_claim_type(event_type: str | None) -> tuple[str, str]:
    return CLAIM_DEFINITIONS.get(event_type or "", DEFAULT_CLAIM)


def evidence_role(status: str | None) -> str:
    return ROLE_BY_STATUS.get(status or "", "UNKNOWN")


class EvidenceIntelligenceService:
    def __init__(self, db: Session):
        self.db = db
        self._change = RiskChangeService(db)

    # --- basic lookups ------------------------------------------------------------
    def label(self, entity_id: str) -> str:
        target = self.db.query(MonitorTarget).filter(MonitorTarget.entity_id == entity_id).first()
        return target.company_name if target else entity_id

    def snapshots(self, entity_id: str) -> list[AssessmentSnapshot]:
        return (
            self.db.query(AssessmentSnapshot)
            .filter(AssessmentSnapshot.entity_id == entity_id)
            .order_by(AssessmentSnapshot.id)
            .all()
        )

    def _snapshot(self, entity_id: str, assessment_id: str | None) -> AssessmentSnapshot:
        rows = self.snapshots(entity_id)
        if not rows:
            raise LookupError(f"no assessment snapshot recorded for entity: {entity_id}")
        if assessment_id:
            for r in rows:
                if r.snapshot_id == assessment_id:
                    return r
            raise ValueError(f"assessment snapshot not found for this entity: {assessment_id}")
        return rows[-1]

    def _context_ids(self, entity_id: str) -> set[str]:
        rows = (
            self.db.query(AssessmentContextSnapshot.snapshot_id)
            .filter(AssessmentContextSnapshot.entity_id == entity_id)
            .all()
        )
        return {r[0] for r in rows}

    # --- scope: events + evidence for one assessment snapshot --------------------------
    def _evidence_view(self, item: dict, event: dict | None, *, entity_id: str, data_nature: str, basis: str) -> dict:
        notes = item.get("verification_notes")
        parsed = parse_verification_notes(notes)
        url = item.get("source_url")
        name = parsed["source"] or (ci.source_label(None, url) if url else None)
        reliability = ci.num(item.get("source_reliability"))
        status = item.get("verification_status") if basis in ("RECORDED_CONTEXT", "CURRENT_RECORDED_STATE") else None
        source_key = url or name
        source_type, source_type_basis = classify_source_type(name, url, data_nature)
        return {
            "evidence_id": item.get("evidence_id"),
            "event_id": item.get("event_id"),
            "event_type": (event or {}).get("event_type"),
            "dimension_id": (event or {}).get("dimension_id"),
            "verification_status": status,
            "role": evidence_role(status),
            "status_basis": basis,
            "source_name": name,
            "source_url": url,
            "source_id": source_id_for(source_key) if source_key else None,
            "source_type": source_type,
            "source_type_basis": source_type_basis,
            "source_reliability": reliability,
            "source_reliability_display": reliability if reliability is not None else "Unknown",
            "source_reliability_basis": "recorded evidence.source_reliability (source reliability map at ingestion)" if reliability is not None else "not recorded",
            "independent_sources": parsed["independent_sources"],
            "independent_sources_known": parsed["independent_sources"] is not None,
            "is_reprint": parsed["reprint"],
            "contradiction_group_id": item.get("contradiction_group_id"),
            "published_at": ci.iso(item.get("published_at")),
            "collected_at": ci.iso(item.get("created_at")),
            "verified_at": ci.iso(item.get("verified_at")),
            "verification_notes": notes,
            "claim_id": None,
        }

    def _scope(self, snapshot: AssessmentSnapshot) -> dict:
        bundle = self._change._bundle(snapshot)
        recorded = bundle["evidence"]["status_basis"] == "RECORDED_CONTEXT"
        data_nature = ci.classify_data_nature(snapshot.entity_id)
        events = [dict(e) for e in bundle["events"]["items"]]
        events_by_id = {e["event_id"]: e for e in events}
        presence = {p["evidence_id"]: p for p in (bundle["evidence"].get("presence") or [])}
        if recorded:
            items = []
            for raw in bundle["evidence"]["items"]:
                it = dict(raw)
                p = presence.get(it.get("evidence_id"), {})
                it["created_at"] = it.get("created_at") or p.get("created_at")
                items.append(it)
            basis = "RECORDED_CONTEXT"
        else:
            items = [dict(p) for p in (bundle["evidence"].get("presence") or [])]
            basis = "CURRENT_RECORDED_STATE"
        evidence = [self._evidence_view(it, events_by_id.get(it.get("event_id") or ""), entity_id=snapshot.entity_id, data_nature=data_nature, basis=basis) for it in items]
        return {
            "snapshot": ci.snapshot_meta(_snapshot_dict(snapshot)),
            "entity_id": snapshot.entity_id,
            "data_nature": data_nature,
            "context_status": "RECORDED_CONTEXT" if recorded else "LEGACY_CONTEXT_UNAVAILABLE",
            "evidence_state_basis": basis,
            "events_basis": bundle["events"]["basis"],
            "events": events,
            "evidence": evidence,
        }

    def _claim_ids_by_event(self, scope: dict) -> dict[str, str]:
        out = {}
        for e in scope["events"]:
            ctype, _ = _event_claim_type(e.get("event_type"))
            out[e["event_id"]] = claim_id_for(scope["entity_id"], e["event_id"], ctype)
        return out

    # --- Claim Verification (Stage 3) ------------------------------------------------
    def _verify_claim(self, event: dict, evs: list[dict], scope: dict, entity_label: str) -> dict:
        entity_id = scope["entity_id"]
        claim_type, phrase = _event_claim_type(event.get("event_type"))
        cid = claim_id_for(entity_id, event["event_id"], claim_type)
        supporting = [e for e in evs if evidence_role(e["verification_status"]) == "SUPPORTING"]
        contradicting = [e for e in evs if evidence_role(e["verification_status"]) == "CONTRADICTING"]
        pending = [e for e in evs if evidence_role(e["verification_status"]) == "PENDING"]
        verified = [e for e in supporting if e["verification_status"] == "verified"]
        partially = [e for e in supporting if e["verification_status"] == "partially_supported"]

        def _srcs(items: list[dict]) -> tuple[set[str], dict[str, str], bool]:
            keys: set[str] = set()
            display: dict[str, str] = {}
            unknown = False
            for it in items:
                srcs = it.get("independent_sources")
                if srcs:
                    for s in srcs:
                        s = (s or "").strip()
                        if s:
                            keys.add(s.lower())
                            display.setdefault(s.lower(), s)
                else:
                    unknown = True
            return keys, display, unknown

        verified_sources, verified_display, verified_unknown = _srcs(verified)
        supporting_sources, supporting_display, supporting_unknown = _srcs(supporting)

        rules: list[str] = []
        limitations: list[str] = [
            "Claim status is derived from the recorded evidence verification statuses (frozen four-state definitions); it does not replace or modify them.",
            "Source independence is read from the recorded verification_notes (independent_sources=...). When that metadata is absent, independence is UNKNOWN — it is never guessed.",
            "partially_supported evidence is never treated as verified; the absence of contradicting evidence alone never makes a claim Supported.",
        ]
        if scope["evidence_state_basis"] == "CURRENT_RECORDED_STATE":
            limitations.append(
                "LEGACY snapshot: per-evidence status at assessment time was not recorded. Verification uses the CURRENT recorded evidence state (labelled CURRENT_RECORDED_STATE), not a historical status."
            )

        if not evs:
            status = "INSUFFICIENT_EVIDENCE"
            rules.append("R0_NO_EVIDENCE_LINKED")
            explanation = f"Insufficient evidence: no evidence is linked to event {event['event_id']}; the claim cannot be verified."
        elif contradicting:
            status = "CONTRADICTED"
            rules.append("R1_CONTRADICTING_EVIDENCE_PRESENT")
            explanation = (
                f"Contradicted: contradicting evidence present ({', '.join(e['evidence_id'] for e in contradicting)}). "
                f"Supporting evidence: {', '.join(e['evidence_id'] for e in supporting) or 'none'}."
            )
            if supporting:
                rules.append("R1B_BOTH_SUPPORT_AND_CONTRADICTION")
        elif not supporting:
            status = "PENDING_VERIFICATION"
            rules.append("R2_EVIDENCE_NOT_YET_VERIFIED")
            explanation = (
                f"Pending verification: evidence exists but is pending only ({', '.join(e['evidence_id'] for e in pending)}); "
                "no supportive evidence yet, so the claim is not treated as supported."
            )
        elif verified and not verified_unknown and len(verified_sources) >= 2:
            status = "SUPPORTED"
            rules.extend(["R3_VERIFIED_EVIDENCE_PRESENT", "R4_INDEPENDENT_CORROBORATION_CONFIRMED"])
            explanation = (
                f"Supported: {len(verified)} verified evidence item(s) with {len(verified_sources)} distinct independent source(s) "
                f"({', '.join(sorted(verified_display.values()))}); no contradicting evidence."
            )
        elif verified:
            status = "PARTIALLY_SUPPORTED"
            if verified_unknown:
                rules.extend(["R3_VERIFIED_EVIDENCE_PRESENT", "R5_VERIFIED_BUT_INDEPENDENCE_UNKNOWN"])
                explanation = (
                    f"Partially supported: verified evidence exists ({', '.join(e['evidence_id'] for e in verified)}) but source independence "
                    "cannot be confirmed from the recorded metadata, so the claim is not elevated to Supported."
                )
            else:
                rules.extend(["R3_VERIFIED_EVIDENCE_PRESENT", "R5_VERIFIED_BUT_SINGLE_INDEPENDENT_SOURCE"])
                explanation = (
                    f"Partially supported: verified evidence exists ({', '.join(e['evidence_id'] for e in verified)}) but only "
                    f"{len(verified_sources)} distinct independent source(s) are recorded ({', '.join(sorted(verified_display.values())) or 'none'}); "
                    "independent corroboration by at least two distinct sources is not confirmed."
                )
        else:
            status = "PARTIALLY_SUPPORTED"
            rules.append("R6_PARTIALLY_SUPPORTED_EVIDENCE_ONLY")
            explanation = (
                f"Partially supported: supporting evidence is only partially_supported ({', '.join(e['evidence_id'] for e in partially)}) — "
                "partially_supported is not treated as verified."
            )

        # claim-level independence summary
        if not supporting:
            independence_status = "NOT_APPLICABLE"
        elif status == "SUPPORTED":
            independence_status = "CONFIRMED_MULTIPLE_INDEPENDENT_SOURCES"
        elif supporting_sources and not supporting_unknown and len(supporting_sources) == 1:
            independence_status = "SINGLE_SOURCE"
        else:
            independence_status = "UNKNOWN_OR_UNCONFIRMED"

        times = [ci.as_utc(event.get("event_time"))] + [ci.as_utc(e.get("published_at")) for e in evs]
        times = [t for t in times if t is not None]
        updates = [ci.as_utc(e.get("collected_at")) or ci.as_utc(e.get("published_at")) for e in evs] + [ci.as_utc(scope["snapshot"].get("created_at"))]
        updates = [t for t in updates if t is not None]
        desc = (event.get("description") or "").strip()
        claim_text = f"{entity_label} {phrase}" + (f" — reported as: \"{desc}\"." if desc else ".")

        return {
            "claim_id": cid,
            "entity_id": entity_id,
            "assessment_id": scope["snapshot"]["snapshot_id"],
            "claim_text": claim_text,
            "claim_type": claim_type,
            "related_dimension": event.get("dimension_id"),
            "related_event_ids": [event["event_id"]],
            "related_event": {
                "event_id": event["event_id"], "event_type": event.get("event_type"),
                "event_time": ci.iso(event.get("event_time")), "description": event.get("description"),
            },
            "supporting_evidence_ids": [e["evidence_id"] for e in supporting],
            "contradicting_evidence_ids": [e["evidence_id"] for e in contradicting],
            "pending_evidence_ids": [e["evidence_id"] for e in pending],
            "evidence_breakdown": [
                {
                    "evidence_id": e["evidence_id"], "role": evidence_role(e["verification_status"]),
                    "verification_status": e["verification_status"], "source_name": e["source_name"],
                    "independent_sources": e["independent_sources"], "is_reprint": e["is_reprint"],
                }
                for e in evs
            ],
            "verification_status": status,
            "verification_status_label": CLAIM_STATUS_LABELS[status],
            "verification_explanation": explanation,
            "verification_method": CLAIM_METHOD,
            "rules_applied": rules,
            "independence": {
                "status": independence_status,
                "verified_sources": sorted(verified_display.values()),
                "supporting_sources": sorted(supporting_display.values()),
                "verified_evidence_independence_unknown": verified_unknown,
                "supporting_evidence_independence_unknown": supporting_unknown,
                "basis": "parsed from evidence.verification_notes independent_sources=...; unknown when absent",
            },
            "first_observed_time": ci.iso(min(times)) if times else None,
            "last_updated_time": ci.iso(max(updates)) if updates else None,
            "attribution_tier": "INFERRED",
            "claim_generation": "DETERMINISTIC_TEMPLATE from event_type + event description (no LLM)",
            "limitations": limitations,
            "evidence_state_basis": scope["evidence_state_basis"],
            "context_status": scope["context_status"],
            "data_nature": scope["data_nature"],
        }

    def build_claims(self, scope: dict) -> list[dict]:
        entity_label = self.label(scope["entity_id"])
        claims = []
        for e in scope["events"]:
            evs = [ev for ev in scope["evidence"] if ev["event_id"] == e["event_id"]]
            claims.append(self._verify_claim(e, evs, scope, entity_label))
        order = {k: i for i, k in enumerate(DIMENSION_KEYS)}
        claims.sort(key=lambda c: (order.get(c.get("related_dimension") or "", 99), c["related_event"]["event_time"] or "", c["claim_id"]))
        by_event = {c["related_event_ids"][0]: c["claim_id"] for c in claims}
        for ev in scope["evidence"]:
            ev["claim_id"] = by_event.get(ev["event_id"])
        return claims

    # --- public claim endpoints data ---------------------------------------------------
    def claims(self, entity_id: str, assessment_id: str | None = None) -> dict:
        snapshot = self._snapshot(entity_id, assessment_id)
        scope = self._scope(snapshot)
        claims = self.build_claims(scope)
        return {
            "entity_id": entity_id,
            "label": self.label(entity_id),
            "data_nature": scope["data_nature"],
            "assessment": scope["snapshot"],
            "context_status": scope["context_status"],
            "evidence_state_basis": scope["evidence_state_basis"],
            "events_basis": scope["events_basis"],
            "claims": claims,
            "summary": {
                "total": len(claims),
                "by_status": {s: sum(1 for c in claims if c["verification_status"] == s) for s in CLAIM_STATUS_LABELS},
            },
            "methodology": {
                "method": CLAIM_METHOD,
                "status_definitions": {
                    "SUPPORTED": ">=1 verified evidence and >=2 distinct independent sources confirmed by recorded metadata; no contradicting evidence.",
                    "PARTIALLY_SUPPORTED": "supporting evidence exists but it is only partially_supported, or verified evidence without confirmed independent corroboration; no contradicting evidence.",
                    "PENDING_VERIFICATION": "evidence exists but is pending only; no supportive evidence yet.",
                    "CONTRADICTED": "contradicting (contradicted) evidence is present.",
                    "INSUFFICIENT_EVIDENCE": "no evidence is linked to the event.",
                },
                "notes": [
                    "Claim verification statuses are business states for claims; they do not replace the frozen evidence four-state definitions.",
                    "A claim is generated per corporate event from the event type and description (deterministic template); every claim maps back to a real event.",
                ],
            },
        }

    def claim_detail(self, entity_id: str, claim_id: str, assessment_id: str | None = None) -> dict:
        data = self.claims(entity_id, assessment_id)
        claim = next((c for c in data["claims"] if c["claim_id"] == claim_id), None)
        if claim is None:
            raise LookupError(f"claim not found: {claim_id}")
        evidence_by_id = {}
        snapshot = self._snapshot(entity_id, assessment_id)
        scope = self._scope(snapshot)
        for ev in scope["evidence"]:
            evidence_by_id[ev["evidence_id"]] = ev
        related_ids = claim["supporting_evidence_ids"] + claim["contradicting_evidence_ids"] + claim["pending_evidence_ids"]
        claim["evidence"] = [evidence_by_id[i] for i in related_ids if i in evidence_by_id]
        source_details = []
        seen_sources: set[str] = set()
        for e in claim["evidence"]:
            sid = e.get("source_id")
            if sid and sid not in seen_sources:
                seen_sources.add(sid)
                source_details.append({"source_id": sid, "source_name": e.get("source_name"), "source_url": e.get("source_url"), "source_type": e.get("source_type")})
        claim["sources"] = sorted(seen_sources)
        claim["source_details"] = source_details
        claim["entity_id"] = entity_id
        claim["assessment"] = data["assessment"]
        claim["context_status"] = data["context_status"]
        claim["evidence_state_basis"] = data["evidence_state_basis"]
        return claim

    # --- Evidence Provenance Graph (Stage 2) --------------------------------------------
    def _qualify_source(self, ev: dict) -> tuple[str, str]:
        """Return (traceability_status, independence_status) for an evidence view."""
        has_url = bool(ev.get("source_url"))
        has_name = bool(ev.get("source_name"))
        has_pub = bool(ev.get("published_at"))
        if has_url and has_name and has_pub:
            trace = "FULLY_TRACEABLE"
        elif has_url or has_name:
            trace = "PARTIALLY_TRACEABLE"
        else:
            trace = "NOT_TRACEABLE"
        srcs = ev.get("independent_sources")
        if ev.get("is_reprint") is True:
            indep = "REPRINT_DETECTED"
        elif srcs is None:
            indep = "UNKNOWN"
        elif len(srcs) >= 2:
            indep = "MULTIPLE_INDEPENDENT_SOURCES"
        elif len(srcs) == 1:
            indep = "SINGLE_SOURCE"
        else:
            indep = "UNKNOWN"
        return trace, indep

    def build_graph(self, entity_id: str, assessment_id: str | None = None, dimension: str | None = None,
                    evidence_status: str | None = None, claim_id: str | None = None) -> dict:
        if dimension and dimension not in DIMENSION_KEYS:
            raise ValueError(f"unknown dimension: {dimension}")
        if evidence_status and evidence_status not in EVIDENCE_STATUSES:
            raise ValueError(f"unknown evidence_status: {evidence_status}")
        snapshot = self._snapshot(entity_id, assessment_id)
        scope = self._scope(snapshot)
        claims = self.build_claims(scope)
        claim_by_id = {c["claim_id"]: c for c in claims}
        claim_by_event = {c["related_event_ids"][0]: c for c in claims}
        if claim_id and claim_id not in claim_by_id:
            raise ValueError(f"claim not found in this assessment: {claim_id}")
        meta = scope["snapshot"]
        entity_label = self.label(entity_id)
        data_nature = scope["data_nature"]
        snap_id = meta["snapshot_id"]
        entity_node_id = f"assessment:{snap_id}"
        node_ids: set[str] = set()
        nodes: list[dict] = []
        edges: list[dict] = []

        def add_node(node: dict) -> None:
            if node["id"] in node_ids:
                return
            node_ids.add(node["id"])
            nodes.append(node)

        def add_edge(edge: dict) -> None:
            edges.append(edge)

        # assessment
        add_node({
            "id": entity_node_id, "kind": "assessment", "data_id": snap_id,
            "label": entity_label, "sub": "Assessment",
            "data": {
                "snapshot_id": snap_id, "entity_id": entity_id, "entity_label": entity_label,
                "risk_score": meta.get("risk_score"), "risk_level": meta.get("risk_level"),
                "assessment_time": meta.get("created_at"), "model_version": meta.get("model_version"),
                "context_status": scope["context_status"], "evidence_state_basis": scope["evidence_state_basis"],
                "completeness_status": meta.get("completeness_status"), "missing_dimensions": meta.get("missing_dimensions"),
                "data_nature": data_nature,
            },
        })

        # dimensions
        s_scores = ci.snapshot_scores(_snapshot_dict(snapshot))
        s_weights = ci.snapshot_weights(_snapshot_dict(snapshot))
        eff, _total, _avail = ci.distribution(s_scores, s_weights)
        events_by_dim: dict[str, list[dict]] = {}
        for e in scope["events"]:
            events_by_dim.setdefault(e.get("dimension_id") or "", []).append(e)
        for k in DIMENSION_KEYS:
            score = s_scores.get(k)
            ew = eff.get(k)
            wc = (ew * score) if (score is not None and ew is not None) else None
            dim_node_id = f"dimension:{k}"
            dim_events = events_by_dim.get(k, [])
            dim_claim_ids = [claim_by_event[e["event_id"]]["claim_id"] for e in dim_events if e["event_id"] in claim_by_event]
            add_node({
                "id": dim_node_id, "kind": "dimension", "data_id": k, "label": dimension_name(k), "sub": "Risk Dimension",
                "data": {
                    "dimension_id": k, "dimension_score": score, "effective_weight": ci.rnd(ew, 6),
                    "weighted_contribution": ci.rnd(wc, 4), "weightage": ci.rnd(s_weights.get(k, 0.0), 6),
                    "availability": "available" if score is not None else "unavailable",
                    "high_risk_dimension": k in HIGH_RISK_DIMENSIONS,
                    "event_ids": [e["event_id"] for e in dim_events], "claim_ids": dim_claim_ids,
                },
            })
            add_edge({
                "id": f"e:{entity_node_id}->{dim_node_id}", "source": entity_node_id, "target": dim_node_id,
                "relation": "ASSESSES_DIMENSION", "label": (f"score {score}" if score is not None else "no data"),
                "data": {
                    "relation": "ASSESSES_DIMENSION", "basis": "snapshot dimension_scores_snapshot + weights_snapshot (recorded at assessment)",
                    "tier": "OBSERVED", "dimension_id": k, "dimension_score": score,
                    "effective_weight": ci.rnd(ew, 6), "weighted_contribution": ci.rnd(wc, 4),
                    "availability": "available" if score is not None else "unavailable",
                },
            })
            # driver (dimension has a score OR events exist in the dimension)
            if score is not None or dim_events:
                did = driver_id_for(entity_id, snap_id, k)
                driver_node_id = f"driver:{did}"
                if wc is None:
                    impact_direction = "NO_SCORE_AVAILABLE"
                elif wc > 0:
                    impact_direction = "CONTRIBUTES_TO_RISK"
                else:
                    impact_direction = "NO_CONTRIBUTION"
                add_node({
                    "id": driver_node_id, "kind": "driver", "data_id": did,
                    "label": f"{dimension_name(k)} driver", "sub": "Risk Driver",
                    "data": {
                        "driver_id": did, "driver_type": "DIMENSION_RISK_DRIVER", "attribution_tier": "OBSERVED",
                        "evidence_tier": "HYPOTHETICAL" if data_nature == "HYPOTHETICAL" else "OBSERVED",
                        "related_dimension": k, "impact_direction": impact_direction,
                        "impact_value": ci.rnd(wc, 4), "weighted_contribution": ci.rnd(wc, 4),
                        "event_ids": [e["event_id"] for e in dim_events], "claim_ids": dim_claim_ids,
                        "basis": "dimension-level risk driver derived from the recorded assessment contribution; event attribution is rule-based (INFERRED)",
                    },
                })
                add_edge({
                    "id": f"e:{dim_node_id}->{driver_node_id}", "source": dim_node_id, "target": driver_node_id,
                    "relation": "HAS_RISK_DRIVER", "label": "driver",
                    "data": {"relation": "HAS_RISK_DRIVER", "basis": "dimension contribution recorded in the snapshot", "tier": "OBSERVED", "dimension_id": k},
                })
                for e in dim_events:
                    claim = claim_by_event.get(e["event_id"])
                    ev_node_id = f"event:{e['event_id']}"
                    add_node({
                        "id": ev_node_id, "kind": "event", "data_id": e["event_id"],
                        "label": str(e.get("event_type") or "event").replace("_", " "), "sub": e["event_id"],
                        "data": {
                            "event_id": e["event_id"], "event_type": e.get("event_type"),
                            "title": e.get("description"), "event_time": e.get("event_time"),
                            "dimension_id": e.get("dimension_id"), "event_cluster_id": e.get("event_cluster_id"),
                            "event_status": claim["verification_status"] if claim else "UNCLASSIFIED",
                            "claim_id": claim["claim_id"] if claim else None,
                            "presence_basis": scope["events_basis"],
                        },
                    })
                    add_edge({
                        "id": f"e:{driver_node_id}->{ev_node_id}", "source": driver_node_id, "target": ev_node_id,
                        "relation": "ATTRIBUTED_EVENT", "label": "event",
                        "data": {
                            "relation": "ATTRIBUTED_EVENT",
                            "basis": "event.dimension_id = dimension (event-type taxonomy classification); event present in the assessment scope",
                            "tier": "INFERRED", "dimension_id": k, "event_id": e["event_id"],
                        },
                    })

        # evidence + sources (attached to events present in scope)
        scope_events = {e["event_id"] for e in scope["events"]}
        sources: dict[str, dict] = {}
        for ev in scope["evidence"]:
            if ev["event_id"] not in scope_events:
                continue
            eid = ev["evidence_id"]
            ev_node_id = f"evidence:{eid}"
            trace_status, indep_status = self._qualify_source(ev)
            add_node({
                "id": ev_node_id, "kind": "evidence", "data_id": eid, "label": eid, "sub": ev.get("source_name") or "unknown source",
                "data": {
                    **ev,
                    "traceability_status": trace_status, "independence_status": indep_status,
                },
            })
            role = ev.get("role") or "UNKNOWN"
            if role == "CONTRADICTING":
                relation, label = "CONTRADICTED_BY", "contradicts"
            elif role == "PENDING":
                relation, label = "PENDING_EVIDENCE", "pending"
            elif role == "SUPPORTING":
                relation, label = "SUPPORTED_BY", "supports"
            else:
                relation, label = "EVIDENCE_STATUS_UNKNOWN", "evidence"
            add_edge({
                "id": f"e:event:{ev['event_id']}->{ev_node_id}", "source": f"event:{ev['event_id']}", "target": ev_node_id,
                "relation": relation, "label": label,
                "data": {
                    "relation": relation, "basis": "evidence.event_id = event.event_id (stable ID)",
                    "evidence_status": ev.get("verification_status"), "tier": "OBSERVED",
                    "evidence_id": eid, "event_id": ev["event_id"], "dimension_id": ev.get("dimension_id"),
                },
            })
            if ev.get("source_id"):
                sid = ev["source_id"]
                src_node_id = f"source:{sid}"
                if sid not in sources:
                    sources[sid] = {
                        "source_id": sid, "source_name": ev.get("source_name"), "source_url": ev.get("source_url"),
                        "source_type": ev.get("source_type"), "source_type_basis": ev.get("source_type_basis"),
                        "publication_time": ev.get("published_at"), "evidence_ids": [],
                        "traceability_status": trace_status,
                    }
                sources[sid]["evidence_ids"].append(eid)
                if ev.get("published_at") and (sources[sid]["publication_time"] is None or ev["published_at"] < sources[sid]["publication_time"]):
                    sources[sid]["publication_time"] = ev["published_at"]
                add_node({
                    "id": src_node_id, "kind": "source", "data_id": sid,
                    "label": sources[sid]["source_name"] or sources[sid]["source_type"] or "source", "sub": sources[sid]["source_type"],
                    "data": {**sources[sid], "evidence_ids": list(sources[sid]["evidence_ids"]), "data_nature": data_nature},
                })
                add_edge({
                    "id": f"e:{ev_node_id}->{src_node_id}", "source": ev_node_id, "target": src_node_id,
                    "relation": "FROM_SOURCE", "label": "source",
                    "data": {
                        "relation": "FROM_SOURCE",
                        "basis": "evidence.source_url" if ev.get("source_url") else "evidence.verification_notes source= (no URL recorded)",
                        "tier": "OBSERVED", "source_url": ev.get("source_url"), "source_id": sid, "evidence_id": eid,
                    },
                })

        # ---- apply filters (dimension / claim / evidence_status) ---------------------------
        applied = {"dimension": dimension, "evidence_status": evidence_status, "claim_id": claim_id}
        keep: set[str] | None = None
        if claim_id:
            claim = claim_by_id[claim_id]
            dim = claim.get("related_dimension")
            claim_events = set(claim["related_event_ids"])
            claim_evidence = set(claim["supporting_evidence_ids"] + claim["contradicting_evidence_ids"] + claim["pending_evidence_ids"])
            keep = {entity_node_id} | {f"event:{e}" for e in claim_events} | {f"evidence:{e}" for e in claim_evidence}
            if dim:
                keep.add(f"dimension:{dim}")
                did = driver_id_for(entity_id, snap_id, dim)
                if f"driver:{did}" in node_ids:
                    keep.add(f"driver:{did}")
            for ev in scope["evidence"]:
                if ev["evidence_id"] in claim_evidence and ev.get("source_id"):
                    keep.add(f"source:{ev['source_id']}")
        if dimension:
            dim_keep = {entity_node_id, f"dimension:{dimension}"}
            for n in nodes:
                if n["id"] in dim_keep:
                    continue
                if n["kind"] == "driver" and n["data"].get("related_dimension") == dimension:
                    dim_keep.add(n["id"])
                elif n["kind"] == "event" and n["data"].get("dimension_id") == dimension:
                    dim_keep.add(n["id"])
            # evidence of those events + their sources
            dim_event_ids = {n["data_id"] for n in nodes if n["kind"] == "event" and n["data"].get("dimension_id") == dimension}
            dim_ev_ids = {ev["evidence_id"] for ev in scope["evidence"] if ev["event_id"] in dim_event_ids}
            for ev in scope["evidence"]:
                if ev["evidence_id"] in dim_ev_ids:
                    dim_keep.add(f"evidence:{ev['evidence_id']}")
                    if ev.get("source_id"):
                        dim_keep.add(f"source:{ev['source_id']}")
            keep = dim_keep if keep is None else (keep & dim_keep)
        if evidence_status:
            matching_ev = {f"evidence:{ev['evidence_id']}" for ev in scope["evidence"] if ev.get("verification_status") == evidence_status}
            if keep is not None:
                matching_ev = matching_ev & keep
            events_with_ev = {
                ed["source"] for ed in edges
                if ed["relation"] in ("SUPPORTED_BY", "CONTRADICTED_BY", "PENDING_EVIDENCE", "EVIDENCE_STATUS_UNKNOWN")
                and ed["target"] in matching_ev
            }
            sources_kept = {ed["target"] for ed in edges if ed["relation"] == "FROM_SOURCE" and ed["source"] in matching_ev}
            if keep is not None:
                events_with_ev = events_with_ev & keep
                sources_kept = sources_kept & keep
            non_leaf = {n["id"] for n in nodes if n["kind"] in ("assessment", "dimension", "driver")}
            keep = ((keep & non_leaf) if keep is not None else non_leaf) | events_with_ev | matching_ev | sources_kept

        if keep is not None:
            nodes = [n for n in nodes if n["id"] in keep]
            kept_ids = {n["id"] for n in nodes}
            edges = [e for e in edges if e["source"] in kept_ids and e["target"] in kept_ids]
        else:
            kept_ids = node_ids

        counts: dict[str, int] = {}
        for n in nodes:
            counts[n["kind"]] = counts.get(n["kind"], 0) + 1

        return {
            "evidence_intelligence_version": EVIDENCE_INTELLIGENCE_VERSION,
            "entity_id": entity_id,
            "label": entity_label,
            "data_nature": data_nature,
            "assessment": meta,
            "context_status": scope["context_status"],
            "evidence_state_basis": scope["evidence_state_basis"],
            "events_basis": scope["events_basis"],
            "nodes": nodes,
            "edges": edges,
            "claims": [
                {
                    "claim_id": c["claim_id"], "claim_text": c["claim_text"], "claim_type": c["claim_type"],
                    "verification_status": c["verification_status"], "verification_status_label": c["verification_status_label"],
                    "related_dimension": c["related_dimension"], "related_event_ids": c["related_event_ids"],
                    "related_event_id": c["related_event_ids"][0],
                    "supporting_evidence_ids": c["supporting_evidence_ids"],
                    "contradicting_evidence_ids": c["contradicting_evidence_ids"],
                    "pending_evidence_ids": c["pending_evidence_ids"],
                    "supporting_count": len(c["supporting_evidence_ids"]),
                    "contradicting_count": len(c["contradicting_evidence_ids"]),
                    "pending_count": len(c["pending_evidence_ids"]),
                }
                for c in claims
            ],
            "applied_filters": applied,
            "counts": {"nodes": len(nodes), "edges": len(edges), "by_kind": counts},
            "edge_relations": sorted({e["relation"] for e in edges}),
            "limitations": [
                "Every node and edge is built from recorded Agent 5 data (assessment snapshot, snapshot context or evidence rows); no edge is created from title similarity.",
                "Driver -> Event edges are rule-based (event-type taxonomy classification) and marked tier=INFERRED; Assessment -> Dimension, Event -> Evidence and Evidence -> Source edges are recorded relations (tier=OBSERVED).",
                "Source type and source-name parsing are heuristic derivations (labelled with their basis).",
            ] + ([
                "LEGACY snapshot: per-evidence status at assessment time was not recorded; evidence nodes carry the CURRENT recorded evidence status (evidence_state_basis=CURRENT_RECORDED_STATE) and event presence is reconstructed from created_at (events_basis=TIME_WINDOW_RECONSTRUCTED, INFERRED)."
            ] if scope["context_status"] == "LEGACY_CONTEXT_UNAVAILABLE" else []),
        }

    # --- Evidence Quality Intelligence (Stage 4) -------------------------------------------
    def build_quality(self, entity_id: str, assessment_id: str | None = None) -> dict:
        snapshot = self._snapshot(entity_id, assessment_id)
        scope = self._scope(snapshot)
        claims = self.build_claims(scope)
        ref = ci.as_utc(snapshot.created_at) or datetime.now(timezone.utc)
        events_by_id = {e["event_id"]: e for e in scope["events"]}
        claims_by_event = {c["related_event_ids"][0]: c for c in claims}
        claim_by_id = {c["claim_id"]: c for c in claims}

        per_evidence: list[dict] = []
        for ev in scope["evidence"]:
            trace_status, indep_status = self._qualify_source(ev)
            event = events_by_id.get(ev["event_id"] or "", {})
            published = ci.as_utc(ev.get("published_at"))
            collected = ci.as_utc(ev.get("collected_at"))
            event_time = ci.as_utc(event.get("event_time"))
            age_days = (ref - published).days if published else None
            event_age_days = (ref - event_time).days if event_time else None
            flags: list[str] = []
            missing: list[str] = []
            if published is None:
                missing.append("published_at"); flags.append("MISSING_PUBLISHED_AT")
            if collected is None:
                missing.append("collected_at"); flags.append("MISSING_COLLECTED_AT")
            if event_time is None:
                missing.append("event_time"); flags.append("MISSING_EVENT_TIME")
            older = None
            if age_days is not None:
                older = age_days > SYSTEM_TEMPORAL_WINDOW_DAYS
                if older:
                    flags.append("OLDER_THAN_WINDOW_SYSTEM_RULE")
            if published and collected and collected < published:
                flags.append("COLLECTED_BEFORE_PUBLISHED_TIMESTAMP_ANOMALY")
            if published and published > ref:
                flags.append("PUBLISHED_AFTER_REFERENCE_TIME")
            claim = claims_by_event.get(ev["event_id"] or "")
            per_evidence.append({
                "evidence_id": ev["evidence_id"], "event_id": ev["event_id"],
                "dimension_id": ev.get("dimension_id"), "claim_id": ev.get("claim_id"),
                "verification_status": ev["verification_status"], "role": ev["role"],
                "status_basis": ev["status_basis"],
                "traceability": {
                    "has_source_url": bool(ev.get("source_url")), "has_source_name": bool(ev.get("source_name")),
                    "has_published_at": bool(ev.get("published_at")), "has_collected_at": bool(ev.get("collected_at")),
                    "status": trace_status, "source_url": ev.get("source_url"), "source_name": ev.get("source_name"),
                    "basis": "presence of evidence.source_url, parsed source name (verification_notes source= or URL host) and evidence.published_at",
                },
                "independence": {
                    "independent_sources": ev.get("independent_sources"), "independent_sources_known": ev.get("independent_sources_known"),
                    "is_reprint": ev.get("is_reprint"), "status": indep_status,
                    "basis": "parsed from evidence.verification_notes (independent_sources=... ; reprint=...); absent metadata => UNKNOWN",
                },
                "support": {
                    "verification_status": ev["verification_status"], "role": ev["role"],
                    "note": "Existing four-state evidence definition used unchanged (verified / partially_supported / pending / contradicted).",
                },
                "temporal": {
                    "published_at": ev.get("published_at"), "collected_at": ev.get("collected_at"),
                    "event_time": ci.iso(event.get("event_time")),
                    "age_days_at_reference": age_days, "event_age_days_at_reference": event_age_days,
                    "older_than_window_system_rule": older, "missing_fields": missing, "flags": flags,
                    "reference_time": ci.iso(ref), "reference_time_basis": "assessment snapshot created_at",
                },
                "source_reliability": {
                    "value": ev.get("source_reliability"), "display": ev.get("source_reliability_display"),
                    "basis": ev.get("source_reliability_basis"),
                },
                "conflict": {
                    "is_contradicted": ev["verification_status"] == "contradicted",
                    "contradiction_group_id": ev.get("contradiction_group_id"),
                    "claim_has_support_and_contradiction": bool(claim and claim["supporting_evidence_ids"] and claim["contradicting_evidence_ids"] and ev.get("claim_id") == claim["claim_id"]),
                },
            })

        # SYSTEM_INDEX (not an approved methodology): composite evidence-quality index over recorded fields
        for e in per_evidence:
            trace_s = {"FULLY_TRACEABLE": 1.0, "PARTIALLY_TRACEABLE": 0.5}.get(e["traceability"]["status"], 0.0)
            indep_s = {"MULTIPLE_INDEPENDENT_SOURCES": 1.0, "SINGLE_SOURCE": 0.5, "REPRINT_DETECTED": 0.25}.get(e["independence"]["status"], 0.25)
            age = e["temporal"]["age_days_at_reference"]
            temporal_s = round(max(0.0, min(1.0, 1.0 - (age / 365.0))), 4) if age is not None else 0.0
            value = round(100.0 * (0.40 * trace_s + 0.35 * indep_s + 0.25 * temporal_s), 1)
            e["quality_index"] = {
                "value": value, "scale": "0-100", "label": "SYSTEM_INDEX_NOT_APPROVED_METHODOLOGY",
                "components": {
                    "traceability": {"score": trace_s, "weight": 0.40, "basis": e["traceability"]["status"]},
                    "independence": {"score": indep_s, "weight": 0.35, "basis": e["independence"]["status"]},
                    "temporal": {"score": temporal_s, "weight": 0.25,
                                 "basis": (f"age {age}d at reference; max(0, min(1, 1 - age/365))" if age is not None else "published_at missing -> 0")},
                },
                "note": "SYSTEM_INDEX — composite over recorded traceability / independence / temporal fields. Not an approved methodology; does not change Evidence Confidence or the risk score.",
            }

        # claim-level quality / conflicts
        claims_out = []
        conflicts: list[dict] = []
        for c in claims:
            ids = c["supporting_evidence_ids"] + c["contradicting_evidence_ids"] + c["pending_evidence_ids"]
            evs = [ev for ev in scope["evidence"] if ev["evidence_id"] in ids]
            supporting = [e for e in evs if e["role"] == "SUPPORTING"]
            contradicting = [e for e in evs if e["role"] == "CONTRADICTING"]
            # duplicate-source corroboration risk: multiple supporting evidence but fewer distinct independent sources
            union_keys: set[str] = set()
            union_display: dict[str, str] = {}
            for e in supporting:
                for s in (e.get("independent_sources") or []):
                    s = (s or "").strip()
                    if s:
                        union_keys.add(s.lower())
                        union_display.setdefault(s.lower(), s)
            dup_risk = len(supporting) >= 2 and (len(union_keys) < len(supporting)) and bool(union_keys)
            reprint_any = any(e.get("is_reprint") is True for e in evs)
            has_conflict = bool(supporting and contradicting)
            claims_out.append({
                "claim_id": c["claim_id"], "claim_text": c["claim_text"], "verification_status": c["verification_status"],
                "verification_status_label": c["verification_status_label"], "related_dimension": c["related_dimension"],
                "supporting_evidence_ids": c["supporting_evidence_ids"], "contradicting_evidence_ids": c["contradicting_evidence_ids"],
                "pending_evidence_ids": c["pending_evidence_ids"],
                "has_conflict": has_conflict, "duplicate_source_corroboration_risk": dup_risk,
                "supporting_evidence_count": len(supporting),
                "distinct_supporting_independent_sources": sorted(union_display.values()),
                "reprint_detected": reprint_any,
                "independence_status": c["independence"]["status"],
            })
            if has_conflict:
                conflicts.append({
                    "type": "SUPPORT_AND_CONTRADICTION", "claim_id": c["claim_id"], "dimension_id": c["related_dimension"],
                    "supporting_evidence_ids": c["supporting_evidence_ids"],
                    "contradicting_evidence_ids": c["contradicting_evidence_ids"],
                    "explanation": "The same claim has both supporting and contradicting evidence in the recorded state; it is unresolved (claim status Contradicted).",
                })
            if dup_risk:
                conflicts.append({
                    "type": "DUPLICATE_SOURCE_CORROBORATION_RISK", "claim_id": c["claim_id"], "dimension_id": c["related_dimension"],
                    "evidence_ids": [e["evidence_id"] for e in supporting],
                    "explanation": (
                        f"{len(supporting)} supporting evidence item(s) rely on only {len(union_keys)} distinct independent source(s) "
                        f"({', '.join(sorted(union_display.values())) or 'unknown'}); multiple evidence rows from the same source are not independent corroboration."
                    ),
                })
            if reprint_any:
                conflicts.append({
                    "type": "REPRINT_DETECTED", "claim_id": c["claim_id"], "dimension_id": c["related_dimension"],
                    "evidence_ids": [e["evidence_id"] for e in evs if e.get("is_reprint") is True],
                    "explanation": "Recorded verification_notes flag at least one evidence item as a reprint; reprints are not independent sources.",
                })

        # contradiction groups across evidence
        groups: dict[str, list[str]] = {}
        for ev in scope["evidence"]:
            if ev.get("contradiction_group_id"):
                groups.setdefault(ev["contradiction_group_id"], []).append(ev["evidence_id"])
        for gid, ids in groups.items():
            if len(ids) >= 2:
                conflicts.append({
                    "type": "CONTRADICTION_GROUP", "contradiction_group_id": gid, "evidence_ids": ids,
                    "explanation": "Multiple evidence items share a contradiction_group_id (recorded conflict group).",
                })

        def _count(pred) -> int:
            return sum(1 for e in per_evidence if pred(e))

        summary = {
            "evidence_count": len(per_evidence),
            "traceability": {
                "fully_traceable": _count(lambda e: e["traceability"]["status"] == "FULLY_TRACEABLE"),
                "partially_traceable": _count(lambda e: e["traceability"]["status"] == "PARTIALLY_TRACEABLE"),
                "not_traceable": _count(lambda e: e["traceability"]["status"] == "NOT_TRACEABLE"),
            },
            "support": {s: _count(lambda e, s=s: e["verification_status"] == s) for s in EVIDENCE_STATUSES},
            "independence": {
                "multiple_independent_sources": _count(lambda e: e["independence"]["status"] == "MULTIPLE_INDEPENDENT_SOURCES"),
                "single_source": _count(lambda e: e["independence"]["status"] == "SINGLE_SOURCE"),
                "reprint_detected": _count(lambda e: e["independence"]["status"] == "REPRINT_DETECTED"),
                "unknown": _count(lambda e: e["independence"]["status"] == "UNKNOWN"),
            },
            "temporal": {
                "older_than_window_system_rule": _count(lambda e: e["temporal"]["older_than_window_system_rule"] is True),
                "missing_published_at": _count(lambda e: "published_at" in e["temporal"]["missing_fields"]),
                "missing_collected_at": _count(lambda e: "collected_at" in e["temporal"]["missing_fields"]),
                "missing_event_time": _count(lambda e: "event_time" in e["temporal"]["missing_fields"]),
            },
            "conflicts": {
                "claims_with_support_and_contradiction": sum(1 for c in claims_out if c["has_conflict"]),
                "contradicted_evidence": _count(lambda e: e["conflict"]["is_contradicted"]),
                "duplicate_source_corroboration_risks": sum(1 for c in claims_out if c["duplicate_source_corroboration_risk"]),
            },
            "quality_index": {
                "system_index": True, "label": "SYSTEM_INDEX_NOT_APPROVED_METHODOLOGY",
                "weights": {"traceability": 0.40, "independence": 0.35, "temporal": 0.25},
                "mean": (round(sum(e["quality_index"]["value"] for e in per_evidence) / len(per_evidence), 1) if per_evidence else None),
                "note": "Composite evidence-quality index over recorded fields (traceability 40% / independence 35% / temporal freshness 25%). It is a labelled SYSTEM_INDEX for triage only — not an approved methodology, and it never changes the Evidence Confidence formula or the risk score.",
            },
        }

        return {
            "evidence_intelligence_version": EVIDENCE_INTELLIGENCE_VERSION,
            "entity_id": entity_id,
            "label": self.label(entity_id),
            "data_nature": scope["data_nature"],
            "assessment": scope["snapshot"],
            "context_status": scope["context_status"],
            "evidence_state_basis": scope["evidence_state_basis"],
            "reference_time": ci.iso(ref),
            "reference_time_basis": "assessment snapshot created_at",
            "summary": summary,
            "evidence": per_evidence,
            "claims": claims_out,
            "conflicts": conflicts,
            "temporal_rule": {"window_days": SYSTEM_TEMPORAL_WINDOW_DAYS, "label": "SYSTEM_ANALYSIS_RULE", "note": TEMPORAL_RULE_NOTE},
            "methodology_notes": [
                "Evidence Quality Intelligence is descriptive analysis over recorded fields; it does not change the evidence-confidence formula or the risk score.",
                "Source reliability is shown exactly as recorded on the evidence row; when not recorded it is displayed as Unknown — no reliability value is invented.",
                "Independence comes from recorded verification_notes; missing metadata is UNKNOWN, not 'independent'.",
                "The temporal window flag is a system analysis rule (see temporal_rule), not an approved methodology.",
                "quality_index is a labelled SYSTEM_INDEX composite over recorded fields for analyst triage; it is not an approved methodology and does not affect Evidence Confidence or the risk score.",
            ],
        }

    # --- Evidence Gap Detection (Stage 5) ------------------------------------------------------
    def build_gaps(self, entity_id: str, assessment_id: str | None = None) -> dict:
        snapshot = self._snapshot(entity_id, assessment_id)
        scope = self._scope(snapshot)
        claims = self.build_claims(scope)
        entity_label = self.label(entity_id)
        snap_id = snapshot.snapshot_id
        evidence = scope["evidence"]
        events_by_id = {e["event_id"]: e for e in scope["events"]}
        ev_by_event: dict[str, list[dict]] = {}
        for ev in evidence:
            ev_by_event.setdefault(ev["event_id"] or "", []).append(ev)
        s_scores = ci.snapshot_scores(_snapshot_dict(snapshot))

        gaps: list[dict] = []

        def add(gap_type: str, dimension: str | None, key: str, severity: str, reason: str, missing: str, action: str,
                *, event_ids=None, claim_ids=None, evidence_ids=None, snapshot_ids=None) -> None:
            gaps.append({
                "gap_id": gap_id_for(entity_id, snap_id, gap_type, key),
                "gap_type": gap_type,
                "related_dimension": dimension,
                "related_event_ids": list(event_ids or []),
                "related_claim_ids": list(claim_ids or []),
                "related_evidence_ids": list(evidence_ids or []),
                "related_snapshot_ids": list(snapshot_ids or []),
                "severity": severity,
                "detection_reason": reason,
                "missing_information": missing,
                "recommended_verification_action": action,
            })

        # 1. high-risk dimension without supporting evidence
        for dim in HIGH_RISK_DIMENSIONS:
            score = s_scores.get(dim)
            dim_events = [e for e in scope["events"] if e.get("dimension_id") == dim]
            supporting = [ev for ev in evidence if ev.get("dimension_id") == dim and ev["role"] == "SUPPORTING"]
            if score is None and not dim_events:
                add("HIGH_RISK_DIMENSION_NO_SUPPORT", dim, dim, "DESCRIPTIVE_HIGH",
                    f"High-attention dimension {dimension_name(dim)} has no available score and no events/evidence in this assessment.",
                    f"Dimension score and any events/evidence for {dimension_name(dim)}",
                    f"Collect events and independent evidence for {dimension_name(dim)} and record a new assessment.")
            elif score is None and dim_events and not supporting:
                add("HIGH_RISK_DIMENSION_NO_SUPPORT", dim, dim, "DESCRIPTIVE_HIGH",
                    f"High-attention dimension {dimension_name(dim)} has events but no supporting evidence (verified/partially_supported) and no available score.",
                    f"Supporting evidence for events {', '.join(e['event_id'] for e in dim_events)}",
                    "Obtain evidence in a supportive state (or resolve contradictions) and re-assess the dimension.",
                    event_ids=[e["event_id"] for e in dim_events],
                    evidence_ids=[ev["evidence_id"] for ev in evidence if ev.get("dimension_id") == dim])
            elif score is not None and not supporting:
                add("HIGH_RISK_DIMENSION_NO_SUPPORT", dim, dim, "DESCRIPTIVE_MEDIUM",
                    f"High-attention dimension {dimension_name(dim)} has a score ({score}) but no supporting evidence is linked.",
                    "Supporting evidence linked to the dimension's events",
                    "Link and verify evidence for this dimension before relying on the score.",
                    evidence_ids=[ev["evidence_id"] for ev in evidence if ev.get("dimension_id") == dim])

        # 2. events without evidence
        for e in scope["events"]:
            if not ev_by_event.get(e["event_id"]):
                cid = claim_id_for(entity_id, e["event_id"], _event_claim_type(e.get("event_type"))[0])
                add("EVENT_WITHOUT_EVIDENCE", e.get("dimension_id"), e["event_id"], "DESCRIPTIVE_HIGH",
                    f"Event {e['event_id']} ({e.get('event_type')}) has no linked evidence.",
                    "Any evidence record linked to this event",
                    "Attach evidence for the event (or remove the unsubstantiated event from the assessment).",
                    event_ids=[e["event_id"]], claim_ids=[cid])

        # 3 / 4 / 10. claim-level gaps
        for c in claims:
            st = c["verification_status"]
            dim = c.get("related_dimension")
            ev_ids = c["supporting_evidence_ids"] + c["contradicting_evidence_ids"] + c["pending_evidence_ids"]
            if st == "INSUFFICIENT_EVIDENCE":
                add("CLAIM_NO_VERIFIED_SUPPORT", dim, c["claim_id"], "DESCRIPTIVE_HIGH",
                    f"Claim {c['claim_id']} has no supporting evidence at all.",
                    "Verifiable supporting evidence for the claim",
                    "Collect evidence linked to the related event and re-run claim verification.",
                    event_ids=c["related_event_ids"], claim_ids=[c["claim_id"]])
            elif st == "PENDING_VERIFICATION":
                add("KEY_RISK_EVIDENCE_UNCONFIRMED", dim, c["claim_id"], "DESCRIPTIVE_HIGH",
                    f"Claim {c['claim_id']} has only pending evidence ({', '.join(c['pending_evidence_ids'])}); it is not confirmed.",
                    "Verification of the pending evidence",
                    "Complete verification of the pending evidence before treating the claim as supported.",
                    event_ids=c["related_event_ids"], claim_ids=[c["claim_id"]], evidence_ids=c["pending_evidence_ids"])
            elif st == "PARTIALLY_SUPPORTED":
                add("CLAIM_NO_VERIFIED_SUPPORT", dim, c["claim_id"], "DESCRIPTIVE_MEDIUM",
                    f"Claim {c['claim_id']} is partially supported only; no verified supporting evidence with confirmed independent corroboration.",
                    "Verified evidence with at least two distinct independent sources",
                    "Obtain independent corroboration and complete verification of the supporting evidence.",
                    event_ids=c["related_event_ids"], claim_ids=[c["claim_id"]], evidence_ids=c["supporting_evidence_ids"])
            elif st == "CONTRADICTED":
                add("UNRESOLVED_CONTRADICTION", dim, c["claim_id"], "DESCRIPTIVE_HIGH",
                    f"Claim {c['claim_id']} has contradicting evidence ({', '.join(c['contradicting_evidence_ids'])}) that is unresolved.",
                    "Resolution of the contradiction between supporting and contradicting evidence",
                    "Review the contradiction group, request clarification from the original sources and re-verify the evidence.",
                    event_ids=c["related_event_ids"], claim_ids=[c["claim_id"]],
                    evidence_ids=c["contradicting_evidence_ids"] + c["supporting_evidence_ids"])

        # 5. evidence without source url
        for ev in evidence:
            if not ev.get("source_url"):
                add("EVIDENCE_MISSING_SOURCE_URL", ev.get("dimension_id"), ev["evidence_id"], "DESCRIPTIVE_MEDIUM",
                    f"Evidence {ev['evidence_id']} has no original source URL.",
                    "Original source URL for the evidence",
                    "Record the original source URL (or document reference) for the evidence.",
                    event_ids=[ev["event_id"]] if ev.get("event_id") else [], evidence_ids=[ev["evidence_id"]],
                    claim_ids=[ev["claim_id"]] if ev.get("claim_id") else [])

        # 6. independence unknown
        for ev in evidence:
            if ev["role"] == "SUPPORTING" and not ev.get("independent_sources_known"):
                add("INDEPENDENCE_UNKNOWN", ev.get("dimension_id"), ev["evidence_id"], "DESCRIPTIVE_MEDIUM",
                    f"Evidence {ev['evidence_id']} has no recorded independent-source metadata; source independence is UNKNOWN.",
                    "Independent source information (independent_sources) for the evidence",
                    "Record which sources are independent and whether the item is a reprint.",
                    event_ids=[ev["event_id"]] if ev.get("event_id") else [], evidence_ids=[ev["evidence_id"]],
                    claim_ids=[ev["claim_id"]] if ev.get("claim_id") else [])

        # 9. single-source dependence
        for c in claims:
            if c["independence"]["status"] == "SINGLE_SOURCE":
                add("SINGLE_SOURCE_DEPENDENCE", c.get("related_dimension"), c["claim_id"], "DESCRIPTIVE_MEDIUM",
                    f"Claim {c['claim_id']} relies on a single independent source ({', '.join(c['independence']['supporting_sources']) or 'unknown'}).",
                    "A second independent source",
                    "Search for an independent second source to corroborate the claim.",
                    event_ids=c["related_event_ids"], claim_ids=[c["claim_id"]], evidence_ids=c["supporting_evidence_ids"])

        # 7. missing time information
        for ev in evidence:
            missing_fields = []
            if not ev.get("published_at"):
                missing_fields.append("published_at")
            if not ev.get("collected_at"):
                missing_fields.append("collected_at")
            if missing_fields:
                add("MISSING_TIME_FIELDS", ev.get("dimension_id"), ev["evidence_id"], "DESCRIPTIVE_LOW",
                    f"Evidence {ev['evidence_id']} is missing time field(s): {', '.join(missing_fields)}.",
                    f"Missing time field(s): {', '.join(missing_fields)}",
                    "Record the publication and collection timestamps for the evidence.",
                    event_ids=[ev["event_id"]] if ev.get("event_id") else [], evidence_ids=[ev["evidence_id"]],
                    claim_ids=[ev["claim_id"]] if ev.get("claim_id") else [])
        for e in scope["events"]:
            if not e.get("event_time"):
                add("MISSING_TIME_FIELDS", e.get("dimension_id"), e["event_id"], "DESCRIPTIVE_LOW",
                    f"Event {e['event_id']} has no event time recorded.",
                    "Event time", "Record when the event occurred / was reported.",
                    event_ids=[e["event_id"]])

        # 8. legacy snapshots without recorded evidence context
        recorded_ids = self._context_ids(entity_id)
        legacy_ids = [s.snapshot_id for s in self.snapshots(entity_id) if s.snapshot_id not in recorded_ids]
        if snap_id in legacy_ids:
            add("LEGACY_SNAPSHOT_NO_CONTEXT", None, snap_id, "DESCRIPTIVE_MEDIUM",
                f"Assessment {snap_id} is a legacy snapshot without a recorded evidence context; per-evidence status at assessment time is unavailable.",
                "Recorded snapshot context (events/evidence status at assessment time)",
                "Run a fresh assessment to record the snapshot context; do not treat current evidence status as the historical status.",
                snapshot_ids=[snap_id])
        other_legacy = [sid for sid in legacy_ids if sid != snap_id]
        if other_legacy:
            add("LEGACY_SNAPSHOT_NO_CONTEXT", None, "other-legacy", "DESCRIPTIVE_LOW",
                f"The entity has {len(other_legacy)} other legacy snapshot(s) without a recorded evidence context.",
                "Recorded snapshot context for the legacy snapshots",
                "Legacy snapshots remain LEGACY_CONTEXT_UNAVAILABLE; re-assess the entity to create snapshots with recorded context.",
                snapshot_ids=other_legacy)

        # extra traceability gap: dimension score without any event in scope
        for dim in DIMENSION_KEYS:
            score = s_scores.get(dim)
            if score is not None and not any(e.get("dimension_id") == dim for e in scope["events"]):
                add("DIMENSION_SCORE_WITHOUT_SUPPORTING_EVENT", dim, dim, "DESCRIPTIVE_MEDIUM",
                    f"Dimension {dimension_name(dim)} has a score ({score}) but no event is linked to it in this assessment scope.",
                    "Events/evidence traceable to the dimension score",
                    "Confirm the source of the dimension score and link the supporting events/evidence.",
                    evidence_ids=[ev["evidence_id"] for ev in evidence if ev.get("dimension_id") == dim])

        sev_rank = {"DESCRIPTIVE_HIGH": 0, "DESCRIPTIVE_MEDIUM": 1, "DESCRIPTIVE_LOW": 2}
        dim_order = {k: i for i, k in enumerate(DIMENSION_KEYS)}
        gaps.sort(key=lambda g: (sev_rank.get(g["severity"], 9), dim_order.get(g["related_dimension"] or "", 99), g["gap_type"], g["gap_id"]))
        for i, g in enumerate(gaps, start=1):
            g["rank"] = i

        by_dimension: dict[str, list[str]] = {k: [] for k in DIMENSION_KEYS}
        unassigned: list[str] = []
        for g in gaps:
            dim = g.get("related_dimension")
            if dim in by_dimension:
                by_dimension[dim].append(g["gap_id"])
            else:
                unassigned.append(g["gap_id"])

        return {
            "evidence_intelligence_version": EVIDENCE_INTELLIGENCE_VERSION,
            "entity_id": entity_id,
            "label": entity_label,
            "data_nature": scope["data_nature"],
            "assessment": scope["snapshot"],
            "context_status": scope["context_status"],
            "evidence_state_basis": scope["evidence_state_basis"],
            "gaps": gaps,
            "by_dimension": by_dimension,
            "unassigned_gap_ids": unassigned,
            "summary": {
                "total": len(gaps),
                "by_severity": {s: sum(1 for g in gaps if g["severity"] == s) for s in ("DESCRIPTIVE_HIGH", "DESCRIPTIVE_MEDIUM", "DESCRIPTIVE_LOW")},
                "by_type": sorted({g["gap_type"] for g in gaps}),
                "dimensions_with_gaps": [k for k in DIMENSION_KEYS if by_dimension[k]],
            },
            "severity_note": SEVERITY_NOTE,
            "methodology_notes": [
                "Gap detection is deterministic over the assessment scope (events/evidence of the selected snapshot).",
                "Gap severity is a descriptive attention priority, not a risk level.",
                "Gaps describe missing or unconfirmed information; they are not risk signals by themselves.",
            ],
        }

    # --- Assessment Evidence Audit Trail (Stage 6) -----------------------------------------------
    def list_audit_trails(self, entity_id: str) -> list[dict]:
        rows = self.snapshots(entity_id)
        recorded_ids = self._context_ids(entity_id)
        contexts = {
            c.snapshot_id: c
            for c in self.db.query(AssessmentContextSnapshot).filter(AssessmentContextSnapshot.entity_id == entity_id).all()
        }
        out = []
        for i, r in enumerate(rows, start=1):
            has_ctx = r.snapshot_id in recorded_ids
            ctx = contexts.get(r.snapshot_id)
            out.append({
                "index": i,
                "snapshot_id": r.snapshot_id,
                "risk_score": r.risk_score,
                "risk_level": r.risk_level,
                "created_at": ci.iso(r.created_at),
                "completeness_status": ci.completeness_of(ci.snapshot_scores(_snapshot_dict(r))),
                "context_status": "RECORDED_CONTEXT" if has_ctx else "LEGACY_CONTEXT_UNAVAILABLE",
                "events_recorded": len(ctx.events_snapshot or []) if ctx else None,
                "evidence_recorded": len(ctx.evidence_snapshot or []) if ctx else None,
            })
        return out

    def build_audit_trail(self, entity_id: str, snapshot_id: str) -> dict:
        snapshot = self._snapshot(entity_id, snapshot_id)
        bundle = self._change._bundle(snapshot)
        data_nature = ci.classify_data_nature(entity_id)
        label = self.label(entity_id)
        recorded = bundle["evidence"]["status_basis"] == "RECORDED_CONTEXT"
        raw_events = bundle["events"]["items"]
        events_by_id = {e["event_id"]: e for e in raw_events}
        presence = {p["evidence_id"]: p for p in (bundle["evidence"].get("presence") or [])}

        # all entity events (to detect events not yet present at this assessment)
        db_events = {e.event_id: e for e in self.db.query(CorporateRiskEvent).filter(CorporateRiskEvent.entity_id == entity_id).all()}
        scope_event_ids = {e["event_id"] for e in raw_events}
        events_not_included = []
        for eid, row in sorted(db_events.items(), key=lambda kv: kv[1].id):
            if eid not in scope_event_ids:
                events_not_included.append({
                    "event_id": eid, "event_type": row.event_type, "dimension_id": row.dimension_id,
                    "created_at": ci.iso(row.created_at),
                    "reason": "not present at this assessment (created after the snapshot time)" if not recorded else "not present in the snapshot's recorded event context",
                })

        # evidence
        evidence_included = []
        if recorded:
            for item in bundle["evidence"]["items"]:
                p = presence.get(item["evidence_id"], {})
                status = item.get("verification_status")
                role = evidence_role(status)
                evidence_included.append({
                    "evidence_id": item["evidence_id"], "event_id": item.get("event_id"),
                    "status_at_assessment": status, "role_at_assessment": role,
                    "status_basis": "RECORDED_CONTEXT", "presence_basis": "RECORDED_CONTEXT",
                    "source_name": ci.source_label(item.get("verification_notes"), item.get("source_url")) or p.get("source"),
                    "source_url": item.get("source_url"), "published_at": ci.iso(item.get("published_at")),
                    "collected_at": ci.iso(p.get("created_at")), "current_recorded_status": None,
                    "note": "Status as recorded in the snapshot context at assessment time.",
                })
        else:
            for ev_id, p in sorted(presence.items(), key=lambda kv: kv[1].get("created_at") or ""):
                evidence_included.append({
                    "evidence_id": ev_id, "event_id": p.get("event_id"),
                    "status_at_assessment": None, "role_at_assessment": None,
                    "status_basis": "NOT_RECORDED_LEGACY", "presence_basis": "CREATION_TIMESTAMP_RECONSTRUCTED_INFERRED",
                    "source_name": p.get("source"), "source_url": p.get("source_url"),
                    "published_at": p.get("published_at"), "collected_at": p.get("created_at"),
                    "current_recorded_status": p.get("verification_status"),
                    "note": "LEGACY snapshot: status at assessment time was NOT recorded. current_recorded_status is the present-day row value, shown for reference only — it is not the historical status.",
                })

        evidence_not_included = []
        for ev_id, p in presence.items():
            if recorded and ev_id not in {e["evidence_id"] for e in evidence_included}:
                evidence_not_included.append({"evidence_id": ev_id, "reason": "created after this assessment (not in the recorded context)", "collected_at": p.get("created_at")})

        claim_ids_by_event = {
            e["event_id"]: claim_id_for(entity_id, e["event_id"], _event_claim_type(e.get("event_type"))[0])
            for e in raw_events
        }
        events_out = []
        for e in raw_events:
            events_out.append({
                "event_id": e["event_id"], "event_type": e.get("event_type"), "dimension_id": e.get("dimension_id"),
                "event_time": ci.iso(e.get("event_time")), "description": e.get("description"),
                "event_cluster_id": e.get("event_cluster_id"),
                "presence_basis": bundle["events"]["basis"],
                "dimension_relation_tier": "INFERRED",
                "claim_id": claim_ids_by_event.get(e["event_id"]),
            })

        meta = ci.snapshot_meta(_snapshot_dict(snapshot))
        supporting = [e["evidence_id"] for e in evidence_included if e.get("role_at_assessment") == "SUPPORTING"]
        contradicting = [e["evidence_id"] for e in evidence_included if e.get("role_at_assessment") == "CONTRADICTING"]
        pending = [e["evidence_id"] for e in evidence_included if e.get("role_at_assessment") == "PENDING"]

        unavailable: list[str] = []
        if not recorded:
            unavailable.extend([
                "Per-evidence verification status at assessment time (snapshot has no recorded context — LEGACY_CONTEXT_UNAVAILABLE).",
                "Which evidence supported or contradicted the risk judgment at that time (cannot be derived from the current state).",
            ])
        unavailable.append(
            "Dimension score inputs (dimension scores are recorded in the snapshot, but the raw scoring inputs/weighting rationale beyond weights_snapshot are not stored)."
        )
        if meta.get("missing_dimensions"):
            unavailable.append("Dimensions without a score at this assessment: " + ", ".join(meta["missing_dimensions"]) + " (excluded from the score, never zero).")
        unavailable.append("Risk-level thresholds are PENDING_APPROVAL; risk_level at this assessment is PENDING_APPROVAL, not a validated classification.")
        if any((x.get("event_id") or "").startswith("mon-evt-") for x in raw_events):
            unavailable.append("Monitoring-derived dimension scores are PROVISIONAL (Phase 11 verification-state points); severity mapping PENDING_APPROVAL.")

        return {
            "evidence_intelligence_version": EVIDENCE_INTELLIGENCE_VERSION,
            "entity_id": entity_id,
            "label": label,
            "data_nature": data_nature,
            "assessment": meta,
            "context_status": "RECORDED_CONTEXT" if recorded else "LEGACY_CONTEXT_UNAVAILABLE",
            "context_status_label": "Recorded snapshot context" if recorded else "LEGACY / HISTORICAL CONTEXT UNAVAILABLE",
            "evidence_state_basis": "RECORDED_CONTEXT" if recorded else "NOT_RECORDED_LEGACY",
            "events_basis": bundle["events"]["basis"],
            "events_included": events_out,
            "evidence_included": evidence_included,
            "supporting_evidence_ids": supporting if recorded else None,
            "contradicting_evidence_ids": contradicting if recorded else None,
            "pending_evidence_ids": pending if recorded else None,
            "events_not_included": events_not_included,
            "evidence_not_included": evidence_not_included,
            "derived_relations": [
                {"relation": "EVENT_TO_DIMENSION", "tier": "INFERRED", "basis": "event-type taxonomy classification (severity.event_dimension)",
                 "items": [{"event_id": e["event_id"], "dimension_id": e.get("dimension_id")} for e in raw_events]},
                {"relation": "EVENT_PRESENCE", "tier": "OBSERVED" if recorded else "INFERRED",
                 "basis": "recorded snapshot context" if recorded else "created_at <= snapshot.created_at (time-window reconstruction)",
                 "items": [{"event_id": e["event_id"], "basis": bundle["events"]["basis"]} for e in raw_events]},
                {"relation": "EVIDENCE_TO_EVENT", "tier": "OBSERVED", "basis": "evidence.event_id = event.event_id (stable ID)",
                 "items": [{"evidence_id": e["evidence_id"], "event_id": e["event_id"]} for e in evidence_included]},
            ],
            "unavailable_information": unavailable,
            "summary": {
                "events_included": len(events_out),
                "evidence_included": len(evidence_included),
                "supporting_evidence": len(supporting) if recorded else None,
                "contradicting_evidence": len(contradicting) if recorded else None,
                "pending_evidence": len(pending) if recorded else None,
                "events_not_included": len(events_not_included),
                "evidence_not_included": len(evidence_not_included),
            },
            "limitations": [
                "The audit trail reflects exactly what the Agent 5 snapshot/context recorded; nothing is back-filled or inferred from the present except where explicitly labelled INFERRED.",
                "LEGACY snapshots (created before Phase 13A context recording) are marked LEGACY_CONTEXT_UNAVAILABLE; the current evidence status is shown only as a separate reference column and is never presented as the historical status.",
            ],
        }

    # --- AI Evidence Explanation (Stage 8) ------------------------------------------------------
    def _entity_ids(self, entity_id: str) -> dict[str, set[str]]:
        snapshots = {s.snapshot_id for s in self.snapshots(entity_id)}
        events = self.db.query(CorporateRiskEvent).filter(CorporateRiskEvent.entity_id == entity_id).all()
        event_ids = {e.event_id for e in events}
        ev_rows = self.db.query(Evidence).filter(Evidence.event_id.in_(list(event_ids))).all() if event_ids else []
        evidence_ids = {r.evidence_id for r in ev_rows}
        sources: set[str] = set()
        for r in ev_rows:
            parsed = parse_verification_notes(r.verification_notes)
            name = parsed["source"] or (ci.source_label(None, r.source_url) if r.source_url else None)
            key = r.source_url or name
            if key:
                sources.add(source_id_for(key))
        claim_ids = set()
        for e in events:
            ctype, _ = _event_claim_type(e.event_type)
            claim_ids.add(claim_id_for(entity_id, e.event_id, ctype))
        return {
            "assessment_ids": snapshots, "claim_ids": claim_ids, "event_ids": event_ids,
            "evidence_ids": evidence_ids, "source_ids": sources,
        }

    async def explain(self, entity_id: str, assessment_id: str | None = None, claim_id: str | None = None, llm=None) -> dict:
        from app.agents.agent5.services import evidence_explainer as ee

        snapshot = self._snapshot(entity_id, assessment_id)
        scope = self._scope(snapshot)
        claims = self.build_claims(scope)
        gap_data = self.build_gaps(entity_id, snapshot.snapshot_id)
        gaps = gap_data["gaps"]

        selected_claim = None
        if claim_id:
            selected_claim = next((c for c in claims if c["claim_id"] == claim_id), None)
            if selected_claim is None:
                raise LookupError(f"claim not found: {claim_id}")

        if selected_claim is not None:
            scoped_claims = [selected_claim]
            ev_ids = set(selected_claim["supporting_evidence_ids"] + selected_claim["contradicting_evidence_ids"] + selected_claim["pending_evidence_ids"])
            scoped_evidence = [e for e in scope["evidence"] if e["evidence_id"] in ev_ids]
            scoped_gaps = [
                g for g in gaps
                if claim_id in (g.get("related_claim_ids") or [])
                or (g.get("related_evidence_ids") and set(g["related_evidence_ids"]) & ev_ids)
            ]
        else:
            scoped_claims = claims
            scoped_evidence = scope["evidence"]
            scoped_gaps = gaps

        allowed = {
            "assessment_ids": {snapshot.snapshot_id},
            "claim_ids": {c["claim_id"] for c in scoped_claims},
            "event_ids": {eid for c in scoped_claims for eid in c["related_event_ids"]},
            "evidence_ids": {e["evidence_id"] for e in scoped_evidence},
            "source_ids": {e["source_id"] for e in scoped_evidence if e.get("source_id")},
        }
        by_status = {s: sum(1 for c in scoped_claims if c["verification_status"] == s) for s in CLAIM_STATUS_LABELS}
        counts = {
            "claims": len(scoped_claims),
            "claims_by_status": by_status,
            "evidence": len(scoped_evidence),
            "supporting_evidence": sum(1 for e in scoped_evidence if e.get("role") == "SUPPORTING"),
            "contradicting_evidence": sum(1 for e in scoped_evidence if e.get("role") == "CONTRADICTING"),
            "pending_evidence": sum(1 for e in scoped_evidence if e.get("role") == "PENDING"),
            "gaps": len(scoped_gaps),
            "gaps_high": sum(1 for g in scoped_gaps if g["severity"] == "DESCRIPTIVE_HIGH"),
            "gaps_medium": sum(1 for g in scoped_gaps if g["severity"] == "DESCRIPTIVE_MEDIUM"),
            "gaps_low": sum(1 for g in scoped_gaps if g["severity"] == "DESCRIPTIVE_LOW"),
        }
        assessment_ctx = {**scope["snapshot"], "context_status": scope["context_status"], "evidence_state_basis": scope["evidence_state_basis"]}
        context = {
            "entity_id": entity_id,
            "entity_label": self.label(entity_id),
            "data_nature": scope["data_nature"],
            "assessment": assessment_ctx,
            "scope": {"assessment_id": snapshot.snapshot_id, "claim_id": claim_id},
            "claims": scoped_claims,
            "evidence": scoped_evidence,
            "gaps": scoped_gaps,
            "counts": counts,
            "allowed": allowed,
            "entity_all_ids": self._entity_ids(entity_id),
        }
        result = await ee.explain_evidence(context, llm=llm)
        out = {
            "evidence_intelligence_version": EVIDENCE_INTELLIGENCE_VERSION,
            "entity_id": entity_id,
            "label": self.label(entity_id),
            "data_nature": scope["data_nature"],
            "assessment_id": snapshot.snapshot_id,
            "claim_id": claim_id,
            "context_status": scope["context_status"],
            "evidence_state_basis": scope["evidence_state_basis"],
            "scope": context["scope"],
            "generation_mode": result["generation_mode"],
            "explanation": result["explanation"],
            "citations": result["citations"],
            "grounding": result["grounding"],
        }
        for k in ("fallback_reason", "rejected_citations", "rejected_numbers"):
            if k in result:
                out[k] = result[k]
        return out
