"""Formatting helpers for context document sections."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from local_pulse.shared.constants import (
    CONTENT_PREVIEW_LENGTH_100,
    CONTENT_PREVIEW_LENGTH_200,
    MIN_SUBSTANTIAL_CONTENT_LENGTH,
)

MAX_ENTITY_DESCRIPTION_CHARS = 2000

SectionValueResolver = Callable[[Mapping[str, Any]], Any | None]
SectionValueFormatter = Callable[[Any], str]


@dataclass(frozen=True)
class SectionFieldTemplate:
    label: str
    resolver: SectionValueResolver
    formatter: SectionValueFormatter | None = None


def _as_mapping(value: Any) -> Mapping[str, Any] | None:
    if isinstance(value, dict):
        return value
    return None


def _resolve_first_nonempty(source: Mapping[str, Any], keys: Sequence[str]) -> Any | None:
    for key in keys:
        value = source.get(key)
        if value is None:
            continue
        if isinstance(value, str) and not value.strip():
            continue
        return value
    return None


def _resolver_from_keys(*keys: str) -> SectionValueResolver:
    return lambda source: _resolve_first_nonempty(source, keys)


def _format_as_text(value: Any) -> str:
    return str(value)


def _format_rating_summary(value: Any) -> str:
    rating, user_count = value
    return f"{rating}/5 ({user_count} reviews)"


def _resolve_rating_summary(source: Mapping[str, Any]) -> tuple[Any, Any] | None:
    rating = source.get("rating")
    user_count = source.get("user_rating_count") or source.get("userRatingCount")
    if rating and user_count:
        return rating, user_count
    return None


def _render_section_template(
    source: Mapping[str, Any] | None,
    *,
    templates: Sequence[SectionFieldTemplate],
) -> str:
    if not source:
        return ""

    lines: list[str] = []
    for template in templates:
        value = template.resolver(source)
        if value is None:
            continue
        formatter = template.formatter or _format_as_text
        rendered = formatter(value)
        if not rendered:
            continue
        lines.append(f"\n  {template.label}: {rendered}")

    return "".join(lines)


VENUE_SECTION_TEMPLATES: tuple[SectionFieldTemplate, ...] = (
    SectionFieldTemplate(label="Website", resolver=_resolver_from_keys("website", "websiteUri")),
    SectionFieldTemplate(
        label="Address", resolver=_resolver_from_keys("address", "formattedAddress")
    ),
    SectionFieldTemplate(
        label="Phone",
        resolver=_resolver_from_keys("phone", "internationalPhoneNumber"),
    ),
    SectionFieldTemplate(
        label="Rating",
        resolver=_resolve_rating_summary,
        formatter=_format_rating_summary,
    ),
)

SPOTIFY_SECTION_TEMPLATES: tuple[SectionFieldTemplate, ...] = (
    SectionFieldTemplate(label="Spotify", resolver=_resolver_from_keys("artist_url", "url")),
)


def format_pricing(pricing: dict[str, Any]) -> str:
    """Format pricing dict into a readable string."""
    if pricing.get("free"):
        return "Free"

    parts: list[str] = []
    currency_code = pricing.get("currency", "EUR")
    currency_symbol = (
        "\u20ac" if currency_code and currency_code.upper() in {"EUR", "EURO"} else ""
    ) or (currency_code or "")

    min_price = pricing.get("min")
    max_price = pricing.get("max")
    amount = pricing.get("amount")

    if min_price is not None and max_price is not None:
        parts.append(f"{currency_symbol}{min_price} - {currency_symbol}{max_price}")
    elif amount is not None:
        parts.append(f"{currency_symbol}{amount}")
    elif min_price is not None:
        parts.append(f"From {currency_symbol}{min_price}")
    elif max_price is not None:
        parts.append(f"Up to {currency_symbol}{max_price}")

    details = pricing.get("details", "")
    if details and "not visible" not in details.lower():
        if parts:
            parts.append(f"({details})")
        else:
            parts.append(details)

    return " ".join(parts) if parts else ""


def format_social_media_links(social_media: dict[str, Any]) -> str:
    """Format social media links into a display string."""
    payload = _as_mapping(social_media)
    if not payload:
        return ""

    links: list[str] = []
    for platform, data in payload.items():
        url: str | None = None
        nested_data = _as_mapping(data)
        if nested_data:
            nested_url = nested_data.get("url")
            if isinstance(nested_url, str) and nested_url:
                url = nested_url
        elif isinstance(data, str) and data.startswith("http"):
            url = data

        if url:
            links.append(f"{platform}: {url}")

    return f"\n  Social Media: {', '.join(links)}" if links else ""


def format_venue_data(google_places: dict[str, Any]) -> str:
    """Format Google Places venue data into display lines."""
    return _render_section_template(_as_mapping(google_places), templates=VENUE_SECTION_TEMPLATES)


def format_spotify_data(spotify: dict[str, Any]) -> str:
    """Format Spotify data into a display string."""
    return _render_section_template(_as_mapping(spotify), templates=SPOTIFY_SECTION_TEMPLATES)


def extract_external_context(context_doc: str) -> str:
    """Extract raw external content from an existing context document."""
    marker = "## EXTERNAL CONTEXT"
    start_idx = context_doc.find(marker)
    if start_idx == -1:
        return ""

    content_start = context_doc.find("\n", start_idx)
    if content_start == -1:
        return ""
    content_start += 1

    next_section = context_doc.find("\n## ", content_start)
    if next_section == -1:
        raw_content = context_doc[content_start:].strip()
    else:
        raw_content = context_doc[content_start:next_section].strip()

    if (
        raw_content.startswith("FROM ")
        or "URL:" in raw_content[:CONTENT_PREVIEW_LENGTH_100]
        or "http" in raw_content[:CONTENT_PREVIEW_LENGTH_200]
        or len(raw_content) > MIN_SUBSTANTIAL_CONTENT_LENGTH
    ):
        return raw_content

    return ""
