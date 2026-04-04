"""Organizer agent prompt builder for Stage 2 pre-enrichment."""

from datetime import datetime

from local_pulse.pipeline.enrichment.prompts.organizer_agent_prompt_template import (
    build_prompt_template,
)
from local_pulse.shared.entity_types import EntityType


def _build_entity_types_list() -> str:
    valid_types = [
        EntityType.MUSICAL_PERFORMER.value,
        EntityType.PERFORMER.value,
        EntityType.VENUE.value,
        EntityType.ORGANIZATION.value,
        EntityType.EVENT.value,
    ]
    return ", ".join(valid_types)


def _build_existing_types(existing_event_types: list[str] | None) -> str:
    if not existing_event_types:
        return "music, art, activism, educational, general"
    return ", ".join(sorted(existing_event_types))


def _build_context_section(
    context_doc: str,
    location_hint: str,
    extra_context: str,
) -> str:
    context_parts: list[str] = []
    if context_doc:
        context_parts.append(f"CONTEXT DOCUMENT (full):\n{context_doc}")
    if location_hint:
        context_parts.append(f"LOCATION HINT: {location_hint}")
    if extra_context:
        context_parts.append(f"EXTRA INFO: {extra_context}")

    if not context_parts:
        return ""

    joined = "\n".join(context_parts)
    return f"\nADDITIONAL CONTEXT (use ALL of this to improve accuracy):\n{joined}\n\n"


def _resolve_current_date(current_date: str) -> str:
    if current_date:
        return current_date
    return datetime.now().strftime("%A, %B %d, %Y")


def build_organizer_agent_prompt(
    context_doc: str = "",
    location_hint: str = "",
    extra_context: str = "",
    current_date: str = "",
    existing_event_types: list[str] | None = None,
) -> str:
    """Build organizer agent analysis prompt with optional context injection."""
    prompt_template = build_prompt_template()
    entity_types_list = _build_entity_types_list()
    resolved_date = _resolve_current_date(current_date)
    existing_types_str = _build_existing_types(existing_event_types)
    context_section = _build_context_section(context_doc, location_hint, extra_context)

    return (
        prompt_template.replace("<<CONTEXT_SECTION>>", context_section)
        .replace("<<CURRENT_DATE>>", resolved_date)
        .replace("<<ENTITY_TYPES_LIST>>", entity_types_list)
        .replace("<<EXISTING_TYPES_STR>>", existing_types_str)
    )
