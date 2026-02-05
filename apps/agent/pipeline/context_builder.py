"""Build search context from extension metadata payloads."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any

from apps.agent.search.models import SearchContext


def _get_list(payload: dict[str, Any], key: str) -> list[str]:
    value = payload.get(key)
    if not value:
        return []
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    return [str(value).strip()]


MENTION_RE = re.compile(r"@([A-Za-z0-9._]+)")
HASHTAG_RE = re.compile(r"#([A-Za-z0-9_]+)")
URL_RE = re.compile(r"(https?://\\S+|www\\.\\S+)")
TRAILING_PUNCTUATION = ").,;:!?"
LOCATION_PARTS_WITH_COUNTRY = 2


def _dedupe(values: list[str]) -> list[str]:
    seen: set[str] = set()
    unique: list[str] = []
    for value in values:
        cleaned = value.strip()
        if not cleaned:
            continue
        key = cleaned.lower()
        if key in seen:
            continue
        seen.add(key)
        unique.append(cleaned)
    return unique


def _normalize_handles(values: list[str]) -> list[str]:
    normalized: list[str] = []
    for value in values:
        cleaned = value.strip()
        if cleaned.startswith("@"):
            cleaned = cleaned[1:]
        if cleaned:
            normalized.append(cleaned)
    return _dedupe(normalized)


def _extract_caption_mentions(caption: str | None) -> list[str]:
    if not caption:
        return []
    return _normalize_handles([match.group(1) for match in MENTION_RE.finditer(caption)])


def _extract_caption_hashtags(caption: str | None) -> list[str]:
    if not caption:
        return []
    return _dedupe([match.group(1) for match in HASHTAG_RE.finditer(caption)])


def _extract_caption_urls(caption: str | None) -> list[str]:
    if not caption:
        return []
    urls: list[str] = []
    for match in URL_RE.finditer(caption):
        raw = match.group(0).rstrip(TRAILING_PUNCTUATION)
        if raw.startswith("www."):
            raw = f"https://{raw}"
        urls.append(raw)
    return _dedupe(urls)


def _split_location_hint(value: str | None) -> tuple[str | None, str | None, str | None]:
    if not value:
        return None, None, None
    parts = [part.strip() for part in value.split(",") if part.strip()]
    if not parts:
        return None, None, None
    if len(parts) == 1:
        return None, parts[0], None
    venue = parts[0]
    if len(parts) == LOCATION_PARTS_WITH_COUNTRY:
        return venue, parts[1], None
    city = parts[-2]
    country = parts[-1]
    return venue, city, country


def _parse_event_date(value: str | None) -> str | None:
    if not value:
        return None
    try:
        normalized = value.replace("Z", "+00:00")
        parsed = datetime.fromisoformat(normalized)
        return parsed.date().isoformat()
    except ValueError:
        return value


def _vision_event(vision_result: dict[str, Any]) -> dict[str, Any] | None:
    events = vision_result.get("events")
    if isinstance(events, list) and events:
        event = events[0]
        if isinstance(event, dict):
            return event
    return None


def _vision_entities(vision_result: dict[str, Any]) -> list[dict[str, Any]]:
    entities = vision_result.get("entities")
    if isinstance(entities, list):
        return [entity for entity in entities if isinstance(entity, dict)]
    return []


def _extract_vision_artists(vision_result: dict[str, Any]) -> list[str]:
    artists: list[str] = []
    event = _vision_event(vision_result)
    if event:
        performers = event.get("performers")
        if isinstance(performers, list):
            artists.extend([str(item).strip() for item in performers if str(item).strip()])
    for entity in _vision_entities(vision_result):
        entity_type = str(entity.get("entity_type") or "").lower()
        if entity_type == "venue":
            continue
        name = str(entity.get("name") or "").strip()
        if name:
            artists.append(name)
    return _dedupe(artists)


def _extract_vision_venue(vision_result: dict[str, Any]) -> str | None:
    for entity in _vision_entities(vision_result):
        entity_type = str(entity.get("entity_type") or "").lower()
        if entity_type == "venue":
            name = str(entity.get("name") or "").strip()
            if name:
                return name
    event = _vision_event(vision_result)
    if event:
        location = str(event.get("location") or "").strip()
        venue, _, _ = _split_location_hint(location)
        return venue
    return None


def _extract_vision_location(vision_result: dict[str, Any]) -> tuple[str | None, str | None]:
    event = _vision_event(vision_result)
    if event:
        location = str(event.get("location") or "").strip()
        _, city, country = _split_location_hint(location)
        return city, country
    return None, None


def _extract_vision_event_name(vision_result: dict[str, Any]) -> str | None:
    event = _vision_event(vision_result)
    if event:
        title = str(event.get("title") or "").strip()
        if title:
            return title
    return None


def _extract_vision_event_date(vision_result: dict[str, Any]) -> str | None:
    event = _vision_event(vision_result)
    if not event:
        return None
    datetime_value = event.get("datetime")
    if isinstance(datetime_value, str):
        return _parse_event_date(datetime_value)
    datetimes = event.get("datetimes")
    if isinstance(datetimes, list) and datetimes:
        return _parse_event_date(str(datetimes[0]))
    return None


def build_search_context(
    metadata: dict[str, Any],
    vision_result: dict[str, Any] | None = None,
    *,
    location_hint: str | None = None,
    extra_context: str | None = None,
) -> SearchContext:
    """Build SearchContext from extension metadata and optional vision output."""

    location_name = metadata.get("location_name")
    if location_name is not None and not isinstance(location_name, str):
        location_name = str(location_name)
    location_venue = None
    location_city = None
    location_country = None
    if location_name:
        parts = [part.strip() for part in location_name.split(",") if part.strip()]
        if len(parts) == 1:
            location_city = parts[0]
        elif len(parts) == LOCATION_PARTS_WITH_COUNTRY:
            location_city, location_country = parts
        else:
            location_venue = parts[0]
            location_city = parts[-2]
            location_country = parts[-1]

    context = SearchContext(
        event_name=metadata.get("event_name"),
        venue_name=metadata.get("venue_name"),
        city=metadata.get("city") or location_city,
        country=metadata.get("country") or location_country,
        event_date=metadata.get("event_date"),
        artists=_get_list(metadata, "artists"),
        instagram_caption=metadata.get("caption_text"),
        instagram_post_url=metadata.get("post_url"),
        caption_urls=_get_list(metadata, "caption_urls"),
        hashtags=_get_list(metadata, "hashtags"),
        mentions=_get_list(metadata, "mentions"),
        tagged_accounts=_get_list(metadata, "tagged_accounts"),
        location_url=metadata.get("location_url"),
    )

    caption_mentions = _extract_caption_mentions(context.instagram_caption)
    caption_hashtags = _extract_caption_hashtags(context.instagram_caption)
    caption_urls = _extract_caption_urls(context.instagram_caption)

    context.mentions = _normalize_handles(context.mentions + caption_mentions)
    context.tagged_accounts = _normalize_handles(context.tagged_accounts)
    context.hashtags = _dedupe(context.hashtags + caption_hashtags)
    context.caption_urls = _dedupe(context.caption_urls + caption_urls)

    if not context.venue_name and location_venue and location_venue != context.city:
        context.venue_name = location_venue

    venue_hint, city_hint, country_hint = _split_location_hint(location_hint)
    if not context.venue_name and venue_hint and venue_hint != context.city:
        context.venue_name = venue_hint
    if not context.city and city_hint:
        context.city = city_hint
    if not context.country and country_hint:
        context.country = country_hint

    if vision_result:
        if not context.event_name:
            context.event_name = _extract_vision_event_name(vision_result)
        if not context.event_date:
            context.event_date = _extract_vision_event_date(vision_result)
        if not context.venue_name:
            context.venue_name = _extract_vision_venue(vision_result)
        if not context.city or not context.country:
            vision_city, vision_country = _extract_vision_location(vision_result)
            if not context.city and vision_city:
                context.city = vision_city
            if not context.country and vision_country:
                context.country = vision_country
        vision_artists = _extract_vision_artists(vision_result)
        context.artists = _dedupe(context.artists + vision_artists)

    if extra_context:
        # Keep user-provided context hints as trailing artist cues when relevant.
        extra_mentions = _extract_caption_mentions(extra_context)
        if extra_mentions:
            context.artists = _dedupe(context.artists + extra_mentions)

    context.artists = _dedupe(context.artists + context.mentions + context.tagged_accounts)

    return context


__all__ = ["build_search_context"]
