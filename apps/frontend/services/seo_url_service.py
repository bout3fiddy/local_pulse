"""Helpers for canonical SEO URL construction."""

from __future__ import annotations

from urllib.parse import urljoin

from apps.frontend.config import get_settings
from apps.frontend.models import EventDetail, EventSummary
from apps.frontend.services.slug_service import create_slug

settings = get_settings()
LOCATION_WITH_COUNTRY_PARTS = 3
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


def get_city_slug_from_event_detail(event_detail: EventDetail) -> str | None:
    """Resolve city slug from venue metadata, with location fallback."""
    venue = event_detail.venue
    if venue and isinstance(venue.google_places, dict):
        city = venue.google_places.get("city")
        if isinstance(city, str) and city.strip():
            city_slug = create_slug(city.strip())
            if city_slug:
                return city_slug

    location = event_detail.event.location
    if isinstance(location, str) and location.strip():
        parts = [part.strip() for part in location.split(",") if part.strip()]
        if parts:
            candidate = parts[-2] if len(parts) >= LOCATION_WITH_COUNTRY_PARTS else parts[-1]
            city_slug = create_slug(_normalize_location_city_candidate(candidate))
            if city_slug:
                return city_slug

    return None


def get_city_slug_from_event_summary(event: EventSummary) -> str | None:
    """Resolve city slug from event summary data."""
    if event.venue_city and event.venue_city.strip():
        city_slug = create_slug(event.venue_city.strip())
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


def build_event_path_from_summary(event: EventSummary) -> str:
    """Build canonical event path from EventSummary model."""
    event_slug = build_event_slug(event.title, event.poster_id)
    city_slug = get_city_slug_from_event_summary(event)
    return build_event_path(city_slug=city_slug, event_slug=event_slug)


def to_absolute_url(path: str) -> str:
    """Resolve absolute URL for canonical/sitemap usage."""
    base = settings.site_url.rstrip("/") + "/"
    return urljoin(base, path.lstrip("/"))
