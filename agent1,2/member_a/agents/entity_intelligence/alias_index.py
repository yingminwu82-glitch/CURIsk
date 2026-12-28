from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable, Literal

from shared.common.text import normalize_key
from shared.schemas.entity import EntityProfile, MentionType

TextField = Literal["title", "content"]


@dataclass(frozen=True)
class MentionRef:
    entity_id: str
    mention_type: MentionType
    alias_type: str
    is_confirmed: bool


@dataclass(frozen=True)
class Mention:
    field: TextField
    start: int
    end: int
    term: str
    quote: str
    refs: dict[str, tuple[MentionRef, ...]]

    @property
    def candidate_entity_ids(self) -> list[str]:
        return sorted(self.refs)

    @property
    def candidate_count(self) -> int:
        return len(self.refs)


def _has_ascii_word_chars(value: str) -> bool:
    return bool(re.search(r"[A-Za-z0-9]", value))


def _has_cjk(value: str) -> bool:
    return bool(re.search(r"[\u3400-\u9fff]", value))


def _pattern_for_term(term: str) -> str:
    escaped = re.escape(term)
    if _has_ascii_word_chars(term) and not _has_cjk(term):
        return rf"(?<![A-Za-z0-9]){escaped}(?![A-Za-z0-9])"
    return escaped


class AliasIndex:
    """Dictionary-based, deterministic entity/identifier matcher.

    Exact names and aliases are matched case-insensitively for ASCII terms. The
    index keeps every entity sharing a term so Agent 2 can surface ambiguity
    instead of silently choosing one entity.
    """

    def __init__(self, profiles: Iterable[EntityProfile]) -> None:
        self.profiles: dict[str, EntityProfile] = {}
        name_refs: dict[str, list[MentionRef]] = {}
        name_terms: dict[str, str] = {}
        identifier_refs: dict[str, list[MentionRef]] = {}
        identifier_terms: dict[str, str] = {}

        for profile in profiles:
            self.profiles[profile.entity_id] = profile
            self._add_term(
                name_refs,
                name_terms,
                term=profile.company_name,
                ref=MentionRef(
                    entity_id=profile.entity_id,
                    mention_type=MentionType.LEGAL_NAME,
                    alias_type="legal_name",
                    is_confirmed=True,
                ),
            )
            for alias in profile.aliases:
                self._add_term(
                    name_refs,
                    name_terms,
                    term=alias.name,
                    ref=MentionRef(
                        entity_id=profile.entity_id,
                        mention_type=MentionType.ALIAS,
                        alias_type=alias.alias_type,
                        is_confirmed=alias.is_confirmed,
                    ),
                )
            for identifier in profile.identifiers:
                key = normalize_key(identifier.value)
                identical = identifier_refs.setdefault(key, [])
                if not any(
                    item.entity_id == profile.entity_id
                    and item.alias_type == identifier.identifier_type
                    for item in identical
                ):
                    identical.append(
                        MentionRef(
                            entity_id=profile.entity_id,
                            mention_type=MentionType.IDENTIFIER,
                            alias_type=identifier.identifier_type,
                            is_confirmed=True,
                        )
                    )
                identifier_terms.setdefault(key, identifier.value)

        self._name_refs = {
            key: tuple(value) for key, value in name_refs.items() if key
        }
        self._identifier_refs = {
            key: tuple(value) for key, value in identifier_refs.items() if key
        }
        self._name_regex = self._compile(self._name_refs, name_terms)
        self._identifier_regex = self._compile(
            self._identifier_refs, identifier_terms
        )

    @staticmethod
    def _add_term(
        refs: dict[str, list[MentionRef]],
        terms: dict[str, str],
        *,
        term: str,
        ref: MentionRef,
    ) -> None:
        key = normalize_key(term)
        if not key:
            return
        bucket = refs.setdefault(key, [])
        if not any(
            item.entity_id == ref.entity_id
            and item.mention_type == ref.mention_type
            and item.alias_type == ref.alias_type
            for item in bucket
        ):
            bucket.append(ref)
        existing = terms.get(key)
        if existing is None or len(term) > len(existing):
            terms[key] = term

    @staticmethod
    def _compile(
        refs: dict[str, tuple[MentionRef, ...]],
        terms: dict[str, str],
    ) -> re.Pattern[str] | None:
        if not refs:
            return None
        ordered_terms = sorted(
            (terms[key] for key in refs if key in terms),
            key=len,
            reverse=True,
        )
        if not ordered_terms:
            return None
        pattern = "|".join(_pattern_for_term(term) for term in ordered_terms)
        return re.compile(pattern, re.IGNORECASE)

    def _matches(
        self,
        *,
        field: TextField,
        text: str,
    ) -> list[Mention]:
        mentions: list[Mention] = []
        if not text:
            return mentions

        for regex, refs in (
            (self._name_regex, self._name_refs),
            (self._identifier_regex, self._identifier_refs),
        ):
            if regex is None:
                continue
            for match in regex.finditer(text):
                key = normalize_key(match.group(0))
                candidates = refs.get(key, ())
                if not candidates:
                    continue
                grouped: dict[str, list[MentionRef]] = {}
                for candidate in candidates:
                    grouped.setdefault(candidate.entity_id, []).append(candidate)
                mentions.append(
                    Mention(
                        field=field,
                        start=match.start(),
                        end=match.end(),
                        term=match.group(0),
                        quote=match.group(0),
                        refs={
                            entity_id: tuple(values)
                            for entity_id, values in grouped.items()
                        },
                    )
                )
        mentions.sort(key=lambda item: (item.start, item.end))
        return mentions

    def find_mentions(
        self,
        *,
        title: str,
        content: str,
    ) -> list[Mention]:
        return [
            *self._matches(field="title", text=title),
            *self._matches(field="content", text=content),
        ]

    @property
    def entity_ids(self) -> list[str]:
        return sorted(self.profiles)
