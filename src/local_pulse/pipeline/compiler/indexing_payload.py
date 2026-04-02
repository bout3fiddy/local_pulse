"""
Indexing Payload -- structured data for search blob assembly.

Purpose:
    Carries all fields needed to build a search blob directly from upstream
    stage data (organizer agent result, venue entity, metadata) instead of reparsing
    compiled Pulse Script markdown.

Architecture:
    ``build_indexing_payload`` is the factory that converts raw organizer agent result
    dicts + optional venue data into a typed ``IndexingPayload``.  The payload
    is then consumed by ``build_search_blob_from_payload`` in
    ``search_blob_extractor`` to produce the final search blob dict.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class IndexingPayload:
    """Typed container for all fields the search blob needs.

    Every attribute maps 1-to-1 with a search blob field so that assembly
    is a simple transcription rather than a regex extraction.
    """

    # Event identity
    title: str | None = None
    event_type: str | None = None

    # Date/time
    date: str | None = None
    time: str | None = None
    event_datetime: str | None = None
    event_datetimes: list[str] = field(default_factory=list)
    is_recurring: bool = False
    recurrence_pattern: str | None = None
    is_multi_day: bool = False

    # Venue
    venue_name: str | None = None
    venue_address: str | None = None
    venue_city: str | None = None

    # Participants
    artists: list[str] = field(default_factory=list)
    participants: list[str] = field(default_factory=list)

    # Tags
    tags: list[str] = field(default_factory=list)
    genre_tags: list[str] = field(default_factory=list)
    vibe_tags: list[str] = field(default_factory=list)
    style_tags: list[str] = field(default_factory=list)
    mood_tags: list[str] = field(default_factory=list)
    type_tags: list[str] = field(default_factory=list)

    # Pricing
    price: str | None = None

    # Links
    ticketing_url: str | None = None

    # Full text for free-text search (optional override)
    full_text: str = ""


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _extract_performers(
    events: list[dict[str, Any]],
    entities: list[dict[str, Any]],
) -> tuple[list[str], list[str]]:
    """Return (artists, participants) from events + entities."""
    seen: set[str] = set()
    artists: list[str] = []
    participants: list[str] = []

    # First: performers from the primary event
    if events:
        for performer in events[0].get("performers", []):
            if isinstance(performer, str) and performer.strip():
                name = performer.strip()
                key = name.lower()
                if key not in seen:
                    seen.add(key)
                    artists.append(name)

    # Second: non-venue entities
    for entity in entities:
        entity_type = str(entity.get("entity_type", "")).lower()
        if "venue" in entity_type:
            continue
        name = entity.get("name")
        if isinstance(name, str) and name.strip():
            name = name.strip()
            key = name.lower()
            if key not in seen:
                seen.add(key)
                participants.append(name)

    if not artists and participants:
        artists = list(participants)

    all_participants = list(artists) + [
        p for p in participants if p.lower() not in {a.lower() for a in artists}
    ]
    return artists, all_participants


def _extract_venue_from_entities(
    entities: list[dict[str, Any]],
) -> tuple[str | None, str | None]:
    """Return (venue_name, venue_address) from entities."""
    for entity in entities:
        entity_type = str(entity.get("entity_type", "")).lower()
        if "venue" not in entity_type:
            continue
        name = entity.get("name")
        # Try google_places for address
        gp = entity.get("google_places", {})
        address = gp.get("address") or gp.get("formatted_address") if isinstance(gp, dict) else None
        return (
            name.strip() if isinstance(name, str) else None,
            address.strip() if isinstance(address, str) else None,
        )
    return None, None


def _extract_city_from_address(address: str | None) -> str | None:
    """Lightweight city extraction from address string.

    Delegates to the existing CityExtractor logic for consistency.
    """
    if not address:
        return None
    # Re-use the battle-tested CityExtractor from search_blob_extractor
    from local_pulse.pipeline.compiler.search_blob_extractor import CityExtractor

    return CityExtractor().extract_city_from_address(address)


def _normalize_tags(raw: Any) -> list[str]:
    """Convert a value (list or comma-separated string) to lowercase tag list."""
    if isinstance(raw, list):
        return [str(t).strip().lower() for t in raw if str(t).strip()]
    if isinstance(raw, str) and raw.strip():
        return [t.strip().lower() for t in raw.split(",") if t.strip()]
    return []


def _format_price(pricing: dict[str, Any] | None) -> str | None:
    """Format pricing dict into human-readable string."""
    if not pricing or not isinstance(pricing, dict):
        return None
    if pricing.get("free"):
        return "Free"
    currency = pricing.get("currency", "EUR")
    symbol = {"EUR": "\u20ac", "USD": "$", "GBP": "\u00a3"}.get(currency, currency)
    min_p = pricing.get("min")
    max_p = pricing.get("max")
    amount = pricing.get("amount")
    if amount is not None:
        return f"{symbol}{amount}"
    if min_p is not None and max_p is not None:
        return f"{symbol}{min_p}-{max_p}"
    if min_p is not None:
        return f"from {symbol}{min_p}"
    details = pricing.get("details")
    if isinstance(details, str) and details.strip():
        return details.strip()
    return None


def _extract_date_time(
    events: list[dict[str, Any]],
) -> tuple[str | None, str | None, str | None, list[str]]:
    """Extract date, time, event_datetime, event_datetimes from events."""
    if not events:
        return None, None, None, []

    event = events[0]
    # Human-readable date from schedule
    schedule = event.get("schedule", [])
    date_str: str | None = None
    if isinstance(schedule, list) and schedule:
        date_str = str(schedule[0])

    # Time from time_info
    time_str: str | None = None
    time_info = event.get("time_info", [])
    if isinstance(time_info, list) and time_info:
        first_time = str(time_info[0])
        # Extract just the time if it contains a label like "Doors open: 19:30"
        if ":" in first_time:
            label, _, value = first_time.partition(":")
            if value and any(c.isdigit() for c in value):
                # If the label is non-numeric ("Doors open"), take the value part
                time_str = (
                    value.strip() if not any(c.isdigit() for c in label) else first_time.strip()
                )

    # ISO datetime
    event_datetime = event.get("datetime")
    if isinstance(event_datetime, str) and not event_datetime.strip():
        event_datetime = None

    # Multi-day datetimes
    event_datetimes_raw = event.get("datetimes", [])
    event_datetimes: list[str] = []
    if isinstance(event_datetimes_raw, list):
        for dt in event_datetimes_raw:
            if isinstance(dt, str) and dt.strip():
                event_datetimes.append(dt.strip())

    return date_str, time_str, event_datetime, event_datetimes


# ---------------------------------------------------------------------------
# Factory
# ---------------------------------------------------------------------------


def build_indexing_payload(
    vision_result: dict[str, Any] | None = None,
    venue_data: dict[str, Any] | None = None,
    metadata: dict[str, Any] | None = None,
) -> IndexingPayload:
    """Build an ``IndexingPayload`` from upstream stage data.

    @param vision_result: Raw vision analysis result dict
    @param venue_data: Resolved venue data (from venue provider / posters.venue_data)
    @param metadata: Poster metadata (may carry ticketing_url, website_url)
    @return: Populated IndexingPayload
    """
    if vision_result is None:
        vision_result = {}
    if venue_data is None:
        venue_data = {}
    if metadata is None:
        metadata = {}

    vision_context: dict[str, Any] = vision_result.get("vision_context", {})
    events: list[dict[str, Any]] = vision_result.get("events", [])
    entities: list[dict[str, Any]] = vision_result.get("entities", [])

    # Title
    title: str | None = None
    if events:
        t = events[0].get("title")
        if isinstance(t, str) and t.strip():
            title = t.strip()

    # Event type
    event_type = vision_context.get("event_type")
    if isinstance(event_type, str) and not event_type.strip():
        event_type = None

    # Date/time
    date_str, time_str, event_datetime, event_datetimes = _extract_date_time(events)
    is_multi_day = len(event_datetimes) > 1

    # Recurrence
    is_recurring = False
    recurrence_pattern: str | None = None
    if events:
        is_recurring = bool(events[0].get("is_recurring", False))
        rp = events[0].get("recurrence_pattern")
        recurrence_pattern = rp if isinstance(rp, str) and rp.strip() else None

    # Venue (prefer venue_data, fall back to entity extraction)
    venue_name = venue_data.get("name") if venue_data else None
    venue_address = venue_data.get("address") if venue_data else None
    if not venue_name or not venue_address:
        ent_name, ent_addr = _extract_venue_from_entities(entities)
        if not venue_name:
            venue_name = ent_name
        if not venue_address:
            venue_address = ent_addr
    # Location from event can also provide venue info
    if not venue_name and events:
        loc = events[0].get("location")
        if isinstance(loc, str) and loc.strip():
            venue_name = loc.strip()

    venue_city = _extract_city_from_address(venue_address)

    # Participants
    artists, participants = _extract_performers(events, entities)

    # Tags
    genre_tags = _normalize_tags(vision_context.get("genre_hints"))
    vibe_tags = _normalize_tags(vision_context.get("atmosphere_tags"))
    movement_tags = _normalize_tags(vision_context.get("movement_tags"))
    art_style_tags = _normalize_tags(vision_context.get("art_style_tags"))
    type_tags: list[str] = []
    if event_type:
        type_tags = [event_type.lower()]

    # Merge all tags
    seen_tags: set[str] = set()
    all_tags: list[str] = []
    for tag_list in (genre_tags, vibe_tags, movement_tags, art_style_tags, type_tags):
        for tag in tag_list:
            if tag and tag not in seen_tags:
                seen_tags.add(tag)
                all_tags.append(tag)

    # Price
    price: str | None = None
    if events:
        price = _format_price(events[0].get("pricing"))

    # Ticketing URL
    ticketing_url = metadata.get("ticketing_url") or metadata.get("website_url")

    return IndexingPayload(
        title=title,
        event_type=event_type,
        date=date_str,
        time=time_str,
        event_datetime=event_datetime,
        event_datetimes=event_datetimes,
        is_recurring=is_recurring,
        recurrence_pattern=recurrence_pattern,
        is_multi_day=is_multi_day,
        venue_name=venue_name if isinstance(venue_name, str) else None,
        venue_address=venue_address if isinstance(venue_address, str) else None,
        venue_city=venue_city,
        artists=artists,
        participants=participants,
        tags=all_tags,
        genre_tags=genre_tags,
        vibe_tags=vibe_tags,
        style_tags=art_style_tags,
        mood_tags=movement_tags,
        type_tags=type_tags,
        price=price,
        ticketing_url=ticketing_url if isinstance(ticketing_url, str) else None,
    )
