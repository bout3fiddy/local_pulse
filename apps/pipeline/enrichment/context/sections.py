"""Section builders for context documents."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from apps.pipeline.enrichment.context.formatters import (
    MAX_ENTITY_DESCRIPTION_CHARS,
    extract_external_context,
    format_pricing,
    format_social_media_links,
    format_spotify_data,
    format_venue_data,
)
from apps.shared.constants import MIN_DESCRIPTION_LENGTH
from apps.shared.entity_types import EntityType


@dataclass(frozen=True)
class ContextDocumentInputs:
    poster_text: str
    vision_context: dict[str, Any]
    events: list[dict[str, Any]]
    entities: list[dict[str, Any]]
    scraped_content: str
    user_provided_urls: list[str] | None
    location_hint: str | None
    extra_context: str | None
    enriched_entities: list[dict[str, Any]] | None
    website_url: str | None
    ticketing_url: str | None
    event_page_content: str


@dataclass(frozen=True)
class ContextSection:
    title: str
    builder: Callable[[ContextDocumentInputs], str]


def build_event_summary(inputs: ContextDocumentInputs) -> str:
    parts: list[str] = []
    vision_context = inputs.vision_context
    events = inputs.events
    entities = inputs.enriched_entities if inputs.enriched_entities else inputs.entities

    headliner_name = _select_headliner_name(entities, events)

    overall_theme = vision_context.get("overall_theme", "")
    event_type = vision_context.get("event_type", "")
    if overall_theme:
        parts.append(f"Theme: {overall_theme}")
    if event_type:
        parts.append(f"Event Type: {event_type}")

    atmosphere_tags = vision_context.get("atmosphere_tags", [])
    if atmosphere_tags:
        parts.append(f"Atmosphere: {', '.join(atmosphere_tags)}")

    visual_style = vision_context.get("visual_style", "")
    if visual_style:
        parts.append(f"Visual Style: {visual_style}")

    genre_hints = vision_context.get("genre_hints", [])
    if genre_hints:
        parts.append(f"Genre: {', '.join(genre_hints)}")

    movement_tags = vision_context.get("movement_tags", [])
    if movement_tags:
        parts.append(f"Movement: {', '.join(movement_tags)}")

    art_style_tags = vision_context.get("art_style_tags", [])
    if art_style_tags:
        parts.append(f"Art Style: {', '.join(art_style_tags)}")

    audience_tags = vision_context.get("audience_tags", [])
    if audience_tags:
        parts.append(f"Audience: {', '.join(audience_tags)}")

    target_audience = vision_context.get("target_audience", "")
    if target_audience:
        parts.append(f"Target Audience: {target_audience}")

    if events:
        event = events[0]
        title = event.get("title", "")
        if title:
            parts.append(f"Title: {title}")

        if headliner_name:
            parts.append(f"Headliner: {headliner_name}")

        event_datetime = event.get("event_datetime") or event.get("datetime")
        schedule = event.get("schedule", [])
        if event_datetime:
            parts.append(f"Date/Time: {event_datetime}")
        if schedule:
            parts.append(f"Schedule: {', '.join(schedule)}")

        time_info = event.get("time_info", [])
        if time_info:
            parts.append(f"Time Details: {', '.join(time_info)}")

        location = event.get("location", "")
        if location:
            parts.append(f"Location: {location}")

        pricing = event.get("pricing", {})
        if pricing and isinstance(pricing, dict):
            pricing_str = format_pricing(pricing)
            if pricing_str:
                parts.append(f"Pricing: {pricing_str}")

        if inputs.website_url:
            parts.append(f"Website: {inputs.website_url}")
        if inputs.ticketing_url:
            parts.append(f"Ticketing: {inputs.ticketing_url}")

        description = event.get("description", "")
        if description and len(description) > MIN_DESCRIPTION_LENGTH:
            parts.append(f"Description: {description}")

    return "\n".join(parts)


def build_poster_text(inputs: ContextDocumentInputs) -> str:
    poster_text = inputs.poster_text.strip()
    return poster_text if poster_text else ""


def build_user_context(inputs: ContextDocumentInputs) -> str:
    parts: list[str] = []
    user_provided_urls = inputs.user_provided_urls

    if user_provided_urls:
        if len(user_provided_urls) == 1:
            parts.append(f"URL: {user_provided_urls[0]}")
        else:
            parts.append(f"URLs ({len(user_provided_urls)}):")
            for url in user_provided_urls:
                parts.append(f"  - {url}")
    if inputs.location_hint:
        parts.append(f"Location hint: {inputs.location_hint}")
    if inputs.extra_context:
        parts.append(f"Additional context: {inputs.extra_context}")
    if inputs.website_url:
        parts.append(f"Website URL: {inputs.website_url}")
    if inputs.ticketing_url:
        parts.append(f"Ticketing URL: {inputs.ticketing_url}")

    return "\n".join(parts)


def build_external_context(inputs: ContextDocumentInputs) -> str:
    content = inputs.scraped_content.strip()
    if not content:
        return ""
    if content.startswith("## "):
        extracted = extract_external_context(content)
        return extracted
    return content


def build_event_page_details(inputs: ContextDocumentInputs) -> str:
    content = inputs.event_page_content.strip()
    return content if content else ""


def build_entity_section(inputs: ContextDocumentInputs) -> str:
    entity_list = inputs.enriched_entities if inputs.enriched_entities else inputs.entities
    if not entity_list:
        return ""

    headliner_name = _select_headliner_name(entity_list, inputs.events)

    parts: list[str] = []
    for entity in entity_list:
        name = entity.get("name", "Unknown")
        entity_type = entity.get("entity_type", "unknown")
        confidence = entity.get("confidence", 0)

        headliner_tag = ""
        if headliner_name and str(name).strip().lower() == headliner_name.strip().lower():
            headliner_tag = " [HEADLINER]"

        line = f"- {name}{headliner_tag} ({entity_type}"
        if confidence > 0:
            line += f", {int(confidence * 100)}% confidence"
        line += ")"

        description = entity.get("description") or entity.get("biography", "")
        if description:
            brief = (
                description[:MAX_ENTITY_DESCRIPTION_CHARS] + "..."
                if len(description) > MAX_ENTITY_DESCRIPTION_CHARS
                else description
            )
            line += f"\n  {brief}"

        social_media = (
            entity.get("social_media", {}) if isinstance(entity.get("social_media"), dict) else {}
        )
        known_urls = (
            entity.get("known_urls", {}) if isinstance(entity.get("known_urls"), dict) else {}
        )
        if known_urls:
            social_media = {**known_urls, **social_media}
        line += format_social_media_links(social_media)

        entity_type_lower = str(entity_type).lower()
        if "venue" in entity_type_lower:
            line += format_venue_data(entity.get("google_places", {}))

        if any(token in entity_type_lower for token in ("musical", "performer", "dj", "band")):
            line += format_spotify_data(entity.get("spotify", {}))

        parts.append(line)

    return "\n".join(parts)


def _select_headliner_name(
    entities: list[dict[str, Any]] | None, events: list[dict[str, Any]] | None
) -> str | None:
    """Select headliner name based on importance_score or event performers."""
    if entities:
        musical_entities = [
            entity
            for entity in entities
            if EntityType.normalize(str(entity.get("entity_type", ""))).is_musical
        ]
        if musical_entities:
            headliner = max(
                musical_entities, key=lambda e: float(e.get("importance_score", 0.0) or 0.0)
            )
            name = headliner.get("name")
            if isinstance(name, str) and name.strip():
                return name.strip()

    if events:
        performers = events[0].get("performers", [])
        if isinstance(performers, list) and performers:
            performer = performers[0]
            if isinstance(performer, str) and performer.strip():
                return performer.strip()

    return None


def build_notable_clues(inputs: ContextDocumentInputs) -> str:
    notable_clues = inputs.vision_context.get("notable_clues", [])
    if not notable_clues:
        return ""
    return "\n".join(f"- {clue}" for clue in notable_clues)


SECTION_REGISTRY: list[ContextSection] = [
    ContextSection("EVENT SUMMARY", build_event_summary),
    ContextSection("POSTER TEXT", build_poster_text),
    ContextSection("USER-PROVIDED CONTEXT", build_user_context),
    ContextSection("EXTERNAL CONTEXT (from websites)", build_external_context),
    ContextSection("EVENT PAGE DETAILS", build_event_page_details),
    ContextSection("ENTITIES", build_entity_section),
    ContextSection("NOTABLE CLUES", build_notable_clues),
]
