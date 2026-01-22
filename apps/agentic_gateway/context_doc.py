from __future__ import annotations

from typing import Any

from apps.pipeline.enrichment.context.context_document import build_context_document


def build_context_doc_from_inputs(
    *,
    poster_text: str = "",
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
    """Thin wrapper so the agentic runner can build the exact same context doc format."""
    return build_context_document(
        poster_text=poster_text,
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
