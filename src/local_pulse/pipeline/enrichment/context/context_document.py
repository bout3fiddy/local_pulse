"""Context document builder and enrichment appenders."""

from __future__ import annotations

import logging
from typing import Any

from local_pulse.pipeline.enrichment.context.appenders import (
    ENRICHMENT_APPENDERS,
    append_enrichment_sections,
    append_google_places_section,
    append_soundcloud_section,
    append_spotify_section,
)
from local_pulse.pipeline.enrichment.context.sections import SECTION_REGISTRY, ContextDocumentInputs
from local_pulse.pipeline.enrichment.context.updater import update_with_enrichment

logger = logging.getLogger(__name__)


class ContextDocumentBuilder:
    """Builds comprehensive Context Documents for posters."""

    def build(
        self,
        inputs: ContextDocumentInputs | None = None,
        *,
        poster_text: str = "",
        vision_result: dict[str, Any] | None = None,
        vision_context: dict[str, Any] | None = None,
        events: list[dict[str, Any]] | None = None,
        entities: list[dict[str, Any]] | None = None,
        scraped_content: str = "",
        user_provided_urls: list[str] | None = None,
        location_hint: str | None = None,
        extra_context: str | None = None,
        enriched_entities: list[dict[str, Any]] | None = None,
        website_url: str | None = None,
        ticketing_url: str | None = None,
        event_page_content: str = "",
    ) -> str:
        """Build a comprehensive Context Document."""
        _ = vision_result
        if inputs is None:
            inputs = ContextDocumentInputs(
                poster_text=poster_text,
                vision_context=vision_context or {},
                events=events or [],
                entities=entities or [],
                scraped_content=scraped_content,
                user_provided_urls=user_provided_urls,
                location_hint=location_hint,
                extra_context=extra_context,
                enriched_entities=enriched_entities,
                website_url=website_url,
                ticketing_url=ticketing_url,
                event_page_content=event_page_content,
            )

        sections: list[str] = []
        for section in SECTION_REGISTRY:
            content = section.builder(inputs)
            if content:
                sections.append(f"## {section.title}\n{content}")

        context_doc = "\n\n".join(sections)
        logger.debug(
            "Built Context Document: %s characters, %s sections",
            len(context_doc),
            len(sections),
        )
        return context_doc

    def update_with_enrichment(
        self,
        existing_context_doc: str,
        enriched_entities: list[dict[str, Any]],
        additional_scraped_content: str = "",
    ) -> str:
        """Update an existing Context Document with enrichment results."""
        return update_with_enrichment(
            existing_context_doc,
            enriched_entities,
            additional_scraped_content=additional_scraped_content,
        )


def build_context_document(
    inputs: ContextDocumentInputs | None = None,
    *,
    poster_text: str = "",
    vision_result: dict[str, Any] | None = None,
    vision_context: dict[str, Any] | None = None,
    events: list[dict[str, Any]] | None = None,
    entities: list[dict[str, Any]] | None = None,
    scraped_content: str = "",
    user_provided_urls: list[str] | None = None,
    location_hint: str | None = None,
    extra_context: str | None = None,
    enriched_entities: list[dict[str, Any]] | None = None,
    website_url: str | None = None,
    ticketing_url: str | None = None,
    event_page_content: str = "",
) -> str:
    """Convenience wrapper for building context documents."""
    builder = ContextDocumentBuilder()
    return builder.build(
        inputs=inputs,
        poster_text=poster_text,
        vision_result=vision_result,
        vision_context=vision_context,
        events=events,
        entities=entities,
        scraped_content=scraped_content,
        user_provided_urls=user_provided_urls,
        location_hint=location_hint,
        extra_context=extra_context,
        enriched_entities=enriched_entities,
        website_url=website_url,
        ticketing_url=ticketing_url,
        event_page_content=event_page_content,
    )


__all__ = [
    "ContextDocumentBuilder",
    "ContextDocumentInputs",
    "build_context_document",
    "append_spotify_section",
    "append_soundcloud_section",
    "append_google_places_section",
    "append_enrichment_sections",
    "ENRICHMENT_APPENDERS",
]
