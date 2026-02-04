"""Map agentic search evidence into static pipeline upload fields."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from apps.agent.search.models import SearchCandidate, SearchContext
from apps.agent.util.url_filters import is_social_url
from apps.shared.constants import (
    MAX_EXTRA_CONTEXT_LENGTH,
    MAX_LOCATION_HINT_LENGTH,
    MAX_PLACE_ID_LENGTH,
    MAX_URL_LENGTH,
)
from apps.shared.url_validator import URLValidationError, validate_url_safe


def _truncate(value: str | None, max_len: int) -> str | None:
    if not value:
        return None
    if len(value) <= max_len:
        return value
    return value[: max_len - 3].rstrip() + "..."


def _dedupe_preserve(values: list[str]) -> list[str]:
    seen: set[str] = set()
    unique: list[str] = []
    for value in values:
        key = value.strip().lower()
        if not key or key in seen:
            continue
        seen.add(key)
        unique.append(value)
    return unique


def _prefix_handles(values: list[str]) -> list[str]:
    prefixed: list[str] = []
    for value in values:
        cleaned = value.strip()
        if not cleaned:
            continue
        if cleaned.startswith("@"):
            prefixed.append(cleaned)
        else:
            prefixed.append(f"@{cleaned}")
    return prefixed


def _instagram_profile_urls(values: list[str]) -> list[str]:
    urls: list[str] = []
    for value in values:
        cleaned = value.strip()
        if not cleaned:
            continue
        if cleaned.startswith("@"):
            cleaned = cleaned[1:]
        if not cleaned:
            continue
        urls.append(f"https://www.instagram.com/{cleaned}/")
    return _dedupe_preserve(urls)


def _validate_url(value: str) -> str | None:
    if not value or not isinstance(value, str):
        return None
    trimmed = value.strip()
    if not trimmed or len(trimmed) > MAX_URL_LENGTH:
        return None
    try:
        return validate_url_safe(trimmed, allow_local_urls=False)
    except URLValidationError:
        return None


def _collect_user_urls(
    event_candidate: SearchCandidate | None,
    entity_candidates: list[SearchCandidate],
    extra_urls: list[str] | None = None,
) -> tuple[list[str], list[str], list[str]]:
    urls: list[str] = []
    if extra_urls:
        urls.extend(extra_urls)
    if event_candidate:
        urls.append(event_candidate.url)
    for candidate in entity_candidates:
        if candidate.url:
            urls.append(candidate.url)
    valid: list[str] = []
    invalid: list[str] = []
    social: list[str] = []
    for url in urls:
        normalized = _validate_url(url)
        if normalized:
            if is_social_url(normalized):
                social.append(normalized)
            else:
                valid.append(normalized)
        elif url:
            invalid.append(url)
    return _dedupe_preserve(valid), _dedupe_preserve(invalid), _dedupe_preserve(social)


def _build_location_hint(context: SearchContext) -> str | None:
    parts: list[str] = []
    if context.venue_name:
        parts.append(context.venue_name.strip())
    if context.city:
        parts.append(context.city.strip())
    if context.country:
        parts.append(context.country.strip())
    if not parts:
        return None
    hint = ", ".join(part for part in parts if part)
    return _truncate(hint, MAX_LOCATION_HINT_LENGTH)


def _build_extra_context(
    context: SearchContext,
    evidence_highlights: list[str],
    *,
    event_url: str | None = None,
    ticketing_url: str | None = None,
    social_urls: list[str] | None = None,
    candidate_urls: list[str] | None = None,
) -> str | None:
    lines: list[str] = []
    if context.event_name:
        lines.append(f"Event: {context.event_name}")
    if context.event_date:
        lines.append(f"Date: {context.event_date}")
    if context.venue_name:
        lines.append(f"Venue: {context.venue_name}")
    location_parts = [part for part in [context.city, context.country] if part]
    if location_parts:
        lines.append(f"Location: {', '.join(location_parts)}")
    if context.artists:
        lines.append(f"Lineup: {', '.join(context.artists)}")
    if context.mentions:
        lines.append(f"Mentions: {', '.join(_prefix_handles(context.mentions))}")
        mention_urls = _instagram_profile_urls(context.mentions)
        if mention_urls:
            lines.append(f"Mention URLs: {' '.join(mention_urls)}")
    if context.tagged_accounts:
        lines.append(f"Tagged accounts: {', '.join(_prefix_handles(context.tagged_accounts))}")
        tagged_urls = _instagram_profile_urls(context.tagged_accounts)
        if tagged_urls:
            lines.append(f"Tagged URLs: {' '.join(tagged_urls)}")
    if context.hashtags:
        lines.append(f"Hashtags: {', '.join(context.hashtags)}")
    if event_url:
        lines.append(f"Event URL: {event_url}")
    if ticketing_url:
        lines.append(f"Ticketing URL: {ticketing_url}")
    if context.caption_urls:
        lines.append(f"Caption URLs: {' '.join(context.caption_urls)}")
    if context.location_url and not is_social_url(context.location_url):
        lines.append(f"Location URL: {context.location_url}")
    if social_urls:
        lines.append(f"Social URLs: {' '.join(social_urls)}")
    if candidate_urls:
        lines.append(f"Candidate URLs: {' '.join(candidate_urls)}")
    if context.instagram_caption:
        caption = context.instagram_caption.strip()
        if caption:
            lines.append("Caption:")
            lines.append(caption)
    if evidence_highlights:
        lines.append("Evidence: " + " | ".join(evidence_highlights))

    if not lines:
        return None

    combined = "\n".join(lines)
    return _truncate(combined, MAX_EXTRA_CONTEXT_LENGTH)


@dataclass(frozen=True)
class UploadPayloadResult:
    payload: dict[str, Any]
    invalid_urls: list[str]


def build_upload_request_payload(
    *,
    context: SearchContext,
    event_candidate: SearchCandidate | None,
    ticketing_candidate: SearchCandidate | None,
    entity_candidates: list[SearchCandidate] | None = None,
    venue_place_id: str | None = None,
    evidence_highlights: list[str] | None = None,
    candidate_urls: list[str] | None = None,
) -> UploadPayloadResult:
    """Build upload request payload for the static pipeline."""

    entities = entity_candidates or []
    extra_urls: list[str] = []
    if context.caption_urls:
        extra_urls.extend(context.caption_urls)
    if context.location_url:
        extra_urls.append(context.location_url)
    if candidate_urls:
        extra_urls.extend(candidate_urls)
    user_urls, invalid_urls, social_urls = _collect_user_urls(event_candidate, entities, extra_urls)

    ticketing_url = None
    if ticketing_candidate and ticketing_candidate.url:
        ticketing_url = _validate_url(ticketing_candidate.url)
        if not ticketing_url:
            invalid_urls.append(ticketing_candidate.url)
            invalid_urls = _dedupe_preserve(invalid_urls)
        elif is_social_url(ticketing_url):
            social_urls.append(ticketing_url)
            ticketing_url = None

    if ticketing_url and ticketing_url in user_urls:
        user_urls = [url for url in user_urls if url != ticketing_url]

    if context.instagram_post_url:
        social_urls.append(context.instagram_post_url)

    payload: dict[str, Any] = {}
    if user_urls:
        payload["user_provided_urls"] = user_urls
    if ticketing_url:
        payload["ticketing_url"] = ticketing_url

    location_hint = _build_location_hint(context)
    if location_hint:
        payload["location_hint"] = location_hint

    if venue_place_id:
        payload["venue_place_id"] = _truncate(venue_place_id.strip(), MAX_PLACE_ID_LENGTH)

    extra_context = _build_extra_context(
        context,
        evidence_highlights or [],
        event_url=event_candidate.url if event_candidate else None,
        ticketing_url=ticketing_url,
        social_urls=_dedupe_preserve(social_urls),
        candidate_urls=_dedupe_preserve(candidate_urls or []),
    )
    if extra_context:
        payload["extra_context"] = extra_context

    return UploadPayloadResult(payload=payload, invalid_urls=invalid_urls)


__all__ = ["UploadPayloadResult", "build_upload_request_payload"]
