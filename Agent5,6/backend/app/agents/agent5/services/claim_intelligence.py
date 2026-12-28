"""Phase 13C — Persistent Claim & Temporal Risk Intelligence (Agent 5).

Three layers:
1. PersistentClaim — long-running risk-proposition identity across assessments (mutable projection).
2. ClaimObservation — immutable per-assessment observation of a persistent claim
   (verification status, lifecycle transition, evidence deltas, match result, coverage).
3. ClaimObservationEvidence — immutable evidence snapshot used by one observation.

Deterministic & explainable:
- Identity matching uses stable event IDs first; text similarity alone can at most produce
  POSSIBLE_MATCH (never an automatic merge); different entities are never compared.
- Claim verification reuses the Phase 13B rules unchanged (EvidenceIntelligenceService.build_claims).
- Lifecycle is a separate projection; it never changes Risk Score or Evidence Confidence.
- NOT_OBSERVED is an observation result / change type; INACTIVE requires sufficient coverage
  for 2 consecutive covered non-observations (system rule); RESOLVED requires an explicit
  recorded resolution result or explicit resolution evidence.
"""
from __future__ import annotations

import hashlib
import re
import unicodedata
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.agents.agent5.models.claim_intelligence_entities import (
    ClaimCanonicalLink,
    ClaimObservation,
    ClaimObservationEvidence,
    ClaimResolutionRecord,
    ClaimSyncTask,
    PersistentClaim,
)
from app.agents.agent5.models.corporate_entities import AssessmentContextSnapshot, AssessmentSnapshot, CorporateRiskEvent, Evidence
from app.agents.agent5.services import change_intelligence as ci
from app.agents.agent5.services.change_service import _snapshot_dict
from app.agents.agent5.services.dimensions import DIMENSION_KEYS, dimension_name
from app.agents.agent5.services.evidence_intelligence import EvidenceIntelligenceService

CLAIM_LIFECYCLE_RULES_VERSION = "CLAIM_LIFECYCLE_RULES_V1"
IDENTITY_MATCHING_RULES_VERSION = "IDENTITY_MATCHING_RULES_V1"

LIFECYCLE_STATUSES = ["NEW", "PENDING", "SUPPORTED", "PARTIALLY_SUPPORTED", "CONTRADICTED", "RESOLVED", "INACTIVE", "UNCERTAIN"]
VERIFICATION_STATUSES = ["SUPPORTED", "PARTIALLY_SUPPORTED", "PENDING_VERIFICATION", "CONTRADICTED", "INSUFFICIENT_EVIDENCE"]

VERIFICATION_TO_LIFECYCLE = {
    "SUPPORTED": "SUPPORTED",
    "PARTIALLY_SUPPORTED": "PARTIALLY_SUPPORTED",
    "PENDING_VERIFICATION": "PENDING",
    "CONTRADICTED": "CONTRADICTED",
    "INSUFFICIENT_EVIDENCE": "UNCERTAIN",
}
STATUS_RANK = {
    "INSUFFICIENT_EVIDENCE": 0,
    "CONTRADICTED": 0,
    "PENDING_VERIFICATION": 1,
    "PARTIALLY_SUPPORTED": 2,
    "SUPPORTED": 3,
}

CHANGE_TYPES = [
    "NEW_CLAIM", "CONTINUING_CLAIM", "STATUS_UPGRADED", "STATUS_DOWNGRADED", "CONTRADICTION_ADDED",
    "CONTRADICTION_REMOVED", "CONFLICT_RESOLVED", "RESOLVED", "INACTIVE", "NOT_OBSERVED",
    "UNCERTAIN_MATCH", "EVIDENCE_CHANGED",
]
CHANGE_TYPE_LABELS = {
    "NEW_CLAIM": "New claim", "CONTINUING_CLAIM": "Continuing claim", "STATUS_UPGRADED": "Status upgraded",
    "STATUS_DOWNGRADED": "Status downgraded", "CONTRADICTION_ADDED": "Contradiction added",
    "CONTRADICTION_REMOVED": "Contradiction removed", "CONFLICT_RESOLVED": "Conflict resolved",
    "RESOLVED": "Resolved", "INACTIVE": "Inactive", "NOT_OBSERVED": "Not observed",
    "UNCERTAIN_MATCH": "Uncertain match", "EVIDENCE_CHANGED": "Evidence changed",
}
CHANGE_PRIORITY = [
    "RESOLVED", "CONFLICT_RESOLVED", "CONTRADICTION_ADDED", "CONTRADICTION_REMOVED", "INACTIVE",
    "STATUS_UPGRADED", "STATUS_DOWNGRADED", "UNCERTAIN_MATCH", "NEW_CLAIM", "NOT_OBSERVED",
    "EVIDENCE_CHANGED", "CONTINUING_CLAIM",
]

# System-analysis rule (NOT an approved methodology): a claim is marked INACTIVE only after
# this many consecutive *covered* assessments did not observe it.
INACTIVE_AFTER_CONSECUTIVE_COVERED_NOT_OBSERVED = 2

# Phase 13D — resolution types (design based on the existing business structure; OTHER requires a description)
RESOLUTION_TYPES = [
    "ISSUE_REMEDIATED", "REGULATORY_MATTER_CLOSED", "CONTRACTUAL_DISPUTE_SETTLED",
    "INCIDENT_CONTAINED", "FALSE_POSITIVE_CONFIRMED", "OTHER",
]

RESOLUTION_EVIDENCE_MARKER = "resolution=claim_resolved"
RESOLUTION_EVIDENCE_MARKER_ALT = "resolution=confirmed_resolved"

NOT_OBSERVED = "NOT_OBSERVED"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _h(*parts) -> str:
    return hashlib.sha1("|".join(str(p) for p in parts).encode("utf-8")).hexdigest()


def _norm(text: str | None) -> str:
    s = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode().lower()
    s = re.sub(r"[^a-z0-9 ]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _bigrams(s: str) -> set[str]:
    return {s[i:i + 2] for i in range(len(s) - 1)} if len(s) > 1 else {s}


def proposition_similarity(a: str | None, b: str | None) -> float:
    """Deterministic similarity: 0.5 * token Jaccard + 0.5 * character-bigram Dice."""
    na, nb = _norm(a), _norm(b)
    if not na or not nb:
        return 0.0
    ta, tb = set(na.split()), set(nb.split())
    jaccard = len(ta & tb) / len(ta | tb) if (ta | tb) else 0.0
    ba, bb = _bigrams(na), _bigrams(nb)
    dice = (2 * len(ba & bb) / (len(ba) + len(bb))) if (ba or bb) else 0.0
    return round(0.5 * jaccard + 0.5 * dice, 4)


def _event_time_close(a: str | None, b: str | None, days: int = 0) -> bool:
    da, dbb = ci.as_utc(a), ci.as_utc(b)
    if da is None or dbb is None:
        return False
    return abs((da - dbb).total_seconds()) <= days * 86400 + 60


def _role(ev: dict) -> str:
    return ev.get("role") or "UNKNOWN"


class ClaimIntelligenceService:
    def __init__(self, db: Session):
        self.db = db
        self._eis = EvidenceIntelligenceService(db)

    # ------------------------------------------------------------------ helpers
    def _snapshots(self, entity_id: str) -> list[AssessmentSnapshot]:
        return (
            self.db.query(AssessmentSnapshot)
            .filter(AssessmentSnapshot.entity_id == entity_id)
            .order_by(AssessmentSnapshot.id)
            .all()
        )

    def _snapshot(self, entity_id: str, assessment_id: str | None) -> tuple[AssessmentSnapshot, list[AssessmentSnapshot]]:
        rows = self._snapshots(entity_id)
        if not rows:
            raise LookupError(f"no assessment snapshot recorded for entity: {entity_id}")
        if assessment_id:
            for r in rows:
                if r.snapshot_id == assessment_id:
                    return r, rows
            raise ValueError(f"assessment snapshot not found for this entity: {assessment_id}")
        return rows[-1], rows

    def _pc_by_id(self, persistent_claim_id: str) -> PersistentClaim:
        pc = self.db.query(PersistentClaim).filter(PersistentClaim.persistent_claim_id == persistent_claim_id).first()
        if pc is None:
            raise LookupError(f"persistent claim not found: {persistent_claim_id}")
        return pc

    def _observations(self, persistent_claim_id: str) -> list[ClaimObservation]:
        return (
            self.db.query(ClaimObservation)
            .filter(ClaimObservation.persistent_claim_id == persistent_claim_id)
            .order_by(ClaimObservation.assessment_index, ClaimObservation.id)
            .all()
        )

    def _obs_evidence_rows(self, observation_id: str) -> list[ClaimObservationEvidence]:
        return (
            self.db.query(ClaimObservationEvidence)
            .filter(ClaimObservationEvidence.observation_id == observation_id)
            .order_by(ClaimObservationEvidence.id)
            .all()
        )

    def _obs_evidence_map(self, observation_id: str) -> dict[str, dict]:
        return {
            r.evidence_id: {"status": r.evidence_status_at_observation, "relationship": r.evidence_relationship}
            for r in self._obs_evidence_rows(observation_id)
        }

    def _resolution_for(self, persistent_claim_id: str, assessment_index: int, rows: list[AssessmentSnapshot]) -> ClaimResolutionRecord | None:
        """Resolution records effective at the given assessment.

        - effective_from_assessment_id set -> effective when that assessment's order <= current index
          (legacy rows carry the same id in the `assessment_id` column).
        - effective_from_assessment_id empty -> a forward resolution: effective from the first assessment
          whose snapshot was created after the resolution was recorded.
        """
        order = {r.snapshot_id: i for i, r in enumerate(rows, start=1)}
        snap_time = ci.as_utc(rows[assessment_index - 1].created_at) if 0 < assessment_index <= len(rows) else None
        recs = (
            self.db.query(ClaimResolutionRecord)
            .filter(ClaimResolutionRecord.persistent_claim_id == persistent_claim_id)
            .order_by(ClaimResolutionRecord.id)
            .all()
        )
        active: list[ClaimResolutionRecord] = []
        for r in recs:
            eff = r.effective_from_assessment_id or (r.assessment_id or None)
            if eff:
                if order.get(eff, 10 ** 9) <= assessment_index:
                    active.append(r)
            else:
                rec_time = ci.as_utc(r.recorded_at)
                if snap_time is not None and rec_time is not None and snap_time > rec_time:
                    active.append(r)
        return active[-1] if active else None

    def _mark_resolution_effective(self, rec: ClaimResolutionRecord, snap: AssessmentSnapshot) -> None:
        if rec.status != "EFFECTIVE" or rec.effective_assessment_id is None:
            rec.status = "EFFECTIVE"
            rec.effective_assessment_id = snap.snapshot_id

    def _has_resolution_evidence(self, claim: dict, scope: dict) -> list[str]:
        """Explicit resolution evidence: verified evidence whose recorded verification_notes carry the resolution marker."""
        ids = set(claim["supporting_evidence_ids"])
        out = []
        for ev in scope["evidence"]:
            if ev["evidence_id"] in ids and ev.get("verification_status") == "verified":
                notes = (ev.get("verification_notes") or "").lower()
                if RESOLUTION_EVIDENCE_MARKER in notes or RESOLUTION_EVIDENCE_MARKER_ALT in notes:
                    out.append(ev["evidence_id"])
        return out

    # ------------------------------------------------------------------ identity matching
    def match_claim(self, claim: dict, candidates: list[PersistentClaim]) -> dict:
        """Deterministic identity matching (same entity only). Returns match result + explainable basis.

        MATCHED: the stable event id of the claim is already an anchor event of an existing persistent claim.
        POSSIBLE_MATCH: no event-id match, but event type + dimension match and the canonical proposition
        similarity is high; the candidate is recorded but the claim is NOT merged automatically.
        UNCERTAIN: two or more possible-match candidates tie -> ambiguous, independent record kept.
        NEW: no candidate qualifies.
        """
        entity_id = claim["entity_id"]
        event = claim.get("related_event") or {}
        event_id = claim["related_event_ids"][0]
        event_type = event.get("event_type")
        event_time = event.get("event_time")
        dim = claim.get("related_dimension")
        claim_ev = set(claim["supporting_evidence_ids"] + claim["contradicting_evidence_ids"] + claim["pending_evidence_ids"])
        norm_text = _norm(claim["claim_text"])
        same_entity = [c for c in candidates if c.entity_id == entity_id]

        for pc in same_entity:
            if event_id in (pc.anchor_event_ids or []):
                return {
                    "match_result": "MATCHED", "persistent_claim": pc, "certainty": 0.95,
                    "basis": {
                        "rules_version": IDENTITY_MATCHING_RULES_VERSION,
                        "rules": ["M1_STABLE_EVENT_ID_MATCH"],
                        "features": [{
                            "persistent_claim_id": pc.persistent_claim_id, "stable_event_id_match": True,
                            "event_id": event_id, "score": 0.95,
                        }],
                        "candidate_persistent_claim_ids": [pc.persistent_claim_id],
                        "note": "Matched by the stable event ID recorded on the existing persistent claim. Deterministic; no LLM involved.",
                    },
                }

        scored = []
        for pc in same_entity:
            sim = proposition_similarity(pc.canonical_proposition, claim["claim_text"])
            type_match = bool(pc.event_type and event_type and pc.event_type == event_type)
            dim_match = bool(pc.risk_dimension and dim and pc.risk_dimension == dim)
            anchor_ev = set(pc.anchor_evidence_ids or [])
            overlap = len(claim_ev & anchor_ev) / len(claim_ev | anchor_ev) if (claim_ev | anchor_ev) else 0.0
            time_match = _event_time_close(pc.first_observed_at.isoformat() if pc.first_observed_at else None, event_time) if False else False
            score = round(0.45 * sim + 0.20 * (1 if type_match else 0) + 0.15 * (1 if dim_match else 0) + 0.10 * overlap + 0.10 * (1 if time_match else 0), 4)
            scored.append({
                "persistent_claim_id": pc.persistent_claim_id, "pc": pc, "score": score, "proposition_similarity": sim,
                "event_type_match": type_match, "dimension_match": dim_match, "evidence_overlap": round(overlap, 4),
                "event_time_match": time_match,
            })
        scored.sort(key=lambda x: (-x["score"], x["persistent_claim_id"]))
        eligible = [s for s in scored if s["proposition_similarity"] >= 0.70 and s["event_type_match"] and s["score"] >= 0.70]
        features = [{k: v for k, v in s.items() if k != "pc"} for s in scored[:3]]

        if len(eligible) >= 2 and abs(eligible[0]["score"] - eligible[1]["score"]) <= 0.05:
            cand = [e["persistent_claim_id"] for e in eligible[:3]]
            return {
                "match_result": "UNCERTAIN", "persistent_claim": None, "certainty": eligible[0]["score"],
                "basis": {
                    "rules_version": IDENTITY_MATCHING_RULES_VERSION,
                    "rules": ["M2_POSSIBLE_CANDIDATES_TIE_UNCERTAIN"],
                    "features": features, "candidate_persistent_claim_ids": cand,
                    "note": "Several existing persistent claims are equally plausible candidates; the claim is kept as an independent record (no merge).",
                },
            }
        if eligible:
            best = eligible[0]
            rules = ["M3_EVENT_TYPE_AND_DIMENSION_MATCH", "M4_HIGH_PROPOSITION_SIMILARITY_CANDIDATE_ONLY"]
            return {
                "match_result": "POSSIBLE_MATCH", "persistent_claim": None, "certainty": best["score"],
                "basis": {
                    "rules_version": IDENTITY_MATCHING_RULES_VERSION, "rules": rules,
                    "features": features, "candidate_persistent_claim_ids": [best["persistent_claim_id"]],
                    "note": "Similar proposition/type/dimension to an existing persistent claim, but no stable event ID match. Kept as a separate persistent claim; candidate retained for review (POSSIBLE_MATCH is never auto-merged).",
                },
            }
        return {
            "match_result": "NEW", "persistent_claim": None, "certainty": None,
            "basis": {
                "rules_version": IDENTITY_MATCHING_RULES_VERSION,
                "rules": ["M0_NO_MATCHING_PERSISTENT_CLAIM"] if not same_entity or not scored else ["M0_BELOW_MATCH_THRESHOLD"],
                "features": features, "candidate_persistent_claim_ids": [],
                "note": "No existing persistent claim of this entity matches (stable event id absent, similarity/type/dimension below threshold).",
            },
        }

    # ------------------------------------------------------------------ evidence snapshot helpers
    @staticmethod
    def _evidence_diff(prev: dict[str, dict], curr: dict[str, dict], ever_contradicted: set[str] | None = None) -> dict:
        prev_ids, curr_ids = set(prev), set(curr)
        prev_contra = {i for i, v in prev.items() if v.get("relationship") == "CONTRADICTING"}
        curr_contra = {i for i, v in curr.items() if v.get("relationship") == "CONTRADICTING"}
        curr_support = {i for i, v in curr.items() if v.get("relationship") == "SUPPORTING"}
        status_changed = [
            {"evidence_id": i, "from": prev[i]["status"], "to": curr[i]["status"]}
            for i in sorted(prev_ids & curr_ids) if prev[i]["status"] != curr[i]["status"]
        ]
        contradiction_added = sorted(curr_contra - prev_contra)
        contradiction_removed = sorted(prev_contra - curr_contra)
        # CONFLICT_RESOLVED requires explicit evidence: an evidence item that was contradicting earlier
        # (previously, or in any earlier recorded observation) is now observed as supportive.
        had_contradiction = prev_contra | set(ever_contradicted or set())
        conflict_resolved = sorted(i for i in curr_support if i in had_contradiction)
        return {
            "new": sorted(curr_ids - prev_ids),
            "removed": sorted(prev_ids - curr_ids),
            "status_changed": status_changed,
            "contradiction_added": contradiction_added,
            "contradiction_removed": contradiction_removed,
            "conflict_resolved": conflict_resolved,
        }

    def _evidence_snapshot(self, scope: dict, claim: dict) -> list[dict]:
        ev_by_id = {e["evidence_id"]: e for e in scope["evidence"]}
        ids = list(dict.fromkeys(claim["supporting_evidence_ids"] + claim["contradicting_evidence_ids"] + claim["pending_evidence_ids"]))
        rows = []
        for eid in ids:
            ev = ev_by_id.get(eid)
            if not ev:
                continue
            _, indep_status = self._eis._qualify_source(ev)
            rows.append({
                "evidence_id": eid,
                "event_id": ev.get("event_id"),
                "source_id": ev.get("source_id"),
                "source_name": ev.get("source_name"),
                "source_url": ev.get("source_url"),
                "evidence_status_at_observation": ev.get("verification_status"),
                "evidence_relationship": _role(ev),
                "source_independence": ev.get("independent_sources"),
                "independence_status": indep_status,
                "provenance_reference": {
                    "source_url": ev.get("source_url"),
                    "verification_notes": ev.get("verification_notes"),
                    "published_at": ev.get("published_at"),
                    "collected_at": ev.get("collected_at"),
                    "status_basis": ev.get("status_basis"),
                },
            })
        return rows

    # ------------------------------------------------------------------ processing
    def ensure_processed(self, entity_id: str) -> dict:
        """Create immutable observations for every assessment of the entity that has none yet."""
        rows = self._snapshots(entity_id)
        processed_now = []
        skipped = 0
        for index, snap in enumerate(rows, start=1):
            exists = self.db.query(ClaimObservation).filter(ClaimObservation.assessment_id == snap.snapshot_id).first()
            if exists is not None:
                skipped += 1
                continue
            # Phase 13D: a FAILED sync task is retried explicitly (POST /claims/sync/tasks/{id}/retry), never as a
            # side effect of a read. Skipping it keeps reads available while the sync failure is isolated.
            failed_task = (
                self.db.query(ClaimSyncTask)
                .filter(ClaimSyncTask.assessment_id == snap.snapshot_id, ClaimSyncTask.status == "FAILED")
                .first()
            )
            if failed_task is not None:
                skipped += 1
                continue
            try:
                self._process_snapshot(entity_id, snap, index, rows)
                self.db.commit()
                processed_now.append(snap.snapshot_id)
            except Exception:
                self.db.rollback()
                raise
        return {"entity_id": entity_id, "assessments_total": len(rows), "processed_now": processed_now, "already_processed": skipped}

    def _process_snapshot(self, entity_id: str, snap: AssessmentSnapshot, index: int, rows: list[AssessmentSnapshot]) -> None:
        eis = self._eis
        scope = eis._scope(snap)
        claims = eis.build_claims(scope)
        recorded = scope["context_status"] == "RECORDED_CONTEXT"
        snap_dict = _snapshot_dict(snap)
        scores = ci.snapshot_scores(snap_dict)
        observed_at = ci.as_utc(snap.created_at) or _now()
        basis_label = "RECORDED_CONTEXT" if recorded else "CURRENT_RECORDED_STATE"
        data_nature = scope["data_nature"]
        entity_label = eis.label(entity_id)

        base_limits = []
        if not recorded:
            base_limits.append(
                "LEGACY assessment: per-evidence status at assessment time was not recorded; this observation uses the CURRENT recorded evidence state (CURRENT_RECORDED_STATE), not a historical status."
            )

        matched_pc_ids: set[str] = set()
        existing_pcs = (
            self.db.query(PersistentClaim).filter(PersistentClaim.entity_id == entity_id).order_by(PersistentClaim.id).all()
        )
        for claim in claims:
            match = self.match_claim(claim, existing_pcs)
            pc: PersistentClaim | None = match["persistent_claim"]
            new_obs_id = "cobs-" + uuid.uuid4().hex[:12]
            ev_rows = self._evidence_snapshot(scope, claim)
            curr_map = {r["evidence_id"]: {"status": r["evidence_status_at_observation"], "relationship": r["evidence_relationship"]} for r in ev_rows}
            summary = {
                "supporting": list(claim["supporting_evidence_ids"]),
                "contradicting": list(claim["contradicting_evidence_ids"]),
                "pending": list(claim["pending_evidence_ids"]),
                "counts": {
                    "supporting": len(claim["supporting_evidence_ids"]),
                    "contradicting": len(claim["contradicting_evidence_ids"]),
                    "pending": len(claim["pending_evidence_ids"]),
                },
            }
            limitations = list(base_limits) + [f"Claim verification limitation: {x}" for x in (claim.get("limitations") or [])]
            rules = [f"CLAIM_VERIFICATION:{r}" for r in claim.get("rules_applied", [])]

            if pc is not None:
                pc_id = pc.persistent_claim_id
                prev_observed = [
                    o for o in self._observations(pc_id) if o.observation_result == "OBSERVED"
                ]
                prev_obs = prev_observed[-1] if prev_observed else None
                prev_map = self._obs_evidence_map(prev_obs.observation_id) if prev_obs else {}
                ever_contra = self._contradicted_before(prev_observed)
                lifecycle_before = pc.current_lifecycle_status
                decision = self._decide_observed_transition(
                    prev_obs=prev_obs, prev_map=prev_map, curr_map=curr_map, verification_status=claim["verification_status"],
                    lifecycle_before=lifecycle_before, resolution_active=False, ever_contradicted=ever_contra,
                )
                resolution = self._resolution_for(pc_id, index, rows)
                if resolution is not None:
                    self._mark_resolution_effective(resolution, snap)
                resolution_evidence = self._has_resolution_evidence(claim, scope)
                resolution_active = bool(resolution or resolution_evidence)
                if resolution_active:
                    decision = self._decide_observed_transition(
                        prev_obs=prev_obs, prev_map=prev_map, curr_map=curr_map, verification_status=claim["verification_status"],
                        lifecycle_before=lifecycle_before, resolution_active=True, ever_contradicted=ever_contra,
                    )
                    rules.append("L7_RESOLUTION_RECORDED" if resolution is not None else "L8_RESOLUTION_EVIDENCE_RECORDED")
                rules.extend(decision["rules"])
                obs = ClaimObservation(
                    observation_id=new_obs_id, persistent_claim_id=pc_id, entity_id=entity_id, assessment_id=snap.snapshot_id,
                    assessment_index=index, observed_at=observed_at, observation_result="OBSERVED",
                    verification_status=claim["verification_status"], lifecycle_status_before=lifecycle_before,
                    lifecycle_status_after=decision["lifecycle_after"], lifecycle_transition=decision["transition"],
                    change_types=decision["change_types"], evidence_changes=decision["evidence_changes"],
                    evidence_status_summary=summary, event_ids=list(claim["related_event_ids"]), evidence_ids=[r["evidence_id"] for r in ev_rows],
                    claim_id=claim["claim_id"], claim_text=claim["claim_text"], match_result="MATCHED", match_certainty=match["certainty"],
                    match_basis=match["basis"], coverage_status="COVERED", observation_basis=basis_label,
                    resolution_applied=resolution_active, rules_applied=rules, limitations=limitations,
                    change_explanation=decision["explanation"],
                )
                self.db.add(obs)
                self._add_evidence_snapshot(new_obs_id, pc_id, ev_rows, observed_at, snap.snapshot_id)
                pc.current_lifecycle_status = decision["lifecycle_after"]
                pc.latest_verification_status = claim["verification_status"]
                pc.latest_claim_id = claim["claim_id"]
                pc.last_observed_at = observed_at
                pc.last_assessment_id = snap.snapshot_id
                pc.observation_count = (pc.observation_count or 0) + 1
                pc.anchor_evidence_ids = sorted(set(pc.anchor_evidence_ids or []) | set(curr_map))
                pc.updated_at = _now()
                matched_pc_ids.add(pc_id)
            else:
                pc_id = "pclaim-" + _h(entity_id, claim.get("claim_type"), _norm(claim["claim_text"]), claim["related_event_ids"][0])[:12]
                existing_same = self.db.query(PersistentClaim).filter(PersistentClaim.persistent_claim_id == pc_id).first()
                if existing_same is not None:  # extremely unlikely hash collision; keep a suffix
                    pc_id = pc_id + "-" + uuid.uuid4().hex[:4]
                pc = PersistentClaim(
                    persistent_claim_id=pc_id, entity_id=entity_id, data_nature=data_nature,
                    canonical_proposition=claim["claim_text"], claim_type=claim.get("claim_type") or "other_risk_event",
                    risk_dimension=claim.get("related_dimension"), event_type=(claim.get("related_event") or {}).get("event_type"),
                    anchor_event_ids=list(claim["related_event_ids"]), anchor_evidence_ids=sorted(curr_map),
                    first_observed_at=ci.as_utc(claim.get("first_observed_time")) or observed_at,
                    last_observed_at=observed_at, first_assessment_id=snap.snapshot_id, last_assessment_id=snap.snapshot_id,
                    current_lifecycle_status="NEW", latest_verification_status=claim["verification_status"],
                    latest_claim_id=claim["claim_id"], identity_confidence=match["certainty"] if match["certainty"] is not None else 1.0,
                    match_certainty=match["certainty"] if match["certainty"] is not None else 1.0,
                    match_basis=match["basis"], observation_count=1,
                )
                self.db.add(pc)
                self.db.flush()
                resolution_evidence_new = bool(self._has_resolution_evidence(claim, scope))
                change_types = ["NEW_CLAIM"]
                if match["match_result"] in ("POSSIBLE_MATCH", "UNCERTAIN"):
                    change_types.append("UNCERTAIN_MATCH")
                if resolution_evidence_new:
                    change_types.append("RESOLVED")
                rules_new = ["L1_FIRST_OBSERVATION_NEW_CLAIM", f"IDENTITY_MATCH:{match['match_result']}"]
                if match["match_result"] in ("POSSIBLE_MATCH", "UNCERTAIN"):
                    rules_new.append("L2_IDENTITY_NOT_AUTO_MERGED")
                if resolution_evidence_new:
                    rules_new.append("L8_RESOLUTION_EVIDENCE_RECORDED")
                explanation = (
                    f"First observation of a new persistent claim ({pc_id}) at assessment {snap.snapshot_id}: {claim['claim_text']} "
                    f"Verification status: {claim['verification_status_label']}. Identity match result: {match['match_result']}."
                )
                if match["match_result"] in ("POSSIBLE_MATCH", "UNCERTAIN"):
                    explanation += " A candidate existing persistent claim was retained for review but NOT merged (no stable event ID match)."
                if resolution_evidence_new:
                    explanation += " Explicit resolution evidence is recorded (resolution marker in the recorded verification notes) → lifecycle RESOLVED."
                ev_changes = self._evidence_diff({}, curr_map)
                obs = ClaimObservation(
                    observation_id=new_obs_id, persistent_claim_id=pc_id, entity_id=entity_id, assessment_id=snap.snapshot_id,
                    assessment_index=index, observed_at=observed_at, observation_result="OBSERVED",
                    verification_status=claim["verification_status"], lifecycle_status_before=None,
                    lifecycle_status_after=("RESOLVED" if resolution_evidence_new else "NEW"),
                    lifecycle_transition=("RESOLVED" if resolution_evidence_new else "NEW_CLAIM"), change_types=change_types, evidence_changes=ev_changes,
                    evidence_status_summary=summary, event_ids=list(claim["related_event_ids"]), evidence_ids=[r["evidence_id"] for r in ev_rows],
                    claim_id=claim["claim_id"], claim_text=claim["claim_text"], match_result=match["match_result"],
                    match_certainty=match["certainty"], match_basis=match["basis"], coverage_status="COVERED",
                    observation_basis=basis_label, resolution_applied=resolution_evidence_new,
                    rules_applied=rules + rules_new, limitations=limitations, change_explanation=explanation,
                )
                self.db.add(obs)
                self._add_evidence_snapshot(new_obs_id, pc_id, ev_rows, observed_at, snap.snapshot_id)
                if resolution_evidence_new:
                    pc.current_lifecycle_status = "RESOLVED"
                matched_pc_ids.add(pc_id)

        # not observed claims: existing persistent claims (created before this assessment) without an observation now
        all_pcs = self.db.query(PersistentClaim).filter(PersistentClaim.entity_id == entity_id).order_by(PersistentClaim.id).all()
        for pc in all_pcs:
            if pc.persistent_claim_id in matched_pc_ids or pc.first_assessment_id == snap.snapshot_id:
                continue
            dim = pc.risk_dimension
            covered = bool(recorded and dim in DIMENSION_KEYS and scores.get(dim) is not None)
            coverage_status = "COVERED" if covered else "INSUFFICIENT_COVERAGE"
            prev_obs_list = self._observations(pc.persistent_claim_id)
            prev_lifecycle = pc.current_lifecycle_status
            # consecutive covered not-observed count including this one
            consecutive = 1 if covered else 0
            if covered:
                for o in reversed(prev_obs_list):
                    if o.observation_result == "NOT_OBSERVED" and o.coverage_status == "COVERED":
                        consecutive += 1
                    else:
                        break
            resolution = self._resolution_for(pc.persistent_claim_id, index, rows)
            if resolution is not None:
                self._mark_resolution_effective(resolution, snap)
            rules_n = []
            if resolution is not None:
                lifecycle_after = "RESOLVED"
                transition = "NOT_OBSERVED"
                change_types = ["NOT_OBSERVED"]
                rules_n.append("L9_RESOLVED_PERSISTS_NOT_OBSERVED")
                explanation = (
                    f"Persistent claim {pc.persistent_claim_id} was not observed at assessment {snap.snapshot_id}. "
                    "It has a recorded RESOLVED result, so the lifecycle stays RESOLVED (not INACTIVE)."
                )
            elif covered and consecutive >= INACTIVE_AFTER_CONSECUTIVE_COVERED_NOT_OBSERVED and prev_lifecycle not in ("RESOLVED", "INACTIVE"):
                lifecycle_after = "INACTIVE"
                transition = "INACTIVE"
                change_types = ["INACTIVE"]
                rules_n.extend(["L4_NOT_OBSERVED_COVERED", f"L3_CONSECUTIVE_COVERED_NOT_OBSERVED_GE_{INACTIVE_AFTER_CONSECUTIVE_COVERED_NOT_OBSERVED}"])
                explanation = (
                    f"Persistent claim {pc.persistent_claim_id} was not observed in {consecutive} consecutive assessments with sufficient coverage "
                    f"(dimension {dim} available in the recorded assessment context). System rule: >= {INACTIVE_AFTER_CONSECUTIVE_COVERED_NOT_OBSERVED} "
                    "consecutive covered non-observations -> INACTIVE. This is a system analysis rule, not an approved risk methodology."
                )
            else:
                lifecycle_after = prev_lifecycle
                transition = "NOT_OBSERVED"
                change_types = ["NOT_OBSERVED"] + ([] if covered else ["INSUFFICIENT_COVERAGE"])
                rules_n.append("L4_NOT_OBSERVED_COVERED" if covered else "L5_NOT_OBSERVED_INSUFFICIENT_COVERAGE")
                if covered:
                    explanation = (
                        f"Persistent claim {pc.persistent_claim_id} was not observed at assessment {snap.snapshot_id}. Coverage is sufficient "
                        f"(dimension {dim} available in the recorded context); this is the {consecutive} covered non-observation(s) in a row "
                        f"(< {INACTIVE_AFTER_CONSECUTIVE_COVERED_NOT_OBSERVED} required for INACTIVE). Lifecycle remains {prev_lifecycle}; "
                        "a claim not appearing is NOT treated as resolved."
                    )
                else:
                    explanation = (
                        f"Persistent claim {pc.persistent_claim_id} was not observed at assessment {snap.snapshot_id}, but coverage is INSUFFICIENT "
                        f"(no recorded context or dimension {dim} has no available score), so the absence cannot be interpreted: NOT_OBSERVED with "
                        f"INSUFFICIENT_COVERAGE, lifecycle remains {prev_lifecycle}. Missing data is never treated as the risk disappearing."
                    )
            obs = ClaimObservation(
                observation_id="cobs-" + uuid.uuid4().hex[:12], persistent_claim_id=pc.persistent_claim_id, entity_id=entity_id,
                assessment_id=snap.snapshot_id, assessment_index=index, observed_at=observed_at, observation_result="NOT_OBSERVED",
                verification_status=None, lifecycle_status_before=prev_lifecycle, lifecycle_status_after=lifecycle_after,
                lifecycle_transition=transition, change_types=change_types, evidence_changes=self._evidence_diff({}, {}),
                evidence_status_summary=None, event_ids=[], evidence_ids=[], claim_id=None, claim_text=None,
                match_result="NOT_APPLICABLE", match_certainty=None, match_basis=None, coverage_status=coverage_status,
                observation_basis="NOT_OBSERVED", resolution_applied=resolution is not None,
                rules_applied=rules_n, limitations=list(base_limits) + [
                    "NOT_OBSERVED is an observation result / change type; it does not by itself resolve, invalidate or lower the claim."
                ],
                change_explanation=explanation,
            )
            self.db.add(obs)
            pc.current_lifecycle_status = lifecycle_after
            pc.last_assessment_id = snap.snapshot_id
            pc.observation_count = (pc.observation_count or 0) + 1
            pc.updated_at = _now()

    def _add_evidence_snapshot(self, observation_id: str, persistent_claim_id: str, rows: list[dict], observed_at: datetime, _snapshot_id: str) -> None:
        for r in rows:
            self.db.add(ClaimObservationEvidence(
                observation_id=observation_id, persistent_claim_id=persistent_claim_id, evidence_id=r["evidence_id"],
                event_id=r["event_id"], source_id=r["source_id"], source_name=r["source_name"], source_url=r["source_url"],
                evidence_status_at_observation=r["evidence_status_at_observation"], evidence_relationship=r["evidence_relationship"],
                source_independence=r["source_independence"], independence_status=r["independence_status"],
                provenance_reference=r["provenance_reference"], observed_at=observed_at,
            ))

    def _contradicted_before(self, obs_list: list[ClaimObservation]) -> set[str]:
        ids: set[str] = set()
        for o in obs_list:
            if o.observation_result != "OBSERVED":
                continue
            for r in self._obs_evidence_rows(o.observation_id):
                if r.evidence_relationship == "CONTRADICTING":
                    ids.add(r.evidence_id)
        return ids

    # ------------------------------------------------------------------ lifecycle transitions (observed)
    def _decide_observed_transition(self, *, prev_obs: ClaimObservation | None, prev_map: dict[str, dict], curr_map: dict[str, dict],
                                    verification_status: str, lifecycle_before: str, resolution_active: bool,
                                    ever_contradicted: set[str] | None = None) -> dict:
        changes = self._evidence_diff(prev_map, curr_map, ever_contradicted)
        rules: list[str] = []
        change_types: list[str] = []
        prev_ver = prev_obs.verification_status if prev_obs is not None else None
        status_change = None
        if prev_ver is not None and prev_ver != verification_status:
            if STATUS_RANK.get(verification_status, 0) > STATUS_RANK.get(prev_ver, 0):
                status_change = "STATUS_UPGRADED"
            elif STATUS_RANK.get(verification_status, 0) < STATUS_RANK.get(prev_ver, 0):
                status_change = "STATUS_DOWNGRADED"
        if changes["contradiction_added"]:
            change_types.append("CONTRADICTION_ADDED"); rules.append("L10_CONTRADICTION_ADDED")
        if changes["conflict_resolved"]:
            change_types.append("CONFLICT_RESOLVED"); rules.append("L12_CONFLICT_RESOLVED_EXPLICIT_REVERIFICATION")
        elif changes["contradiction_removed"]:
            change_types.append("CONTRADICTION_REMOVED"); rules.append("L11_CONTRADICTION_REMOVED_NOT_RESOLVED")
        if status_change:
            change_types.append(status_change); rules.append(f"L6_{status_change}")
        if not change_types and (changes["new"] or changes["removed"] or changes["status_changed"]):
            change_types.append("EVIDENCE_CHANGED"); rules.append("L13_EVIDENCE_CHANGED_STATUS_UNCHANGED")

        if resolution_active:
            lifecycle_after = "RESOLVED"
            if lifecycle_before != "RESOLVED":
                change_types.insert(0, "RESOLVED")
                transition = "RESOLVED"
            else:
                transition = "CONTINUING_CLAIM"
                if not change_types:
                    change_types = ["CONTINUING_CLAIM"]
        else:
            lifecycle_after = VERIFICATION_TO_LIFECYCLE.get(verification_status, "UNCERTAIN")
            if not change_types:
                change_types = ["CONTINUING_CLAIM"]
                rules.append("L14_CONTINUING_NO_CHANGE")
            transition = min(change_types, key=lambda t: CHANGE_PRIORITY.index(t) if t in CHANGE_PRIORITY else 99)

        # concise deterministic explanation with the concrete evidence basis
        parts = []
        if prev_ver is None:
            parts.append(f"Observed with verification status {verification_status}.")
        elif prev_ver == verification_status:
            parts.append(f"Verification status unchanged ({verification_status}).")
        else:
            parts.append(f"Verification status changed {prev_ver} → {verification_status}.")
        if prev_obs is None:
            parts.append("First recorded observation in a matched persistent claim (previous assessment had not observed it).")
        if changes["new"]:
            parts.append(f"New evidence: {', '.join(changes['new'])}.")
        if changes["removed"]:
            parts.append(f"Evidence no longer associated with the claim (not revoked): {', '.join(changes['removed'])}.")
        if changes["status_changed"]:
            parts.append("Evidence status changed: " + "; ".join(f"{c['evidence_id']} {c['from']} → {c['to']}" for c in changes["status_changed"]) + ".")
        if changes["contradiction_added"]:
            parts.append(f"Contradicting evidence added: {', '.join(changes['contradiction_added'])}.")
        if changes["conflict_resolved"]:
            parts.append(
                f"Previously contradicting evidence {', '.join(changes['conflict_resolved'])} is now recorded as supportive — "
                "the contradiction is explicitly resolved by the recorded re-verification (CONFLICT_RESOLVED)."
            )
        elif changes["contradiction_removed"]:
            parts.append(
                f"Previously contradicting evidence {', '.join(changes['contradiction_removed'])} is no longer observed. "
                "That is CONTRADICTION_REMOVED, not CONFLICT_RESOLVED: there is no explicit resolution evidence/result."
            )
        if resolution_active:
            parts.append("An explicit recorded resolution applies to this claim → lifecycle RESOLVED.")
        parts.append(f"Lifecycle: {lifecycle_before} → {lifecycle_after} ({transition}).")
        return {
            "lifecycle_after": lifecycle_after, "transition": transition, "change_types": change_types,
            "evidence_changes": changes, "rules": rules, "explanation": " ".join(parts),
        }

    # ------------------------------------------------------------------ serializers
    @staticmethod
    def _iso(dt: datetime | None) -> str | None:
        return ci.iso(dt)

    def observation_dict(self, o: ClaimObservation, include_evidence: bool = False) -> dict:
        out = {
            "observation_id": o.observation_id, "persistent_claim_id": o.persistent_claim_id, "entity_id": o.entity_id,
            "assessment_id": o.assessment_id, "assessment_index": o.assessment_index, "observed_at": self._iso(o.observed_at),
            "observation_result": o.observation_result, "verification_status": o.verification_status,
            "lifecycle_status_before": o.lifecycle_status_before, "lifecycle_status_after": o.lifecycle_status_after,
            "lifecycle_transition": o.lifecycle_transition, "change_types": o.change_types or [],
            "evidence_changes": o.evidence_changes or {"new": [], "removed": [], "status_changed": [], "contradiction_added": [], "contradiction_removed": [], "conflict_resolved": []},
            "evidence_status_summary": o.evidence_status_summary, "event_ids": o.event_ids or [], "evidence_ids": o.evidence_ids or [],
            "claim_id": o.claim_id, "claim_text": o.claim_text, "match_result": o.match_result, "match_certainty": o.match_certainty,
            "match_basis": o.match_basis, "coverage_status": o.coverage_status, "observation_basis": o.observation_basis,
            "resolution_applied": o.resolution_applied, "rules_applied": o.rules_applied or [], "limitations": o.limitations or [],
            "change_explanation": o.change_explanation, "created_at": self._iso(o.created_at),
        }
        if include_evidence:
            out["evidence_snapshot"] = [self.evidence_snapshot_dict(r) for r in self._obs_evidence_rows(o.observation_id)]
        return out

    @staticmethod
    def evidence_snapshot_dict(r: ClaimObservationEvidence) -> dict:
        return {
            "observation_id": r.observation_id, "evidence_id": r.evidence_id, "event_id": r.event_id, "source_id": r.source_id,
            "source_name": r.source_name, "source_url": r.source_url,
            "evidence_status_at_observation": r.evidence_status_at_observation, "evidence_relationship": r.evidence_relationship,
            "source_independence": r.source_independence, "independence_status": r.independence_status,
            "provenance_reference": r.provenance_reference or {}, "observed_at": ClaimIntelligenceService._iso(r.observed_at),
        }

    def pc_dict(self, pc: PersistentClaim, include_latest: bool = True) -> dict:
        canon_id, linked_ids = self._canonical_info(pc.persistent_claim_id)
        out = {
            "persistent_claim_id": pc.persistent_claim_id, "entity_id": pc.entity_id, "data_nature": pc.data_nature,
            "canonical_persistent_claim_id": canon_id, "linked_persistent_claim_ids": linked_ids,
            "canonical_proposition": pc.canonical_proposition, "claim_type": pc.claim_type, "risk_dimension": pc.risk_dimension,
            "event_type": pc.event_type, "anchor_event_ids": pc.anchor_event_ids or [], "anchor_evidence_ids": pc.anchor_evidence_ids or [],
            "first_observed_at": self._iso(pc.first_observed_at), "last_observed_at": self._iso(pc.last_observed_at),
            "first_assessment_id": pc.first_assessment_id, "last_assessment_id": pc.last_assessment_id,
            "current_lifecycle_status": pc.current_lifecycle_status, "latest_verification_status": pc.latest_verification_status,
            "latest_claim_id": pc.latest_claim_id, "identity_confidence": pc.identity_confidence, "match_certainty": pc.match_certainty,
            "match_basis": pc.match_basis, "observation_count": pc.observation_count,
            "created_at": self._iso(pc.created_at), "updated_at": self._iso(pc.updated_at),
        }
        if include_latest:
            obs = self._observations(pc.persistent_claim_id)
            latest = obs[-1] if obs else None
            out["latest_observation"] = self.observation_dict(latest, include_evidence=True) if latest else None
            out["change_types_latest"] = (latest.change_types if latest else []) or []
            out["change_type_latest"] = (latest.lifecycle_transition if latest else None)
        return out

    # ------------------------------------------------------------------ public read APIs
    def _all_entities_with_snapshots(self) -> list[str]:
        return [r[0] for r in self.db.query(AssessmentSnapshot.entity_id).distinct().all()]

    def list_persistent(self, entity_id: str | None = None, lifecycle_status: str | None = None, dimension: str | None = None,
                        change_type: str | None = None, assessment_id: str | None = None, limit: int = 200, offset: int = 0) -> dict:
        if entity_id:
            self.ensure_processed(entity_id)
            entities = [entity_id]
        else:
            entities = self._all_entities_with_snapshots()
            for e in entities:
                self.ensure_processed(e)
        q = self.db.query(PersistentClaim)
        if entity_id:
            q = q.filter(PersistentClaim.entity_id == entity_id)
        if lifecycle_status:
            q = q.filter(PersistentClaim.current_lifecycle_status == lifecycle_status)
        if dimension:
            q = q.filter(PersistentClaim.risk_dimension == dimension)
        rows = q.order_by(PersistentClaim.id).all()
        items = []
        for pc in rows:
            d = self.pc_dict(pc)
            latest = d.get("latest_observation")
            ct = set(d["change_types_latest"])
            if change_type and change_type not in ct:
                continue
            if assessment_id:
                obs = self.db.query(ClaimObservation).filter(
                    ClaimObservation.persistent_claim_id == pc.persistent_claim_id, ClaimObservation.assessment_id == assessment_id
                ).first()
                if obs is None:
                    continue
                d["assessment_observation"] = self.observation_dict(obs)
            items.append(d)
        total = len(items)
        return {
            "items": items[offset: offset + limit], "total": total, "limit": limit, "offset": offset,
            "rules_version": CLAIM_LIFECYCLE_RULES_VERSION,
        }

    def persistent_detail(self, persistent_claim_id: str) -> dict:
        pc = self._pc_by_id(persistent_claim_id)
        self.ensure_processed(pc.entity_id)
        self.db.refresh(pc)
        obs = self._observations(persistent_claim_id)
        d = self.pc_dict(pc, include_latest=False)
        d["observations"] = [self.observation_dict(o, include_evidence=True) for o in obs]
        d["latest_observation"] = self.observation_dict(obs[-1], include_evidence=True) if obs else None
        d["evidence_evolution"] = self.evidence_evolution(persistent_claim_id)["evidence_timeline"]
        d["timeline"] = self.timeline(persistent_claim_id)["events"]
        resolved = (
            self.db.query(ClaimResolutionRecord)
            .filter(ClaimResolutionRecord.persistent_claim_id == persistent_claim_id)
            .order_by(ClaimResolutionRecord.id).all()
        )
        d["resolution_records"] = [self.resolution_dict(r) for r in resolved]
        canon_id, linked_ids = self._canonical_info(persistent_claim_id)
        d["canonical"] = {
            "canonical_persistent_claim_id": canon_id,
            "linked_persistent_claim_ids": linked_ids,
            "linked_claims": [self.pc_dict(p, include_latest=False) for p in self._linked_claims(linked_ids)],
            "note": "Human-confirmed canonical relationship (CONFIRM_MATCH). The linked persistent claim keeps its own id, observations and evidence history — nothing was merged or rewritten.",
        }
        d["limitations"] = [
            "Lifecycle is a projection over immutable observations; it never changes the Risk Score or Evidence Confidence.",
            "NOT_OBSERVED does not mean RESOLVED; RESOLVED requires a recorded resolution result or explicit resolution evidence.",
            "INACTIVE requires sufficient coverage for 2 consecutive non-observations (system analysis rule, not an approved methodology).",
        ]
        return d

    def observations(self, persistent_claim_id: str) -> dict:
        pc = self._pc_by_id(persistent_claim_id)
        self.ensure_processed(pc.entity_id)
        obs = self._observations(persistent_claim_id)
        return {
            "persistent_claim_id": persistent_claim_id, "entity_id": pc.entity_id,
            "observations": [self.observation_dict(o) for o in obs],
        }

    # ------------------------------------------------------------------ pairwise comparison
    def pairwise(self, entity_id: str, previous_assessment_id: str | None, current_assessment_id: str | None) -> dict:
        self.ensure_processed(entity_id)
        rows = self._snapshots(entity_id)
        if not rows:
            raise LookupError(f"no assessment snapshot recorded for entity: {entity_id}")
        by_id = {r.snapshot_id: (i, r) for i, r in enumerate(rows, start=1)}
        if previous_assessment_id or current_assessment_id:
            if not previous_assessment_id or not current_assessment_id:
                raise ValueError("both previous_assessment_id and current_assessment_id are required")
            if previous_assessment_id not in by_id or current_assessment_id not in by_id:
                raise ValueError("assessment snapshot not found for this entity")
            prev_idx, prev_snap = by_id[previous_assessment_id]
            curr_idx, curr_snap = by_id[current_assessment_id]
            if prev_idx >= curr_idx:
                raise ValueError("previous_assessment_id must be earlier than current_assessment_id")
        else:
            if len(rows) < 2:
                raise ValueError("at least two assessments are required for a pairwise comparison (provide explicit ids or add another assessment)")
            prev_idx, prev_snap = len(rows) - 1, rows[-2]
            curr_idx, curr_snap = len(rows), rows[-1]

        obs_rows = self.db.query(ClaimObservation).filter(ClaimObservation.entity_id == entity_id).all()
        obs_by_assess: dict[str, dict[str, ClaimObservation]] = {}
        for o in obs_rows:
            obs_by_assess.setdefault(o.assessment_id, {})[o.persistent_claim_id] = o
        a_map = obs_by_assess.get(prev_snap.snapshot_id, {})
        b_map = obs_by_assess.get(curr_snap.snapshot_id, {})
        pcs = self.db.query(PersistentClaim).filter(PersistentClaim.entity_id == entity_id).order_by(PersistentClaim.id).all()
        ev_maps: dict[str, dict[str, dict]] = {}

        def evmap(obs: ClaimObservation | None) -> dict[str, dict]:
            if obs is None or obs.observation_result != "OBSERVED":
                return {}
            if obs.observation_id not in ev_maps:
                ev_maps[obs.observation_id] = self._obs_evidence_map(obs.observation_id)
            return ev_maps[obs.observation_id]

        existing_at_current = {r.snapshot_id for r in rows[:curr_idx]}
        total_claims_in_current = sum(1 for pc in pcs if (pc.first_assessment_id or "") in existing_at_current)
        changes = []
        for pc in pcs:
            a = a_map.get(pc.persistent_claim_id)
            b = b_map.get(pc.persistent_claim_id)
            if b is None:
                continue  # persistent claim did not exist yet at the current assessment
            first_idx = by_id.get(pc.first_assessment_id or "", (10 ** 9, None))[0]
            ev_b = evmap(b)
            if first_idx > prev_idx:
                # claim created after (or at) the previous assessment -> new relative to previous
                if b.observation_result == "OBSERVED":
                    ev_changes = self._evidence_diff({}, ev_b)
                    types = ["NEW_CLAIM"] + (["UNCERTAIN_MATCH"] if b.match_result in ("POSSIBLE_MATCH", "UNCERTAIN") else [])
                else:
                    ev_changes = self._evidence_diff({}, {})
                    types = ["NEW_CLAIM"]
                primary = "UNCERTAIN_MATCH" if "UNCERTAIN_MATCH" in types else "NEW_CLAIM"
                entry = {
                    "persistent_claim_id": pc.persistent_claim_id, "claim": pc.canonical_proposition, "claim_type": pc.claim_type,
                    "dimension": pc.risk_dimension, "event_type": pc.event_type,
                    "previous_status": None, "current_status": b.verification_status,
                    "previous_lifecycle": None, "current_lifecycle": b.lifecycle_status_after,
                    "change_type": primary, "change_types": types,
                    "evidence_changes": ev_changes, "new_evidence_ids": ev_changes["new"], "removed_evidence_ids": ev_changes["removed"],
                    "match_result": b.match_result, "match_certainty": b.match_certainty, "match_basis": b.match_basis,
                    "coverage_status": b.coverage_status, "previous_coverage_status": None,
                    "first_observed_at": self._iso(pc.first_observed_at), "last_observed_at": self._iso(pc.last_observed_at),
                    "change_explanation": (
                        f"New persistent claim first observed at assessment {curr_snap.snapshot_id} (verification {b.verification_status or 'NOT_OBSERVED'}"
                        + (f", identity match {b.match_result}" if b.match_result in ("POSSIBLE_MATCH", "UNCERTAIN") else "") + ")."
                    ),
                    "rules_applied": list(b.rules_applied or []), "limitations": list(b.limitations or []),
                }
                changes.append(entry)
                continue
            if a is None:
                continue
            if a.observation_result == "NOT_OBSERVED" and b.observation_result == "NOT_OBSERVED":
                lifecycle_changed = a.lifecycle_status_after != b.lifecycle_status_after
                # keep claims whose absence cannot be interpreted (insufficient coverage) visible in every comparison
                if not lifecycle_changed and b.coverage_status != "INSUFFICIENT_COVERAGE":
                    continue
                types = ["INACTIVE"] if b.lifecycle_transition == "INACTIVE" else (["NOT_OBSERVED"] + (["INSUFFICIENT_COVERAGE"] if b.coverage_status != "COVERED" else []))
                entry = {
                    "persistent_claim_id": pc.persistent_claim_id, "claim": pc.canonical_proposition, "claim_type": pc.claim_type,
                    "dimension": pc.risk_dimension, "event_type": pc.event_type,
                    "previous_status": None, "current_status": None,
                    "previous_lifecycle": a.lifecycle_status_after, "current_lifecycle": b.lifecycle_status_after,
                    "change_type": types[0], "change_types": types,
                    "evidence_changes": self._evidence_diff({}, {}), "new_evidence_ids": [], "removed_evidence_ids": [],
                    "match_result": b.match_result, "match_certainty": b.match_certainty, "match_basis": b.match_basis,
                    "coverage_status": b.coverage_status, "previous_coverage_status": a.coverage_status,
                    "first_observed_at": self._iso(pc.first_observed_at), "last_observed_at": self._iso(pc.last_observed_at),
                    "change_explanation": f"Not observed at both assessments; lifecycle {a.lifecycle_status_after} → {b.lifecycle_status_after} (coverage: {b.coverage_status}).",
                    "rules_applied": list(b.rules_applied or []), "limitations": list(b.limitations or []),
                }
                changes.append(entry)
                continue
            if a.observation_result == "OBSERVED" and b.observation_result == "NOT_OBSERVED":
                types = ["NOT_OBSERVED"]
                if b.lifecycle_transition == "INACTIVE" and a.lifecycle_status_after != "INACTIVE":
                    types.append("INACTIVE")
                if b.coverage_status != "COVERED":
                    types.append("INSUFFICIENT_COVERAGE")
                primary = "INACTIVE" if "INACTIVE" in types else "NOT_OBSERVED"
                entry = {
                    "persistent_claim_id": pc.persistent_claim_id, "claim": pc.canonical_proposition, "claim_type": pc.claim_type,
                    "dimension": pc.risk_dimension, "event_type": pc.event_type,
                    "previous_status": a.verification_status, "current_status": None,
                    "previous_lifecycle": a.lifecycle_status_after, "current_lifecycle": b.lifecycle_status_after,
                    "change_type": primary, "change_types": types,
                    "evidence_changes": self._evidence_diff(evmap(a), {}), "new_evidence_ids": [], "removed_evidence_ids": sorted(evmap(a)),
                    "match_result": b.match_result, "match_certainty": b.match_certainty, "match_basis": b.match_basis,
                    "coverage_status": b.coverage_status, "previous_coverage_status": a.coverage_status,
                    "first_observed_at": self._iso(pc.first_observed_at), "last_observed_at": self._iso(pc.last_observed_at),
                    "change_explanation": b.change_explanation,
                    "rules_applied": list(b.rules_applied or []), "limitations": list(b.limitations or []),
                }
                changes.append(entry)
                continue
            if a.observation_result == "NOT_OBSERVED" and b.observation_result == "OBSERVED":
                ev_changes = self._evidence_diff({}, ev_b)
                entry = {
                    "persistent_claim_id": pc.persistent_claim_id, "claim": pc.canonical_proposition, "claim_type": pc.claim_type,
                    "dimension": pc.risk_dimension, "event_type": pc.event_type,
                    "previous_status": None, "current_status": b.verification_status,
                    "previous_lifecycle": a.lifecycle_status_after, "current_lifecycle": b.lifecycle_status_after,
                    "change_type": "CONTINUING_CLAIM", "change_types": ["CONTINUING_CLAIM"] + (["EVIDENCE_CHANGED"] if (ev_changes["new"] or ev_changes["removed"] or ev_changes["status_changed"]) else []),
                    "evidence_changes": ev_changes, "new_evidence_ids": ev_changes["new"], "removed_evidence_ids": ev_changes["removed"],
                    "match_result": b.match_result, "match_certainty": b.match_certainty, "match_basis": b.match_basis,
                    "coverage_status": b.coverage_status, "previous_coverage_status": a.coverage_status,
                    "first_observed_at": self._iso(pc.first_observed_at), "last_observed_at": self._iso(pc.last_observed_at),
                    "change_explanation": f"Not observed at the previous assessment (coverage {a.coverage_status}); observed again at {curr_snap.snapshot_id} with verification {b.verification_status}.",
                    "rules_applied": list(b.rules_applied or []), "limitations": list(b.limitations or []),
                }
                changes.append(entry)
                continue

            # both observed
            ev_a, ev_b2 = evmap(a), ev_b
            earlier_obs = [
                o for o in obs_rows
                if o.persistent_claim_id == pc.persistent_claim_id and o.observation_result == "OBSERVED" and o.assessment_index <= prev_idx
            ]
            earlier_obs.sort(key=lambda o: o.assessment_index)
            ever_contra_pair = self._contradicted_before(earlier_obs)
            ev_changes = self._evidence_diff(ev_a, ev_b2, ever_contra_pair)
            types: list[str] = []
            if ev_changes["contradiction_added"]:
                types.append("CONTRADICTION_ADDED")
            if ev_changes["conflict_resolved"]:
                types.append("CONFLICT_RESOLVED")
            elif ev_changes["contradiction_removed"]:
                types.append("CONTRADICTION_REMOVED")
            if a.verification_status != b.verification_status:
                if STATUS_RANK.get(b.verification_status or "", 0) > STATUS_RANK.get(a.verification_status or "", 0):
                    types.append("STATUS_UPGRADED")
                else:
                    types.append("STATUS_DOWNGRADED")
            if b.resolution_applied and not a.resolution_applied:
                types.append("RESOLVED")
            if not types and (ev_changes["new"] or ev_changes["removed"] or ev_changes["status_changed"]):
                types.append("EVIDENCE_CHANGED")
            if not types:
                types = ["CONTINUING_CLAIM"]
            primary = min(types, key=lambda t: CHANGE_PRIORITY.index(t) if t in CHANGE_PRIORITY else 99)
            explanation = self._change_explanation(types, a, b, ev_changes)
            entry = {
                "persistent_claim_id": pc.persistent_claim_id, "claim": pc.canonical_proposition, "claim_type": pc.claim_type,
                "dimension": pc.risk_dimension, "event_type": pc.event_type,
                "previous_status": a.verification_status, "current_status": b.verification_status,
                "previous_lifecycle": a.lifecycle_status_after, "current_lifecycle": b.lifecycle_status_after,
                "change_type": primary, "change_types": types,
                "evidence_changes": ev_changes, "new_evidence_ids": ev_changes["new"], "removed_evidence_ids": ev_changes["removed"],
                "match_result": b.match_result, "match_certainty": b.match_certainty, "match_basis": b.match_basis,
                "coverage_status": b.coverage_status, "previous_coverage_status": a.coverage_status,
                "first_observed_at": self._iso(pc.first_observed_at), "last_observed_at": self._iso(pc.last_observed_at),
                "change_explanation": explanation,
                "rules_applied": sorted(set(list(a.rules_applied or []) + list(b.rules_applied or []))),
                "limitations": list(dict.fromkeys(list(a.limitations or []) + list(b.limitations or []))),
            }
            changes.append(entry)

        # sort: primary change priority then dimension then claim
        changes.sort(key=lambda c: (CHANGE_PRIORITY.index(c["change_type"]) if c["change_type"] in CHANGE_PRIORITY else 99,
                                    DIMENSION_KEYS.index(c["dimension"]) if c["dimension"] in DIMENSION_KEYS else 99, c["persistent_claim_id"]))

        def has(c: dict, t: str) -> bool:
            return t in c["change_types"]

        claims_summary = {
            "total_claims_in_current": total_claims_in_current,
            "new_claims": sum(1 for c in changes if has(c, "NEW_CLAIM")),
            "continuing_claims": sum(1 for c in changes if has(c, "CONTINUING_CLAIM") or has(c, "STATUS_UPGRADED") or has(c, "STATUS_DOWNGRADED") or has(c, "CONTRADICTION_ADDED") or has(c, "CONTRADICTION_REMOVED") or has(c, "CONFLICT_RESOLVED") or has(c, "EVIDENCE_CHANGED") or has(c, "RESOLVED")),
            "status_changed": sum(1 for c in changes if has(c, "STATUS_UPGRADED") or has(c, "STATUS_DOWNGRADED")),
            "newly_supported": sum(1 for c in changes if c["current_status"] == "SUPPORTED" and c["previous_status"] != "SUPPORTED"),
            "newly_contradicted": sum(1 for c in changes if c["current_status"] == "CONTRADICTED" and c["previous_status"] != "CONTRADICTED"),
            "contradiction_added": sum(1 for c in changes if has(c, "CONTRADICTION_ADDED")),
            "contradiction_removed": sum(1 for c in changes if has(c, "CONTRADICTION_REMOVED") or has(c, "CONFLICT_RESOLVED")),
            "conflict_resolved": sum(1 for c in changes if has(c, "CONFLICT_RESOLVED")),
            "resolved": sum(1 for c in changes if has(c, "RESOLVED")),
            "inactive": sum(1 for c in changes if has(c, "INACTIVE")),
            "not_observed": sum(1 for c in changes if has(c, "NOT_OBSERVED")),
            "insufficient_coverage": sum(1 for c in changes if has(c, "INSUFFICIENT_COVERAGE")),
            "uncertain_matches": sum(1 for c in changes if has(c, "UNCERTAIN_MATCH") or c["match_result"] in ("POSSIBLE_MATCH", "UNCERTAIN")),
            "evidence_changed": sum(1 for c in changes if c["new_evidence_ids"] or c["removed_evidence_ids"] or c["evidence_changes"]["status_changed"]),
        }

        def aggregate(field: str) -> list:
            vals: list = []
            for c in changes:
                vals.extend(c["evidence_changes"].get(field, []))
            seen, out = set(), []
            for v in vals:
                key = v if isinstance(v, str) else v.get("evidence_id")
                if key not in seen:
                    seen.add(key); out.append(v)
            return out

        evidence_summary = {f: aggregate(f) for f in ("new", "removed", "status_changed", "contradiction_added", "contradiction_removed", "conflict_resolved")}

        prev_meta = ci.snapshot_meta(_snapshot_dict(prev_snap))
        curr_meta = ci.snapshot_meta(_snapshot_dict(curr_snap))
        prev_score, curr_score = ci.num(prev_snap.risk_score), ci.num(curr_snap.risk_score)
        delta = (curr_score - prev_score) if (prev_score is not None and curr_score is not None) else None
        direction = ci.direction_of(delta)
        p_w, c_w = ci.snapshot_weights(_snapshot_dict(prev_snap)), ci.snapshot_weights(_snapshot_dict(curr_snap))
        weights_changed = any(abs(c_w[k] - p_w[k]) > 1e-9 for k in DIMENSION_KEYS)
        prev_ctx = self.db.query(AssessmentContextSnapshot).filter(AssessmentContextSnapshot.snapshot_id == prev_snap.snapshot_id).first()
        curr_ctx = self.db.query(AssessmentContextSnapshot).filter(AssessmentContextSnapshot.snapshot_id == curr_snap.snapshot_id).first()
        prev_ctx_status = "RECORDED_CONTEXT" if prev_ctx is not None else "LEGACY_CONTEXT_UNAVAILABLE"
        curr_ctx_status = "RECORDED_CONTEXT" if curr_ctx is not None else "LEGACY_CONTEXT_UNAVAILABLE"
        substantive = bool(changes)
        unchanged_but_claims_changed = (direction == "UNCHANGED") and (
            any(has(c, t) for c in changes for t in ("NEW_CLAIM", "STATUS_UPGRADED", "STATUS_DOWNGRADED", "CONTRADICTION_ADDED", "CONTRADICTION_REMOVED", "CONFLICT_RESOLVED", "RESOLVED", "INACTIVE", "EVIDENCE_CHANGED", "UNCERTAIN_MATCH"))
            or any(c["new_evidence_ids"] or c["removed_evidence_ids"] or c["evidence_changes"]["status_changed"] for c in changes)
        )

        return {
            "entity_id": entity_id, "label": self._eis.label(entity_id), "data_nature": ci.classify_data_nature(entity_id),
            "previous_assessment": {**prev_meta, "context_status": prev_ctx_status},
            "current_assessment": {**curr_meta, "context_status": curr_ctx_status},
            "risk_change": {
                "previous_score": ci.rnd(prev_score, 2), "current_score": ci.rnd(curr_score, 2),
                "absolute_change": ci.rnd(delta, 2), "change_direction": direction, "weights_changed": weights_changed,
                "risk_score_changed": (delta is not None and abs(delta) > 0.005),
                "basis": "recorded Assessment Snapshot risk_score (deterministic Risk Engine output) — independent of claim lifecycle and evidence snapshots; claim/evidence evolution never alters the risk score.",
            },
            "claims_summary": claims_summary,
            "changes": changes,
            "new_claims": [c["persistent_claim_id"] for c in changes if has(c, "NEW_CLAIM")],
            "continuing_claims": [c["persistent_claim_id"] for c in changes if not has(c, "NEW_CLAIM") and (c["current_status"] is not None)],
            "not_observed_claim_ids": [c["persistent_claim_id"] for c in changes if has(c, "NOT_OBSERVED")],
            "uncertain_match_claim_ids": [c["persistent_claim_id"] for c in changes if has(c, "UNCERTAIN_MATCH") or c["match_result"] in ("POSSIBLE_MATCH", "UNCERTAIN")],
            "evidence_summary": evidence_summary,
            "coverage": {
                "previous": {"context_status": prev_ctx_status, "evidence_state_basis": "RECORDED_CONTEXT" if prev_ctx is not None else "CURRENT_RECORDED_STATE"},
                "current": {"context_status": curr_ctx_status, "evidence_state_basis": "RECORDED_CONTEXT" if curr_ctx is not None else "CURRENT_RECORDED_STATE"},
                "differences": ([] if prev_ctx_status == curr_ctx_status else ["Assessment evidence-context availability differs between the two assessments (see context_status)."]),
            },
            "substantive_intelligence_change": substantive,
            "risk_score_unchanged_but_claims_changed": unchanged_but_claims_changed,
            "independence_note": "Risk Score, Claim Verification/Lifecycle and Evidence Evolution are computed independently. A claim status change never changes the risk score; an evidence status change never changes Evidence Confidence by itself.",
            "rules_version": CLAIM_LIFECYCLE_RULES_VERSION,
            "limitations": list(dict.fromkeys(
                [lim for c in changes for lim in c["limitations"]]
                + (["One or both assessments are LEGACY snapshots: their observation basis is CURRENT_RECORDED_STATE, not a recorded historical status."] if "LEGACY_CONTEXT_UNAVAILABLE" in (prev_ctx_status, curr_ctx_status) else [])
                + ["INACTIVE requires sufficient coverage for 2 consecutive non-observations (system analysis rule)."]
            )),
        }

    def _change_explanation(self, types: list[str], a: ClaimObservation, b: ClaimObservation, ev_changes: dict) -> str:
        parts = [f"Verification {a.verification_status} → {b.verification_status}." if a.verification_status != b.verification_status else f"Verification unchanged ({b.verification_status})."]
        if ev_changes["new"]:
            parts.append(f"New evidence: {', '.join(ev_changes['new'])}.")
        if ev_changes["removed"]:
            parts.append(f"Evidence no longer associated: {', '.join(ev_changes['removed'])} (not revoked).")
        if ev_changes["status_changed"]:
            parts.append("Evidence status changed: " + "; ".join(f"{c['evidence_id']} {c['from']} → {c['to']}" for c in ev_changes["status_changed"]) + ".")
        if "CONTRADICTION_ADDED" in types:
            parts.append(f"Contradicting evidence added: {', '.join(ev_changes['contradiction_added'])}.")
        if "CONFLICT_RESOLVED" in types:
            parts.append(f"Previously contradicting evidence {', '.join(ev_changes['conflict_resolved'])} is now supportive → CONFLICT_RESOLVED.")
        elif "CONTRADICTION_REMOVED" in types:
            parts.append(f"Contradicting evidence no longer observed ({', '.join(ev_changes['contradiction_removed'])}); no explicit resolution evidence → CONTRADICTION_REMOVED (not CONFLICT_RESOLVED).")
        if "RESOLVED" in types:
            parts.append("An explicit recorded resolution applies from this assessment → RESOLVED.")
        if "STATUS_UPGRADED" in types:
            parts.append("Status upgraded according to the fixed claim-verification rules.")
        if "STATUS_DOWNGRADED" in types:
            parts.append("Status downgraded according to the fixed claim-verification rules.")
        if "EVIDENCE_CHANGED" in types:
            parts.append("Evidence snapshot changed while the verification status stayed the same.")
        if "CONTINUING_CLAIM" in types:
            parts.append("No claim-level change between the two assessments.")
        return " ".join(parts)

    def claim_changes_for_assessment(self, entity_id: str, assessment_id: str | None = None) -> dict:
        self.ensure_processed(entity_id)
        snap, rows = self._snapshot(entity_id, assessment_id)
        idx = next(i for i, r in enumerate(rows, start=1) if r.snapshot_id == snap.snapshot_id)
        meta = ci.snapshot_meta(_snapshot_dict(snap))
        if idx == 1:
            obs = self.db.query(ClaimObservation).filter(ClaimObservation.assessment_id == snap.snapshot_id).all()
            return {
                "entity_id": entity_id, "assessment": meta, "previous_assessment": None, "no_previous_assessment": True,
                "message": "This is the first assessment of the entity; there is no previous assessment to compare against.",
                "changes": [], "claims_summary": {"new_claims": len([o for o in obs if o.observation_result == "OBSERVED"]), "total_in_current": len(obs)},
            }
        result = self.pairwise(entity_id, rows[idx - 2].snapshot_id, snap.snapshot_id)
        result["no_previous_assessment"] = False
        return result

    def lifecycle_overview(self, entity_id: str, assessment_id: str | None = None) -> dict:
        self.ensure_processed(entity_id)
        snap, rows = self._snapshot(entity_id, assessment_id)
        idx = next(i for i, r in enumerate(rows, start=1) if r.snapshot_id == snap.snapshot_id)
        obs_now = self.db.query(ClaimObservation).filter(ClaimObservation.assessment_id == snap.snapshot_id).all()
        pcs = self.db.query(PersistentClaim).filter(PersistentClaim.entity_id == entity_id).all()
        pc_by_id = {p.persistent_claim_id: p for p in pcs if (p.first_assessment_id or "") in {r.snapshot_id for r in rows[:idx]}}
        changes: list[dict] = []
        has_prev = idx > 1
        if has_prev:
            cmp = self.pairwise(entity_id, rows[idx - 2].snapshot_id, snap.snapshot_id)
            changes = cmp["changes"]
        observed_now = [o for o in obs_now if o.observation_result == "OBSERVED"]
        not_observed_now = [o for o in obs_now if o.observation_result == "NOT_OBSERVED"]

        def cnt(pred) -> int:
            return sum(1 for c in changes if pred(c))

        created_here = [p for p in pc_by_id.values() if p.first_assessment_id == snap.snapshot_id]
        by_lifecycle: dict[str, int] = {}
        by_verification: dict[str, int] = {}
        for o in obs_now:
            by_lifecycle[o.lifecycle_status_after] = by_lifecycle.get(o.lifecycle_status_after, 0) + 1
            if o.observation_result == "OBSERVED" and o.verification_status:
                by_verification[o.verification_status] = by_verification.get(o.verification_status, 0) + 1
        insufficient = [o for o in not_observed_now if o.coverage_status == "INSUFFICIENT_COVERAGE"]
        ctx = self.db.query(AssessmentContextSnapshot).filter(AssessmentContextSnapshot.snapshot_id == snap.snapshot_id).first()
        summary = {
            "total_persistent_claims": len(pc_by_id),
            "observed_now": len(observed_now),
            "not_observed_now": len(not_observed_now),
            "new_claims": len(created_here),
            "continuing_claims": sum(1 for o in observed_now if pc_by_id.get(o.persistent_claim_id) and pc_by_id[o.persistent_claim_id].first_assessment_id != snap.snapshot_id),
            "status_changes": cnt(lambda c: "STATUS_UPGRADED" in c["change_types"] or "STATUS_DOWNGRADED" in c["change_types"]),
            "newly_supported": cnt(lambda c: c["current_status"] == "SUPPORTED" and c["previous_status"] != "SUPPORTED"),
            "newly_contradicted": cnt(lambda c: c["current_status"] == "CONTRADICTED" and c["previous_status"] != "CONTRADICTED"),
            "resolved": cnt(lambda c: "RESOLVED" in c["change_types"]),
            "inactive": cnt(lambda c: "INACTIVE" in c["change_types"]),
            "uncertain_or_insufficient_coverage": sum(1 for o in obs_now if o.lifecycle_status_after == "UNCERTAIN" and o.observation_result == "OBSERVED") + len(insufficient),
            "conflict_resolved": cnt(lambda c: "CONFLICT_RESOLVED" in c["change_types"]),
            "contradiction_added": cnt(lambda c: "CONTRADICTION_ADDED" in c["change_types"]),
            "uncertain_matches": cnt(lambda c: "UNCERTAIN_MATCH" in c["change_types"] or c["match_result"] in ("POSSIBLE_MATCH", "UNCERTAIN")),
            "evidence_changed_claims": cnt(lambda c: bool(c["new_evidence_ids"] or c["removed_evidence_ids"] or c["evidence_changes"]["status_changed"])),
            "by_lifecycle": {s: by_lifecycle.get(s, 0) for s in LIFECYCLE_STATUSES if by_lifecycle.get(s, 0)},
            "by_verification": {s: by_verification.get(s, 0) for s in VERIFICATION_STATUSES if by_verification.get(s, 0)},
        }
        return {
            "entity_id": entity_id, "label": self._eis.label(entity_id), "data_nature": ci.classify_data_nature(entity_id),
            "assessment": {**ci.snapshot_meta(_snapshot_dict(snap)), "context_status": "RECORDED_CONTEXT" if ctx is not None else "LEGACY_CONTEXT_UNAVAILABLE"},
            "previous_assessment_id": rows[idx - 2].snapshot_id if has_prev else None,
            "has_comparison": has_prev,
            "summary": summary,
            "empty": len(pc_by_id) == 0,
            "independence_note": "Overview counts are derived from immutable Claim Observations; the Risk Score is produced by the Risk Engine only and is never changed by claim lifecycle.",
            "rules_version": CLAIM_LIFECYCLE_RULES_VERSION,
        }

    # ------------------------------------------------------------------ timeline / evidence evolution
    def timeline(self, persistent_claim_id: str) -> dict:
        pc = self._pc_by_id(persistent_claim_id)
        self.ensure_processed(pc.entity_id)
        obs = self._observations(persistent_claim_id)
        events: list[dict] = []
        seq = 0

        def add(index: int, obs_row: ClaimObservation, etype: str, title: str, detail: str, **kw) -> None:
            nonlocal seq
            seq += 1
            events.append({
                "event_id": "te-" + _h(persistent_claim_id, obs_row.assessment_id, etype, seq)[:10],
                "at": self._iso(obs_row.observed_at), "assessment_id": obs_row.assessment_id,
                "assessment_index": obs_row.assessment_index, "observation_id": obs_row.observation_id,
                "type": etype, "title": title, "detail": detail,
                "observation_basis": obs_row.observation_basis,
                "tier": "OBSERVED" if obs_row.observation_basis == "RECORDED_CONTEXT" else ("INFERRED_CURRENT_STATE" if obs_row.observation_basis == "CURRENT_RECORDED_STATE" else "OBSERVED"),
                **kw,
            })

        for o in obs:
            if o.observation_basis == "CURRENT_RECORDED_STATE":
                add(o.assessment_index, o, "LEGACY_CONTEXT", "Legacy assessment context",
                    "LEGACY: this assessment had no recorded evidence context; the observation uses the current recorded evidence state (CURRENT_RECORDED_STATE).")
            if o.observation_result == "NOT_OBSERVED":
                label = o.lifecycle_transition
                add(o.assessment_index, o, "NOT_OBSERVED", f"Not observed · {label}",
                    o.change_explanation, coverage_status=o.coverage_status,
                    from_status=o.lifecycle_status_before, to_status=o.lifecycle_status_after)
                if o.lifecycle_transition == "INACTIVE":
                    add(o.assessment_index, o, "INACTIVE", "Claim marked INACTIVE",
                        f"Lifecycle {o.lifecycle_status_before} → INACTIVE (coverage {o.coverage_status}; system rule: 2 consecutive covered non-observations, not an approved methodology).",
                        from_status=o.lifecycle_status_before, to_status="INACTIVE")
                continue
            if "NEW_CLAIM" in (o.change_types or []):
                add(o.assessment_index, o, "CLAIM_CREATED", "Claim created / first observed",
                    f"Persistent claim first observed. Verification status: {o.verification_status}. Identity match: {o.match_result}.",
                    to_status=o.verification_status, claim_id=o.claim_id, match_result=o.match_result)
            elif "CONTINUING_CLAIM" not in (o.change_types or []):
                add(o.assessment_index, o, "OBSERVED", "Observed", f"Verification status: {o.verification_status}.",
                    to_status=o.verification_status, claim_id=o.claim_id)
            else:
                add(o.assessment_index, o, "CONTINUING_CLAIM", "Continuing claim", o.change_explanation, to_status=o.verification_status, claim_id=o.claim_id)
            if o.verification_status == "PENDING_VERIFICATION":
                add(o.assessment_index, o, "VERIFICATION_PENDING", "Verification pending",
                    "Evidence exists but is pending only; Phase 13B rule R2 → PENDING_VERIFICATION.", to_status="PENDING_VERIFICATION")
            ch = o.evidence_changes or {}
            for eid in ch.get("new", []):
                snap = next((r for r in self._obs_evidence_rows(o.observation_id) if r.evidence_id == eid), None)
                st = snap.evidence_status_at_observation if snap else None
                add(o.assessment_index, o, "NEW_EVIDENCE_ADDED", f"New evidence added: {eid}",
                    f"Evidence {eid} first observed for this claim (status {st or '—'}, relationship {snap.evidence_relationship if snap else '—'}).",
                    evidence_id=eid, to_status=st)
                if st == "verified":
                    add(o.assessment_index, o, "EVIDENCE_VERIFIED", f"Evidence verified: {eid}",
                        f"New evidence {eid} was first observed as verified (recorded status at assessment {o.assessment_id}).",
                        evidence_id=eid, to_status="verified")
                elif st == "contradicted":
                    add(o.assessment_index, o, "EVIDENCE_CONTRADICTED", f"Evidence contradicted: {eid}",
                        f"New evidence {eid} was first observed as contradicted (recorded status at assessment {o.assessment_id}).",
                        evidence_id=eid, to_status="contradicted")
            for c in ch.get("status_changed", []):
                add(o.assessment_index, o, "EVIDENCE_STATUS_CHANGED", f"Evidence status changed: {c['evidence_id']}",
                    f"Evidence {c['evidence_id']} status {c['from']} → {c['to']} at assessment {o.assessment_id}.",
                    evidence_id=c["evidence_id"], from_status=c["from"], to_status=c["to"])
                if c["to"] == "verified" and c["from"] != "verified":
                    add(o.assessment_index, o, "EVIDENCE_VERIFIED", f"Evidence verified: {c['evidence_id']}",
                        f"Evidence {c['evidence_id']} became verified (was {c['from']}).", evidence_id=c["evidence_id"], from_status=c["from"], to_status="verified")
                if c["to"] == "contradicted" and c["from"] != "contradicted":
                    add(o.assessment_index, o, "EVIDENCE_CONTRADICTED", f"Evidence contradicted: {c['evidence_id']}",
                        f"Evidence {c['evidence_id']} became contradicted (was {c['from']}).", evidence_id=c["evidence_id"], from_status=c["from"], to_status="contradicted")
            for eid in ch.get("removed", []):
                add(o.assessment_index, o, "EVIDENCE_NO_LONGER_ASSOCIATED", f"Evidence no longer associated: {eid}",
                    f"Evidence {eid} was observed earlier for this claim but is not part of this observation. This is not evidence that the evidence item was revoked.",
                    evidence_id=eid)
            for eid in ch.get("contradiction_added", []):
                add(o.assessment_index, o, "CONTRADICTION_ADDED", f"Contradicting evidence added: {eid}", f"Evidence {eid} is contradicting for this claim at assessment {o.assessment_id}.", evidence_id=eid)
            for eid in ch.get("conflict_resolved", []):
                add(o.assessment_index, o, "CONFLICT_RESOLVED", f"Conflict resolved: {eid}", f"Previously contradicting evidence {eid} is now recorded as supportive.", evidence_id=eid)
            for eid in ch.get("contradiction_removed", []):
                if eid not in ch.get("conflict_resolved", []):
                    add(o.assessment_index, o, "CONTRADICTION_REMOVED", f"Contradiction removed: {eid}",
                        f"Contradicting evidence {eid} is no longer observed. CONTRADICTION_REMOVED — not CONFLICT_RESOLVED (no explicit resolution evidence).", evidence_id=eid)
            if "STATUS_UPGRADED" in (o.change_types or []):
                add(o.assessment_index, o, "STATUS_UPGRADED", "Status upgraded", f"Verification status {self._prev_ver(o)} → {o.verification_status}.", from_status=self._prev_ver(o), to_status=o.verification_status)
            if "STATUS_DOWNGRADED" in (o.change_types or []):
                add(o.assessment_index, o, "STATUS_DOWNGRADED", "Status downgraded", f"Verification status {self._prev_ver(o)} → {o.verification_status}.", from_status=self._prev_ver(o), to_status=o.verification_status)
            if "RESOLVED" in (o.change_types or []):
                add(o.assessment_index, o, "RESOLVED", "Claim resolved", o.change_explanation, to_status="RESOLVED")
        events.sort(key=lambda e: (e["assessment_index"], e["at"] or "", e["event_id"]))
        return {
            "persistent_claim_id": persistent_claim_id, "entity_id": pc.entity_id, "canonical_proposition": pc.canonical_proposition,
            "current_lifecycle_status": pc.current_lifecycle_status, "events": events,
            "note": "Every timeline node is backed by a stored Claim Observation and/or Claim Observation Evidence snapshot. Legacy observations are flagged LEGACY_CONTEXT / CURRENT_RECORDED_STATE.",
        }

    def _prev_ver(self, o: ClaimObservation) -> str | None:
        rows = [x for x in self._observations(o.persistent_claim_id) if x.assessment_index < o.assessment_index and x.observation_result == "OBSERVED"]
        return rows[-1].verification_status if rows else None

    def evidence_evolution(self, persistent_claim_id: str) -> dict:
        pc = self._pc_by_id(persistent_claim_id)
        self.ensure_processed(pc.entity_id)
        obs = self._observations(persistent_claim_id)
        order: list[str] = []
        per: dict[str, dict] = {}
        for o in obs:
            if o.observation_result != "OBSERVED":
                continue
            for r in self._obs_evidence_rows(o.observation_id):
                if r.evidence_id not in per:
                    order.append(r.evidence_id)
                    per[r.evidence_id] = {
                        "evidence_id": r.evidence_id, "event_id": r.event_id, "source_id": r.source_id,
                        "source_name": r.source_name, "source_url": r.source_url,
                        "first_observed_assessment": o.assessment_id, "first_status": r.evidence_status_at_observation,
                        "observations": [], "status_changes": [],
                        "no_longer_associated_at": None, "provenance_reference": r.provenance_reference or {},
                        "observation_basis": o.observation_basis,
                    }
                item = per[r.evidence_id]
                if item["observations"] and item["observations"][-1]["status"] != r.evidence_status_at_observation:
                    item["status_changes"].append({"from": item["observations"][-1]["status"], "to": r.evidence_status_at_observation, "at_assessment_id": o.assessment_id})
                item["observations"].append({
                    "observation_id": o.observation_id, "assessment_id": o.assessment_id, "assessment_index": o.assessment_index,
                    "observed_at": self._iso(o.observed_at), "status": r.evidence_status_at_observation,
                    "relationship": r.evidence_relationship, "source_independence": r.source_independence,
                    "independence_status": r.independence_status, "observation_basis": o.observation_basis,
                })
        # no longer associated: latest observation (observed) does not include the evidence, where evidence in last observed snapshot differs
        observed_obs = [o for o in obs if o.observation_result == "OBSERVED"]
        if observed_obs:
            last = observed_obs[-1]
            last_ids = {r.evidence_id for r in self._obs_evidence_rows(last.observation_id)}
            for eid, item in per.items():
                if eid not in last_ids:
                    item["no_longer_associated_at"] = last.assessment_id
        for eid, item in per.items():
            item["current_status"] = item["observations"][-1]["status"] if item["observations"] else None
            item["last_observed_assessment_id"] = item["observations"][-1]["assessment_id"] if item["observations"] else None
        timeline = [per[eid] for eid in order]
        return {
            "persistent_claim_id": persistent_claim_id, "entity_id": pc.entity_id, "canonical_proposition": pc.canonical_proposition,
            "evidence_timeline": timeline,
            "summary": {
                "evidence_count": len(timeline),
                "status_changed_evidence": [e["evidence_id"] for e in timeline if e["status_changes"]],
                "newly_added_evidence": [e["evidence_id"] for e in timeline if e["first_observed_assessment"] != pc.first_assessment_id],
                "no_longer_associated_evidence": [e["evidence_id"] for e in timeline if e["no_longer_associated_at"]],
                "ever_contradicted_evidence": [e["evidence_id"] for e in timeline if any(x["status"] == "contradicted" for x in e["observations"])],
                "ever_verified_evidence": [e["evidence_id"] for e in timeline if any(x["status"] == "verified" for x in e["observations"])],
            },
            "notes": [
                "Evidence snapshots are recorded per observation and never rewritten when current evidence rows change.",
                "Evidence 'no longer associated' means it was not part of a later observation; it is not interpreted as the evidence being revoked.",
                "Evidence Provenance (Phase 13B) remains the graph view; this section is the temporal evidence view for the claim.",
            ],
        }

    # ------------------------------------------------------------------ longitudinal
    def longitudinal(self, entity_id: str, persistent_claim_id: str | None = None) -> dict:
        self.ensure_processed(entity_id)
        rows = self._snapshots(entity_id)
        if persistent_claim_id:
            self._pc_by_id(persistent_claim_id)
        obs_all = self.db.query(ClaimObservation).filter(ClaimObservation.entity_id == entity_id).order_by(ClaimObservation.assessment_index, ClaimObservation.id).all()
        by_assess: dict[str, list[ClaimObservation]] = {}
        for o in obs_all:
            if persistent_claim_id and o.persistent_claim_id != persistent_claim_id:
                continue
            by_assess.setdefault(o.assessment_id, []).append(o)
        pcs = self.db.query(PersistentClaim).filter(PersistentClaim.entity_id == entity_id).order_by(PersistentClaim.id).all()
        if persistent_claim_id:
            pcs = [p for p in pcs if p.persistent_claim_id == persistent_claim_id]
        assessments = []
        for i, r in enumerate(rows, start=1):
            ctx = self.db.query(AssessmentContextSnapshot).filter(AssessmentContextSnapshot.snapshot_id == r.snapshot_id).first()
            obs = by_assess.get(r.snapshot_id, [])
            assessments.append({
                "index": i, "assessment_id": r.snapshot_id, "risk_score": r.risk_score, "risk_level": r.risk_level,
                "created_at": ci.iso(r.created_at), "context_status": "RECORDED_CONTEXT" if ctx is not None else "LEGACY_CONTEXT_UNAVAILABLE",
                "observations": [self.observation_dict(o, include_evidence=True) for o in obs],
                "observation_count": len(obs),
            })
        return {
            "entity_id": entity_id, "label": self._eis.label(entity_id), "data_nature": ci.classify_data_nature(entity_id),
            "persistent_claim_id": persistent_claim_id,
            "persistent_claims": [self.pc_dict(p, include_latest=False) for p in pcs],
            "assessments": assessments,
        }

    # ------------------------------------------------------------------ resolution records (Phase 13D)
    def _canonical_info(self, persistent_claim_id: str) -> tuple[str | None, list[str]]:
        link = (
            self.db.query(ClaimCanonicalLink)
            .filter(ClaimCanonicalLink.linked_persistent_claim_id == persistent_claim_id)
            .first()
        )
        linked = [
            r.linked_persistent_claim_id
            for r in self.db.query(ClaimCanonicalLink)
            .filter(ClaimCanonicalLink.canonical_persistent_claim_id == persistent_claim_id)
            .order_by(ClaimCanonicalLink.id).all()
        ]
        return (link.canonical_persistent_claim_id if link else None), linked

    def _linked_claims(self, ids: list[str]) -> list[PersistentClaim]:
        if not ids:
            return []
        return self.db.query(PersistentClaim).filter(PersistentClaim.persistent_claim_id.in_(ids)).order_by(PersistentClaim.id).all()

    def _entity_evidence_rows(self, entity_id: str) -> dict[str, Evidence]:
        event_ids = [e.event_id for e in self.db.query(CorporateRiskEvent).filter(CorporateRiskEvent.entity_id == entity_id).all()]
        rows = self.db.query(Evidence).filter(Evidence.event_id.in_(event_ids)).all() if event_ids else []
        return {r.evidence_id: r for r in rows}

    def resolution_dict(self, r: ClaimResolutionRecord) -> dict:
        eff_from = r.effective_from_assessment_id or (r.assessment_id or None)
        effective = bool(r.effective_assessment_id) or r.status == "EFFECTIVE"
        reason = r.resolution_reason or r.resolution_note or ""
        return {
            "record_id": r.record_id, "persistent_claim_id": r.persistent_claim_id, "entity_id": r.entity_id,
            "resolution_type": r.resolution_type or "OTHER",
            "resolution_reason": reason,
            "resolution_description": r.resolution_description or r.resolution_note or "",
            "resolution_note": reason,
            "verification_notes": r.verification_notes,
            "resolution_date": self._iso(r.resolution_date),
            "basis": r.basis or "EVIDENCE_BACKED",
            "evidence_ids": r.evidence_ids or [],
            "status": "EFFECTIVE" if effective else "PENDING_EFFECTIVE",
            "effective_from_assessment_id": eff_from,
            "effective_assessment_id": r.effective_assessment_id,
            "lifecycle_result": "RESOLVED" if effective else "PENDING_EFFECTIVE",
            "future_effective": eff_from is None,
            "assessment_id": eff_from or "",
            "recorded_by": r.recorded_by, "recorded_at": self._iso(r.recorded_at),
        }

    def resolutions(self, persistent_claim_id: str) -> dict:
        pc = self._pc_by_id(persistent_claim_id)
        self.ensure_processed(pc.entity_id)
        self.db.refresh(pc)
        recs = (
            self.db.query(ClaimResolutionRecord)
            .filter(ClaimResolutionRecord.persistent_claim_id == persistent_claim_id)
            .order_by(ClaimResolutionRecord.id.desc()).all()
        )
        ev_map = self._entity_evidence_rows(pc.entity_id)
        items = []
        for r in recs:
            d = self.resolution_dict(r)
            d["supporting_evidence"] = [
                {"evidence_id": eid, "exists": eid in ev_map,
                 "verification_status": ev_map[eid].verification_status if eid in ev_map else None,
                 "source_url": ev_map[eid].source_url if eid in ev_map else None}
                for eid in (r.evidence_ids or [])
            ]
            items.append(d)
        return {
            "persistent_claim_id": persistent_claim_id, "entity_id": pc.entity_id,
            "current_lifecycle_status": pc.current_lifecycle_status, "resolutions": items, "total": len(items),
            "resolution_types": RESOLUTION_TYPES,
            "note": "A resolution never rewrites past observations; it becomes effective from a later assessment (PENDING_EFFECTIVE → EFFECTIVE).",
        }

    def record_resolution(self, persistent_claim_id: str, assessment_id: str | None = None, resolution_note: str | None = None,
                          evidence_ids: list[str] | None = None, recorded_by: str | None = None,
                          resolution_type: str | None = None, resolution_reason: str | None = None,
                          resolution_description: str | None = None, verification_notes: str | None = None,
                          resolution_date=None) -> dict:
        """Record a resolution result (Phase 13D Resolution Management).

        Validation: claim exists; entity matches; evidence ids must be existing Evidence rows of the SAME entity
        (unknown / foreign ids rejected); OTHER requires a description; MANUAL_VERIFICATION (no supporting evidence)
        requires detailed verification notes; resolution_date must be plausible (not in the future, not before the
        claim's first observation).
        Timing: applies only from a LATER assessment; an already-processed assessment cannot be targeted (409).
        When assessment_id is omitted the resolution applies from the next assessment created after recording.
        """
        pc = self._pc_by_id(persistent_claim_id)
        rows = self._snapshots(pc.entity_id)
        if not rows:
            raise LookupError(f"no assessment snapshot recorded for entity: {pc.entity_id}")
        rtype = (resolution_type or "OTHER").strip().upper()
        if rtype not in RESOLUTION_TYPES:
            raise ValueError(f"unknown resolution_type: {resolution_type}")
        reason = (resolution_reason if resolution_reason is not None else (resolution_note or "")).strip()
        desc = (resolution_description if resolution_description is not None else (resolution_note or "")).strip()
        notes = (verification_notes or "").strip()
        if not reason:
            raise ValueError("resolution_reason is required")
        if rtype == "OTHER" and not desc:
            raise ValueError("resolution_type OTHER requires a resolution_description")
        eff_from: str | None = None
        if assessment_id:
            snap = next((r for r in rows if r.snapshot_id == assessment_id), None)
            if snap is None:
                raise ValueError(f"assessment snapshot not found for this entity: {assessment_id}")
            existing = self.db.query(ClaimObservation).filter(ClaimObservation.assessment_id == assessment_id).first()
            if existing is not None:
                raise RuntimeError(
                    "assessment already processed: claim observations are immutable; a resolution record cannot be applied retroactively. "
                    "Record the resolution for a future assessment instead."
                )
            eff_from = assessment_id
        ev_map = self._entity_evidence_rows(pc.entity_id)
        ev_ids = list(dict.fromkeys(str(e).strip() for e in (evidence_ids or []) if str(e).strip()))
        bad = [e for e in ev_ids if e not in ev_map]
        if bad:
            raise ValueError(f"supporting evidence not found for entity {pc.entity_id}: {', '.join(bad)}")
        basis = "EVIDENCE_BACKED" if ev_ids else "MANUAL_VERIFICATION"
        if basis == "MANUAL_VERIFICATION" and len(notes) < 20:
            raise ValueError("MANUAL_VERIFICATION (no supporting evidence) requires detailed verification_notes (at least 20 characters)")
        now = _now()
        rdate = ci.as_utc(resolution_date) if resolution_date is not None else now
        if rdate is None:
            raise ValueError("resolution_date is invalid; use an ISO date or datetime")
        if rdate > now + timedelta(days=1):
            raise ValueError("resolution_date is in the future")
        first_obs = ci.as_utc(pc.first_observed_at)
        if first_obs is not None and rdate.date() < first_obs.date():
            raise ValueError("resolution_date is earlier than the claim's first observation date")
        rec = ClaimResolutionRecord(
            record_id="resrec-" + uuid.uuid4().hex[:10], persistent_claim_id=persistent_claim_id, entity_id=pc.entity_id,
            assessment_id=eff_from or "", resolution_note=reason, evidence_ids=ev_ids, recorded_by=recorded_by,
            recorded_at=now, resolution_type=rtype, resolution_reason=reason, resolution_description=desc or None,
            verification_notes=notes or None, resolution_date=rdate, basis=basis, status="PENDING_EFFECTIVE",
            effective_from_assessment_id=eff_from, effective_assessment_id=None,
        )
        self.db.add(rec)
        self.db.commit()
        out = self.resolution_dict(rec)
        out["future_effective"] = eff_from is None
        return out

    # ------------------------------------------------------------------ AI evolution explanation
    def _entity_claim_ids(self, entity_id: str) -> dict[str, set[str]]:
        pcs = self.db.query(PersistentClaim).filter(PersistentClaim.entity_id == entity_id).all()
        obs = self.db.query(ClaimObservation).filter(ClaimObservation.entity_id == entity_id).all()
        ev_rows = []
        if pcs:
            ev_rows = self.db.query(ClaimObservationEvidence).filter(
                ClaimObservationEvidence.persistent_claim_id.in_([p.persistent_claim_id for p in pcs])
            ).all()
        events: set[str] = set()
        evidence: set[str] = set()
        sources: set[str] = set()
        claims: set[str] = set()
        for o in obs:
            events.update(o.event_ids or [])
            evidence.update(o.evidence_ids or [])
            if o.claim_id:
                claims.add(o.claim_id)
        for r in ev_rows:
            if r.event_id:
                events.add(r.event_id)
            if r.evidence_id:
                evidence.add(r.evidence_id)
            if r.source_id:
                sources.add(r.source_id)
        return {
            "persistent_claim_ids": {p.persistent_claim_id for p in pcs}, "claim_ids": claims,
            "assessment_ids": {s.snapshot_id for s in self._snapshots(entity_id)}, "event_ids": events,
            "evidence_ids": evidence, "observation_ids": {o.observation_id for o in obs}, "source_ids": sources,
        }

    def _questions_for(self, changes: list[dict], obs: list[dict] | None = None) -> list[str]:
        qs: list[str] = []
        for c in changes:
            pid = c.get("persistent_claim_id")
            if c.get("match_result") in ("POSSIBLE_MATCH", "UNCERTAIN") or "UNCERTAIN_MATCH" in (c.get("change_types") or []):
                qs.append(f"Should {pid} be linked to its candidate existing persistent claim (identity match {c.get('match_result')}, not auto-merged)?")
            if c.get("current_status") == "CONTRADICTED":
                qs.append(f"What resolves the contradicting evidence for {pid}?")
            if "CONTRADICTION_REMOVED" in (c.get("change_types") or []) and "CONFLICT_RESOLVED" not in (c.get("change_types") or []):
                qs.append(f"Is there explicit resolution evidence or a recorded resolution result for {pid} (currently only CONTRADICTION_REMOVED)?")
            if "NOT_OBSERVED" in (c.get("change_types") or []) and c.get("coverage_status") == "INSUFFICIENT_COVERAGE":
                qs.append(f"The absence of {pid} could not be assessed (insufficient coverage) — collect data for its dimension in a future assessment.")
            if c.get("current_lifecycle") == "UNCERTAIN":
                qs.append(f"What evidence is needed to classify {pid} (currently UNCERTAIN / insufficient evidence)?")
            if c.get("current_status") in ("PARTIALLY_SUPPORTED", "PENDING_VERIFICATION"):
                qs.append(f"Can independent corroborating evidence be obtained for {pid} (currently {c.get('current_status')})?")
        for o in obs or []:
            if o.get("observation_result") == "NOT_OBSERVED" and o.get("coverage_status") == "INSUFFICIENT_COVERAGE":
                qs.append(f"Collect data for the dimension of {o.get('persistent_claim_id')} to interpret its absence at {o.get('assessment_id')} (insufficient coverage).")
        return list(dict.fromkeys(qs))

    async def explain(self, entity_id: str, previous_assessment_id: str | None = None, current_assessment_id: str | None = None,
                      persistent_claim_id: str | None = None, assessment_id: str | None = None, llm=None) -> dict:
        from app.agents.agent5.services import claim_explainer as ce

        self.ensure_processed(entity_id)
        rows = self._snapshots(entity_id)
        if not rows:
            raise LookupError(f"no assessment snapshot recorded for entity: {entity_id}")
        label = self._eis.label(entity_id)
        data_nature = ci.classify_data_nature(entity_id)
        entity_all = self._entity_claim_ids(entity_id)

        if persistent_claim_id:
            pc = self._pc_by_id(persistent_claim_id)
            if pc.entity_id != entity_id:
                raise ValueError("persistent claim does not belong to this entity")
            detail = self.persistent_detail(persistent_claim_id)
            obs = detail["observations"]
            legacy_involved = any(o["observation_basis"] == "CURRENT_RECORDED_STATE" for o in obs)
            changes = [
                {
                    "persistent_claim_id": persistent_claim_id, "change_type": (o["change_types"] or ["CONTINUING_CLAIM"])[0],
                    "change_types": o["change_types"], "previous_status": o["lifecycle_status_before"] if o["observation_result"] == "OBSERVED" else None,
                    "current_status": o["verification_status"], "previous_lifecycle": o["lifecycle_status_before"],
                    "current_lifecycle": o["lifecycle_status_after"], "coverage_status": o["coverage_status"],
                    "match_result": o["match_result"], "change_explanation": o["change_explanation"],
                }
                for o in obs
            ]
            allowed = {
                "persistent_claim_ids": {persistent_claim_id},
                "claim_ids": {o["claim_id"] for o in obs if o.get("claim_id")},
                "assessment_ids": {o["assessment_id"] for o in obs},
                "event_ids": set(detail["anchor_event_ids"]) | {e for o in obs for e in (o.get("event_ids") or [])},
                "evidence_ids": {e["evidence_id"] for e in detail["evidence_evolution"]} | {e for o in obs for e in (o.get("evidence_ids") or [])},
                "observation_ids": {o["observation_id"] for o in obs},
                "source_ids": {e["source_id"] for e in detail["evidence_evolution"] if e.get("source_id")},
            }
            context = {
                "entity_id": entity_id, "entity_label": label, "data_nature": data_nature,
                "scope": {"type": "PERSISTENT_CLAIM", "persistent_claim_id": persistent_claim_id},
                "persistent_claim": {k: detail[k] for k in (
                    "persistent_claim_id", "canonical_proposition", "risk_dimension", "event_type", "current_lifecycle_status",
                    "latest_verification_status", "first_observed_at", "last_observed_at", "match_certainty")},
                "observations": obs, "evidence_evolution": detail["evidence_evolution"],
                "counts": {"observations": len(obs), "evidence": len(detail["evidence_evolution"])},
                "legacy_involved": legacy_involved,
                "questions_from_changes": self._questions_for(changes, obs),
                "allowed": allowed, "entity_all_ids": entity_all,
            }
        else:
            if not (previous_assessment_id and current_assessment_id) and assessment_id:
                snap, rs = self._snapshot(entity_id, assessment_id)
                idx = next(i for i, r in enumerate(rs, start=1) if r.snapshot_id == snap.snapshot_id)
                if idx > 1:
                    previous_assessment_id, current_assessment_id = rs[idx - 2].snapshot_id, snap.snapshot_id
            if previous_assessment_id and current_assessment_id:
                cmp = self.pairwise(entity_id, previous_assessment_id, current_assessment_id)
            else:
                if len(rows) < 2:
                    raise ValueError("at least two assessments are required for an evolution explanation")
                cmp = self.pairwise(entity_id, rows[-2].snapshot_id, rows[-1].snapshot_id)
            changes = cmp["changes"]
            prev_id, curr_id = cmp["previous_assessment"]["snapshot_id"], cmp["current_assessment"]["snapshot_id"]
            legacy_involved = "LEGACY_CONTEXT_UNAVAILABLE" in (cmp["previous_assessment"]["context_status"], cmp["current_assessment"]["context_status"])
            pids = [c["persistent_claim_id"] for c in changes]
            obs_rows = self.db.query(ClaimObservation).filter(
                ClaimObservation.entity_id == entity_id, ClaimObservation.assessment_id.in_([prev_id, curr_id])
            ).all()
            obs_scope = [o for o in obs_rows if o.persistent_claim_id in set(pids)]
            ev_rows = []
            if obs_scope:
                ev_rows = self.db.query(ClaimObservationEvidence).filter(
                    ClaimObservationEvidence.observation_id.in_([o.observation_id for o in obs_scope])
                ).all()
            ev_ids = {r.evidence_id for r in ev_rows}
            for key in ("new", "removed", "contradiction_added", "contradiction_removed", "conflict_resolved"):
                ev_ids.update(v for v in cmp["evidence_summary"].get(key, []) if isinstance(v, str))
            ev_ids.update(ch["evidence_id"] for ch in cmp["evidence_summary"].get("status_changed", []))
            allowed = {
                "persistent_claim_ids": set(pids),
                "claim_ids": {o.claim_id for o in obs_scope if o.claim_id},
                "assessment_ids": {prev_id, curr_id},
                "event_ids": {e for o in obs_scope for e in (o.event_ids or [])},
                "evidence_ids": ev_ids,
                "observation_ids": {o.observation_id for o in obs_scope},
                "source_ids": {r.source_id for r in ev_rows if r.source_id},
            }
            context = {
                "entity_id": entity_id, "entity_label": label, "data_nature": data_nature,
                "scope": {"type": "PAIRWISE", "previous_assessment_id": prev_id, "current_assessment_id": curr_id},
                "risk_change": cmp["risk_change"], "claims_summary": cmp["claims_summary"], "changes": changes,
                "evidence_summary": cmp["evidence_summary"], "counts": {**cmp["claims_summary"], "changes": len(changes)},
                "risk_score_unchanged_but_claims_changed": cmp["risk_score_unchanged_but_claims_changed"],
                "legacy_involved": legacy_involved,
                "questions_from_changes": self._questions_for(changes),
                "allowed": allowed, "entity_all_ids": entity_all,
            }

        result = await ce.explain_claim_evolution(context, llm=llm)
        out = {
            "entity_id": entity_id, "label": label, "data_nature": data_nature, "scope": context["scope"],
            "generation_mode": result["generation_mode"], "explanation": result["explanation"],
            "citations": result["citations"], "grounding": result["grounding"],
        }
        for k in ("fallback_reason", "rejected_citations", "rejected_numbers", "rejected_statuses"):
            if k in result:
                out[k] = result[k]
        return out
