"""Helpers for canonical SEO URL construction."""

import html
from collections.abc import Mapping
from typing import Any
from urllib.parse import urljoin

from local_pulse.public_runtime.config import get_settings
from local_pulse.public_runtime.models import EventDetail
from local_pulse.public_runtime.services.slug_service import create_slug
from local_pulse.shared.locale_data import is_country_name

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


def normalize_city_slug_for_lookup(city_slug: str | None) -> str | None:
    """Canonicalize optional city slug input used for lookup routes."""
    if city_slug is None:
        return None
    normalized = create_slug(city_slug)
    return normalized or None


def _city_from_address_components(components: list) -> str | None:
    for component in components:
        if not isinstance(component, Mapping):
            continue
        types = component.get("types")
        if not isinstance(types, list) or "locality" not in types:
            continue
        value = component.get("longText")
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def _city_from_formatted_address(address: str) -> str | None:
    parts = [part.strip() for part in address.split(",") if part.strip()]
    for part in reversed(parts):
        if is_country_name(part):
            continue
        slug = _slugify_city_candidate(part)
        if slug:
            return part
    return None


def _city_slug_from_google_places(google_places: Mapping[str, Any] | None) -> str | None:
    if not isinstance(google_places, Mapping):
        return None

    city = google_places.get("city")
    if isinstance(city, str) and city.strip():
        city_slug = _slugify_city_candidate(city.strip())
        if city_slug:
            return city_slug

    components = google_places.get("addressComponents")
    if isinstance(components, list):
        candidate = _city_from_address_components(components)
        if candidate:
            city_slug = _slugify_city_candidate(candidate)
            if city_slug:
                return city_slug

    address = google_places.get("address")
    if isinstance(address, str) and address.strip():
        candidate = _city_from_formatted_address(address)
        if candidate:
            city_slug = _slugify_city_candidate(candidate)
            if city_slug:
                return city_slug

    return None


def _is_venue_location_segment(segment: str, venue_name: str | None) -> bool:
    if not venue_name:
        return False
    segment_slug = create_slug(_normalize_location_city_candidate(segment.strip()))
    venue_slug = create_slug(venue_name.strip())
    if not segment_slug or not venue_slug:
        return False
    return segment_slug == venue_slug


def _select_location_city_candidate(parts: list[str], *, venue_name: str | None) -> str:
    if len(parts) >= LOCATION_WITH_COUNTRY_PARTS:
        return parts[-2]
    if len(parts) == LOCATION_TWO_PARTS and _is_venue_location_segment(parts[0], venue_name):
        return parts[1]
    return parts[0]


def _city_slug_from_location(
    location: str | None,
    *,
    venue_name: str | None,
) -> str | None:
    if not isinstance(location, str) or not location.strip():
        return None

    parts = [part.strip() for part in location.split(",") if part.strip()]
    if not parts:
        return None

    candidate = _select_location_city_candidate(parts, venue_name=venue_name)
    return _slugify_city_candidate(candidate)


def _resolve_city_slug(
    *,
    venue_google_places: Mapping[str, Any] | None,
    explicit_city: str | None = None,
    location: str | None = None,
    venue_name: str | None = None,
) -> str | None:
    city_slug = _city_slug_from_google_places(venue_google_places)
    if city_slug:
        return city_slug

    if isinstance(explicit_city, str) and explicit_city.strip():
        city_slug = _slugify_city_candidate(explicit_city.strip())
        if city_slug:
            return city_slug

    return _city_slug_from_location(location, venue_name=venue_name)


def _build_event_path_components(
    *,
    title: str | None,
    poster_id: str,
    venue_google_places: Mapping[str, Any] | None,
    explicit_city: str | None = None,
    location: str | None = None,
    venue_name: str | None = None,
) -> tuple[str | None, str]:
    city_slug = _resolve_city_slug(
        venue_google_places=venue_google_places,
        explicit_city=explicit_city,
        location=location,
        venue_name=venue_name,
    )
    event_slug = build_event_slug(title, poster_id)
    return city_slug, event_slug


def get_city_slug_from_event_detail(event_detail: EventDetail) -> str | None:
    """Resolve city slug from venue metadata, with location fallback."""
    venue = event_detail.venue
    venue_google_places = (
        venue.google_places if venue and isinstance(venue.google_places, dict) else None
    )
    venue_name = venue.name if venue and isinstance(venue.name, str) else None
    location = event_detail.event.location if isinstance(event_detail.event.location, str) else None
    return _resolve_city_slug(
        venue_google_places=venue_google_places,
        location=location,
        venue_name=venue_name,
    )


def get_city_slug_from_search_blob(
    *,
    search_blob: Mapping[str, Any] | None,
    venue_google_places: Mapping[str, Any] | None = None,
) -> str | None:
    if not search_blob:
        return _resolve_city_slug(venue_google_places=venue_google_places)

    raw_venue_name = search_blob.get("venue_name")
    venue_name = (
        raw_venue_name.strip() if isinstance(raw_venue_name, str) and raw_venue_name else None
    )
    location = search_blob.get("venue_address")
    location_value = location if isinstance(location, str) else None
    raw_city = search_blob.get("venue_city")
    explicit_city = raw_city if isinstance(raw_city, str) else None
    return _resolve_city_slug(
        venue_google_places=venue_google_places,
        explicit_city=explicit_city,
        location=location_value,
        venue_name=venue_name,
    )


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
    venue = event_detail.venue
    venue_google_places = (
        venue.google_places if venue and isinstance(venue.google_places, dict) else None
    )
    venue_name = venue.name if venue and isinstance(venue.name, str) else None
    location = event_detail.event.location if isinstance(event_detail.event.location, str) else None
    city_slug, event_slug = _build_event_path_components(
        title=event_detail.event.title,
        poster_id=event_detail.poster.poster_id,
        venue_google_places=venue_google_places,
        location=location,
        venue_name=venue_name,
    )
    return build_event_path(city_slug=city_slug, event_slug=event_slug)


def build_event_path_from_search_blob(
    *,
    poster_id: str,
    search_blob: Mapping[str, Any] | None,
    venue_google_places: Mapping[str, Any] | None = None,
) -> str:
    """Build canonical event path from poster/search_blob row data."""
    title: str | None = None
    explicit_city: str | None = None
    location: str | None = None
    venue_name: str | None = None

    if search_blob:
        raw_title = search_blob.get("title")
        if isinstance(raw_title, str) and raw_title.strip():
            title = html.unescape(raw_title.strip())
        raw_city = search_blob.get("venue_city")
        if isinstance(raw_city, str):
            explicit_city = raw_city
        raw_location = search_blob.get("venue_address")
        if isinstance(raw_location, str):
            location = raw_location
        raw_venue_name = search_blob.get("venue_name")
        if isinstance(raw_venue_name, str) and raw_venue_name:
            venue_name = raw_venue_name.strip()

    city_slug, event_slug = _build_event_path_components(
        title=title,
        poster_id=poster_id,
        venue_google_places=venue_google_places,
        explicit_city=explicit_city,
        location=location,
        venue_name=venue_name,
    )
    return build_event_path(city_slug=city_slug, event_slug=event_slug)


def to_absolute_url(path: str) -> str:
    """Resolve absolute URL for canonical/sitemap usage."""
    base = settings.site_url.rstrip("/") + "/"
    return urljoin(base, path.lstrip("/"))
