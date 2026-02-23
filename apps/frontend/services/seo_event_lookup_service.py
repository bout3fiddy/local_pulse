"""Shared event lookup helpers for SEO routes."""

from __future__ import annotations

from apps.frontend.database import db
from apps.frontend.models import EventDetail


async def load_event_detail_by_slug(city_slug: str | None, event_slug: str) -> EventDetail | None:
    """Resolve event detail by slug using the requested city scope only."""
    return await db.get_event_by_slug(city_slug or "", event_slug)
