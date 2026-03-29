"""Stable subject identities for graph-backed enrichment workflow steps."""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass
from typing import Any

_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")


def _normalize_fragment(value: str | None, *, fallback: str) -> str:
    normalized = _NON_ALNUM_RE.sub("-", (value or "").strip().lower()).strip("-")
    return normalized or fallback


def poster_subject_key(poster_id: str) -> str:
    """Poster subject identity is stable by UUID."""
    return poster_id


def provider_subject_key(entity_subject_key: str, provider_name: str) -> str:
    return f"{entity_subject_key}:{_normalize_fragment(provider_name, fallback='provider')}"


@dataclass(frozen=True)
class PosterEntitySubject:
    """Stable per-poster subject identity for a ranked entity candidate."""

    subject_key: str
    entity: dict[str, Any]
    ordinal: int


def build_poster_entity_subjects(entities: list[dict[str, Any]]) -> list[PosterEntitySubject]:
    """Derive stable per-poster entity identities from ordered entity candidates."""
    counts: defaultdict[str, int] = defaultdict(int)
    subjects: list[PosterEntitySubject] = []

    for entity in entities:
        entity_type = _normalize_fragment(entity.get("entity_type"), fallback="entity")
        name = _normalize_fragment(entity.get("name"), fallback="unknown")
        role = _normalize_fragment(entity.get("event_role"), fallback="role")
        base_key = f"{entity_type}:{name}:{role}"
        counts[base_key] += 1
        ordinal = counts[base_key]
        subject_key = f"{base_key}:{ordinal}"

        payload = dict(entity)
        payload["workflow_subject_key"] = subject_key
        subjects.append(
            PosterEntitySubject(
                subject_key=subject_key,
                entity=payload,
                ordinal=ordinal,
            )
        )

    return subjects


def build_subject_lookup(entities: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {
        str(entity["workflow_subject_key"]): entity
        for entity in entities
        if entity.get("workflow_subject_key")
    }
