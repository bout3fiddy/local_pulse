"""
Organizer Agent Processor Service - Single Responsibility for organizer agent analysis.

Purpose:
    Handles organizer agent analysis orchestration including prompt building,
    API calls, and coordinating with the response parser.

Responsibilities:
    - Build organizer agent prompts with context
    - Execute organizer agent analysis via OpenRouter
    - Coordinate with ResponseParser for JSON extraction
    - Handle image path conversion (GCS, HTTP, local)

Design Principles:
    - SRP: Focuses on organizer agent analysis orchestration
    - DIP: Accepts ImageIngestor and ResponseParser as dependencies
    - DRY: Delegates response parsing to ResponseParser
"""

import asyncio
import logging
import os
import time
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from local_pulse.pipeline.enrichment.config import (
    GCS_PUBLIC_URL_PREFIX,
    GCS_URI_PREFIX,
    ORGANIZER_AGENT_TEMPERATURE,
)
from local_pulse.pipeline.enrichment.enrichment.response_parser import (
    ResponseParseError,
    ResponseParser,
)
from local_pulse.pipeline.enrichment.prompts.organizer_agent_prompt import (
    build_organizer_agent_prompt,
)
from local_pulse.pipeline.enrichment.prompts.organizer_agent_prompt_template import (
    ORGANIZER_AGENT_SCHEMA_VERSION,
)
from local_pulse.shared.image_ingestor import ImageIngestionRequest, ImageIngestor

logger = logging.getLogger(__name__)


@dataclass
class OrganizerAgentResult:
    """Result of organizer agent analysis."""

    success: bool
    vision_result: dict[str, Any] | None = None
    processing_time: float = 0.0
    error: str | None = None


@dataclass(frozen=True)
class OrganizerAgentContext:
    """Typed optional inputs for an organizer agent analysis run."""

    location_hint: str | None = None
    extra_context: str | None = None
    existing_event_types: tuple[str, ...] = ()
    max_tokens: int | None = None
    poster_id: str | None = None
    run_id: str | None = None
    stage: str | None = None


class OrganizerAgentProcessor:
    """
    Service for running organizer agent analysis on poster images.

    Handles the complete organizer agent analysis flow:
    1. Convert image paths (GCS or local) to accessible URLs
    2. Build organizer agent prompts with context
    3. Execute organizer agent analysis via LLM
    4. Parse JSON response via ResponseParser

    Dependencies:
        - ImageIngestor: For executing organizer agent API calls
        - ResponseParser: For parsing JSON from LLM responses
    """

    def __init__(
        self,
        image_ingestor: ImageIngestor,
        response_parser: ResponseParser | None = None,
    ) -> None:
        """
        Initialize organizer agent processor with injected dependencies.

        Initialization Pattern:
            - Required dependencies: Passed as positional/required parameters
            - Optional dependencies: Accept as optional with sensible defaults
            - No db_pool: This service is stateless, delegates to ImageIngestor
            - No logger setup: Uses module-level logger for consistency

        This follows DIP (Dependency Inversion Principle) by accepting
        abstractions as parameters, making the service testable and flexible.

        @param image_ingestor: Image ingestor for organizer agent analysis (required)
        @param response_parser: Parser for LLM responses (defaults to new instance)
        """
        self.image_ingestor = image_ingestor
        self.response_parser = response_parser or ResponseParser()

    async def analyze(
        self,
        image_path: str,
        context_doc: str,
        context: OrganizerAgentContext | None = None,
    ) -> OrganizerAgentResult:
        """
        Run organizer agent analysis on a poster image.

        @param image_path: Path to image (local, GCS, or HTTP URL)
        @param context_doc: Context document for enhanced analysis
        @param location_hint: Location hint for disambiguation
        @param extra_context: Additional context from user
        @param existing_event_types: Existing event types for prompt injection
        @param poster_id: Poster UUID for logging
        @param run_id: Run UUID for logging
        @param stage: Stage name for logging
        @return: OrganizerAgentResult with analysis data
        """
        context = context or OrganizerAgentContext()

        try:
            organizer_start = time.time()

            prompt = self._build_prompt(context_doc=context_doc, context=context)
            accessible_path = self._resolve_accessible_path(image_path)
            if accessible_path is None:
                return OrganizerAgentResult(
                    success=False,
                    error=f"Image file not found: {image_path}",
                )

            response = await self._run_ingestion(
                accessible_path=accessible_path,
                prompt=prompt,
                context=context,
            )

            organizer_json = self._parse_response(response)
            organizer_json.setdefault("schema_version", ORGANIZER_AGENT_SCHEMA_VERSION)
            processing_time = time.time() - organizer_start

            logger.info(f"   Organizer agent analysis took {processing_time:.2f}s")

            return OrganizerAgentResult(
                success=True,
                vision_result=organizer_json,
                processing_time=processing_time,
            )

        except ResponseParseError as e:
            logger.error(f"Organizer agent analysis JSON parsing failed: {e}", exc_info=True)
            raise
        except Exception as e:
            logger.error(f"Organizer agent analysis failed: {e}", exc_info=True)
            raise

    def _build_prompt(self, *, context_doc: str, context: OrganizerAgentContext) -> str:
        return build_organizer_agent_prompt(
            context_doc=context_doc,
            location_hint=context.location_hint or "",
            extra_context=context.extra_context or "",
            current_date=datetime.now().strftime("%A, %B %d, %Y"),
            existing_event_types=list(context.existing_event_types),
        )

    async def _run_ingestion(
        self,
        *,
        accessible_path: str,
        prompt: str,
        context: OrganizerAgentContext,
    ) -> str:
        request = ImageIngestionRequest(
            image_source=accessible_path,
            prompt=prompt,
            max_tokens=context.max_tokens,
            temperature=ORGANIZER_AGENT_TEMPERATURE,
            poster_id=context.poster_id,
            run_id=context.run_id,
            stage=context.stage,
        )
        return await asyncio.to_thread(
            self.image_ingestor.ingest,
            request,
            display_progress=False,
        )

    def _resolve_accessible_path(self, image_path: str) -> str | None:
        return self._get_accessible_image_path(image_path)

    def _parse_response(self, response: str) -> dict[str, Any]:
        return self._parse_organizer_agent_response(response)

    def _get_accessible_image_path(self, image_path: str) -> str | None:
        """
        Convert image path to an accessible URL or validate local path.

        @param image_path: Original image path (GCS, HTTP, or local)
        @return: Accessible path or None if not found
        """
        if image_path.startswith(GCS_URI_PREFIX):
            gcs_url = image_path.replace(GCS_URI_PREFIX, GCS_PUBLIC_URL_PREFIX)
            logger.info(f"Converting GCS URI to public URL: {gcs_url}")
            return gcs_url

        if image_path.startswith("http"):
            return image_path

        # Local file path - verify existence
        if not os.path.exists(image_path):
            logger.error(f"Image file not found: {image_path}")
            return None

        return image_path

    def _parse_organizer_agent_response(self, response: str) -> dict[str, Any]:
        """
        Parse organizer agent analysis JSON response using injected ResponseParser.

        Delegates to ResponseParser.parse_organizer_agent_response which handles:
        - JSON in markdown code blocks (```json ... ```)
        - Raw JSON
        - JSON embedded in text

        @param response: Raw response string from organizer agent model
        @return: Parsed JSON dict
        @raises ResponseParseError: If JSON parsing fails
        """
        return self.response_parser.parse_organizer_agent_response(response)
