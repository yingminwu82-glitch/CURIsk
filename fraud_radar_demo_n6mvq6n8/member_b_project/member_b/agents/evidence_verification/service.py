"""Agent 4 · Evidence Verification.

The verdict is produced by deterministic rules:

1. group documents by original source (reprints are not independent)
2. extract a few comparable claims (e.g. default_status: yes/no)
3. compare claims across independent sources
4. assign Verified / Partially Supported / Pending / Contradicted

The LLM is intentionally not used here.
"""

from __future__ import annotations

import hashlib
from collections import defaultdict

from shared.schemas.models import (
    ClaimConflict,
    Document,
    Event,
    EvidenceItem,
    VerificationResult,
    VerificationStatus,
)

from .rules import (
    canonical_domain,
    content_similarity,
    extract_claims,
    infer_source_type,
    reliability_for,
)

VERIFICATION_BASE_SCORE = {
    VerificationStatus.VERIFIED: 0.85,
    VerificationStatus.PARTIALLY_SUPPORTED: 0.60,
    VerificationStatus.PENDING: 0.30,
    VerificationStatus.CONTRADICTED: 0.20,
}


class EvidenceVerificationService:
    def __init__(self, independence_similarity_threshold: float = 0.85) -> None:
        self.independence_similarity_threshold = independence_similarity_threshold

    def verify(
        self, event: Event, documents: list[Document]
    ) -> VerificationResult:
        event_doc_ids = set(event.document_ids)
        provided_ids = {document.document_id for document in documents}
        missing_document_ids = sorted(event_doc_ids - provided_ids)

        if event_doc_ids:
            event_docs = [
                document
                for document in documents
                if document.document_id in event_doc_ids
            ]
        else:
            event_docs = list(documents)

        event_docs = sorted(
            event_docs, key=lambda document: (document.published_at, document.document_id)
        )

        groups = self._group_documents(event_docs)
        claims_by_doc = {
            document.document_id: extract_claims(
                f"{document.title} {document.content}"
            )
            for document in event_docs
        }

        references, contradictions, per_claim = self._compare_claims(
            event_docs, claims_by_doc, groups
        )

        supports = {
            document.document_id: self._supports_event(
                claims_by_doc[document.document_id], references
            )
            for document in event_docs
        }

        supporting_docs = [
            document for document in event_docs if supports[document.document_id]
        ]
        contradicting_docs = [
            document for document in event_docs if not supports[document.document_id]
        ]

        supporting_groups = {
            groups[document.document_id] for document in supporting_docs
        }
        total_groups = set(groups.values())

        reliable_supporting_groups = {
            group_id
            for group_id in supporting_groups
            if any(
                reliability_for(infer_source_type(document)) >= 0.6
                for document in supporting_docs
                if groups[document.document_id] == group_id
            )
        }
        has_official_support = any(
            reliability_for(infer_source_type(document)) >= 0.9
            for document in supporting_docs
        )

        if contradictions:
            verification_status = VerificationStatus.CONTRADICTED
        elif has_official_support or len(reliable_supporting_groups) >= 2:
            verification_status = VerificationStatus.VERIFIED
        elif len(reliable_supporting_groups) >= 1:
            verification_status = VerificationStatus.PARTIALLY_SUPPORTED
        else:
            verification_status = VerificationStatus.PENDING

        unverified_claims = self._unverified_claims(per_claim, groups)

        review_reasons: list[str] = []
        if verification_status != VerificationStatus.VERIFIED:
            review_reasons.append(
                f"verification_status={verification_status.value}"
            )
        if contradictions:
            review_reasons.append(
                "contradictions=" + ",".join(
                    conflict.claim for conflict in contradictions
                )
            )
        if unverified_claims:
            review_reasons.append(
                "unverified_claims=" + ",".join(unverified_claims)
            )
        if missing_document_ids:
            review_reasons.append(
                "missing_documents=" + ",".join(missing_document_ids)
            )
        if not event_docs:
            review_reasons.append("no_evidence_documents")

        low_match_docs = [
            document.document_id
            for document in event_docs
            if document.match_confidence is not None
            and document.match_confidence < 0.6
        ]
        if low_match_docs:
            review_reasons.append(
                "low_entity_match_confidence=" + ",".join(low_match_docs)
            )

        evidence_items = [
            self._to_evidence_item(
                document,
                groups[document.document_id],
                claims_by_doc[document.document_id],
                supports[document.document_id],
                event.event_id,
                verification_status,
            )
            for document in event_docs
        ]

        score = self._heuristic_score(
            verification_status,
            len(supporting_groups),
            len(contradictions),
        )

        return VerificationResult(
            event_id=event.event_id,
            verification_status=verification_status,
            independent_sources=len(supporting_groups),
            independent_sources_total=len(total_groups),
            supporting_evidence=[
                document.document_id for document in supporting_docs
            ],
            contradicting_evidence=[
                document.document_id for document in contradicting_docs
            ],
            unverified_claims=unverified_claims,
            contradictions=contradictions,
            evidence=evidence_items,
            needs_human_review=bool(review_reasons),
            review_reasons=review_reasons,
            verification_score=score,
        )

    def _group_documents(self, documents: list[Document]) -> dict[str, str]:
        """Assign each document to an independent-source group.

        Two documents share a group if they point at the same original URL
        domain, or if their body text is near-identical (reprint detection).
        """

        parent = {document.document_id: document.document_id for document in documents}

        def find(node: str) -> str:
            while parent[node] != node:
                parent[node] = parent[parent[node]]
                node = parent[node]
            return node

        def union(left: str, right: str) -> None:
            left_root, right_root = find(left), find(right)
            if left_root != right_root:
                parent[right_root] = left_root

        by_origin: dict[str, str] = {}
        for document in documents:
            origin_url = document.original_source_url or document.url
            origin = canonical_domain(origin_url)
            if origin in by_origin:
                union(document.document_id, by_origin[origin])
            else:
                by_origin[origin] = document.document_id

        for index, left in enumerate(documents):
            for right in documents[index + 1 :]:
                if (
                    content_similarity(left.content, right.content)
                    >= self.independence_similarity_threshold
                ):
                    union(left.document_id, right.document_id)

        grouped: dict[str, list[Document]] = defaultdict(list)
        for document in documents:
            grouped[find(document.document_id)].append(document)

        sorted_groups = sorted(
            grouped.values(),
            key=lambda group: min(document.document_id for document in group),
        )
        mapping: dict[str, str] = {}
        for index, group in enumerate(sorted_groups, start=1):
            group_id = f"grp_{index}"
            for document in group:
                mapping[document.document_id] = group_id
        return mapping

    def _compare_claims(
        self,
        documents: list[Document],
        claims_by_doc: dict[str, dict[str, str]],
        groups: dict[str, str],
    ) -> tuple[dict[str, str | None], list[ClaimConflict], dict[str, dict[str, list[Document]]]]:
        per_claim: dict[str, dict[str, list[Document]]] = {}

        for document in documents:
            for claim, value in claims_by_doc[document.document_id].items():
                per_claim.setdefault(claim, {}).setdefault(value, []).append(document)

        references: dict[str, str | None] = {}
        contradictions: list[ClaimConflict] = []

        for claim, value_to_docs in per_claim.items():
            if len(value_to_docs) == 1:
                references[claim] = next(iter(value_to_docs))
                continue

            scored: list[tuple[float, int, str]] = []
            for value, docs in value_to_docs.items():
                max_reliability = max(
                    reliability_for(infer_source_type(document))
                    for document in docs
                )
                group_count = len(
                    {groups[document.document_id] for document in docs}
                )
                scored.append((max_reliability, group_count, value))

            scored.sort(reverse=True)
            top, second = scored[0], scored[1]
            if top[0] > second[0] or (top[0] == second[0] and top[1] > second[1]):
                references[claim] = top[2]
            else:
                # No clear reference value: keep the conflict and ask a human.
                references[claim] = None

            contradictions.append(
                ClaimConflict(
                    claim=claim,
                    values={
                        value: sorted(
                            document.document_id for document in docs
                        )
                        for value, docs in value_to_docs.items()
                    },
                    note="Independent sources disagree on this claim.",
                )
            )

        return references, contradictions, per_claim

    def _supports_event(
        self, claims: dict[str, str], references: dict[str, str | None]
    ) -> bool:
        if not claims:
            return True
        for claim, value in claims.items():
            reference = references.get(claim)
            if reference is not None and value != reference:
                return False
        return True

    def _unverified_claims(
        self,
        per_claim: dict[str, dict[str, list[Document]]],
        groups: dict[str, str],
    ) -> list[str]:
        unverified: list[str] = []
        for claim, value_to_docs in per_claim.items():
            docs = [
                document
                for documents_for_value in value_to_docs.values()
                for document in documents_for_value
            ]
            group_ids = {groups[document.document_id] for document in docs}
            max_reliability = max(
                reliability_for(infer_source_type(document)) for document in docs
            )
            if len(group_ids) == 1 and max_reliability < 0.9:
                unverified.append(claim)
        return sorted(unverified)

    def _to_evidence_item(
        self,
        document: Document,
        independence_group: str,
        claims: dict[str, str],
        supports_event: bool,
        event_id: str,
        event_status: VerificationStatus,
    ) -> EvidenceItem:
        source_type = infer_source_type(document)
        reliability = reliability_for(source_type)
        evidence_status = self._evidence_status(
            event_status, supports_event, reliability
        )
        evidence_id = "evd_" + hashlib.sha1(
            f"{event_id}|{document.document_id}".encode()
        ).hexdigest()[:12]
        return EvidenceItem(
            evidence_id=evidence_id,
            document_id=document.document_id,
            revision_id=document.revision_id,
            source=document.source,
            source_type=source_type,
            url=document.url,
            published_at=document.published_at,
            independence_group=independence_group,
            reliability_score=reliability,
            verification_status=evidence_status,
            supports_event=supports_event,
            claims=claims,
            snippet=(document.content or document.title)[:240],
        )

    @staticmethod
    def _evidence_status(
        event_status: VerificationStatus,
        supports_event: bool,
        reliability: float,
    ) -> VerificationStatus:
        """Make B's event-level verdict usable as C's evidence-level input.

        C's Agent 5 stores ``verification_status`` per evidence row.  We keep
        the event verdict as the main output and derive a conservative
        per-evidence status:
        - contradicting evidence is always ``contradicted``;
        - a verified/partial/pending event propagates its status to supporters;
        - for a contradicted event, official supporters remain ``verified`` and
          weaker supporters stay ``partially_supported``.
        """

        if not supports_event:
            return VerificationStatus.CONTRADICTED
        if event_status == VerificationStatus.CONTRADICTED:
            return (
                VerificationStatus.VERIFIED
                if reliability >= 0.9
                else VerificationStatus.PARTIALLY_SUPPORTED
            )
        return event_status

    def _heuristic_score(
        self,
        status: VerificationStatus,
        independent_sources: int,
        contradiction_count: int,
    ) -> float:
        score = (
            VERIFICATION_BASE_SCORE[status]
            + min(0.10, 0.03 * independent_sources)
            - 0.05 * contradiction_count
        )
        return round(max(0.05, min(0.98, score)), 3)
