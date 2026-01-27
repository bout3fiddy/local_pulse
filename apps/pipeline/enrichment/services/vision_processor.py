"""
Vision Processor Service - Single Responsibility for vision analysis.

Purpose:
    Handles vision analysis orchestration including prompt building,
    API calls, and coordinating with the response parser.

Responsibilities:
    - Build vision prompts with context
    - Execute vision analysis via OpenRouter
    - Coordinate with ResponseParser for JSON extraction
    - Handle image path conversion (GCS, HTTP, local)

Design Principles:
    - SRP: Focuses on vision analysis orchestration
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

from apps.pipeline.enrichment.config import (
    GCS_PUBLIC_URL_PREFIX,
    GCS_URI_PREFIX,
    VISION_TEMPERATURE,
)
from apps.pipeline.enrichment.enrichment.response_parser import ResponseParseError, ResponseParser
from apps.pipeline.enrichment.prompts.vision_prompt import build_vision_prompt
from apps.pipeline.enrichment.prompts.vision_prompt_template import VISION_SCHEMA_VERSION
from apps.shared.image_ingestor import ImageIngestor

logger = logging.getLogger(__name__)


@dataclass
class VisionAnalysisResult:
    """Result of vision analysis."""

    success: bool
    vision_result: dict[str, Any] | None = None
    processing_time: float = 0.0
    error: str | None = None


class VisionProcessor:
    """
    Service for running vision analysis on poster images.

    Handles the complete vision analysis flow:
    1. Convert image paths (GCS or local) to accessible URLs
    2. Build vision prompts with context
    3. Execute vision analysis via LLM
    4. Parse JSON response via ResponseParser

    Dependencies:
        - ImageIngestor: For executing vision API calls
        - ResponseParser: For parsing JSON from LLM responses
    """

    def __init__(
        self,
        image_ingestor: ImageIngestor,
        response_parser: ResponseParser | None = None,
    ) -> None:
        """
        Initialize vision processor with injected dependencies.

        Initialization Pattern:
            - Required dependencies: Passed as positional/required parameters
            - Optional dependencies: Accept as optional with sensible defaults
            - No db_pool: This service is stateless, delegates to ImageIngestor
            - No logger setup: Uses module-level logger for consistency

        This follows DIP (Dependency Inversion Principle) by accepting
        abstractions as parameters, making the service testable and flexible.

        @param image_ingestor: Image ingestor for vision analysis (required)
        @param response_parser: Parser for LLM responses (defaults to new instance)
        """
        self.image_ingestor = image_ingestor
        self.response_parser = response_parser or ResponseParser()

    async def analyze(
        self,
        image_path: str,
        context_doc: str,
        location_hint: str | None = None,
        extra_context: str | None = None,
        existing_event_types: list[str] | None = None,
        max_tokens: int | None = None,
        poster_id: str | None = None,
        run_id: str | None = None,
        stage: str | None = None,
    ) -> VisionAnalysisResult:
        """
        Run vision analysis on a poster image.

        @param image_path: Path to image (local, GCS, or HTTP URL)
        @param context_doc: Context document for enhanced analysis
        @param location_hint: Location hint for disambiguation
        @param extra_context: Additional context from user
        @param existing_event_types: Existing event types for prompt injection
        @param poster_id: Poster UUID for logging
        @param run_id: Run UUID for logging
        @param stage: Stage name for logging
        @return: VisionAnalysisResult with analysis data
        """
        # Build the vision prompt
        prompt = build_vision_prompt(
            context_doc=context_doc,
            location_hint=location_hint or "",
            extra_context=extra_context or "",
            current_date=datetime.now().strftime("%A, %B %d, %Y"),
            existing_event_types=existing_event_types or [],
        )

        try:
            vision_start = time.time()

            # Handle image path conversion
            accessible_path = self._get_accessible_image_path(image_path)
            if accessible_path is None:
                return VisionAnalysisResult(
                    success=False,
                    error=f"Image file not found: {image_path}",
                )

            # Run vision analysis
            response = await asyncio.to_thread(
                self.image_ingestor.ingest_and_extract,
                accessible_path,
                custom_prompt=prompt,
                max_tokens=max_tokens,
                temperature=VISION_TEMPERATURE,
                display_progress=False,
                poster_id=poster_id,
                run_id=run_id,
                stage=stage,
            )

            # Parse the response
            vision_json = self._parse_vision_response(response)
            vision_json.setdefault("schema_version", VISION_SCHEMA_VERSION)
            processing_time = time.time() - vision_start

            logger.info(f"   Vision analysis took {processing_time:.2f}s")

            return VisionAnalysisResult(
                success=True,
                vision_result=vision_json,
                processing_time=processing_time,
            )

        except ResponseParseError as e:
            logger.error(f"Vision analysis JSON parsing failed: {e}", exc_info=True)
            raise
        except Exception as e:
            logger.error(f"Vision analysis failed: {e}", exc_info=True)
            raise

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

    def _parse_vision_response(self, response: str) -> dict[str, Any]:
        """
        Parse vision analysis JSON response using injected ResponseParser.

        Delegates to ResponseParser.parse_vision_response which handles:
        - JSON in markdown code blocks (```json ... ```)
        - Raw JSON
        - JSON embedded in text

        @param response: Raw response string from vision model
        @return: Parsed JSON dict
        @raises ResponseParseError: If JSON parsing fails
        """
        return self.response_parser.parse_vision_response(response)
