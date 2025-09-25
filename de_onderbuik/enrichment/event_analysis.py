"""
Event Analysis Utilities - Event-Type Detection and Entity Limits

Purpose:
    Provides lightweight, reusable helpers for understanding poster content
    before enrichment. Supplies an event-type detector powered by OpenRouter
    responses and a dynamic entity limit calculator that adapts to the poster
    density. Works entirely with functional-style helpers to match repository
    preferences while keeping code short, testable, and observable.

Critical Components:
    - EventTypeResult: Dataclass capturing detected event metadata
    - EventTypeDetector: Performs cached OpenRouter calls for classification
    - DynamicEntityLimitManager: Computes adaptive entity limits and ordering

Navigation Guide:
    1. EventTypeDetector.detect_event_type() to classify posters
    2. DynamicEntityLimitManager.get_dynamic_limit() for adaptive thresholds
    3. DynamicEntityLimitManager.prioritize_entities() for ordered lists

Design Decisions:
    - Functional, composable helpers instead of heavy class hierarchies
    - SHA256 cache keys to avoid leaking poster text in memory dumps
    - JSON-first parsing with graceful fallbacks for LLM responses
    - Explicit logging at DEBUG/INFO for traceability without noise

Dependencies:
    - Used by: enrichment.orchestrator for end-to-end workflows
    - Depends on: OpenRouterClient interface, logging, dataclasses
    - External: OpenRouter API via provided client

Example Usage:
    detector = EventTypeDetector(openrouter_client)
    result = detector.detect_event_type(poster_text, vision_context)

Performance Notes:
    - Single OpenRouter call per unique poster/vision pair (cached afterwards)
    - Dynamic limit calculation runs in constant time per invocation
    - Prioritisation uses lightweight sorting with small entity lists only
"""

from __future__ import annotations

import hashlib
import json
import logging
import textwrap
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Dict, List

from de_onderbuik.enrichment.contracts import EntityData

LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class EventTypeResult:
    """Structured outcome from event-type detection."""

    event_type: str = "other"
    confidence: float = 0.0
    reasoning: str = ""
    primary_focus: str = ""


class EventTypeDetector:
    """Utility wrapper for cached, OpenRouter-backed event-type detection."""

    def __init__(self, openrouter_client):
        """@param openrouter_client: Shared OpenRouter client for text calls."""

        self._client = openrouter_client
        self._cache: Dict[str, EventTypeResult] = {}
        self._logger = LOGGER.getChild(self.__class__.__name__)

    def detect_event_type(self, poster_text: str, vision_context: str = "") -> EventTypeResult:
        """Infer the event type for given poster content.

        @param poster_text: OCR output from the poster
        @param vision_context: Structured vision analysis summary
        @return: Parsed EventTypeResult instance
        """

        if not self._client or not poster_text.strip():
            self._logger.debug("Event type detection skipped due to missing inputs")
            return EventTypeResult()

        cache_key = self._build_cache_key(poster_text, vision_context)
        if cache_key in self._cache:
            self._logger.debug("Reusing cached event-type classification")
            return self._cache[cache_key]

        prompt = self._build_prompt(poster_text, vision_context)
        try:
            response_text = self._client.generate_text(
                prompt, max_tokens=400, temperature=0.1
            )
            result = self._parse_response(response_text)
            self._cache[cache_key] = result
            self._logger.info(
                "Detected event type %s (confidence %.2f)",
                result.event_type,
                result.confidence,
            )
            return result
        except Exception as exc:  # noqa: BLE001 - propagate context upstream
            self._logger.warning("Event type detection failed: %s", exc)
            return EventTypeResult()

    @staticmethod
    def _build_cache_key(poster_text: str, vision_context: str) -> str:
        """Create a stable cache key using SHA256 hashing."""

        sha = hashlib.sha256()
        sha.update(poster_text.strip().encode("utf-8", errors="ignore"))
        if vision_context.strip():
            sha.update(b"::vision::")
            sha.update(vision_context.strip().encode("utf-8", errors="ignore"))
        return sha.hexdigest()

    @staticmethod
    def _build_prompt(poster_text: str, vision_context: str) -> str:
        """Compose the LLM prompt for event-type classification."""

        context_section = (
            f"VISION CONTEXT:\n{vision_context.strip()}"
            if vision_context.strip()
            else ""
        )

        json_template = textwrap.dedent(
            """
            {
              "event_type": "music_concert|art_exhibition|market_fair|theater_performance|sports_event|workshop_class|festival_cultural|business_networking|food_drink|other",
              "confidence": 0.0-1.0,
              "reasoning": "short explanation",
              "primary_focus": "core activity"
            }
            """
        ).strip()

        segments = [
            "You are an event-type analyst. Review the poster content and classify the event.",
            "Always return valid JSON. If unsure, fall back to 'other' with low confidence.",
            "",
            "RESPONSE JSON TEMPLATE:",
            json_template,
            "",
            "POSTER TEXT:",
            poster_text.strip(),
        ]

        if context_section:
            segments.extend(["", context_section])

        return "\n".join(segments)

    def _parse_response(self, response_text: str) -> EventTypeResult:
        """Parse JSON response with defensive fallbacks."""

        if not response_text.strip():
            return EventTypeResult()

        json_start = response_text.find("{")
        json_end = response_text.rfind("}") + 1
        if json_start == -1 or json_end <= json_start:
            self._logger.debug("Event-type response missing JSON, returning default")
            return EventTypeResult()

        try:
            payload = json.loads(response_text[json_start:json_end])
        except json.JSONDecodeError as exc:
            self._logger.debug("Failed to decode event-type JSON: %s", exc)
            return EventTypeResult()

        return EventTypeResult(
            event_type=str(payload.get("event_type", "other")).strip() or "other",
            confidence=float(payload.get("confidence", 0.0) or 0.0),
            reasoning=str(payload.get("reasoning", "")).strip(),
            primary_focus=str(payload.get("primary_focus", "")).strip(),
        )


class DynamicEntityLimitManager:
    """Utility for computing and prioritising entity limits per event type."""

    _EVENT_BASE_LIMITS: Dict[str, int] = {
        "music_concert": 15,
        "art_exhibition": 22,
        "market_fair": 24,
        "theater_performance": 12,
        "sports_event": 12,
        "workshop_class": 12,
        "festival_cultural": 20,
        "business_networking": 16,
        "food_drink": 14,
        "other": 12,
    }

    _MIN_LIMIT: int = 6
    _MAX_LIMIT: int = 30

    def __init__(self) -> None:
        self._logger = LOGGER.getChild(self.__class__.__name__)

    def get_dynamic_limit(
        self,
        event_type: str,
        text_length: int,
        entity_candidates: int,
    ) -> int:
        """Compute an adaptive entity cap.

        @param event_type: Detected event type classification
        @param text_length: Length of poster text
        @param entity_candidates: Raw count of extracted entity suggestions
        @return: Clamped entity limit combining heuristics
        """

        base_limit = self._EVENT_BASE_LIMITS.get(event_type, self._EVENT_BASE_LIMITS["other"])

        adjusted_limit = base_limit

        # Longer posters tend to list more participants/vendors.
        if text_length > 2500:
            adjusted_limit += 6
        elif text_length > 1500:
            adjusted_limit += 4
        elif text_length < 600:
            adjusted_limit -= 2

        # High candidate volume implies dense posters deserving a higher cap.
        if entity_candidates >= 25:
            adjusted_limit += 5
        elif entity_candidates <= 8:
            adjusted_limit -= 2

        final_limit = max(self._MIN_LIMIT, min(self._MAX_LIMIT, adjusted_limit))
        self._logger.debug(
            "Dynamic entity limit computed: event_type=%s, text_len=%s, candidates=%s, limit=%s",
            event_type,
            text_length,
            entity_candidates,
            final_limit,
        )
        return final_limit

    def prioritise_entities(
        self,
        entities: Iterable[EntityData],
        event_type: str,
    ) -> List[EntityData]:
        """Return entities sorted by event-type specific priorities."""

        priority_order = self._priority_for_event(event_type)
        priority_map = {label: index for index, label in enumerate(priority_order)}

        def _priority(entity: EntityData) -> tuple[int, float]:
            rank = priority_map.get(entity.entity_type, len(priority_order))
            confidence_score = 1.0 - (entity.confidence or 0.0)
            return rank, confidence_score

        sorted_entities = sorted(list(entities), key=_priority)
        self._logger.debug(
            "Prioritised %d entities for event_type=%s", len(sorted_entities), event_type
        )
        return sorted_entities

    @staticmethod
    def _priority_for_event(event_type: str) -> List[str]:
        """Lookup helper for event-specific entity ordering."""

        mapping = {
            "music_concert": ["performer", "event", "venue", "organizer", "datetime"],
            "art_exhibition": ["event", "artist", "venue", "organizer", "datetime"],
            "market_fair": ["event", "vendor", "venue", "organizer", "datetime"],
            "theater_performance": ["event", "performer", "venue", "datetime", "organizer"],
            "festival_cultural": ["event", "performer", "venue", "organizer", "datetime"],
            "workshop_class": ["event", "instructor", "venue", "datetime", "organizer"],
            "business_networking": ["event", "organizer", "venue", "datetime", "speaker"],
            "food_drink": ["event", "venue", "vendor", "organizer", "datetime"],
        }
        return mapping.get(event_type, ["event", "performer", "venue", "organizer", "datetime"])


__all__ = [
    "DynamicEntityLimitManager",
    "EventTypeDetector",
    "EventTypeResult",
]


