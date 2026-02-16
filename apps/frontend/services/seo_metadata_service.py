"""SEO metadata and JSON-LD builders for event pages."""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from apps.frontend.config import get_settings
from apps.frontend.models import EventDetail
from apps.frontend.services.seo_url_service import build_event_path_from_detail, to_absolute_url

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


def _resolve_image_url(event_detail: EventDetail) -> str | None:
    image_url = event_detail.poster_url
    if not image_url:
        return None
    if image_url.startswith("http://") or image_url.startswith("https://"):
        return image_url
    return to_absolute_url(image_url)


def _resolve_ticket_url(event_detail: EventDetail) -> str | None:
    ticket_url = event_detail.poster.ticketing_url or event_detail.event.event_page_url
    if not isinstance(ticket_url, str) or not ticket_url.strip():
        return None
    return ticket_url.strip()


def _resolve_venue_name(event_detail: EventDetail) -> str | None:
    if event_detail.venue and event_detail.venue.name.strip():
        return event_detail.venue.name.strip()
    if event_detail.event.location and event_detail.event.location.strip():
        return event_detail.event.location.strip()
    return None


def _resolve_venue_address(event_detail: EventDetail) -> str | None:
    venue = event_detail.venue
    if venue and isinstance(venue.google_places, dict):
        address = venue.google_places.get("address") or venue.google_places.get("formattedAddress")
        if isinstance(address, str) and address.strip():
            return address.strip()
    if event_detail.event.location and event_detail.event.location.strip():
        return event_detail.event.location.strip()
    return None


def _resolve_maps_url(event_detail: EventDetail) -> str | None:
    venue = event_detail.venue
    if venue and isinstance(venue.google_places, dict):
        maps_url = venue.google_places.get("google_maps_uri")
        if isinstance(maps_url, str) and maps_url.strip():
            return maps_url.strip()
    return None


def _build_offers(event_detail: EventDetail) -> list[dict[str, Any]]:
    ticket_url = _resolve_ticket_url(event_detail)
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


def _build_event_json_ld(event_detail: EventDetail, canonical_url: str) -> str | None:
    start = _ensure_timezone(event_detail.event.event_datetime)
    venue_name = _resolve_venue_name(event_detail)
    if start is None or not venue_name:
        return None

    payload: dict[str, Any] = {
        "@context": "https://schema.org",
        "@type": "Event",
        "name": event_detail.event.title,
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

    description = _resolve_description(event_detail)
    if description:
        payload["description"] = description

    image_url = _resolve_image_url(event_detail)
    if image_url:
        payload["image"] = [image_url]

    end_candidates = [
        _ensure_timezone(dt) for dt in (event_detail.event.event_datetimes or []) if dt is not None
    ]
    if end_candidates:
        payload["endDate"] = end_candidates[-1].isoformat()

    address = _resolve_venue_address(event_detail)
    if address:
        payload["location"]["address"] = address

    maps_url = _resolve_maps_url(event_detail)
    if maps_url:
        payload["location"]["url"] = maps_url

    offers = _build_offers(event_detail)
    if offers:
        payload["offers"] = offers

    performers = [
        name.strip() for name in (event_detail.event.performers or []) if name and name.strip()
    ]
    if performers:
        payload["performer"] = [{"@type": "PerformingGroup", "name": name} for name in performers]

    return json.dumps(payload, ensure_ascii=False)


def build_event_page_metadata(event_detail: EventDetail) -> dict[str, Any]:
    """Build canonical metadata payload for server-rendered event page."""
    canonical_path = build_event_path_from_detail(event_detail)
    canonical_url = to_absolute_url(canonical_path)
    title = (event_detail.event.title or "Event").strip() or "Event"
    description = _resolve_description(event_detail)
    image_url = _resolve_image_url(event_detail)
    start_datetime = _ensure_timezone(event_detail.event.event_datetime)

    return {
        "title": title,
        "description": description,
        "canonical_path": canonical_path,
        "canonical_url": canonical_url,
        "image_url": image_url,
        "image_alt": DEFAULT_IMAGE_ALT,
        "event_datetime_iso": start_datetime.isoformat() if start_datetime else None,
        "event_datetime_display": _format_datetime_for_display(start_datetime),
        "venue_name": _resolve_venue_name(event_detail),
        "venue_address": _resolve_venue_address(event_detail),
        "ticket_url": _resolve_ticket_url(event_detail),
        "performers": [
            name.strip() for name in (event_detail.event.performers or []) if name and name.strip()
        ],
        "json_ld": _build_event_json_ld(event_detail, canonical_url),
    }
