"""Formatting helpers for context document sections."""

from __future__ import annotations

from typing import Any

from apps.shared.constants import (
    CONTENT_PREVIEW_LENGTH_100,
    CONTENT_PREVIEW_LENGTH_200,
    MIN_SUBSTANTIAL_CONTENT_LENGTH,
)

MAX_ENTITY_DESCRIPTION_CHARS = 2000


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
    if not social_media or not isinstance(social_media, dict):
        return ""

    links: list[str] = []
    for platform, data in social_media.items():
        if isinstance(data, dict) and data.get("url"):
            links.append(f"{platform}: {data['url']}")
        elif isinstance(data, str) and data.startswith("http"):
            links.append(f"{platform}: {data}")

    return f"\n  Social Media: {', '.join(links)}" if links else ""


def format_venue_data(google_places: dict[str, Any]) -> str:
    """Format Google Places venue data into display lines."""
    if not google_places or not isinstance(google_places, dict):
        return ""

    lines: list[str] = []
    website = google_places.get("website") or google_places.get("websiteUri")
    if website:
        lines.append(f"\n  Website: {website}")

    address = google_places.get("address") or google_places.get("formattedAddress")
    if address:
        lines.append(f"\n  Address: {address}")

    phone = google_places.get("phone") or google_places.get("internationalPhoneNumber")
    if phone:
        lines.append(f"\n  Phone: {phone}")

    rating = google_places.get("rating")
    user_count = google_places.get("user_rating_count") or google_places.get("userRatingCount")
    if rating and user_count:
        lines.append(f"\n  Rating: {rating}/5 ({user_count} reviews)")

    osm_url = google_places.get("osm_url") or google_places.get("openstreetmap_url")
    if osm_url:
        lines.append(f"\n  OpenStreetMap: {osm_url}")

    return "".join(lines)


def format_spotify_data(spotify: dict[str, Any]) -> str:
    """Format Spotify data into a display string."""
    if not spotify or not isinstance(spotify, dict):
        return ""

    spotify_url = spotify.get("artist_url") or spotify.get("url")
    return f"\n  Spotify: {spotify_url}" if spotify_url else ""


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
