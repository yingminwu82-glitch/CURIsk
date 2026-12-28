from __future__ import annotations

import re
from dataclasses import dataclass

from shared.common.ids import new_id
from shared.schemas.entity import (
    MentionType,
    Relationship,
    RelationshipEvidence,
)
from shared.schemas.monitoring import MonitoringDocument

from .alias_index import AliasIndex, Mention

SENTENCE_BOUNDARIES = "。！？!?；;\n"


@dataclass(frozen=True)
class _UsableMention:
    mention: Mention
    entity_id: str | None


class RelationshipExtractor:
    """Conservative deterministic extractor for explicit Chinese relations.

    Extracted claims are always ``pending``. They are candidate graph edges, not
    verified facts, and are never used for indirect matching until a human or
    upstream workflow accepts them.
    """

    def __init__(self, index: AliasIndex) -> None:
        self.index = index

    @staticmethod
    def _usable(mention: Mention) -> _UsableMention:
        if mention.candidate_count != 1:
            return _UsableMention(mention=mention, entity_id=None)
        entity_id = next(iter(mention.refs))
        refs = mention.refs[entity_id]
        if not any(
            ref.mention_type in {MentionType.LEGAL_NAME, MentionType.ALIAS}
            for ref in refs
        ):
            return _UsableMention(mention=mention, entity_id=None)
        return _UsableMention(mention=mention, entity_id=entity_id)

    @staticmethod
    def _sentence(text: str, start: int, end: int) -> str:
        sentence_start = 0
        for delimiter in SENTENCE_BOUNDARIES:
            index = text.rfind(delimiter, 0, start)
            if index >= 0:
                sentence_start = max(sentence_start, index + 1)
        sentence_end = len(text)
        for delimiter in SENTENCE_BOUNDARIES:
            index = text.find(delimiter, end)
            if index >= 0:
                sentence_end = min(sentence_end, index)
        quote = text[sentence_start:sentence_end].strip()
        if len(quote) > 500:
            quote = text[max(0, start - 120) : min(len(text), end + 180)].strip()
        return quote

    @staticmethod
    def _after_relation(after: str, noun: str) -> bool:
        cleaned = after.lstrip()
        if cleaned.startswith("的"):
            cleaned = cleaned[1:]
        for prefix in ("控股", "全资", "参股", "主要", "实际"):
            if cleaned.startswith(prefix):
                cleaned = cleaned[len(prefix) :]
                break
        if not cleaned.startswith(noun):
            return False
        tail = cleaned[len(noun) :]
        if tail.startswith(("提供", "供应", "向")):
            return False
        return True

    @staticmethod
    def _ownership_pct(value: str) -> float | None:
        match = re.search(r"(\d+(?:\.\d+)?)\s*%", value)
        if not match:
            return None
        percentage = float(match.group(1))
        if not 0 <= percentage <= 100:
            return None
        return percentage

    def _detect(
        self,
        text: str,
        left: Mention,
        right: Mention,
    ) -> tuple[str, float, float | None, bool] | None:
        between = text[left.end : right.start]
        if not between or len(between) > 120:
            return None
        if any(delimiter in between for delimiter in SENTENCE_BOUNDARIES):
            return None
        if any(
            negation in between
            for negation in ("不是", "并非", "不持有", "未持有", "没有", "并未")
        ):
            return None
        after = text[right.end : right.end + 100]
        after_lstrip = after.lstrip()

        if "担保" in after[:25] and ("为" in between or "向" in between):
            return "guarantees", 0.65, None, False

        if (
            "持有" in between
            or "持股" in between
            or "拥有" in between
        ) and ("股权" in after or "股份" in after or "股权" in between):
            percentage = self._ownership_pct(f"{between} {after}")
            confidence = 0.72 if percentage is not None else 0.62
            return "shareholder_of", confidence, percentage, False

        if ("是" in between or "为" in between) and self._after_relation(
            after, "股东"
        ):
            return "shareholder_of", 0.60, None, False

        if ("是" in between or "为" in between) and self._after_relation(
            after, "子公司"
        ):
            return "subsidiary_of", 0.72, None, False

        if ("是" in between or "为" in between) and self._after_relation(
            after, "母公司"
        ):
            # "A 是 B 的母公司" means B is a subsidiary of A.
            return "subsidiary_of", 0.72, None, True

        if ("是" in between or "为" in between) and self._after_relation(
            after, "董事"
        ):
            return "director_of", 0.70, None, False

        if ("是" in between or "为" in between) and self._after_relation(
            after, "供应商"
        ):
            return "supplier_of", 0.66, None, False

        if ("是" in between or "为" in between) and self._after_relation(
            after, "客户"
        ):
            return "customer_of", 0.64, None, False

        if ("为" in between or "向" in between) and (
            after_lstrip.startswith("提供")
            or after_lstrip.startswith("供应")
        ):
            return "supplier_of", 0.58, None, False

        if "由" in between and ("控股" in after or "控制" in after):
            return "subsidiary_of", 0.68, None, False

        return None

    def extract(self, document: MonitoringDocument) -> list[Relationship]:
        claims: dict[tuple[str, str, str, float | None], Relationship] = {}
        fields = [
            ("title", document.title),
            ("content", document.content),
        ]
        for field_name, field_text in fields:
            mentions = self.index.find_mentions(
                title=field_text if field_name == "title" else "",
                content=field_text if field_name == "content" else "",
            )
            if not mentions:
                continue
            usable = [self._usable(mention) for mention in mentions]
            for left, right in zip(usable, usable[1:]):
                if left.entity_id is None or right.entity_id is None:
                    continue
                if left.entity_id == right.entity_id:
                    continue
                detected = self._detect(
                    field_text,
                    left.mention,
                    right.mention,
                )
                if detected is None:
                    continue
                relationship_type, confidence, ownership_pct, reverse = detected
                source_entity_id = (
                    right.entity_id if reverse else left.entity_id
                )
                target_entity_id = (
                    left.entity_id if reverse else right.entity_id
                )
                quote = self._sentence(
                    field_text,
                    left.mention.start,
                    right.mention.end,
                )
                evidence = RelationshipEvidence(
                    document_id=document.document_id,
                    revision_id=document.revision_id,
                    source_url=document.url,
                    quote=quote,
                )
                key = (
                    source_entity_id,
                    target_entity_id,
                    relationship_type,
                    ownership_pct,
                )
                existing = claims.get(key)
                if existing is not None:
                    if quote not in {
                        item.quote for item in existing.evidence
                    }:
                        existing.evidence.append(evidence)
                    existing.confidence = max(existing.confidence, confidence)
                    continue
                claims[key] = Relationship(
                    relationship_id=new_id("rel"),
                    source_entity_id=source_entity_id,
                    target_entity_id=target_entity_id,
                    relationship_type=relationship_type,
                    ownership_pct=ownership_pct,
                    valid_from=None,
                    valid_to=None,
                    confidence=confidence,
                    evidence=[evidence],
                    extraction_method="rule_extraction",
                    review_status="pending",
                )
        return list(claims.values())
