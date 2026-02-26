"""Context document update helpers for enrichment stages."""

from __future__ import annotations

from typing import Any

from local_pulse.pipeline.enrichment.context.sections import (
    ContextDocumentInputs,
    build_entity_section,
)

ENTITIES_SECTION_HEADER = "ENTITIES"
ADDITIONAL_CONTEXT_HEADER = "ADDITIONAL CONTEXT (from event page)"


def update_with_enrichment(
    existing_context_doc: str,
    enriched_entities: list[dict[str, Any]],
    additional_scraped_content: str = "",
) -> str:
    """Update an existing Context Document with enrichment results."""
    sections = existing_context_doc.split("\n\n## ")

    entity_section = build_entity_section(
        ContextDocumentInputs(
            poster_text="",
            vision_context={},
            events=[],
            entities=[],
            scraped_content="",
            user_provided_urls=None,
            location_hint=None,
            extra_context=None,
            enriched_entities=enriched_entities,
            website_url=None,
            ticketing_url=None,
            event_page_content="",
        )
    )

    updated_sections: list[str] = []
    entities_updated = False

    for section in sections:
        if section.startswith(f"{ENTITIES_SECTION_HEADER}\n") or section.startswith(
            f"## {ENTITIES_SECTION_HEADER}\n"
        ):
            updated_sections.append(f"{ENTITIES_SECTION_HEADER}\n{entity_section}")
            entities_updated = True
        else:
            updated_sections.append(section)

    if not entities_updated and entity_section:
        updated_sections.append(f"{ENTITIES_SECTION_HEADER}\n{entity_section}")

    if additional_scraped_content:
        updated_sections.append(f"{ADDITIONAL_CONTEXT_HEADER}\n{additional_scraped_content}")

    if not updated_sections:
        return ""

    # Ensure first section has "## " prefix (it may have been stripped or replaced)
    first_section = updated_sections[0]
    result = f"## {first_section}" if not first_section.startswith("## ") else first_section

    for section in updated_sections[1:]:
        if not section.startswith("## "):
            result += f"\n\n## {section}"
        else:
            result += f"\n\n{section}"

    return result
