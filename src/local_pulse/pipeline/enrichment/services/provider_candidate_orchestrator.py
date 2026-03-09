"""Shared candidate orchestration helpers for enrichment providers."""

import asyncio
from collections.abc import Awaitable, Callable, Mapping, Sequence
from typing import Any

from local_pulse.pipeline.enrichment.protocols import EnrichmentData


def extract_entity_name(entity: Mapping[str, Any]) -> str | None:
    """Extract non-empty string entity name from provider input payload."""

    value = entity.get("name", "")
    if not isinstance(value, str):
        return None
    normalized = value.strip()
    return normalized or None


async def gather_candidate_payloads(
    candidates: Sequence[dict[str, Any]],
    fetch_candidate: Callable[[dict[str, Any]], Awaitable[dict[str, Any] | None]],
) -> list[dict[str, Any]]:
    """Fetch candidate payloads concurrently and drop `None` responses."""

    if not candidates:
        return []

    tasks = [asyncio.create_task(fetch_candidate(candidate)) for candidate in candidates]
    results = await asyncio.gather(*tasks)
    return [payload for payload in results if payload]


def is_confident_match(
    payload: dict[str, Any],
    *,
    min_score: float,
) -> bool:
    """Check if a candidate payload meets the confidence threshold."""

    match_confidence = payload.get("match_confidence")
    if match_confidence in (None, "none"):
        return False
    match_score = payload.get("match_score")
    if not isinstance(match_score, (int, float)):
        return False
    return match_score >= min_score


def filter_confident_candidates(
    payloads: Sequence[dict[str, Any]],
    is_confident: Callable[[dict[str, Any]], bool],
) -> list[dict[str, Any]]:
    """Filter payloads to confidence-qualified candidates."""

    return [payload for payload in payloads if is_confident(payload)]


def select_best_candidate(
    payloads: Sequence[dict[str, Any]],
    *,
    preferred_identifier: str | int | None,
    identifier_key: str,
    score_key: str = "match_score",
) -> dict[str, Any] | None:
    """Select best payload, preferring identifier match then highest score."""

    if not payloads:
        return None

    if preferred_identifier is not None:
        for payload in payloads:
            if payload.get(identifier_key) == preferred_identifier:
                return payload

    return max(payloads, key=lambda payload: payload.get(score_key, 0.0))


def replace_candidate(
    payloads: Sequence[dict[str, Any]],
    *,
    replacement: dict[str, Any],
    identifier_key: str,
) -> list[dict[str, Any]]:
    """Replace matching candidate entry by identifier while preserving order."""

    replacement_id = replacement.get(identifier_key)
    if replacement_id is None:
        return [dict(payload) for payload in payloads]

    resolved: list[dict[str, Any]] = []
    for payload in payloads:
        if payload.get(identifier_key) == replacement_id:
            resolved.append(replacement)
        else:
            resolved.append(payload)
    return resolved


def build_enrichment_payload(
    *,
    provider_name: str,
    payload: dict[str, Any],
    candidates: Sequence[dict[str, Any]],
    description_key: str = "description",
) -> EnrichmentData:
    """Construct provider enrichment response with candidate list attached."""

    normalized_payload = dict(payload)
    normalized_payload["candidates"] = list(candidates)
    description = normalized_payload.get(description_key, "")
    if not isinstance(description, str):
        description = ""
    return EnrichmentData(
        description=description,
        provider_data=normalized_payload,
        provider_name=provider_name,
    )
