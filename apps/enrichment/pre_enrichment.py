"""
Pre-Enrichment Processor - Stage 2 of the 3-Stage Pipeline

Purpose:
    Builds the "Preview Card" data - enough info for users to decide "I want to go".
    This stage produces 80% of user value: Title, Date, Venue, Price, Description.

    Key outputs:
    - Context Doc (from website scraping)
    - Vision analysis (with Context Doc enhancement)
    - Venue resolution (via Google Places)
    - Preview Card data (NO entity descriptions - that's Stage 3)

Architecture:
    1. Load poster metadata (user_url, qr_url, location_hint, extra_context)
    2. Build Context Doc from websites (user URL + QR URL)
    3. Run vision analysis with Context Doc in prompt
    4. Infer location dynamically (NO hardcoded city lists)
    5. Resolve venue via Google Places
    6. Store results to vision_analysis table
    7. Update status to 'pending_deep_enrichment'

Design Decisions:
    - NO entity descriptions (Stage 3 responsibility)
    - NO hardcoded location lists (dynamic inference only)
    - Reuses proven vision prompt from git commit a41e6bb
    - Context Doc enhances vision accuracy
    - Venue resolution uses dynamic location hints
    - Extends BaseEnrichmentProcessor for DRY compliance
    - Uses VenueResolver service for all venue operations (SRP)
    - Uses VisionResultStorage service for persistence (SRP)
"""

import json
import logging
import os
import re
import time
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Optional

import asyncpg

from apps.enrichment.config import WorkerConfig
from apps.enrichment.core.base_processor import BaseEnrichmentProcessor
from apps.enrichment.core.openrouter import OpenRouterClient
from apps.enrichment.extractors.google_places_extractor import GooglePlacesExtractor
from apps.enrichment.prompts.vision_prompt import build_vision_prompt
from apps.enrichment.scrapers.website_scraper import scrape_and_synthesize_websites
from apps.enrichment.services.venue_resolver import VenueResolver
from apps.enrichment.services.vision_storage import VisionResultStorage, VisionStorageInput
from apps.shared.constants import MIN_LIST_DISPLAY_LIMIT
from apps.shared.entity_types import EntityType
from apps.shared.image_ingestor import ImageIngestor

logger = logging.getLogger(__name__)


@dataclass
class PreEnrichmentResult:
    """
    Result container for Stage 2 pre-enrichment processing.

    @param success: Whether processing succeeded
    @param poster_id: UUID of processed poster
    @param vision_result: Extracted vision data
    @param venue_data: Resolved venue data from Google Places
    @param context_doc: Synthesized context document
    @param processing_time: Total processing time in seconds
    """

    success: bool
    poster_id: str
    vision_result: Optional[dict[str, Any]] = None
    venue_data: Optional[dict[str, Any]] = None
    context_doc: str = ""
    processing_time: float = 0.0
    error: Optional[str] = None


class PreEnrichmentProcessor(BaseEnrichmentProcessor["PreEnrichmentResult"]):
    """
    Stage 2 Pre-Enrichment Processor.

    Builds Preview Card data from poster: Context Doc, Vision Analysis, Venue Resolution.
    Extends BaseEnrichmentProcessor for common initialization and process flow.

    Uses extracted services for SRP compliance:
    - VenueResolver: All venue finding, validation, and resolution
    - VisionResultStorage: Vision result persistence
    """

    def __init__(self, db_pool: asyncpg.Pool, config: WorkerConfig):
        """
        Initialize pre-enrichment processor.

        @param db_pool: Database connection pool
        @param config: Worker configuration
        """
        super().__init__(db_pool, config)

        # Initialize stage-specific components
        self.image_ingestor = ImageIngestor(
            api_key=config.openrouter_api_key, model=config.multimodal_model
        )

        self.openrouter_client = OpenRouterClient(
            api_key=config.openrouter_api_key, model=config.multimodal_model
        )

        # Initialize Google Places extractor (optional)
        places_extractor = None
        if config.google_places_api_key:
            try:
                places_extractor = GooglePlacesExtractor(api_key=config.google_places_api_key)
            except Exception as e:
                logger.warning(f"Google Places not available: {e}")

        # Initialize services (SRP)
        self.venue_resolver = VenueResolver(db_pool, places_extractor)
        self.vision_storage = VisionResultStorage(db_pool)

        logger.info("🚀 Pre-Enrichment Processor initialized")
        logger.info(f"   Vision model: {config.multimodal_model}")
        logger.info(f"   Google Places: {'✅' if places_extractor else '❌'}")

    @property
    def stage_name(self) -> str:
        """Return stage name for logging and cost tracking."""
        return "pre_enrichment"

    def _get_final_status(self) -> str:
        """Return status to set on successful completion."""
        return "enriched"

    def _create_error_result(
        self,
        poster_id: str,
        error: str,
        processing_time: float,
    ) -> "PreEnrichmentResult":
        """Create error result for this stage."""
        return PreEnrichmentResult(
            success=False,
            poster_id=poster_id,
            error=error,
            processing_time=processing_time,
        )

    async def _execute(
        self,
        poster_id: str,
        run_id: str,
        *,
        _force: bool = False,  # noqa: ARG002 - Reserved for future use
    ) -> PreEnrichmentResult:
        """
        Execute Stage 2 Pre-Enrichment logic.

        @param poster_id: UUID of poster to process
        @param run_id: Unique run identifier
        @param _force: Reserved for future use (force re-enrichment)
        @return: PreEnrichmentResult with processing status
        """
        stage = self.stage_name

        # Step 1: Load poster metadata (use repository - DRY)
        metadata = await self.poster_repo.load_metadata(poster_id)
        if not metadata:
            return PreEnrichmentResult(
                success=False,
                poster_id=poster_id,
                error="Poster not found",
            )

        logger.info(f"   File: {metadata['file_path']}")
        user_urls = self._flatten_urls(metadata.get("user_provided_urls"))
        if user_urls:
            logger.info(f"   User URLs ({len(user_urls)}): {', '.join(user_urls)}")
        else:
            logger.info("   User URLs: None")
        logger.info(f"   QR URL: {metadata.get('website_url', 'None')}")
        logger.info(f"   Location hint: {metadata.get('location_hint', 'None')}")

        # Step 2: Scrape website content from URLs
        logger.info("🌐 Step 2: Scraping website content...")
        scraped_content = await self._scrape_website_content(
            user_urls=user_urls,
            qr_url=metadata.get("website_url"),
            poster_id=poster_id,
            run_id=run_id,
            stage=stage,
            poster_text=metadata.get("extra_context"),
        )
        logger.info(f"✅ Scraped content: {len(scraped_content)} characters")

        # Step 3a: Fetch existing event types for dynamic prompt injection
        logger.info("📋 Step 3a: Fetching existing event types...")
        existing_event_types = await self.vision_storage.get_existing_event_types()
        logger.info(
            f"   Found {len(existing_event_types)} existing event types: "
            f"{', '.join(existing_event_types[:MIN_LIST_DISPLAY_LIMIT])}"
            f"{'...' if len(existing_event_types) > MIN_LIST_DISPLAY_LIMIT else ''}"
        )

        # Step 3b: Run vision analysis with scraped content
        logger.info("👁️  Step 3b: Running vision analysis...")
        vision_result = await self._run_vision_analysis(
            image_path=metadata["file_path"],
            context_doc=scraped_content,
            location_hint=metadata.get("location_hint"),
            extra_context=metadata.get("extra_context"),
            poster_id=poster_id,
            run_id=run_id,
            stage=stage,
            existing_event_types=existing_event_types,
        )

        if not vision_result:
            return PreEnrichmentResult(
                success=False,
                poster_id=poster_id,
                error="Vision analysis failed",
            )

        # Step 3c: Check content moderation
        logger.info("🛡️  Step 3c: Checking content moderation...")
        moderation = vision_result.get("moderation", {})
        is_safe = moderation.get("is_safe", True)
        rejection_reason = moderation.get("rejection_reason", "")
        rejection_details = moderation.get("rejection_details", "")

        if not is_safe:
            logger.warning(f"❌ Poster rejected: {rejection_reason} - {rejection_details}")
            await self._handle_rejected_poster(
                poster_id=poster_id,
                vision_result=vision_result,
                rejection_reason=rejection_reason,
                rejection_details=rejection_details,
            )
            return PreEnrichmentResult(
                success=False,
                poster_id=poster_id,
                error=f"Poster rejected: {rejection_reason}",
            )

        logger.info("✅ Content moderation passed")
        logger.info(
            f"✅ Vision analysis complete: "
            f"{len(vision_result.get('entities', []))} entities, "
            f"{len(vision_result.get('events', []))} events"
        )

        # Step 3d: Build comprehensive Context Document
        logger.info("📋 Step 3d: Building comprehensive Context Document...")
        from apps.enrichment.context.context_document import build_context_document

        context_doc = build_context_document(
            poster_text=vision_result.get("poster_text", ""),
            vision_result=vision_result,
            vision_context=vision_result.get("vision_context", {}),
            events=vision_result.get("events", []),
            entities=vision_result.get("entities", []),
            scraped_content=scraped_content,
            user_provided_urls=metadata.get("user_provided_urls"),
            location_hint=metadata.get("location_hint"),
            extra_context=metadata.get("extra_context"),
        )
        logger.info(f"✅ Context Document built: {len(context_doc)} characters")

        # Step 4: Resolve venue via VenueResolver service
        location_hint = metadata.get("location_hint")
        poster_text = vision_result.get("poster_text", "")

        venue_entity, venue_data = await self._resolve_venue_pipeline(
            entities=vision_result.get("entities", []),
            location_hint=location_hint,
            poster_text=poster_text,
            user_urls=user_urls,
            website_url=metadata.get("website_url"),
            poster_id=poster_id,
            run_id=run_id,
            stage=stage,
        )

        # Store venue to entities table for frontend queries
        if venue_entity:
            await self.venue_resolver.store_venue_entity(poster_id, venue_entity, venue_data)

        # Step 5: Store results via VisionResultStorage service
        logger.info("💾 Step 5: Storing results...")
        storage_input = VisionStorageInput(
            poster_id=poster_id,
            vision_model=self.config.multimodal_model,
            vision_result=vision_result,
            context_doc=context_doc,
            processing_time=0.0,  # Will be overwritten by actual time
            is_safe=True,
        )
        await self.vision_storage.store(storage_input)

        # Step 6: Register new event type if created
        vision_context = vision_result.get("vision_context", {})
        event_type = vision_context.get("event_type")
        if event_type:
            await self.vision_storage.register_event_type(event_type)

        # Step 7: Update status to 'enriched'
        await self.poster_repo.update_status(poster_id, "enriched")

        return PreEnrichmentResult(
            success=True,
            poster_id=poster_id,
            vision_result=vision_result,
            venue_data=venue_data,
            context_doc=context_doc,
        )

    def _flatten_urls(self, user_urls: Optional[list[Any]]) -> Optional[list[str]]:
        """Flatten nested URL lists if needed."""
        if not user_urls:
            return None

        flat_urls = []
        for url in user_urls:
            if isinstance(url, list):
                flat_urls.extend(url)
            else:
                flat_urls.append(str(url))
        return flat_urls

    async def _scrape_website_content(
        self,
        user_urls: Optional[list[str]],
        qr_url: Optional[str],
        poster_id: Optional[str] = None,
        run_id: Optional[str] = None,
        stage: Optional[str] = None,
        poster_text: Optional[str] = None,
    ) -> str:
        """
        Scrape and synthesize website content from available URLs.

        Uses BATCHED synthesis: all URLs are scraped first, then synthesized
        in a SINGLE LLM call (cost optimization - 1 call instead of N).
        """
        all_urls = []

        if user_urls:
            for url in user_urls:
                if url and url.strip():
                    all_urls.append(url.strip())

        if qr_url and qr_url.strip():
            all_urls.append(qr_url.strip())

        if not all_urls:
            return ""

        logger.info(f"🔄 Batch scraping {len(all_urls)} URL(s)")

        try:
            content = await scrape_and_synthesize_websites(
                urls=all_urls,
                api_key=self.config.openrouter_api_key,
                model=self.config.text_model,
                poster_id=poster_id,
                run_id=run_id,
                stage=stage,
                poster_text=poster_text,
            )

            if content:
                logger.info(f"   ✅ Scraped {len(content)} characters from {len(all_urls)} URL(s)")
            return content

        except Exception as e:
            logger.warning(f"   ⚠️  Batch scraping failed: {e}")
            return ""

    async def _run_vision_analysis(
        self,
        image_path: str,
        context_doc: str,
        location_hint: Optional[str],
        extra_context: Optional[str],
        poster_id: Optional[str] = None,
        run_id: Optional[str] = None,
        stage: Optional[str] = None,
        existing_event_types: Optional[list[str]] = None,
    ) -> Optional[dict[str, Any]]:
        """
        Run vision analysis with Context Doc enhancement.

        Uses proven vision prompt from git commit a41e6bb, enhanced with Context Doc.
        """
        prompt = build_vision_prompt(
            context_doc=context_doc,
            location_hint=location_hint or "",
            extra_context=extra_context or "",
            current_date=datetime.now().strftime("%A, %B %d, %Y"),
            existing_event_types=existing_event_types or [],
        )

        try:
            vision_start = time.time()

            # Handle GCS paths - convert to public URL
            if image_path.startswith("gs://"):
                gcs_url = image_path.replace("gs://", "https://storage.googleapis.com/")
                logger.info(f"Converting GCS URI to public URL: {gcs_url}")
                image_path = gcs_url
            elif not os.path.exists(image_path) and not image_path.startswith("http"):
                logger.error(f"Image file not found: {image_path}")
                return None

            response = self.image_ingestor.ingest_and_extract(
                image_path,
                custom_prompt=prompt,
                temperature=0.1,
                display_progress=False,
                poster_id=poster_id,
                run_id=run_id,
                stage=stage,
            )

            vision_json = self._parse_vision_response(response)
            vision_time = time.time() - vision_start

            logger.info(f"   Vision analysis took {vision_time:.2f}s")

            return vision_json

        except Exception as e:
            logger.error(f"Vision analysis failed: {e}", exc_info=True)
            raise

    def _parse_vision_response(self, response: str) -> dict[str, Any]:
        """Parse vision analysis JSON response."""
        json_match = re.search(r"```(?:json)?\s*(\{.*\})\s*```", response, re.DOTALL)
        if json_match:
            response = json_match.group(1)
        else:
            json_match = re.search(r"\{.*\}", response, re.DOTALL)
            if json_match:
                response = json_match.group(0)

        try:
            return json.loads(response)
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse vision JSON: {e}")
            logger.debug(f"Response: {response[:500]}")
            raise

    async def _resolve_venue_pipeline(
        self,
        entities: list[dict[str, Any]],
        location_hint: Optional[str],
        poster_text: str,
        user_urls: Optional[list[str]],
        website_url: Optional[str],
        poster_id: str,
        run_id: str,
        stage: str,
    ) -> tuple[Optional[dict[str, Any]], Optional[dict[str, Any]]]:
        """
        Full venue resolution pipeline using VenueResolver service.

        Returns (venue_entity, venue_data) tuple.
        """
        # Find venue entity from vision extraction
        all_venue_entities = [
            e for e in entities if EntityType.normalize(e.get("entity_type", "")).is_venue
        ]

        venue_entity = self.venue_resolver.find_venue_entity(entities, location_hint, poster_text)

        # Fallback: Try extracting from Instagram handles or URLs
        if not venue_entity:
            venue_entity = self.venue_resolver.extract_venue_from_fallbacks(
                poster_text=poster_text,
                user_urls=user_urls,
                website_url=website_url,
                location_hint=location_hint,
            )
            if venue_entity:
                logger.info(f"🔄 Fallback venue extraction: {venue_entity['name']}")
                all_venue_entities.append(venue_entity)

        # Resolve venue via Google Places
        venue_data = None
        if venue_entity and self.venue_resolver.places_extractor:
            logger.info(f"🏢 Resolving venue: {venue_entity['name']}")
            venue_data = await self.venue_resolver.resolve_venue_with_fallback(
                all_venue_entities,
                location_hint,
                poster_text,
                poster_id=poster_id,
                run_id=run_id,
                stage=stage,
            )
            if venue_data:
                logger.info(f"✅ Venue resolved: {venue_data.get('name', 'Unknown')}")
            else:
                logger.warning("⚠️  Venue resolution failed")
        elif venue_entity and not self.venue_resolver.places_extractor:
            logger.warning("⚠️  Google Places not configured - skipping venue resolution")

        return venue_entity, venue_data

    async def _handle_rejected_poster(
        self,
        poster_id: str,
        vision_result: dict[str, Any],
        rejection_reason: str,
        rejection_details: str,
    ) -> None:
        """Handle rejected poster by storing moderation info and updating status."""
        storage_input = VisionStorageInput(
            poster_id=poster_id,
            vision_model=self.config.multimodal_model,
            vision_result=vision_result,
            context_doc="",  # No context doc for rejected posters
            processing_time=0.0,
            is_safe=False,
            rejection_reason=rejection_reason,
            rejection_details=rejection_details,
        )
        await self.vision_storage.store_and_reject_poster(storage_input, self.poster_repo)
