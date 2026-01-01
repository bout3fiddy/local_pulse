"""Prompt builder for enrichment consolidation."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from apps.enrichment.enrichment.consolidation_prompt_template import (
    BATCH_PROMPT_TEMPLATE,
    SINGLE_ENTITY_PROMPT_TEMPLATE,
)
from apps.enrichment.utils.prompt_builder import (
    EnrichmentData,
    PromptBuilder,
    TruncatedContent,
    VisionContext,
)

JsonObject = dict[str, Any]
JsonObjectList = list[JsonObject]


@dataclass(frozen=True)
class ConsolidationPromptBuilder:
    """Builds prompts for single and batch consolidation."""

    def build_single_entity_prompt(
        self,
        ctx: VisionContext,
        content: TruncatedContent,
        entity_name: str,
        entity_type: str,
        entity_confidence: float,
        enrichment_data: EnrichmentData,
    ) -> str:
        vision_section = PromptBuilder.build_vision_context_section(ctx)
        content_sections = PromptBuilder.build_content_sections(content)
        entity_section = PromptBuilder.build_entity_section(
            entity_name, entity_type, entity_confidence
        )
        enrichment_section = PromptBuilder.build_enrichment_section(enrichment_data)

        return (
            SINGLE_ENTITY_PROMPT_TEMPLATE.replace("<<VISION_SECTION>>", vision_section)
            .replace("<<CONTENT_SECTIONS>>", content_sections)
            .replace("<<ENTITY_SECTION>>", entity_section)
            .replace("<<ENRICHMENT_SECTION>>", enrichment_section)
        )

    def build_batch_prompt(
        self,
        entities: JsonObjectList,
        ctx: VisionContext,
        content: TruncatedContent,
        events: JsonObjectList,
    ) -> str:
        entity_summaries = self.build_entity_summaries(entities)

        event_title = events[0].get("title", "") if events else ""
        event_desc = events[0].get("description", "") if events else ""
        event_location = events[0].get("location", "") if events else ""

        event_context = PromptBuilder.build_section(
            "EVENT CONTEXT",
            {
                "Event Title": event_title,
                "Event Description": event_desc,
                "Event Location": event_location,
                "Overall Theme": ctx.overall_theme,
                "Event Type": ctx.event_type,
                "Atmosphere": ctx.atmosphere,
                "Genre Hints": ctx.genre_hints,
                "Movement Tags": ctx.movement_tags,
                "Art Style Tags": ctx.art_style_tags,
            },
        )

        entities_json = json.dumps(entity_summaries, indent=2)
        content_sections = PromptBuilder.build_content_sections(content)

        return (
            BATCH_PROMPT_TEMPLATE.replace("<<EVENT_CONTEXT>>", event_context)
            .replace("<<CONTENT_SECTIONS>>", content_sections)
            .replace("<<ENTITIES_JSON>>", entities_json)
            .replace("<<EVENT_LOCATION>>", event_location)
        )

    def build_entity_summaries(self, entities: JsonObjectList) -> JsonObjectList:
        summaries: list[dict[str, object]] = []
        for index, entity in enumerate(entities):
            raw_results_value = entity.get("raw_enrichment_results")
            raw_results = raw_results_value if isinstance(raw_results_value, dict) else {}
            enrichment_data = EnrichmentData.from_dict(raw_results)

            summaries.append(
                {
                    "index": index,
                    "name": entity.get("name", ""),
                    "type": entity.get("entity_type", ""),
                    "confidence": entity.get("confidence", 0.9),
                    "insights": entity.get("insights", ""),
                    "spotify_data": enrichment_data.spotify,
                    "web_search_data": enrichment_data.web_search,
                    "google_places_data": enrichment_data.google_places,
                }
            )
        return summaries
