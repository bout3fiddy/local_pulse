"""SEO metadata and JSON-LD builders for event pages."""

import json
from collections.abc import Callable, Mapping
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from local_pulse.public_runtime.config import get_settings
from local_pulse.public_runtime.models import EventDetail
from local_pulse.public_runtime.services.seo_url_service import (
    build_event_path_from_detail,
    to_absolute_url,
)

settings = get_settings()

DEFAULT_EVENT_DESCRIPTION = "Discover events on Local Pulse."
MAX_META_DESCRIPTION_LENGTH = 180
DEFAULT_IMAGE_ALT = "Event poster"
EVENT_TYPE_OFFLINE = "https://schema.org/OfflineEventAttendanceMode"
EVENT_STATUS_CANCELLED = "https://schema.org/EventCancelled"
EVENT_STATUS_POSTPONED = "https://schema.org/EventPostponed"
EVENT_STATUS_SCHEDULED = "https://schema.org/EventScheduled"
OFFER_AVAILABILITY_IN_STOCK = "https://schema.org/InStock"
OFFER_AVAILABILITY_SOLD_OUT = "https://schema.org/SoldOut"


def _ensure_timezone(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=ZoneInfo(settings.default_timezone))
    return value


def _format_datetime_for_display(value: datetime | None) -> str | None:
    aware = _ensure_timezone(value)
    if aware is None:
        return None
    return aware.strftime("%A, %d %B %Y at %H:%M %Z")


def _trim_description(value: str | None) -> str:
    text = (value or "").strip()
    if not text:
        return DEFAULT_EVENT_DESCRIPTION
    if len(text) <= MAX_META_DESCRIPTION_LENGTH:
        return text
    return text[: MAX_META_DESCRIPTION_LENGTH - 1].rstrip() + "…"


def _resolve_description(event_detail: EventDetail) -> str:
    return _trim_description(
        event_detail.event.description
        or event_detail.poster.poster_text
        or event_detail.poster.overall_theme
        or event_detail.event.location
    )


def _strip_nonempty(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    cleaned = value.strip()
    return cleaned or None


def _first_nonempty_str(*candidates: Any) -> str | None:
    for candidate in candidates:
        if cleaned := _strip_nonempty(candidate):
            return cleaned
    return None


def _resolve_google_places_value(event_detail: EventDetail, *keys: str) -> str | None:
    venue = event_detail.venue
    if not venue or not isinstance(venue.google_places, dict):
        return None
    for key in keys:
        if value := _strip_nonempty(venue.google_places.get(key)):
            return value
    return None


def _normalize_nonempty_strings(values: list[str] | None) -> list[str]:
    if values is None:
        return []
    normalized_values: list[str] = []
    for value in values:
        if cleaned := _strip_nonempty(value):
            normalized_values.append(cleaned)
    return normalized_values


def _resolve_title(event_detail: EventDetail) -> str:
    return _first_nonempty_str(event_detail.event.title, "Event") or "Event"


def _resolve_image_url(event_detail: EventDetail) -> str | None:
    image_url = _strip_nonempty(event_detail.poster_url)
    if not image_url:
        return None
    if image_url.startswith("http://") or image_url.startswith("https://"):
        return image_url
    return to_absolute_url(image_url)


def _resolve_image_dimensions(event_detail: EventDetail) -> tuple[int | None, int | None]:
    """Return (width, height) from the primary poster media item, if available."""
    for media in event_detail.poster_media:
        if media.is_primary and media.width and media.height:
            return media.width, media.height
    # Fall back to first image-type media with dimensions.
    for media in event_detail.poster_media:
        if media.media_type.startswith("image") and media.width and media.height:
            return media.width, media.height
    return None, None


def _resolve_ticket_url(event_detail: EventDetail) -> str | None:
    return _first_nonempty_str(event_detail.poster.ticketing_url, event_detail.event.event_page_url)


def _resolve_venue_name(event_detail: EventDetail) -> str | None:
    venue_name = event_detail.venue.name if event_detail.venue else None
    return _first_nonempty_str(venue_name, event_detail.event.location)


def _resolve_venue_address(event_detail: EventDetail) -> str | None:
    return _first_nonempty_str(
        _resolve_google_places_value(event_detail, "address"),
        event_detail.event.location,
    )


def _resolve_maps_url(event_detail: EventDetail) -> str | None:
    return _resolve_google_places_value(event_detail, "google_maps_uri")


def _resolve_performer_names(event_detail: EventDetail) -> list[str]:
    return _normalize_nonempty_strings(event_detail.event.performers)


SeoFieldResolver = Callable[[EventDetail], Any]

SEO_FIELD_RESOLVERS: dict[str, SeoFieldResolver] = {
    "title": _resolve_title,
    "description": _resolve_description,
    "image_url": _resolve_image_url,
    "image_dimensions": _resolve_image_dimensions,
    "ticket_url": _resolve_ticket_url,
    "venue_name": _resolve_venue_name,
    "venue_address": _resolve_venue_address,
    "maps_url": _resolve_maps_url,
    "performers": _resolve_performer_names,
}


def _resolve_seo_fields(event_detail: EventDetail, *field_names: str) -> dict[str, Any]:
    return {name: SEO_FIELD_RESOLVERS[name](event_detail) for name in field_names}


def _build_offers(*, event_detail: EventDetail, ticket_url: str | None) -> list[dict[str, Any]]:
    if not ticket_url:
        return []

    offer: dict[str, Any] = {
        "@type": "Offer",
        "url": ticket_url,
        "availability": OFFER_AVAILABILITY_SOLD_OUT
        if event_detail.event.is_sold_out
        else OFFER_AVAILABILITY_IN_STOCK,
    }

    pricing = event_detail.event.pricing
    if isinstance(pricing, dict):
        currency = pricing.get("currency")
        if isinstance(currency, str) and currency.strip():
            offer["priceCurrency"] = currency.strip().upper()

        price_value = pricing.get("amount")
        if price_value is None:
            price_value = pricing.get("min")
        if pricing.get("free") is True:
            price_value = 0
        if isinstance(price_value, (int, float)):
            offer["price"] = str(price_value)

    return [offer]


def _build_event_json_ld(
    event_detail: EventDetail,
    canonical_url: str,
    *,
    resolved_fields: Mapping[str, Any] | None = None,
) -> str | None:
    resolved = (
        dict(resolved_fields)
        if resolved_fields is not None
        else _resolve_seo_fields(
            event_detail,
            "title",
            "description",
            "image_url",
            "image_dimensions",
            "ticket_url",
            "venue_name",
            "venue_address",
            "maps_url",
            "performers",
        )
    )
    start = _ensure_timezone(event_detail.event.event_datetime)
    venue_name = resolved["venue_name"]
    if start is None or not venue_name:
        return None

    payload: dict[str, Any] = {
        "@context": "https://schema.org",
        "@type": "Event",
        "name": resolved["title"],
        "url": canonical_url,
        "startDate": start.isoformat(),
        "eventAttendanceMode": EVENT_TYPE_OFFLINE,
        "eventStatus": EVENT_STATUS_CANCELLED
        if event_detail.event.is_cancelled
        else EVENT_STATUS_POSTPONED
        if event_detail.event.is_postponed
        else EVENT_STATUS_SCHEDULED,
        "location": {
            "@type": "Place",
            "name": venue_name,
        },
    }

    description = resolved["description"]
    if description:
        payload["description"] = description

    image_url = resolved["image_url"]
    if image_url:
        payload["image"] = [image_url]

    end_candidates = [
        _ensure_timezone(dt) for dt in (event_detail.event.event_datetimes or []) if dt is not None
    ]
    if end_candidates:
        payload["endDate"] = end_candidates[-1].isoformat()

    address = resolved["venue_address"]
    if address:
        payload["location"]["address"] = address

    maps_url = resolved["maps_url"]
    if maps_url:
        payload["location"]["url"] = maps_url

    offers = _build_offers(event_detail=event_detail, ticket_url=resolved["ticket_url"])
    if offers:
        payload["offers"] = offers

    performers = resolved["performers"]
    if performers:
        payload["performer"] = [{"@type": "PerformingGroup", "name": name} for name in performers]

    return json.dumps(payload, ensure_ascii=False)


def build_event_page_metadata(event_detail: EventDetail) -> dict[str, Any]:
    """Build canonical metadata payload for server-rendered event page."""
    canonical_path = build_event_path_from_detail(event_detail)
    canonical_url = to_absolute_url(canonical_path)
    resolved = _resolve_seo_fields(
        event_detail,
        "title",
        "description",
        "image_url",
        "image_dimensions",
        "ticket_url",
        "venue_name",
        "venue_address",
        "maps_url",
        "performers",
    )
    start_datetime = _ensure_timezone(event_detail.event.event_datetime)
    image_width, image_height = resolved["image_dimensions"]

    return {
        "title": resolved["title"],
        "description": resolved["description"],
        "canonical_path": canonical_path,
        "canonical_url": canonical_url,
        "image_url": resolved["image_url"],
        "image_width": image_width,
        "image_height": image_height,
        "image_alt": DEFAULT_IMAGE_ALT,
        "event_datetime_iso": start_datetime.isoformat() if start_datetime else None,
        "event_datetime_display": _format_datetime_for_display(start_datetime),
        "venue_name": resolved["venue_name"],
        "venue_address": resolved["venue_address"],
        "ticket_url": resolved["ticket_url"],
        "performers": resolved["performers"],
        "json_ld": _build_event_json_ld(event_detail, canonical_url, resolved_fields=resolved),
    }
