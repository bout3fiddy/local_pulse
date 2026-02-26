"""Section builders for context documents."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from local_pulse.pipeline.enrichment.context.formatters import (
    MAX_ENTITY_DESCRIPTION_CHARS,
    extract_external_context,
    format_pricing,
    format_social_media_links,
    format_spotify_data,
    format_venue_data,
)
from local_pulse.shared.constants import MIN_DESCRIPTION_LENGTH
from local_pulse.shared.entity_types import EntityType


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


@dataclass(frozen=True)
class SummaryFieldDescriptor:
    label: str
    keys: tuple[str, ...]
    value_kind: str  # "text" or "list"


EVENT_SUMMARY_VISION_DESCRIPTORS: tuple[SummaryFieldDescriptor, ...] = (
    SummaryFieldDescriptor("Theme", ("overall_theme",), "text"),
    SummaryFieldDescriptor("Event Type", ("event_type",), "text"),
    SummaryFieldDescriptor("Atmosphere", ("atmosphere_tags",), "list"),
    SummaryFieldDescriptor("Visual Style", ("visual_style",), "text"),
    SummaryFieldDescriptor("Genre", ("genre_hints",), "list"),
    SummaryFieldDescriptor("Movement", ("movement_tags",), "list"),
    SummaryFieldDescriptor("Art Style", ("art_style_tags",), "list"),
    SummaryFieldDescriptor("Audience", ("audience_tags",), "list"),
    SummaryFieldDescriptor("Target Audience", ("target_audience",), "text"),
)

EVENT_SUMMARY_EVENT_PRIMARY_DESCRIPTORS: tuple[SummaryFieldDescriptor, ...] = (
    SummaryFieldDescriptor("Title", ("title",), "text"),
)

EVENT_SUMMARY_EVENT_SECONDARY_DESCRIPTORS: tuple[SummaryFieldDescriptor, ...] = (
    SummaryFieldDescriptor("Date/Time", ("event_datetime", "datetime"), "text"),
    SummaryFieldDescriptor("Schedule", ("schedule",), "list"),
    SummaryFieldDescriptor("Time Details", ("time_info",), "list"),
    SummaryFieldDescriptor("Location", ("location",), "text"),
)


def build_event_summary(inputs: ContextDocumentInputs) -> str:
    parts: list[str] = []
    events = inputs.events
    entities = inputs.enriched_entities if inputs.enriched_entities else inputs.entities

    headliner_name = _select_headliner_name(entities, events)
    _append_summary_descriptors(
        parts=parts,
        source=inputs.vision_context,
        descriptors=EVENT_SUMMARY_VISION_DESCRIPTORS,
    )

    if events:
        event = events[0]
        _append_summary_descriptors(
            parts=parts,
            source=event,
            descriptors=EVENT_SUMMARY_EVENT_PRIMARY_DESCRIPTORS,
        )

        if headliner_name:
            parts.append(f"Headliner: {headliner_name}")

        _append_summary_descriptors(
            parts=parts,
            source=event,
            descriptors=EVENT_SUMMARY_EVENT_SECONDARY_DESCRIPTORS,
        )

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


def _append_summary_descriptors(
    *,
    parts: list[str],
    source: Mapping[str, Any],
    descriptors: tuple[SummaryFieldDescriptor, ...],
) -> None:
    for descriptor in descriptors:
        _append_summary_descriptor(parts=parts, source=source, descriptor=descriptor)


def _append_summary_descriptor(
    *,
    parts: list[str],
    source: Mapping[str, Any],
    descriptor: SummaryFieldDescriptor,
) -> None:
    value = _resolve_summary_descriptor_value(source, descriptor)
    if value is not None:
        parts.append(f"{descriptor.label}: {value}")


def _resolve_summary_descriptor_value(
    source: Mapping[str, Any],
    descriptor: SummaryFieldDescriptor,
) -> str | None:
    raw_value = _resolve_first_present_value(source, descriptor.keys)
    if raw_value is None:
        return None

    if descriptor.value_kind == "list":
        if isinstance(raw_value, list):
            values = [str(item) for item in raw_value if str(item)]
            return ", ".join(values) if values else None
        return None

    if isinstance(raw_value, str):
        return raw_value if raw_value else None
    return str(raw_value)


def _resolve_first_present_value(
    source: Mapping[str, Any],
    keys: tuple[str, ...],
) -> Any | None:
    for key in keys:
        value = source.get(key)
        if value not in (None, "", []):
            return value
    return None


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
    parts = [_build_entity_line(entity, headliner_name=headliner_name) for entity in entity_list]
    return "\n".join(parts)


def _build_entity_line(
    entity: dict[str, Any],
    *,
    headliner_name: str | None,
) -> str:
    name = str(entity.get("name", "Unknown"))
    entity_type = str(entity.get("entity_type", "unknown"))
    confidence = float(entity.get("confidence", 0) or 0)
    is_headliner = (
        bool(headliner_name) and name.strip().lower() == str(headliner_name).strip().lower()
    )

    line = _format_entity_header(
        name=name,
        entity_type=entity_type,
        confidence=confidence,
        is_headliner=is_headliner,
    )

    description = _truncate_entity_description(entity)
    if description:
        line += f"\n  {description}"

    line += format_social_media_links(_merge_entity_social_media_links(entity))

    entity_type_lower = entity_type.lower()
    if "venue" in entity_type_lower:
        line += format_venue_data(entity.get("google_places", {}))

    if any(token in entity_type_lower for token in ("musical", "performer", "dj", "band")):
        line += format_spotify_data(entity.get("spotify", {}))

    return line


def _format_entity_header(
    *,
    name: str,
    entity_type: str,
    confidence: float,
    is_headliner: bool,
) -> str:
    headliner_tag = " [HEADLINER]" if is_headliner else ""
    line = f"- {name}{headliner_tag} ({entity_type}"
    if confidence > 0:
        line += f", {int(confidence * 100)}% confidence"
    line += ")"
    return line


def _truncate_entity_description(entity: dict[str, Any]) -> str:
    description = entity.get("description") or entity.get("biography", "")
    if not description:
        return ""
    description_text = str(description)
    if len(description_text) > MAX_ENTITY_DESCRIPTION_CHARS:
        return description_text[:MAX_ENTITY_DESCRIPTION_CHARS] + "..."
    return description_text


def _merge_entity_social_media_links(entity: dict[str, Any]) -> dict[str, Any]:
    social_media = (
        entity.get("social_media", {}) if isinstance(entity.get("social_media"), dict) else {}
    )
    known_urls = entity.get("known_urls", {}) if isinstance(entity.get("known_urls"), dict) else {}
    if known_urls:
        return {**known_urls, **social_media}
    return social_media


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
