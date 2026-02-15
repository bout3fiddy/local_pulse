"""Helpers for canonical SEO URL construction."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any
from urllib.parse import urljoin

from apps.frontend.config import get_settings
from apps.frontend.models import EventDetail
from apps.frontend.services.slug_service import create_slug

settings = get_settings()
LOCATION_WITH_COUNTRY_PARTS = 3
LOCATION_TWO_PARTS = 2
POSTAL_PREFIX_ALPHA_TOKEN_MAX_LENGTH = 3


def _normalize_location_city_candidate(candidate: str) -> str:
    """Strip common leading postal-code tokens from location-derived city candidates."""
    tokens = [token for token in candidate.strip().split() if token]
    while tokens and any(char.isdigit() for char in tokens[0]):
        tokens = tokens[1:]

    while (
        len(tokens) > 1
        and tokens[0].isalpha()
        and tokens[0].isupper()
        and len(tokens[0]) <= POSTAL_PREFIX_ALPHA_TOKEN_MAX_LENGTH
    ):
        tokens = tokens[1:]

    if not tokens:
        return candidate
    return " ".join(tokens)


def _slugify_city_candidate(candidate: str | None) -> str | None:
    if not candidate:
        return None
    city_slug = create_slug(_normalize_location_city_candidate(candidate))
    return city_slug or None


def _is_venue_location_segment(segment: str, venue_name: str | None) -> bool:
    if not venue_name:
        return False
    segment_slug = create_slug(_normalize_location_city_candidate(segment.strip()))
    venue_slug = create_slug(venue_name.strip())
    if not segment_slug or not venue_slug:
        return False
    return segment_slug == venue_slug or segment_slug in venue_slug or venue_slug in segment_slug


def _select_location_city_candidate(parts: list[str], *, venue_name: str | None) -> str:
    if len(parts) >= LOCATION_WITH_COUNTRY_PARTS:
        return parts[-2]
    if len(parts) == LOCATION_TWO_PARTS and _is_venue_location_segment(parts[0], venue_name):
        return parts[1]
    return parts[0]


def get_city_slug_from_event_detail(event_detail: EventDetail) -> str | None:
    """Resolve city slug from venue metadata, with location fallback."""
    venue = event_detail.venue
    if venue and isinstance(venue.google_places, dict):
        city = venue.google_places.get("city")
        if isinstance(city, str) and city.strip():
            city_slug = _slugify_city_candidate(city.strip())
            if city_slug:
                return city_slug

    location = event_detail.event.location
    if isinstance(location, str) and location.strip():
        parts = [part.strip() for part in location.split(",") if part.strip()]
        if parts:
            venue_name = venue.name if venue and isinstance(venue.name, str) else None
            candidate = _select_location_city_candidate(parts, venue_name=venue_name)
            city_slug = _slugify_city_candidate(candidate)
            if city_slug:
                return city_slug

    return None


def build_event_slug(title: str | None, poster_id: str) -> str:
    """Build canonical event slug including stable poster suffix."""
    title_slug = create_slug((title or "").strip())
    if not title_slug:
        return poster_id
    return f"{title_slug}--{poster_id}"


def build_event_path(*, city_slug: str | None, event_slug: str) -> str:
    """Build canonical path for an event page."""
    if city_slug:
        return f"/events/{city_slug}/e/{event_slug}/"
    return f"/events/e/{event_slug}/"


def build_event_path_from_detail(event_detail: EventDetail) -> str:
    """Build canonical event path from EventDetail model."""
    event_slug = build_event_slug(event_detail.event.title, event_detail.poster.poster_id)
    city_slug = get_city_slug_from_event_detail(event_detail)
    return build_event_path(city_slug=city_slug, event_slug=event_slug)


def build_event_path_from_search_blob(
    *, poster_id: str, search_blob: Mapping[str, Any] | None
) -> str:
    """Build canonical event path from poster/search_blob row data."""
    title: str | None = None
    city_slug: str | None = None

    if search_blob:
        raw_title = search_blob.get("title")
        if isinstance(raw_title, str) and raw_title.strip():
            title = raw_title.strip()

        raw_city = search_blob.get("venue_city")
        if isinstance(raw_city, str) and raw_city.strip():
            city_slug = _slugify_city_candidate(raw_city.strip())

    event_slug = build_event_slug(title, poster_id)
    return build_event_path(city_slug=city_slug, event_slug=event_slug)


def to_absolute_url(path: str) -> str:
    """Resolve absolute URL for canonical/sitemap usage."""
    base = settings.site_url.rstrip("/") + "/"
    return urljoin(base, path.lstrip("/"))
