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
    - Uses VisionProcessor service for vision analysis (SRP)
    - Uses ContentModerator service for content safety checks (SRP)
"""

import logging
from dataclasses import dataclass
from typing import Any, Optional

import asyncpg

from apps.enrichment.config import WorkerConfig
from apps.enrichment.core.base_processor import BaseEnrichmentProcessor
from apps.enrichment.core.openrouter import OpenRouterClient
from apps.enrichment.extractors.google_places_extractor import GooglePlacesExtractor
from apps.enrichment.protocols import (
    ContentModeratorProtocol,
    VenueResolverProtocol,
    VisionProcessorProtocol,
    VisionStorageProtocol,
)
from apps.enrichment.scrapers.website_scraper import scrape_and_synthesize_websites
from apps.enrichment.services.vision_storage import VisionStorageInput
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

    DIP: Accepts service abstractions via constructor injection for testability.
    """

    def __init__(
        self,
        db_pool: asyncpg.Pool,
        config: WorkerConfig,
        *,
        vision_processor: VisionProcessorProtocol | None = None,
        content_moderator: ContentModeratorProtocol | None = None,
        venue_resolver: VenueResolverProtocol | None = None,
        vision_storage: VisionStorageProtocol | None = None,
    ):
        """
        Initialize pre-enrichment processor.

        DIP: Services are injected as abstractions (Protocols). If not provided,
        creates default concrete implementations for backward compatibility.

        @param db_pool: Database connection pool
        @param config: Worker configuration
        @param vision_processor: Optional vision processor (DIP)
        @param content_moderator: Optional content moderator (DIP)
        @param venue_resolver: Optional venue resolver (DIP)
        @param vision_storage: Optional vision storage (DIP)
        """
        super().__init__(db_pool, config)

        self.openrouter_client = OpenRouterClient(
            api_key=config.openrouter_api_key, model=config.multimodal_model
        )

        # DIP: Accept injected services or create defaults
        if vision_processor is not None:
            self.vision_processor: VisionProcessorProtocol = vision_processor
        else:
            from apps.enrichment.services.vision_processor import VisionProcessor

            image_ingestor = ImageIngestor(
                api_key=config.openrouter_api_key, model=config.multimodal_model
            )
            self.vision_processor = VisionProcessor(image_ingestor)

        if content_moderator is not None:
            self.content_moderator: ContentModeratorProtocol = content_moderator
        else:
            from apps.enrichment.services.content_moderator import ContentModerator

            self.content_moderator = ContentModerator()

        if venue_resolver is not None:
            self.venue_resolver: VenueResolverProtocol = venue_resolver
        else:
            from apps.enrichment.services.venue_resolver import VenueResolver

            # Initialize Google Places extractor (optional)
            places_extractor = None
            if config.google_places_api_key:
                try:
                    places_extractor = GooglePlacesExtractor(api_key=config.google_places_api_key)
                except Exception as e:
                    logger.warning(f"Google Places not available: {e}")
            self.venue_resolver = VenueResolver(db_pool, places_extractor)

        if vision_storage is not None:
            self.vision_storage: VisionStorageProtocol = vision_storage
        else:
            from apps.enrichment.services.vision_storage import VisionResultStorage

            self.vision_storage = VisionResultStorage(db_pool)

        logger.info("🚀 Pre-Enrichment Processor initialized")
        logger.info(f"   Vision model: {config.multimodal_model}")
        has_places = (
            hasattr(self.venue_resolver, "places_extractor")
            and self.venue_resolver.places_extractor
        )
        logger.info(f"   Google Places: {'✅' if has_places else '❌'}")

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
        force: bool = False,  # noqa: ARG002 - Reserved for future use
    ) -> PreEnrichmentResult:
        """
        Execute Stage 2 Pre-Enrichment logic.

        @param poster_id: UUID of poster to process
        @param run_id: Unique run identifier
        @param force: Reserved for future use (force re-enrichment)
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

        # Step 3b: Run vision analysis via VisionProcessor service
        logger.info("👁️  Step 3b: Running vision analysis...")
        vision_analysis = await self.vision_processor.analyze(
            image_path=metadata["file_path"],
            context_doc=scraped_content,
            location_hint=metadata.get("location_hint"),
            extra_context=metadata.get("extra_context"),
            existing_event_types=existing_event_types,
            poster_id=poster_id,
            run_id=run_id,
            stage=stage,
        )

        if not vision_analysis.success or not vision_analysis.vision_result:
            return PreEnrichmentResult(
                success=False,
                poster_id=poster_id,
                error=vision_analysis.error or "Vision analysis failed",
            )

        vision_result = vision_analysis.vision_result

        # Step 3c: Check content moderation via ContentModerator service
        logger.info("🛡️  Step 3c: Checking content moderation...")
        moderation_result = self.content_moderator.check(vision_result)

        if not moderation_result.is_safe:
            logger.warning(
                f"❌ Poster rejected: {moderation_result.rejection_reason} - "
                f"{moderation_result.rejection_details}"
            )
            await self._handle_rejected_poster(
                poster_id=poster_id,
                vision_result=vision_result,
                rejection_reason=moderation_result.rejection_reason or "",
                rejection_details=moderation_result.rejection_details or "",
            )
            return PreEnrichmentResult(
                success=False,
                poster_id=poster_id,
                error=f"Poster rejected: {moderation_result.rejection_reason}",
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
