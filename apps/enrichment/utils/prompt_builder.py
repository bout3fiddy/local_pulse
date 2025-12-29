"""
Prompt Builder - Shared Prompt Construction Utilities

Purpose:
    Consolidates duplicated prompt building patterns across enrichment processors.
    Extracts vision context, serializes enrichment data, and builds structured prompts.

Design Principles:
    - DRY: Eliminates duplicate context extraction code in consolidator.py
    - SRP: Single responsibility - build prompts from structured data
    - Reusable: Can be used by any LLM-based processor needing vision context
"""

from dataclasses import dataclass
from typing import Any

from apps.enrichment.utils.json_utils import (
    MAX_CONTEXT_DOCUMENT_CHARS,
    MAX_POSTER_TEXT_CHARS,
    serialize_for_prompt,
    truncate_text,
)


@dataclass(frozen=True)
class VisionContext:
    """
    Extracted vision context data.

    Immutable dataclass containing formatted context fields from vision analysis.
    """

    overall_theme: str
    event_type: str
    atmosphere: str
    genre_hints: str
    movement_tags: str
    art_style_tags: str

    @classmethod
    def from_dict(cls, vision_context: dict[str, Any]) -> "VisionContext":
        """
        Create VisionContext from raw vision analysis dictionary.

        @param vision_context: Raw vision context dict from vision analysis
        @type vision_context: dict[str, Any]
        @return: Structured VisionContext instance
        @rtype: VisionContext
        """
        return cls(
            overall_theme=vision_context.get("overall_theme", ""),
            event_type=vision_context.get("event_type", "general"),
            atmosphere=", ".join(vision_context.get("atmosphere_tags", [])),
            genre_hints=", ".join(vision_context.get("genre_hints", [])),
            movement_tags=", ".join(vision_context.get("movement_tags", [])),
            art_style_tags=", ".join(vision_context.get("art_style_tags", [])),
        )


@dataclass(frozen=True)
class EnrichmentData:
    """
    Serialized enrichment data for prompt inclusion.

    Contains JSON-serialized strings of enrichment provider data.
    """

    spotify: str
    web_search: str
    google_places: str

    @classmethod
    def from_dict(cls, raw_results: dict[str, Any]) -> "EnrichmentData":
        """
        Create EnrichmentData from raw enrichment results.

        @param raw_results: Raw enrichment results from providers
        @type raw_results: dict[str, Any]
        @return: Structured EnrichmentData with serialized strings
        @rtype: EnrichmentData
        """
        return cls(
            spotify=serialize_for_prompt(raw_results.get("spotify")),
            web_search=serialize_for_prompt(
                raw_results.get("web_search")
                or raw_results.get("exa")
                or raw_results.get("google_cse")
            ),
            google_places=serialize_for_prompt(raw_results.get("google_places")),
        )


@dataclass(frozen=True)
class TruncatedContent:
    """
    Truncated poster and context content.

    Contains truncated strings for safe inclusion in prompts.
    """

    poster_text: str
    context_document: str

    @classmethod
    def from_raw(
        cls,
        poster_text: str,
        context_document: str,
        max_poster_chars: int = MAX_POSTER_TEXT_CHARS,
        max_context_chars: int = MAX_CONTEXT_DOCUMENT_CHARS,
    ) -> "TruncatedContent":
        """
        Create TruncatedContent from raw text.

        @param poster_text: Raw OCR poster text
        @type poster_text: str
        @param context_document: Raw context document
        @type context_document: str
        @param max_poster_chars: Maximum poster text characters
        @type max_poster_chars: int
        @param max_context_chars: Maximum context document characters
        @type max_context_chars: int
        @return: TruncatedContent with safely truncated strings
        @rtype: TruncatedContent
        """
        return cls(
            poster_text=truncate_text(poster_text, max_poster_chars),
            context_document=truncate_text(context_document, max_context_chars),
        )


class PromptBuilder:
    """
    Builds structured prompts for LLM consolidation.

    Provides methods to construct consistent prompt sections from vision context,
    enrichment data, and event information.
    """

    @staticmethod
    def build_section(header: str, fields: dict[str, str]) -> str:
        """
        Build a prompt section with header and key-value field list.

        @param header: Section header text (e.g., "POSTER CONTEXT")
        @type header: str
        @param fields: Mapping of field labels to values
        @type fields: dict[str, str]
        @return: Formatted section with header and field list
        @rtype: str
        """
        lines = [f"{header}:"]
        lines.extend(f"- {label}: {value}" for label, value in fields.items())
        return "\n".join(lines)

    @staticmethod
    def build_vision_context_section(ctx: VisionContext) -> str:
        """
        Build POSTER CONTEXT section for prompts.

        @param ctx: Extracted vision context
        @type ctx: VisionContext
        @return: Formatted poster context section
        @rtype: str
        """
        return PromptBuilder.build_section(
            "POSTER CONTEXT",
            {
                "Overall Theme": ctx.overall_theme,
                "Event Type": ctx.event_type,
                "Atmosphere": ctx.atmosphere,
                "Genre Hints": ctx.genre_hints,
                "Movement Tags": ctx.movement_tags,
                "Art Style Tags": ctx.art_style_tags,
            },
        )

    @staticmethod
    def build_content_sections(content: TruncatedContent) -> str:
        """
        Build poster text and context document sections.

        @param content: Truncated content data
        @type content: TruncatedContent
        @return: Formatted content sections
        @rtype: str
        """
        poster_display = content.poster_text if content.poster_text else "N/A"
        context_display = content.context_document if content.context_document else "N/A"

        return f"""POSTER TEXT (OCR):
{poster_display}

CONTEXT DOCUMENT (scraped from user-provided URL):
{context_display}"""

    @staticmethod
    def build_entity_section(
        entity_name: str,
        entity_type: str,
        confidence: float,
    ) -> str:
        """
        Build ENTITY section for single-entity prompts.

        @param entity_name: Name of the entity
        @type entity_name: str
        @param entity_type: Type of entity
        @type entity_type: str
        @param confidence: Entity detection confidence
        @type confidence: float
        @return: Formatted entity section
        @rtype: str
        """
        return PromptBuilder.build_section(
            "ENTITY",
            {
                "Name": entity_name,
                "Type": entity_type,
                "Confidence": str(confidence),
            },
        )

    @staticmethod
    def build_enrichment_section(data: EnrichmentData) -> str:
        """
        Build RAW ENRICHMENT RESULTS section for prompts.

        @param data: Serialized enrichment data
        @type data: EnrichmentData
        @return: Formatted enrichment section
        @rtype: str
        """
        return f"""RAW ENRICHMENT RESULTS FROM DIFFERENT SOURCES:

Spotify Data:
{data.spotify}

Web Search Data:
{data.web_search}

Google Places Data:
{data.google_places}"""

    @staticmethod
    def build_event_context_section(events: list[dict[str, Any]]) -> str:
        """
        Build EVENT CONTEXT section for batch prompts.

        @param events: List of extracted events
        @type events: list[dict[str, Any]]
        @return: Formatted event context section
        @rtype: str
        """
        if not events:
            return PromptBuilder.build_section(
                "EVENT CONTEXT",
                {
                    "Event Title": "N/A",
                    "Event Description": "N/A",
                    "Event Location": "N/A",
                },
            )

        event = events[0]
        return PromptBuilder.build_section(
            "EVENT CONTEXT",
            {
                "Event Title": event.get("title", ""),
                "Event Description": event.get("description", ""),
                "Event Location": event.get("location", ""),
            },
        )
