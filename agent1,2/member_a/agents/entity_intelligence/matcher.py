from __future__ import annotations

from dataclasses import dataclass, field

from shared.common.ids import new_id
from shared.common.time import utcnow
from shared.schemas.entity import (
    EntityCandidate,
    EntityDecision,
    EntityMatchResult,
    EntityResolveResponse,
    EvidenceSpan,
    MentionType,
)
from shared.schemas.monitoring import MonitoringDocument

from .alias_index import AliasIndex, Mention, MentionRef

ALGORITHM_VERSION = "entity-match-v1.1"
DIRECT_THRESHOLD = 0.85
AMBIGUITY_MARGIN = 0.15

IDENTIFIER_SCORE = 0.97
UNIQUE_LEGAL_NAME_SCORE = 0.92
UNIQUE_ALIAS_SCORE = 0.85
UNCONFIRMED_ALIAS_SCORE = 0.78
SHARED_ALIAS_SCORE = 0.55


@dataclass
class EntityAssessment:
    entity_id: str
    base_score: float = 0.0
    categories: set[str] = field(default_factory=set)
    direct_capable: bool = False
    has_unconfirmed_alias: bool = False
    shared_candidates: set[str] = field(default_factory=set)
    mentions: list[Mention] = field(default_factory=list)
    evidence: list[EvidenceSpan] = field(default_factory=list)

    @property
    def corroborated_score(self) -> float:
        independent_categories = {
            category
            for category in self.categories
            if category in {"identifier", "legal_name", "alias"}
        }
        bonus = 0.02 if len(independent_categories) >= 2 else 0.0
        return round(min(0.99, self.base_score + bonus), 4)


class EntityMatcher:
    def __init__(self, index: AliasIndex) -> None:
        self.index = index

    @staticmethod
    def _mention_type_for_target(
        mention: Mention,
        entity_id: str,
    ) -> MentionType:
        refs = mention.refs[entity_id]
        if any(ref.mention_type == MentionType.IDENTIFIER for ref in refs):
            return MentionType.IDENTIFIER
        if any(ref.mention_type == MentionType.LEGAL_NAME for ref in refs):
            return MentionType.LEGAL_NAME
        return MentionType.ALIAS

    @staticmethod
    def _evidence_for_target(
        mention: Mention,
        entity_id: str,
    ) -> EvidenceSpan:
        return EvidenceSpan(
            field=mention.field,
            start=mention.start,
            end=mention.end,
            term=mention.term,
            quote=mention.quote,
            mention_type=EntityMatcher._mention_type_for_target(
                mention,
                entity_id,
            ),
            candidate_entity_ids=mention.candidate_entity_ids,
        )

    def _assess_entity(
        self,
        mentions: list[Mention],
        entity_id: str,
    ) -> EntityAssessment:
        assessment = EntityAssessment(entity_id=entity_id)
        for mention in mentions:
            refs = mention.refs.get(entity_id)
            if not refs:
                continue
            assessment.mentions.append(mention)
            assessment.evidence.append(
                self._evidence_for_target(mention, entity_id)
            )

            if mention.candidate_count > 1:
                assessment.base_score = max(
                    assessment.base_score,
                    SHARED_ALIAS_SCORE,
                )
                assessment.categories.add("shared_alias")
                assessment.shared_candidates.update(mention.candidate_entity_ids)
                continue

            ref_types = {ref.mention_type for ref in refs}
            if MentionType.IDENTIFIER in ref_types:
                assessment.base_score = max(
                    assessment.base_score,
                    IDENTIFIER_SCORE,
                )
                assessment.categories.add("identifier")
                assessment.direct_capable = True
            elif MentionType.LEGAL_NAME in ref_types:
                assessment.base_score = max(
                    assessment.base_score,
                    UNIQUE_LEGAL_NAME_SCORE,
                )
                assessment.categories.add("legal_name")
                assessment.direct_capable = True
            elif MentionType.ALIAS in ref_types:
                if any(ref.is_confirmed for ref in refs):
                    assessment.base_score = max(
                        assessment.base_score,
                        UNIQUE_ALIAS_SCORE,
                    )
                    assessment.categories.add("alias")
                    assessment.direct_capable = True
                else:
                    assessment.base_score = max(
                        assessment.base_score,
                        UNCONFIRMED_ALIAS_SCORE,
                    )
                    assessment.categories.add("alias_unconfirmed")
                    assessment.has_unconfirmed_alias = True
        return assessment

    def _assessments(self, mentions: list[Mention]) -> list[EntityAssessment]:
        entity_ids: set[str] = set()
        for mention in mentions:
            entity_ids.update(mention.refs)
        return [
            self._assess_entity(mentions, entity_id)
            for entity_id in sorted(entity_ids)
        ]

    def _candidate(self, assessment: EntityAssessment) -> EntityCandidate:
        profile = self.index.profiles[assessment.entity_id]
        matched_terms: list[str] = []
        for mention in assessment.mentions:
            if mention.term not in matched_terms:
                matched_terms.append(mention.term)
        return EntityCandidate(
            entity_id=profile.entity_id,
            company_name=profile.company_name,
            match_confidence=assessment.corroborated_score,
            matched_terms=matched_terms,
            evidence=assessment.evidence,
        )

    def _rank_candidates(
        self,
        assessments: list[EntityAssessment],
    ) -> list[EntityCandidate]:
        candidates = [self._candidate(item) for item in assessments]
        candidates.sort(
            key=lambda item: (-item.match_confidence, item.entity_id)
        )
        return candidates

    def assess_document(
        self,
        document: MonitoringDocument,
    ) -> list[EntityAssessment]:
        mentions = self.index.find_mentions(
            title=document.title,
            content=document.content,
        )
        return self._assessments(mentions)

    def rank_candidates(
        self,
        assessments: list[EntityAssessment],
    ) -> list[EntityCandidate]:
        return self._rank_candidates(assessments)

    def resolve(self, text: str, *, limit: int = 10) -> EntityResolveResponse:
        mentions = self.index.find_mentions(title="", content=text)
        assessments = self._assessments(mentions)
        candidates = self._rank_candidates(assessments)[:limit]
        ambiguous = False
        if candidates:
            top = candidates[0]
            second_score = candidates[1].match_confidence if len(candidates) > 1 else 0.0
            ambiguous = (
                top.match_confidence < DIRECT_THRESHOLD
                or (len(candidates) > 1 and top.match_confidence - second_score < AMBIGUITY_MARGIN)
            )
        return EntityResolveResponse(candidates=candidates, ambiguous=ambiguous)

    def _review_reason(self, assessment: EntityAssessment) -> str:
        if assessment.shared_candidates:
            return "别名同时对应多个企业，文档缺少可唯一消歧的标识符。"
        if assessment.has_unconfirmed_alias:
            return "仅命中未确认别名，需要人工确认。"
        return "匹配置信度不足，需要人工复核。"

    def match_document(
        self,
        document: MonitoringDocument,
        target_entity_ids: list[str],
    ) -> list[EntityMatchResult]:
        mentions = self.index.find_mentions(
            title=document.title,
            content=document.content,
        )
        assessments = self._assessments(mentions)
        assessment_by_id = {item.entity_id: item for item in assessments}
        candidates = self._rank_candidates(assessments)

        results: list[EntityMatchResult] = []
        seen_targets: set[str] = set()
        for target_entity_id in target_entity_ids:
            if target_entity_id in seen_targets:
                continue
            seen_targets.add(target_entity_id)
            assessment = assessment_by_id.get(target_entity_id)
            if assessment is None:
                results.append(
                    EntityMatchResult(
                        match_id=new_id("match"),
                        document_id=document.document_id,
                        revision_id=document.revision_id,
                        target_entity_id=target_entity_id,
                        decision=EntityDecision.UNMATCHED,
                        matched_entity_ids=[],
                        match_confidence=0.0,
                        evidence=[],
                        relation_path=[],
                        candidates=[],
                        needs_human_review=False,
                        review_reason=None,
                        algorithm_version=ALGORITHM_VERSION,
                        created_at=utcnow(),
                    )
                )
                continue

            if assessment.direct_capable:
                decision = EntityDecision.DIRECT
                confidence = assessment.corroborated_score
                matched_ids = [target_entity_id]
                review_reason = None
                needs_review = False
            else:
                decision = EntityDecision.AMBIGUOUS
                confidence = assessment.corroborated_score
                matched_ids = sorted(
                    assessment.shared_candidates or {target_entity_id}
                )
                review_reason = self._review_reason(assessment)
                needs_review = True

            results.append(
                EntityMatchResult(
                    match_id=new_id("match"),
                    document_id=document.document_id,
                    revision_id=document.revision_id,
                    target_entity_id=target_entity_id,
                    decision=decision,
                    matched_entity_ids=matched_ids,
                    match_confidence=confidence,
                    evidence=assessment.evidence,
                    relation_path=[],
                    candidates=candidates,
                    needs_human_review=needs_review,
                    review_reason=review_reason,
                    algorithm_version=ALGORITHM_VERSION,
                    created_at=utcnow(),
                )
            )
        return results
