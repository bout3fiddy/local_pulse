"""
Enrichment Consolidator - Strategy-Driven Result Filtering and Consolidation

Purpose:
    Uses YAML strategies and LLM to consolidate enrichment results from multiple providers.
    Adapts consolidation logic based on event type (music, activism, art, etc.).

Key Features:
    - Event-type-aware consolidation
    - Pluggable YAML strategies per event type
    - Domain relevance validation
    - Multi-source data consolidation
    - Quality scoring and filtering
    - Coherent description generation

Design:
    Loads YAML strategies to get event-type-specific consolidation prompts,
    then uses LLM to analyze raw enrichment results and extract relevant data.
"""

import logging
from typing import Any, TypeAlias

from apps.enrichment.config import CONSOLIDATION_TEMPERATURE
from apps.enrichment.core.openrouter import OpenRouterClient
from apps.enrichment.enrichment.consolidation_prompt_builder import ConsolidationPromptBuilder
from apps.enrichment.enrichment.response_parser import ResponseParseError, ResponseParser
from apps.enrichment.utils.json_utils import (
    MAX_CONTEXT_DOCUMENT_CHARS,
    MAX_POSTER_TEXT_CHARS,
)
from apps.enrichment.utils.prompt_builder import (
    EnrichmentData,
    TruncatedContent,
    VisionContext,
)
from apps.shared.settings import settings

logger = logging.getLogger(__name__)

JsonValue: TypeAlias = Any
JsonObject: TypeAlias = dict[str, JsonValue]
JsonObjectList: TypeAlias = list[JsonObject]

MAX_PROMPT_CHARS = 500_000


class EnrichmentConsolidator:
    """
    Strategy-driven enrichment consolidator.

    Filters and consolidates enrichment results using event-type-specific strategies.
    """

    def __init__(
        self,
        openrouter_client: OpenRouterClient | None = None,
        response_parser: ResponseParser | None = None,
        prompt_builder: ConsolidationPromptBuilder | None = None,
        max_tokens: int | None = None,
    ) -> None:
        """
        Initialize enrichment consolidator.

        @param openrouter_client: OpenRouter client for LLM calls
        @type openrouter_client: Optional[OpenRouterClient]
        @param response_parser: Response parser for LLM outputs (injectable for DIP compliance)
        @type response_parser: Optional[ResponseParser]
        @param prompt_builder: Prompt builder for single/batch consolidation
        @type prompt_builder: Optional[ConsolidationPromptBuilder]
        """
        self.llm: OpenRouterClient = openrouter_client or OpenRouterClient()
        self.response_parser: ResponseParser = response_parser or ResponseParser()
        self._prompt_builder = prompt_builder or ConsolidationPromptBuilder()
        self._max_tokens = (
            max_tokens if max_tokens is not None else settings.consolidation_max_tokens
        )
        logger.info("Enrichment consolidator initialized")

    async def consolidate_enrichment(
        self,
        entity_name: str,
        entity_type: str,
        entity_confidence: float,
        vision_context: JsonObject,
        raw_enrichment_results: JsonObject,
        poster_text: str = "",
        context_document: str = "",
    ) -> JsonObject:
        """
        Use strategy-specific prompts and LLM to consolidate and filter enrichment results.

        @param entity_name: Entity name
        @type entity_name: str
        @param entity_type: Entity type
        @type entity_type: str
        @param entity_confidence: Entity detection confidence
        @type entity_confidence: float
        @param vision_context: Full vision analysis context
        @type vision_context: Dict[str, Any]
        @param raw_enrichment_results: Raw results from providers
        @type raw_enrichment_results: Dict[str, Any]
        @param poster_text: OCR text from the poster
        @type poster_text: str
        @param context_document: Context document scraped from user-provided URL
        @type context_document: str
        @return: Consolidated and filtered enrichment
        @rtype: Dict[str, Any]
        """
        # Extract structured context using PromptBuilder utilities
        ctx = VisionContext.from_dict(vision_context)
        enrichment_data = EnrichmentData.from_dict(raw_enrichment_results)
        content = TruncatedContent.from_raw(poster_text, context_document)

        logger.info(
            f"Consolidating {entity_name} ({entity_type}) for event type '{ctx.event_type}'"
        )

        self._log_truncation_warnings(entity_name, poster_text, context_document)

        prompt = self._prompt_builder.build_single_entity_prompt(
            ctx,
            content,
            entity_name,
            entity_type,
            entity_confidence,
            enrichment_data,
        )

        try:
            # Call LLM and parse response
            consolidated = await self._call_llm_and_parse(
                prompt,
                entity_name,
                raw_enrichment_results,
            )
            self._log_consolidation_result(entity_name, consolidated)
            return consolidated

        except Exception as e:
            logger.error(f"Consolidation failed for {entity_name}: {e}")
            return self._error_fallback(entity_name, raw_enrichment_results, str(e))

    def _log_truncation_warnings(
        self, entity_name: str, poster_text: str, context_document: str
    ) -> None:
        """
        Log warnings when content is truncated.

        @param entity_name: Entity name for logging
        @type entity_name: str
        @param poster_text: Original poster text
        @type poster_text: str
        @param context_document: Original context document
        @type context_document: str
        """
        if poster_text and len(poster_text) > MAX_POSTER_TEXT_CHARS:
            logger.info(
                f"Poster text truncated: {len(poster_text):,} chars -> {MAX_POSTER_TEXT_CHARS:,} chars "
                f"(entity: {entity_name})"
            )
        if context_document and len(context_document) > MAX_CONTEXT_DOCUMENT_CHARS:
            logger.info(
                f"Context document truncated: {len(context_document):,} chars -> {MAX_CONTEXT_DOCUMENT_CHARS:,} chars "
                f"(entity: {entity_name})"
            )

    async def _call_llm_and_parse(
        self, prompt: str, entity_name: str, raw_results: JsonObject
    ) -> JsonObject:
        """
        Call LLM with prompt and parse the response.

        @param prompt: The prompt to send to LLM
        @type prompt: str
        @param entity_name: Entity name for logging
        @type entity_name: str
        @param raw_results: Raw enrichment results for fallback
        @type raw_results: JsonObject
        @return: Parsed consolidation result
        @rtype: JsonObject
        """
        prompt_length = len(prompt)
        if prompt_length > MAX_PROMPT_CHARS:
            logger.warning(
                f"Prompt exceeds {MAX_PROMPT_CHARS:,} chars ({prompt_length:,} chars, "
                f"~{prompt_length // 4:,} tokens) for entity {entity_name}. "
                f"This is still within model limits but may impact cost."
            )

        logger.info(
            f"Consolidating enrichment for: {entity_name} (prompt: {prompt_length:,} chars, ~{prompt_length // 4:,} tokens)"
        )

        response = await self.llm.generate_text_async(
            prompt,
            max_tokens=self._max_tokens,
            temperature=CONSOLIDATION_TEMPERATURE,
        )

        return self._parse_consolidation_response(response, entity_name, raw_results)

    def _log_consolidation_result(self, entity_name: str, consolidated: JsonObject) -> None:
        """
        Log the result of consolidation.

        @param entity_name: Entity name
        @type entity_name: str
        @param consolidated: Consolidation result
        @type consolidated: JsonObject
        """
        if consolidated.get("is_relevant"):
            logger.info(
                f"✅ Accepted enrichment for {entity_name}: "
                f"{consolidated.get('domain_match')} (confidence={consolidated.get('confidence', 0):.2f})"
            )
        else:
            logger.warning(
                f"❌ Rejected enrichment for {entity_name}: "
                f"{consolidated.get('rejection_reason', 'Unknown reason')}"
            )

    def _parse_consolidation_response(
        self, response: str, entity_name: str, raw_results: JsonObject
    ) -> JsonObject:
        """
        Parse LLM consolidation response.

        @param response: Raw LLM response
        @type response: str
        @param entity_name: Entity name (for fallback)
        @type entity_name: str
        @param raw_results: Raw enrichment results (for fallback)
        @type raw_results: Dict[str, Any]
        @return: Parsed consolidation
        @rtype: Dict[str, Any]
        """
        try:
            return self.response_parser.parse_consolidation_response(response, entity_name)
        except ResponseParseError as e:
            logger.warning(f"Failed to parse consolidation for {entity_name}: {e}")
            return self._error_fallback(entity_name, raw_results, str(e))

    async def consolidate_and_screen_batch(
        self,
        entities: JsonObjectList,
        vision_context: JsonObject,
        events: JsonObjectList,
        poster_text: str,
        context_document: str,
    ) -> JsonObjectList:
        """
        Consolidate and screen ALL entities in a single LLM call.

        For each entity:
        - Validates enrichment data is relevant
        - Validates Spotify artist name matches entity name
        - Filters out irrelevant entities (albums, songs, etc.)
        - Returns consolidated description and filtered data

        @param entities: List of entities with raw enrichment data
        @type entities: List[Dict[str, Any]]
        @param vision_context: Vision analysis context
        @type vision_context: Dict[str, Any]
        @param events: List of events extracted from poster
        @type events: List[Dict[str, Any]]
        @param poster_text: OCR text from the poster
        @type poster_text: str
        @param context_document: Context document scraped from user-provided URL
        @type context_document: str
        @return: List of consolidated entities (filtered and validated)
        @rtype: List[Dict[str, Any]]
        """
        if not entities:
            return []

        ctx = VisionContext.from_dict(vision_context)
        content = TruncatedContent.from_raw(poster_text, context_document)

        logger.info(
            f"Batch consolidating {len(entities)} entities for event type '{ctx.event_type}'"
        )

        prompt = self._prompt_builder.build_batch_prompt(entities, ctx, content, events)

        try:
            # Call LLM and process response
            return await self._call_batch_llm_and_filter(
                prompt,
                entities,
                vision_context,
                poster_text,
                context_document,
            )

        except Exception as e:
            logger.error(f"Batch consolidation failed: {e}", exc_info=True)
            return await self._batch_fallback(
                entities,
                vision_context,
                poster_text,
                context_document,
            )

    async def _call_batch_llm_and_filter(
        self,
        prompt: str,
        entities: JsonObjectList,
        vision_context: JsonObject,
        poster_text: str,
        context_document: str,
    ) -> JsonObjectList:
        """
        Call LLM for batch consolidation and filter to relevant entities.

        @param prompt: The batch prompt
        @type prompt: str
        @param entities: Original entities list
        @type entities: JsonObjectList
        @param vision_context: Vision context for fallback
        @type vision_context: JsonObject
        @param poster_text: Poster text for fallback
        @type poster_text: str
        @param context_document: Context document for fallback
        @type context_document: str
        @return: List of relevant consolidated entities
        @rtype: JsonObjectList
        """
        logger.info(f"Batch consolidating {len(entities)} entities (prompt: {len(prompt):,} chars)")

        response = await self.llm.generate_text_async(
            prompt,
            max_tokens=self._max_tokens,
            temperature=CONSOLIDATION_TEMPERATURE,
        )

        consolidated_entities = await self._parse_batch_response(
            response,
            entities,
            vision_context,
            poster_text,
            context_document,
        )

        relevant_entities = [
            entity for entity in consolidated_entities if entity.get("is_relevant", False)
        ]

        logger.info(
            f"✅ Batch consolidation complete: {len(relevant_entities)}/{len(entities)} entities passed screening"
        )

        return relevant_entities

    async def _parse_batch_response(
        self,
        response: str,
        original_entities: JsonObjectList,
        vision_context: JsonObject,
        poster_text: str,
        context_document: str,
    ) -> JsonObjectList:
        """
        Parse LLM batch consolidation response.

        @param response: Raw LLM response
        @type response: str
        @param original_entities: Original entities list (for fallback)
        @type original_entities: List[Dict[str, Any]]
        @param vision_context: Vision analysis context (for fallback)
        @type vision_context: Dict[str, Any]
        @param poster_text: OCR text from the poster (for fallback)
        @type poster_text: str
        @param context_document: Context document scraped from user-provided URL (for fallback)
        @type context_document: str
        @return: Parsed consolidated entities
        @rtype: List[Dict[str, Any]]
        """
        try:
            return self.response_parser.parse_batch_consolidation_response(
                response, original_entities
            )
        except ResponseParseError as e:
            logger.warning(f"Failed to parse batch consolidation: {e}")
            return await self._batch_fallback(
                original_entities,
                vision_context,
                poster_text,
                context_document,
            )

    async def _batch_fallback(
        self,
        entities: JsonObjectList,
        vision_context: JsonObject,
        poster_text: str,
        context_document: str,
    ) -> JsonObjectList:
        """
        Fallback to individual consolidation when batch fails.

        @param entities: Entities to consolidate
        @type entities: List[Dict[str, Any]]
        @param vision_context: Vision context
        @type vision_context: Dict[str, Any]
        @param poster_text: Poster text
        @type poster_text: str
        @param context_document: Context document
        @type context_document: str
        @return: Consolidated entities
        @rtype: List[Dict[str, Any]]
        """
        logger.warning("Falling back to individual consolidation")
        results: list[dict[str, object]] = []
        for entity in entities:
            name_value = entity.get("name")
            entity_name = name_value if isinstance(name_value, str) else ""
            type_value = entity.get("entity_type")
            entity_type = type_value if isinstance(type_value, str) else ""
            confidence_value = entity.get("confidence")
            entity_confidence = (
                float(confidence_value) if isinstance(confidence_value, (int, float)) else 0.9
            )
            raw_results_value = entity.get("raw_enrichment_results")
            raw_enrichment_results = (
                raw_results_value if isinstance(raw_results_value, dict) else {}
            )

            consolidated = await self.consolidate_enrichment(
                entity_name=entity_name,
                entity_type=entity_type,
                entity_confidence=entity_confidence,
                vision_context=vision_context,
                raw_enrichment_results=raw_enrichment_results,
                poster_text=poster_text,
                context_document=context_document,
            )
            if consolidated.get("is_relevant", False):
                merged: dict[str, object] = {**dict(entity), **dict(consolidated)}
                results.append(merged)
        return results

    def _error_fallback(
        self, _entity_name: str, _raw_results: JsonObject, error_msg: str
    ) -> JsonObject:
        """
        Generate fallback result when consolidation fails.

        @param entity_name: Entity name
        @type entity_name: str
        @param raw_results: Raw enrichment results
        @type raw_results: Dict[str, Any]
        @param error_msg: Error message
        @type error_msg: str
        @return: Fallback result
        @rtype: Dict[str, Any]
        """
        return {
            "is_relevant": False,
            "confidence": 0.0,
            "consolidated_description": "",
            "key_facts": [],
            "filtered_data": {},
            "rejection_reason": f"Consolidation failed: {error_msg}",
            "domain_match": "error",
        }
