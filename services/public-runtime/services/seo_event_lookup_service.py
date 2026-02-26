"""Shared event lookup helpers for SEO routes."""

from __future__ import annotations

from dataclasses import dataclass

from local_pulse.public_runtime.database import db
from local_pulse.public_runtime.models import EventDetail
from local_pulse.public_runtime.services.seo_url_service import normalize_city_slug_for_lookup


@dataclass(frozen=True)
class SeoEventLookupRequest:
    event_slug: str
    city_slug: str | None

    @classmethod
    def from_route(cls, city_slug: str | None, event_slug: str) -> SeoEventLookupRequest:
        return cls(event_slug=event_slug, city_slug=normalize_city_slug_for_lookup(city_slug))


async def load_event_detail_by_slug(city_slug: str | None, event_slug: str) -> EventDetail | None:
    """Resolve event detail by slug using normalized canonical city slug scope."""
    request = SeoEventLookupRequest.from_route(city_slug, event_slug)
    return await db.get_event_by_slug(request.city_slug, request.event_slug)
