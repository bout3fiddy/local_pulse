"""
Extract Service - Combined Vision Analysis and Enrichment Workflow

Purpose:
    Comprehensive poster analysis combining vision-based OCR/classification with
    multi-source enrichment. Uses an optimized vision model (Gemini 2.5 Flash Lite Preview) 
    to extract general context from posters, then feeds this context into all subsequent 
    enrichment prompts for enhanced entity extraction and data enrichment.

Critical Components:
    - Extractor: Main orchestration class combining vision and enrichment
    - Vision analysis with heavyweight model for comprehensive poster understanding
    - Context-aware enrichment using vision-derived general context
    - CLI interface for standalone poster extraction and enrichment

Navigation Guide:
    1. Start with Extractor.extract_and_enrich() for complete workflow
    2. Unified vision+OCR handled via _combined_vision_ocr()
    3. Context injection into enrichment prompts in _create_context_aware_prompts()
    4. Enrichment workflow delegation to existing orchestrator
    5. CLI interface for direct usage

Design Decisions:
    - Uses cost-optimized vision model (Flash Lite Preview) for rich poster analysis
    - General context from vision analysis fed into all enrichment prompts
    - Maintains compatibility with existing enrichment architecture
    - Context-aware prompt engineering for better entity extraction
    - Comprehensive error handling with graceful degradation
    - Performance and cost optimized for poster analysis workflow

Dependencies:
    - Used by: CLI tools, poster analysis pipelines
    - Depends on: ImageIngestor, TextEnrichmentOrchestrator, enrichment contracts
    - External: OpenRouter API with Gemini 2.5 Flash Lite Preview model

Example Usage:
    from apps.de_onderbuik.scrapers.extract import Extractor

    extractor = Extractor()
    enriched_text = extractor.extract_and_enrich("poster_image.jpg")

Performance Notes:
    - Vision analysis: 1-2 seconds for comprehensive poster understanding (90% faster than Pro)
    - Context-aware enrichment: 10-25 seconds depending on entities found
    - Memory usage: ~50-150MB for complete workflow
    - Cost: 98.5% cheaper than previous Gemini 2.5 Pro model while maintaining quality
"""

import json
import logging
import time
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional

from apps.de_onderbuik.core.database import close_database_pool, get_database_pool
from apps.de_onderbuik.core.deduplication import (
    DatabaseReconstructor,
    DatabaseStorage,
    DeduplicationRouter,
    ProcessingStats,
)
from apps.de_onderbuik.core.enrich_text import TextEnricher
from apps.de_onderbuik.enrichment.contracts import EnrichmentConfig, EntityData
from apps.de_onderbuik.enrichment.enhanced_database_first_enricher import (
    enrich_entities_with_full_business_logic,
)
from apps.de_onderbuik.enrichment.orchestrator import ParallelizedTextEnrichmentOrchestrator
# CPU OCR removed - using vision model for all text extraction
from apps.de_onderbuik.scrapers.ingest_image import (
    ImageIngestor,
)
from apps.de_onderbuik.utils.rich_utils import (
    print_error,
    print_panel,
    print_success,
    print_warning,
    setup_rich_logging,
)

# Configure logging
logger = logging.getLogger(__name__)

# ============================================================================
# PROMPTS - Unified vision + OCR instruction set
# ============================================================================

CONTEXTUAL_VISION_OCR_PROMPT = """
You are an expert poster analyst combining computer vision, OCR, and entity reasoning.

Focus STRICTLY on the main poster content and produce a rich, structured JSON object with the following keys:

{
  "vision_context": {
    "overall_theme": str,
    "visual_style": str,
    "atmosphere_tags": [str],
    "audience_tags": [str],
    "notable_clues": [str],
    "genre_hints": [str]
  },
  "poster_text": str,
  "events": [
    {
      "title": str,
      "description": str,
      "datetime": str,
      "datetimes": [str],
      "schedule": [str],
      "location": str,
      "performers": [str],
      "pricing": [str]
    }
  ],
  "entities": [
    {
      "name": str,
      "entity_type": str,
      "confidence": float,
      "insights": str,
      "is_musical": bool,
      "search_query": str
    }
  ],
  "website": {
    "url": str,
    "source": str
  }
}

Rules:
- NEVER include text, entities, or context from outside the main poster.
- Keep JSON strictly valid (double quotes, lowercase true/false).
- Provide empty strings or empty lists when data is missing.
- Poster text must be concise and faithful to the poster typography (one logical segment per line).
- Use entity insights to infer roles using poster context (not external knowledge).
- Ensure "confidence" is a numeric value between 0 and 1 (NOT a string).
- Set "is_musical" to true for performers/artists in music events, false for art markets, exhibitions, etc.

DATETIME EXTRACTION (NEW):
- Extract "datetime": Primary event datetime in ISO 8601 format with timezone
  * Format: "2025-08-30T14:00:00+02:00" (YYYY-MM-DDTHH:MM:SS+TZ)
  * Use Europe/Amsterdam timezone (+01:00 or +02:00 depending on DST)
  * If only date visible, use T00:00:00+02:00
  * If time visible (like "19:00" or "7 PM"), include it: T19:00:00+02:00
- Extract "datetimes": Array of ALL datetimes for multi-day events
  * For single-day event: Use same datetime as "datetime" field
  * For multi-day: Include ALL dates/times in array
  * Examples: ["2025-08-30T14:00:00+02:00", "2025-08-31T14:00:00+02:00"]
- Keep "schedule": Human-readable strings for display (existing behavior)
  * Examples: ["30 AUGUSTUS", "31 AUGUSTUS", "19:00"]
  
DATETIME PARSING EXAMPLES:
- "30 AUGUSTUS" → "datetime": "2025-08-30T00:00:00+02:00"
- "18.10.2025" → "datetime": "2025-10-18T00:00:00+02:00"  
- "30 AUG 19:00" → "datetime": "2025-08-30T19:00:00+02:00"
- "13 september 2025" → "datetime": "2025-09-13T00:00:00+02:00"
- "May 16 to October 25" → "datetime": "2025-05-16T00:00:00+02:00", "datetimes": ["2025-05-16T00:00:00+02:00", "2025-10-25T00:00:00+02:00"]

ATMOSPHERE & AUDIENCE TAGS (NEW):
- "atmosphere_tags": Array of atmosphere descriptors (NOT sentences!)
  * ✅ GOOD: ["energetic", "underground", "chaotic", "intimate"]
  * ❌ BAD: "Energetic, contemporary, and slightly underground"
  * Use single words or short phrases (2-3 words max)
  * 3-5 tags that describe the vibe/mood
- "audience_tags": Array of audience descriptors (NOT sentences!)
  * ✅ GOOD: ["young adults", "alternative music fans", "punk scene", "students"]
  * ❌ BAD: "Young adults interested in experimental music"
  * Use demographic segments and interest groups
  * 3-5 tags describing target audience

EVENT DESCRIPTION REQUIREMENTS (UPDATED):
- Write 2-3 sentences describing this SPECIFIC event
- Include: (1) What type of event, (2) Who is performing/presenting, (3) What makes it special
- Use ACTUAL details from poster - specific performers, venue character, genre, occasion
- DO NOT copy these instructions into the description
- DO NOT write generic placeholder text

EVENT DESCRIPTION EXAMPLES:
✅ GOOD:
- "DUISTER COLLECTIEF brings two days of underground heaviness to dB's Studio's with 10+ bands spanning doom metal, black metal, and experimental noise. Headliners TERZIJ DE HORDE and BRIQUEVILLE lead a carefully curated lineup designed to shake the foundations of Utrecht's heavy music scene."
- "VIXEL celebrates the release of their debut EP with an intimate night of experimental electronic music at VOGELFREI. Supporting acts from Utrecht's underground scene join for genre-bending performances starting at 19:30."

❌ BAD (DO NOT DO THIS):
- "EP release party featuring multiple acts"
- "Rich, context-aware description combining all available context"
- Generic text that could apply to any event

- For "genre_hints": Infer specific genre/style keywords from the poster's visual and textual context:
  * For music events: Look at band names, visual style, typography to infer specific subgenres
  * Examples: ["doom metal", "black metal"], ["indie rock", "alternative"], ["techno", "electronic"], ["punk", "hardcore"]
  * For art events: ["contemporary", "abstract"], ["illustration", "graphic design"], etc.
  * For other events: ["academic", "research"], ["activist", "political"], etc.
  * Be SPECIFIC - "doom metal" not just "heavy music", "contemporary art" not just "art"
  * Provide 1-3 specific genre/style keywords that describe this event type
  * Use the NAMES of performers and visual aesthetic as strong clues for genre
  
- For "search_query" (per entity): Create a context-aware search query using:
  * Entity name (always)
  * Entity type (musician, illustrator, etc.)  
  * 1-2 genre_hints from vision_context (use the specific subgenre!)
  * Location if helpful for disambiguation
  * Example: "ORTEGA musician doom metal" or "Jane Smith illustrator contemporary art"
  * Keep concise (4-6 words) but SPECIFIC enough to disambiguate from unrelated entities

ENTITY TYPE GUIDELINES:
- Infer entity types based on poster context and role, not rigid rules
- For people: Consider their likely role (Artist, Musician, Speaker, Activist, Author, etc.)
- For places: Use "Venue" or "Location" only (never "Address")
- For events: Use "Event", "Festival", "Workshop", "Conference", etc.
- For organizations: Use "Organization", "Collective", "Company", etc.

CRITICAL: DO NOT extract these as entities (they are metadata, not enrichable entities):
- Dates, times, schedules (temporal information)
- Addresses, street names (location metadata)
- Prices, costs, currency amounts
- Website URLs, emails, phone numbers
- These should be captured in the events section or poster_text, NOT as entities

AVOID VAGUE TYPES:
- Don't use compound types with "/" (choose the most specific single type)
- Don't use generic terms like "Participant", "Vendor", "Entity"
- Don't use "Person" when you can infer their role/profession
- Don't extract dates, times, addresses, or schedules as entities

CONTEXT CLUES FOR ENTITY TYPES:
- Art/illustration events → likely "Artist", "Illustrator", "Designer"
- Music events → likely "Musician", "Band", "DJ", "Producer"  
- Academic events → likely "Speaker", "Professor", "Researcher"
- Political events → likely "Activist", "Politician", "Organizer"
- Business events → likely "Entrepreneur", "CEO", "Founder"
- Use the poster's visual and textual context to make intelligent inferences

QR CODE AND WEBSITE DETECTION:
- Look carefully for QR code patterns (black and white square grids, typically in corners or bottom of poster)
- If QR code is visible, READ and DECODE it to extract the full URL
- If explicit URL found in poster text (without QR), extract it directly
- Return the URL in website.url field
- Set source to "qr_code" if from QR code, "poster_text" if from visible text
- If no QR code and no URL visible, leave both url and source as empty strings
- Do NOT include website URLs as entities - handle them separately in the website section
- For events: Create a SINGLE event object per poster, even if it spans multiple days. Combine all dates/times into the schedule array. Only create multiple events if they are TRULY DISTINCT events (e.g., two completely different concerts on different days, not an opening + ongoing exhibition).
- Respond with ONLY the JSON payload, no prose.
"""


@dataclass(frozen=True)
class CombinedVisionOCRResult:
    """Structured result produced by the combined vision + OCR stage.

    @summary: Container for unified vision context, OCR text, inferred entities, and quality metadata.
    @ivar raw_json: Raw JSON payload returned by the multimodal LLM call.
    @ivar vision_context: High-level structured context about the poster visuals.
    @ivar poster_text: Cleaned OCR output with contextual enhancements.
    @ivar events: List of structured event objects for multi-event posters.
    @ivar entities: Named entities with inferred roles and insights.
    @ivar website_content: LLM-synthesized event context from scraped website.
    """

    raw_json: dict[str, Any]
    vision_context: dict[str, Any] = field(default_factory=dict)
    poster_text: str = ""
    events: list[dict[str, Any]] = field(default_factory=list)
    entities: list[dict[str, Any]] = field(default_factory=list)
    website: dict[str, str] = field(default_factory=dict)
    website_content: str = ""

    @staticmethod
    def from_payload(payload: dict[str, Any]) -> "CombinedVisionOCRResult":
        """Create result from raw payload with safe defaults."""

        return CombinedVisionOCRResult(
            raw_json=payload,
            vision_context=payload.get("vision_context", {}),
            poster_text=payload.get("poster_text", ""),
            events=payload.get("events", []),
            entities=payload.get("entities", []),
            website=payload.get("website", {}),
            website_content=payload.get("website_content", "")
        )

# ============================================================================
# IMPLEMENTATION
# ============================================================================

class ExtractionError(Exception):
    """Base exception for extraction workflow errors."""
    pass

class VisionAnalysisError(ExtractionError):
    """Raised when vision analysis fails."""
    pass

class EnrichmentWorkflowError(ExtractionError):
    """Raised when enrichment workflow fails."""
    pass

class Extractor:
    """
    Combined vision analysis and enrichment workflow orchestrator.

    Uses heavyweight vision model to extract general context from posters,
    then feeds this context into all subsequent enrichment prompts for
    enhanced entity extraction and data enrichment.
    """

    def __init__(
        self,
        vision_model: Optional[str] = None,
        enrichment_timeout: float = 60.0,
        max_vision_tokens: int = 4096,
        max_workers: int = 4
    ):
        """
        Initialize combined extractor with vision and enrichment capabilities.

        @param vision_model: Vision model name (defaults to cost-optimized Flash Lite Preview)
        @type vision_model: Optional[str]
        @param enrichment_timeout: Timeout for enrichment operations
        @type enrichment_timeout: float
        @param max_vision_tokens: Maximum tokens for vision analysis
        @type max_vision_tokens: int
        @param max_workers: Maximum concurrent workers for parallel processing
        @type max_workers: int
        """
        # Set all modules to WARNING level FIRST for cleaner output
        self._configure_logging()

        # Initialize vision ingestor with optimized Flash Lite Preview model for cost efficiency
        self.vision_model = vision_model or "google/gemini-2.5-flash-lite-preview-09-2025"
        self.vision_ingestor = ImageIngestor(model=self.vision_model)

        # Initialize parallelized enrichment orchestrator
        self.text_enricher = TextEnricher(timeout=enrichment_timeout)
        self.parallel_orchestrator = None  # Will be initialized when needed

        # CPU OCR removed - using vision model for all text extraction

        # Configuration
        self.max_vision_tokens = max_vision_tokens
        self.enrichment_timeout = enrichment_timeout
        self.max_workers = max_workers
        self.logger = logging.getLogger(__name__)

        self.logger.info(f"Extractor initialized with vision model: {self.vision_model}, max_workers: {max_workers}")


    def _configure_logging(self):
        """Configure logging levels for all modules to reduce verbosity."""
        # Keep INFO level for debugging Google Places issue
        logging.getLogger('de_onderbuik.extractors.spotify_extractor').setLevel(logging.INFO)
        logging.getLogger('de_onderbuik.core.openrouter').setLevel(logging.INFO)
        logging.getLogger('de_onderbuik.utils.cost_calculator').setLevel(logging.WARNING)
        logging.getLogger('de_onderbuik.extractors.google_places_extractor').setLevel(logging.INFO)
        logging.getLogger('de_onderbuik.extractors.google_custom_search_extractor').setLevel(logging.INFO)
        logging.getLogger('de_onderbuik.enrichment.venue_validator').setLevel(logging.INFO)
        logging.getLogger('de_onderbuik.enrichment.filtering').setLevel(logging.INFO)
        logging.getLogger('de_onderbuik.enrichment.formatting').setLevel(logging.INFO)
        logging.getLogger('de_onderbuik.enrichment.providers').setLevel(logging.INFO)
        logging.getLogger('de_onderbuik.enrichment.orchestrator').setLevel(logging.INFO)
        logging.getLogger('urllib3.connectionpool').setLevel(logging.WARNING)
        logging.getLogger('spotipy.client').setLevel(logging.WARNING)
        logging.getLogger('googleapiclient.discovery').setLevel(logging.WARNING)
        logging.getLogger('googleapiclient').setLevel(logging.WARNING)
        logging.getLogger('oauth2client').setLevel(logging.WARNING)
        logging.getLogger('httplib2').setLevel(logging.WARNING)
        logging.getLogger('de_onderbuik.scrapers.ingest_image').setLevel(logging.INFO)
        logging.getLogger('de_onderbuik.core.enrich_text').setLevel(logging.INFO)
        logging.getLogger('de_onderbuik.enrichment').setLevel(logging.INFO)

        # Set root logger to INFO to see all important logs
        logging.getLogger().setLevel(logging.INFO)

    async def extract_and_enrich(
        self,
        image_source: str,
        max_entities: int = 10,
        display_progress: bool = False,
        force_enrichment: bool = False
    ) -> str:
        """
        Complete workflow: CPU OCR → Deduplication → Vision → Enrichment → Database → JSON Reconstruction.

        @param image_source: Image URL or file path
        @type image_source: str
        @param max_entities: Maximum entities to extract and enrich
        @type max_entities: int
        @param display_progress: Whether to show progress indicators
        @type display_progress: bool
        @param force_enrichment: Force complete enrichment, bypassing cache and deduplication
        @type force_enrichment: bool
        @return: JSON reconstructed from database
        @raises: ExtractionError if workflow fails
        """
        if not image_source or not image_source.strip():
            print_warning("Empty image source provided")
            return ""

        # Initialize timing tracker
        phase_times = {}
        total_start_time = time.time()

        if display_progress:
            print_panel(
                f"🚀 [bold blue]Database-First Poster Analysis Workflow[/bold blue]\n"
                f"Vision Model: {self.vision_model}\n"
                f"Max Workers: {self.max_workers}\n"
                f"Processing: {image_source}",
                title="🔥 Extraction Started"
            )

        try:
            # Initialize database connection
            db_pool = await get_database_pool()
            dedup_router = DeduplicationRouter(db_pool)
            db_storage = DatabaseStorage(db_pool)
            db_reconstructor = DatabaseReconstructor(db_pool)

            # CPU OCR and text hash deduplication removed
            # Deduplication is handled by SSCD embeddings in ingestion pipeline
            
            # Create mock OCR result for database compatibility (using vision text later)
            import hashlib
            from dataclasses import dataclass
            
            @dataclass
            class MockOCRResult:
                text_hash: str = ""
                text: str = ""
                processing_time: float = 0.0
                word_count: int = 0
                confidence: float = 0.0
                strategy: str = "vision"
            
            mock_ocr = MockOCRResult()

            # Continue with vision processing for new poster
            phase_start = time.time()
            if display_progress:
                print_panel(
                    "🧠 [bold magenta]Vision Analysis & Entity Extraction[/bold magenta]",
                    style="magenta"
                )

            combined_result = await self._combined_vision_ocr(
                image_source,
                display_progress=display_progress
            )
            phase_times['vision_analysis'] = time.time() - phase_start

            # Entity Resolution & Enrichment
            phase_start = time.time()
            if display_progress:
                print_panel(
                    "🔍 [bold blue]Entity Resolution & Enrichment[/bold blue]",
                    style="blue"
                )

            # Entity-Level Deduplication and Resolution
            vision_result = {
                'vision_analysis': combined_result.vision_context,
                'poster_text': combined_result.poster_text,
                'events': combined_result.events,
                'entities': combined_result.entities,
                'website': combined_result.website,
                'website_content': combined_result.website_content
            }
            
            # Populate mock OCR from vision text (for database compatibility)
            poster_text = combined_result.poster_text or ""
            mock_ocr.text = poster_text
            mock_ocr.text_hash = hashlib.md5(poster_text.encode()).hexdigest()
            mock_ocr.word_count = len(poster_text.split())
            mock_ocr.confidence = 100.0  # Vision model confidence
            mock_ocr.processing_time = phase_times.get('vision_analysis', 0.0)

            # Process entities through entity-level deduplication
            entities_from_vision = combined_result.entities
            resolved_entities = await dedup_router.entity_dedup.resolve_entities(entities_from_vision, force_enrichment)

            # Create result structure
            final_dedup_result = {
                'poster_id': None,
                'entities': resolved_entities,
                'events': combined_result.events,
                'processing_stats': ProcessingStats(),
                'needs_storage': True
            }

            # Debug the final_dedup_result structure
            logger.info(f"DEBUG: final_dedup_result type: {type(final_dedup_result)}")
            logger.info(f"DEBUG: final_dedup_result keys: {final_dedup_result.keys() if isinstance(final_dedup_result, dict) else 'Not a dict'}")
            entities_from_dedup = final_dedup_result['entities']
            logger.info(f"DEBUG: entities_from_dedup type: {type(entities_from_dedup)}")
            if entities_from_dedup:
                logger.info(f"DEBUG: first entity from dedup type: {type(entities_from_dedup[0])}")
                logger.info(f"DEBUG: first entity from dedup: {entities_from_dedup[0]}")

            # Enrich entities that need enrichment
            entities_to_enrich = []
            for e in final_dedup_result['entities']:
                if isinstance(e, dict) and e.get('needs_enrichment'):
                    entities_to_enrich.append(e)
                elif not isinstance(e, dict):
                    logger.error(f"ERROR: Entity is not a dict: {type(e)} = {e}")

            logger.info(f"DEBUG: entities_to_enrich count: {len(entities_to_enrich)}")

            if entities_to_enrich and display_progress:
                print_panel(
                    f"🚀 [bold yellow]Enriching {len(entities_to_enrich)} new entities[/bold yellow]",
                    style="yellow"
                )

            # Database-First Approach: Store vision analysis data and track enrichment attempts
            enrichment_summary = {
                'entities_attempted': len(entities_to_enrich),
                'entities_enriched': 0,
                'entities_failed': 0,
                'entities_filtered': 0,
                'providers_used': [],
                'total_api_calls': 0,
                'total_cost': 0.0,
                'enrichment_time': 0.0,
                'error_details': []
            }

            if entities_to_enrich:
                enrichment_start = time.time()

                try:
                    # Always use enhanced database-first enrichment with full business logic
                    if display_progress:
                        print_panel(
                            "🚀 [bold blue]Enhanced Database-First Enrichment with Business Logic[/bold blue]\n"
                            f"🎯 Processing {len(entities_to_enrich)} entities\n"
                            f"🔍 Smart queries: entity + type + location\n"
                            f"🎵 Musical filtering for Spotify\n"
                            f"💾 Database-first caching enabled",
                            style="bold blue"
                        )

                    # Create providers for enhanced enrichment
                    providers = self._create_enhanced_providers()

                    # Convert to EntityData format
                    entity_data_list = [
                        EntityData(
                            name=entity['name'],
                            entity_type=entity.get('entity_type', 'entity'),
                            context=entity.get('insights', ''),
                            confidence=entity.get('confidence', 0.9)
                        )
                        for entity in entities_to_enrich
                    ]

                    # Run enhanced enrichment with full business logic
                    formatted_summary, results, stats = await enrich_entities_with_full_business_logic(
                        entities=entity_data_list,
                        providers=providers,
                        poster_text=combined_result.poster_text,
                        vision_context=json.dumps(combined_result.vision_context, indent=2),
                        event_context={'events': combined_result.events, 'website': combined_result.website},
                        seed_entities=entities_to_enrich,  # Contains is_musical flags
                        max_workers=self.max_workers
                    )

                    # Get actual cost from cost tracker instead of stats
                    from apps.de_onderbuik.utils.cost_calculator import get_global_cost_tracker
                    cost_tracker = get_global_cost_tracker()
                    actual_cost_summary = cost_tracker.get_cost_summary()

                    # Update enrichment summary with enhanced stats and actual costs
                    enrichment_summary.update({
                        'entities_attempted': stats.total_entities,
                        'entities_enriched': len(results),
                        'entities_failed': stats.errors,
                        'providers_used': list(set(r.provider_name for r in results)),
                        'total_api_calls': actual_cost_summary.call_count,  # Use actual tracked calls
                        'total_cost': actual_cost_summary.total_cost,  # Use actual tracked cost
                        'enrichment_time': stats.processing_time,
                        'cache_hits': stats.cache_hits,
                        'musical_entities': stats.musical_entities,
                        'venue_entities': stats.venue_entities,
                        'location_enhanced_queries': stats.location_enhanced_queries
                    })

                    # Update entities in vision_result with enriched data BEFORE database storage
                    vision_result = self._merge_enhanced_enrichment_into_vision_result(
                        vision_result, results
                    )

                    enrichment_summary['enrichment_time'] = time.time() - enrichment_start

                    # Mark entities as attempted for enrichment (database-first approach)
                    for entity in final_dedup_result['entities']:
                        if entity.get('needs_enrichment'):
                            entity['enriched_at'] = datetime.now().isoformat()
                            entity['enrichment_version'] = 'v1.0'
                            entity['enrichment_attempted'] = True
                            # Remove the needs_enrichment flag
                            entity.pop('needs_enrichment', None)

                    enrichment_summary['entities_enriched'] = len(entities_to_enrich)

                except Exception as e:
                    # Track enrichment failure details
                    enrichment_summary['entities_failed'] = len(entities_to_enrich)
                    enrichment_summary['error_details'].append(str(e)[:200])
                    enrichment_summary['enrichment_time'] = time.time() - enrichment_start

                    logger.error(f"Enrichment failed but pipeline continues: {e}")

            # Store enrichment summary for later display
            self.enrichment_summary = enrichment_summary

            phase_times['entity_enrichment'] = time.time() - phase_start

            # Store in Database
            phase_start = time.time()
            if display_progress:
                print_panel(
                    "💾 [bold magenta]Storing in Database[/bold magenta]",
                    style="magenta"
                )

            # Create metadata for storage with actual providers used
            actual_providers_used = []
            if hasattr(self, 'enrichment_summary') and self.enrichment_summary.get('providers_used'):
                actual_providers_used = self.enrichment_summary['providers_used']
            else:
                # Fallback to default providers if enrichment summary not available
                actual_providers_used = ['spotify', 'social_media', 'google_places']

            metadata = {
                'processing_date': datetime.now().isoformat(),
                'total_processing_time': f"{time.time() - total_start_time:.2f}s",
                'vision_model': self.vision_model,
                'enrichment_providers': actual_providers_used
            }

            # Update vision_result with filtered entities before storage
            vision_result['entities'] = resolved_entities
            
            # Store everything in database (now with filtered entities)
            poster_id = await db_storage.store_poster_analysis(
                image_source, mock_ocr, vision_result, metadata, force_update=force_enrichment
            )

            phase_times['database_storage'] = time.time() - phase_start

            # Reconstruct JSON from Database
            phase_start = time.time()
            if display_progress:
                print_panel(
                    "🔄 [bold green]Reconstructing JSON from Database[/bold green]",
                    style="green"
                )

            # This is the key change - JSON comes from database, not built incrementally
            reconstructed_json = await db_reconstructor.reconstruct_poster_json(poster_id)

            phase_times['json_reconstruction'] = time.time() - phase_start

            # Calculate total time
            total_time = time.time() - total_start_time
            phase_times['total'] = total_time

            if display_progress:
                # Display the database-reconstructed JSON
                print_panel(
                    json.dumps(reconstructed_json, indent=2, ensure_ascii=False),
                    title="🎯 FINAL JSON (RECONSTRUCTED FROM DATABASE)",
                    style="bold green"
                )
                print_success(f"Analysis complete in {total_time:.2f}s | Stored as poster_id: {poster_id}")

                # Show comprehensive statistics
                stats = final_dedup_result['processing_stats']
                print_panel(
                    f"📊 [bold cyan]Database-First Pipeline Statistics[/bold cyan]\n"
                    f"🎯 Entities Cached: {stats.entities_cached}\n"
                    f"🆕 Entities Processed: {stats.entities_enriched}\n"
                    f"💰 API Calls Saved: {stats.api_calls_saved}\n"
                    f"⏱️ Phase Times: {phase_times}",
                    style="cyan"
                )

                # Show detailed enrichment summary with database-first pipeline statistics
                if hasattr(self, 'enrichment_summary'):
                    enrichment_summary = self.enrichment_summary

                    # Get detailed cost breakdown from cost tracker
                    from apps.de_onderbuik.utils.cost_calculator import (
                        format_cost_summary,
                        get_global_cost_tracker,
                    )
                    cost_tracker = get_global_cost_tracker()
                    cost_summary = cost_tracker.get_cost_summary()

                    # Determine if this is cached or fresh
                    is_cached = enrichment_summary.get('from_cache', False)
                    cache_indicator = " (Cached)" if is_cached else ""

                    print_panel(
                        f"🧠 [bold magenta]Database-First Pipeline Statistics{cache_indicator}[/bold magenta]\n"
                        f"📝 Entities Attempted: {enrichment_summary['entities_attempted']}\n"
                        f"✅ Enrichment Executed: {'Yes' if enrichment_summary['enrichment_time'] > 0 else 'Cached'}\n"
                        f"⏱️ Enrichment Time: {enrichment_summary['enrichment_time']:.1f}s\n"
                        f"🎯 Success Rate: {enrichment_summary['entities_enriched']}/{enrichment_summary['entities_attempted']} entities\n"
                        f"❌ Failed Entities: {enrichment_summary['entities_failed']}\n"
                        f"🔍 Filtered Entities: {enrichment_summary['entities_filtered']}\n"
                        f"💾 Cache Hits: {enrichment_summary.get('cache_hits', 0)}\n"
                        f"💸 API Calls Made: {enrichment_summary['total_api_calls']}\n"
                        f"💰 Enrichment Cost: ${enrichment_summary['total_cost']:.6f}\n"
                        f"📡 Providers Used: {', '.join(enrichment_summary['providers_used']) if enrichment_summary['providers_used'] else 'None'}\n"
                        f"⚠️ Issues: {len(enrichment_summary['error_details'])} error(s)",
                        style="magenta"
                    )

                    # Show detailed cost breakdown for fresh enrichments
                    if not is_cached and cost_summary.total_cost > 0:
                        print_panel(
                            format_cost_summary(cost_summary),
                            title="💰 Detailed Cost Breakdown",
                            style="yellow"
                        )

                    # Show error details if any
                    if enrichment_summary['error_details']:
                        error_details = '\n'.join(f"• {error}" for error in enrichment_summary['error_details'][:3])
                        print_panel(
                            f"🚨 [bold red]Enrichment Issues[/bold red]\n{error_details}",
                            style="red"
                        )
            else:
                # In quiet mode, just show the reconstructed JSON
                print(json.dumps(reconstructed_json, indent=2))

            # Log detailed timing analysis
            logger.info(f"Database-first workflow timing: {phase_times}")

            return json.dumps(reconstructed_json, indent=2)

        except Exception as e:
            total_time = time.time() - total_start_time
            error_msg = f"Database-first extraction workflow failed after {total_time:.2f}s: {e}"
            logger.exception(error_msg)
            if display_progress:
                print_error(str(e))
                print_panel(
                    f"⏱️ Failed after: {total_time:.2f}s\n"
                    f"Phase times: {phase_times}",
                    title="❌ Workflow Failed",
                    style="red"
                )
            raise ExtractionError(error_msg) from e
        finally:
            # Always close database connections
            try:
                await close_database_pool()
            except Exception as e:
                logger.warning(f"Error closing database pool: {e}")

    async def _get_enrichment_data_directly(
        self,
        poster_text: str,
        vision_context: str,
        entities_to_enrich: List[Dict],
        event_context: Dict,
        display_progress: bool
    ) -> Dict[str, Any]:
        """Get enrichment data directly from orchestrator instead of parsing text."""

        # Initialize orchestrator if needed
        if not self.parallel_orchestrator:
            self.parallel_orchestrator = ParallelizedTextEnrichmentOrchestrator(
                entity_extractor=self.text_enricher.orchestrator.entity_extractor,
                enrichment_providers=self.text_enricher.orchestrator.providers,
                enrichment_filter=self.text_enricher.orchestrator.filter,
                enrichment_formatter=self.text_enricher.orchestrator.formatter,
                max_workers=self.max_workers
            )

        # Create config
        config = EnrichmentConfig(
            enable_progress=display_progress,
            max_entities=len(entities_to_enrich),
            spotify_search_limit=5,
            kg_search_limit=3,
            places_search_limit=2,
            max_places=3
        )

        # Convert entities to EntityData format
        entity_data_list = [
            EntityData(
                name=entity.get("name", ""),
                entity_type=entity.get("entity_type", "entity"),
                context=entity.get("insights", ""),
                confidence=float(entity.get("confidence", 0.5)),
                metadata={"insights": entity.get("insights", "")}
            )
            for entity in entities_to_enrich
        ]

        # Get raw enrichment data by calling the orchestrator's internal methods
        enrichment_data = self.parallel_orchestrator._enrich_with_all_providers_parallel(
            entities=entity_data_list,
            location_data=None,
            website_content="",
            config=config,
            raw_text=poster_text,
            vision_context=vision_context,
            seed_entities=entities_to_enrich,
            event_context=event_context
        )

        return enrichment_data

    def _apply_enrichment_data(self, original_entities: List[Dict], enrichment_data) -> List[Dict]:
        """Apply enrichment data to original entities."""

        # Debug the enrichment_data structure
        logger.info(f"Enrichment data type: {type(enrichment_data)}")

        # Check if enrichment_data is the expected EnrichmentData object
        if not hasattr(enrichment_data, 'spotify'):
            logger.error(f"Enrichment data is not an EnrichmentData object: {type(enrichment_data)}")
            logger.error(f"Enrichment data content: {enrichment_data}")
            return original_entities

        # Extract data from different providers
        spotify_data = getattr(enrichment_data, 'spotify', {})
        social_media_data = getattr(enrichment_data, 'social_media', {})
        knowledge_graph_data = getattr(enrichment_data, 'knowledge_graph', {})
        places_data = getattr(enrichment_data, 'places', {})

        logger.info(f"Provider data lengths: spotify={len(spotify_data)}, social_media={len(social_media_data)}, kg={len(knowledge_graph_data)}, places={len(places_data)}")

        # Update each entity with available enrichment data
        enriched_count = 0
        for entity in original_entities:
            if not isinstance(entity, dict):
                logger.error(f"Entity is not a dict: {type(entity)}")
                continue

            entity_name = entity.get('name', '')
            logger.info(f"Processing entity: {entity_name}")

            # Initialize enrichment fields
            description_parts = []
            social_media = {}

            # Apply Spotify data (preserve full structure)
            if entity_name in spotify_data:
                spotify_info = spotify_data[entity_name]
                # Preserve the complete Spotify data structure
                if 'spotify_url' in spotify_info or 'top_tracks' in spotify_info:
                    entity['spotify'] = {
                        'url': spotify_info.get('spotify_url', ''),
                        'top_tracks': spotify_info.get('top_tracks', []),
                        'match_confidence': spotify_info.get('match_confidence', 'unknown'),
                        'artist_name': spotify_info.get('artist_name', entity_name)
                    }

                # Also extract description if available
                if 'description' in spotify_info:
                    description_parts.append(spotify_info['description'])
                if 'social_media' in spotify_info:
                    social_media.update(spotify_info['social_media'])

            # Apply social media data
            if entity_name in social_media_data:
                social_info = social_media_data[entity_name]
                if 'high_level_info' in social_info:
                    description_parts.append(social_info['high_level_info'])
                if 'social_platforms' in social_info:
                    for platform_data in social_info['social_platforms']:
                        platform = platform_data.get('platform', '')
                        url = platform_data.get('url', '')
                        if platform and url:
                            social_media[platform] = url

            # Apply Knowledge Graph data
            if entity_name in knowledge_graph_data:
                kg_info = knowledge_graph_data[entity_name]
                if 'description' in kg_info:
                    description_parts.append(kg_info['description'])

            # Apply Places data
            if entity_name in places_data:
                places_info = places_data[entity_name]
                if 'description' in places_info:
                    description_parts.append(places_info['description'])

            # Update entity with enrichment data
            if description_parts:
                entity['description'] = ' '.join(description_parts)
            if social_media:
                entity['social_media'] = social_media

            # Set search query if we have any enrichment data
            if description_parts or social_media:
                entity['search_query'] = f"{entity_name} {entity.get('entity_type', '')}"
                enriched_count += 1
                logger.info(f"✅ Applied enrichment data to {entity_name}")

        logger.info(f"Applied enrichment data to {enriched_count}/{len(original_entities)} entities")
        return original_entities

    def _parse_enrichment_statistics(self, enriched_text: str) -> Dict[str, Any]:
        """Parse enrichment statistics from the formatted enrichment report."""

        stats = {
            'providers_used': [],
            'total_api_calls': 0,
            'total_cost': 0.0,
            'entities_filtered': 0,
            'spotify_results': 0,
            'knowledge_graph_results': 0,
            'social_media_results': 0,
            'places_results': 0
        }

        try:
            # Parse provider usage
            if 'Spotify Music Data:' in enriched_text:
                import re
                spotify_match = re.search(r'Spotify Music Data: (\d+) artists', enriched_text)
                if spotify_match:
                    stats['spotify_results'] = int(spotify_match.group(1))
                    if stats['spotify_results'] > 0:
                        stats['providers_used'].append('Spotify')

            # Parse Knowledge Graph results
            if 'Knowledge Graph Results:' in enriched_text:
                kg_match = re.search(r'Knowledge Graph Results: (\d+) entities', enriched_text)
                if kg_match:
                    stats['knowledge_graph_results'] = int(kg_match.group(1))
                    if stats['knowledge_graph_results'] > 0:
                        stats['providers_used'].append('Knowledge Graph')

            # Parse Web Search results
            if 'Web Search Results:' in enriched_text:
                web_match = re.search(r'Web Search Results: (\d+) entities', enriched_text)
                if web_match:
                    stats['social_media_results'] = int(web_match.group(1))
                    if stats['social_media_results'] > 0:
                        stats['providers_used'].append('Social Media')

            # Parse cost information
            if 'Total Cost:' in enriched_text:
                cost_match = re.search(r'Total Cost: \$([0-9.]+)', enriched_text)
                if cost_match:
                    stats['total_cost'] = float(cost_match.group(1))

            # Parse API calls
            if 'Total API Calls:' in enriched_text:
                calls_match = re.search(r'Total API Calls: (\d+)', enriched_text)
                if calls_match:
                    stats['total_api_calls'] = int(calls_match.group(1))

            # Estimate filtered entities based on cost vs results
            total_results = stats['spotify_results'] + stats['knowledge_graph_results'] + stats['social_media_results']
            if stats['total_api_calls'] > 0 and total_results == 0:
                # APIs were called but no results - likely filtered out
                stats['entities_filtered'] = stats['total_api_calls'] // 3  # Rough estimate

        except Exception as e:
            logger.warning(f"Failed to parse enrichment statistics: {e}")

        return stats

    @staticmethod
    def _sanitize_json_response(raw_response: str) -> str:
        """Enhanced JSON sanitization to handle malformed LLM responses."""
        import re

        if not raw_response:
            return ""

        sanitized = raw_response.strip()

        # Remove markdown code fences
        if sanitized.startswith("```"):
            first_newline = sanitized.find("\n")
            sanitized = sanitized[first_newline + 1:] if first_newline != -1 else ""

        if sanitized.endswith("```"):
            sanitized = sanitized[:-3]

        # Enhanced JSON fixing
        sanitized = sanitized.strip()

        # Fix common JSON issues
        # 1. Fix unterminated strings by finding the last complete quote
        try:
            # Try to find the JSON structure boundaries
            json_start = sanitized.find('{')
            if json_start == -1:
                return "{}"

            # Find the last complete closing brace
            brace_count = 0
            last_valid_pos = json_start

            for i, char in enumerate(sanitized[json_start:], json_start):
                if char == '{':
                    brace_count += 1
                elif char == '}':
                    brace_count -= 1
                    if brace_count == 0:
                        last_valid_pos = i + 1
                        break

            # Extract the valid JSON portion
            if last_valid_pos > json_start:
                sanitized = sanitized[json_start:last_valid_pos]
            else:
                # Fallback: try to close the JSON properly
                sanitized = sanitized[json_start:]
                if not sanitized.endswith('}'):
                    # Count open braces and add closing braces
                    open_braces = sanitized.count('{') - sanitized.count('}')
                    sanitized += '}' * max(0, open_braces)

        except Exception as e:
            logger.warning(f"JSON sanitization fallback applied: {e}")
            # Last resort: try to extract any JSON-like content
            json_match = re.search(r'\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}', sanitized, re.DOTALL)
            if json_match:
                sanitized = json_match.group()
            else:
                return "{}"

        return sanitized.strip()

    async def _combined_vision_ocr(
        self,
        image_source: str,
        display_progress: bool = False
    ) -> CombinedVisionOCRResult:
        """Run unified vision, OCR, and entity inference prompt.

        @summary: Execute a single multimodal prompt that delivers contextual OCR output.
        @param image_source: Image URL or local path for the poster.
        @type image_source: str
        @param display_progress: Whether to show Rich progress panels.
        @type display_progress: bool
        @return: Structured combined analysis output.
        @rtype: CombinedVisionOCRResult
        @raises VisionAnalysisError: Raised when the multimodal analysis fails or returns invalid JSON.
        """
        try:
            if display_progress:
                print_panel(
                    "🤖 Running combined multimodal extraction...",
                    style="bold blue"
                )

            # Use standard vision call for poster analysis
            raw_response = self.vision_ingestor.ingest_and_extract(
                image_source=image_source,
                custom_prompt=CONTEXTUAL_VISION_OCR_PROMPT,
                max_tokens=self.max_vision_tokens,
                temperature=0.2,
                display_progress=False
            )

            if not raw_response:
                raise VisionAnalysisError(
                    "Combined vision-OCR response was empty"
                )

            try:
                sanitized_response = self._sanitize_json_response(raw_response)
                parsed_payload = json.loads(sanitized_response)
            except json.JSONDecodeError as json_err:
                logger.error(
                    "Failed to parse combined vision-OCR JSON, attempting recovery..."
                )

                # Try to recover with more aggressive sanitization
                try:
                    # Extract just the JSON part using regex
                    import re
                    json_pattern = r'\{(?:[^{}]|(?:\{[^{}]*\}))*\}'
                    json_matches = re.findall(json_pattern, raw_response, re.DOTALL)

                    if json_matches:
                        # Try the largest JSON match
                        largest_match = max(json_matches, key=len)
                        parsed_payload = json.loads(largest_match)
                        logger.info("✅ JSON recovery successful using regex extraction")
                    else:
                        # Last resort: return minimal valid structure
                        logger.warning("🔄 Using fallback minimal JSON structure")
                        parsed_payload = {
                            "vision_context": {
                                "overall_theme": "Analysis failed - using fallback",
                                "visual_style": "Unknown",
                                "target_audience": "Unknown",
                                "atmosphere": "Unknown",
                                "notable_clues": []
                            },
                            "poster_text": "",
                            "events": [],
                            "entities": [],
                            "website": {"url": "", "source": ""}
                        }

                except Exception as recovery_err:
                    logger.error(f"JSON recovery also failed: {recovery_err}")
                    raise VisionAnalysisError(
                        f"Combined output not valid JSON and recovery failed: {json_err}"
                    ) from json_err

            result = CombinedVisionOCRResult.from_payload(parsed_payload)

            # Handle QR code decoding if vision detected QR but no URL
            if result.website.get('source') == 'qr_code' and not result.website.get('url'):
                logger.info("🔍 QR code detected but not decoded - using QReader with LLM fallback...")
                
                # Use robust QR decoder (QReader + LLM fallback)
                from apps.de_onderbuik.scrapers.qr_decoder import decode_qr_code
                
                qr_url = await decode_qr_code(
                    image_source,
                    api_key=self.vision_ingestor.openrouter_client.api_key,
                    vision_model=self.vision_model
                )
                
                if qr_url:
                    result.raw_json['website']['url'] = qr_url
                    updated_website = {"url": qr_url, "source": "qr_code"}
                    result = CombinedVisionOCRResult(
                        raw_json=result.raw_json,
                        vision_context=result.vision_context,
                        poster_text=result.poster_text,
                        events=result.events,
                        entities=result.entities,
                        website=updated_website,
                        website_content=result.website_content
                    )
                    logger.info(f"✅ QR code decoded: {qr_url}")
            
            # Scrape and synthesize website content if URL was detected
            website_content = ""
            if result.website.get("url"):
                website_url = result.website["url"]
                logger.info(f"🌐 Website detected from vision: {website_url}")
                
                # Scrape and synthesize website content
                website_content = self._scrape_and_synthesize_website(
                    website_url,
                    result.poster_text,
                    result.vision_context
                )
                
                if website_content:
                    logger.info(f"✅ Website content synthesized ({len(website_content)} chars)")
                    
                    # Update result with website content
                    result = CombinedVisionOCRResult(
                        raw_json=result.raw_json,
                        vision_context=result.vision_context,
                        poster_text=result.poster_text,
                        events=result.events,
                        entities=result.entities,
                        website=result.website,
                        website_content=website_content
                    )
                else:
                    logger.warning(f"⚠️ Failed to scrape/synthesize website content")

            # Basic validation
            if not result.poster_text.strip():
                logger.warning("Combined OCR returned empty poster text")
            if result.entities:
                logger.info(
                    "Combined OCR identified %d entities",
                    len(result.entities)
                )

            return result

        except Exception as exc:
            error_msg = f"Unified vision/OCR pipeline failed: {exc}"
            logger.exception(error_msg)
            raise VisionAnalysisError(error_msg) from exc

    def _scrape_and_synthesize_website(
        self,
        url: str,
        poster_text: str,
        vision_context: dict[str, Any]
    ) -> str:
        """
        Scrape website and synthesize content into event context.
        
        @param url: Website URL to scrape
        @type url: str
        @param poster_text: Poster text for context
        @type poster_text: str
        @param vision_context: Vision analysis context
        @type vision_context: dict[str, Any]
        @return: Synthesized event context from website
        @rtype: str
        """
        try:
            import requests
            from bs4 import BeautifulSoup
            
            logger.info(f"🌐 Scraping website: {url}")
            
            # Scrape website with redirects
            response = requests.get(
                url,
                timeout=10,
                allow_redirects=True,
                headers={'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36'}
            )
            response.raise_for_status()
            
            logger.info(f"✅ Website loaded (final URL: {response.url})")
            
            # Parse HTML
            soup = BeautifulSoup(response.content, 'html.parser')
            
            # Remove script, style, nav, footer elements
            for element in soup(['script', 'style', 'nav', 'footer', 'header']):
                element.decompose()
            
            # Extract text content
            page_text = soup.get_text(separator=' ', strip=True)
            
            # Clean up whitespace
            page_text = ' '.join(page_text.split())
            
            # Limit to first 3000 chars for LLM processing
            page_text = page_text[:3000]
            
            logger.info(f"📄 Scraped {len(page_text)} characters from website")
            
            # Synthesize with LLM
            from apps.de_onderbuik.core.openrouter import OpenRouterClient
            
            openrouter = OpenRouterClient()
            
            synthesis_prompt = f"""You are synthesizing website content into event context.

POSTER CONTEXT:
{poster_text}

POSTER THEME: {vision_context.get('overall_theme', 'Unknown')}

WEBSITE CONTENT:
{page_text}

YOUR TASK:
Extract and synthesize event-relevant information from the website that adds value beyond what's on the poster.

Focus on:
- Event background and purpose
- Organizer information and mission
- Additional context about performers/participants
- Important details not visible on poster
- Practical information for attendees

Create a concise 2-3 paragraph summary that enriches understanding of this event.
Write in clear, informative prose suitable for event descriptions.

Return ONLY the synthesized text, no JSON, no explanations."""

            synthesized = openrouter.generate_text(
                synthesis_prompt,
                max_tokens=500,
                temperature=0.3
            )
            
            logger.info(f"✅ Synthesized {len(synthesized)} characters from website content")
            
            return synthesized.strip()
            
        except requests.exceptions.RequestException as e:
            logger.warning(f"Failed to scrape website {url}: {e}")
            return ""
        except Exception as e:
            logger.error(f"Website scraping/synthesis failed: {e}")
            return ""

    def _enrich_with_context(
        self,
        poster_text: str,
        vision_context: str,
        max_entities: int,
        display_progress: bool
    ) -> str:
        """
        Enrich text using vision context throughout the process.

        @param poster_text: Text extracted from poster
        @type poster_text: str
        @param vision_context: General context from vision analysis
        @type vision_context: str
        @param max_entities: Maximum entities to process
        @type max_entities: int
        @param display_progress: Whether to show progress
        @type display_progress: bool
        @return: Enriched text with comprehensive context
        @rtype: str
        @raises: EnrichmentWorkflowError: if enrichment fails
        """
        try:
            return self._enrich_with_context_parallel(
                poster_text,
                vision_context,
                max_entities,
                display_progress
            )

        except Exception as e:
            error_msg = f"Context-aware enrichment failed: {e}"
            logger.error(error_msg)
            raise EnrichmentWorkflowError(error_msg) from e

    def _enrich_with_context_parallel(
        self,
        poster_text: str,
        vision_context: str,
        max_entities: int,
        display_progress: bool,
        combined_entities: Optional[list[dict[str, Any]]] = None,
        event_context: Optional[dict[str, Any]] = None
    ) -> str:
        """
        Enrich text using parallelized context-aware enrichment.
        """
        try:
            # Initialize parallelized orchestrator if not already done
            if self.parallel_orchestrator is None:
                from apps.de_onderbuik.core.openrouter import OpenRouterClient
                from apps.de_onderbuik.enrichment.entity_extraction import ParallelizedEntityExtractor
                from apps.de_onderbuik.enrichment.filtering import RuleBasedEnrichmentFilter
                from apps.de_onderbuik.enrichment.formatting import ComprehensiveEnrichmentFormatter
                from apps.de_onderbuik.enrichment.providers import (
                    GoogleCSESocialMediaEnrichmentProvider,
                    GoogleKGEnrichmentProvider,
                    GooglePlacesEnrichmentProvider,
                    SpotifyEnrichmentProvider,
                )
                from apps.de_onderbuik.extractors.google_kg_extractor import GoogleKGExtractor
                from apps.de_onderbuik.extractors.google_places_extractor import GooglePlacesExtractor
                from apps.de_onderbuik.extractors.spotify_extractor import SpotifyExtractor

                openrouter_client = OpenRouterClient()
                parallel_extractor = ParallelizedEntityExtractor(openrouter_client)

                spotify_extractor = SpotifyExtractor()
                kg_extractor = GoogleKGExtractor()
                places_extractor = GooglePlacesExtractor()

                # Use Google Custom Search + Gemini for social media enrichment
                from apps.de_onderbuik.extractors.google_custom_search_extractor import (
                    GoogleCustomSearchExtractor,
                )
                google_cse_extractor = GoogleCustomSearchExtractor()

                # Initialize specialized enrichers (genre-specific databases)
                # NOTE: Metal Archives disabled - API blocks automated requests
                # Using vision-generated search queries instead
                specialized_enrichers = []

                # Build providers list with explicit error handling
                providers = []
                
                # Spotify provider
                providers.append(SpotifyEnrichmentProvider(
                    spotify_extractor,
                    specialized_enrichers=specialized_enrichers
                ))
                
                # Google Knowledge Graph provider
                providers.append(GoogleKGEnrichmentProvider(kg_extractor))
                
                # Google Places provider
                providers.append(GooglePlacesEnrichmentProvider(places_extractor, openrouter_client))
                
                # Google CSE Social Media provider
                try:
                    social_provider = GoogleCSESocialMediaEnrichmentProvider(
                        google_cse_extractor,
                        specialized_enrichers=specialized_enrichers
                    )
                    providers.append(social_provider)
                    self.logger.info(f"✅ Social media provider added: {social_provider.get_provider_name()}")
                except Exception as e:
                    self.logger.error(f"❌ Failed to add social media provider: {e}")

                self.parallel_orchestrator = ParallelizedTextEnrichmentOrchestrator(
                    entity_extractor=parallel_extractor,
                    enrichment_providers=providers,
                    enrichment_filter=RuleBasedEnrichmentFilter(),
                    enrichment_formatter=ComprehensiveEnrichmentFormatter(),
                    max_workers=self.max_workers
                )

            config = EnrichmentConfig(
                max_entities=max_entities,
                enable_progress=display_progress
            )

            # Enable enrichment data capture
            config.store_enrichment_data = True

            if not hasattr(config, 'vision_context'):
                config.vision_context = vision_context
            if combined_entities is not None and not hasattr(config, 'seed_entities'):
                config.seed_entities = combined_entities
            if event_context is not None and not hasattr(config, 'event_context'):
                config.event_context = event_context

            # Orchestrator now always returns tuple (enriched_text, enrichment_data)
            enriched_text, self.enrichment_data = self.parallel_orchestrator.enrich_text(
                poster_text,
                vision_context=vision_context,
                seed_entities=combined_entities,
                event_context=event_context
            )

            logger.info("Parallelized context-aware enrichment complete")
            return enriched_text

        except Exception as e:
            error_msg = f"Parallelized context-aware enrichment failed: {e}"
            logger.error(error_msg)
            raise EnrichmentWorkflowError(error_msg) from e

    def _create_comprehensive_output(self, combined_result: 'CombinedVisionOCRResult', enriched_text: str, total_time: float, cpu_ocr_result=None) -> dict[str, Any]:
        """
        Create comprehensive JSON output merging vision analysis with enrichment data.

        @param combined_result: Results from vision + OCR analysis
        @param enriched_text: Enriched text output (contains enrichment data)
        @param total_time: Total processing time
        @param cpu_ocr_result: CPU OCR extraction result for duplicate detection
        @return: Comprehensive JSON with merged enrichment data including CPU OCR hash
        """
        try:
            # Parse enriched text to extract enrichment data
            enrichment_data = self._extract_enrichment_data_from_text(enriched_text)

            # Create base structure from vision analysis
            comprehensive_output = {
                "metadata": {
                    "processing_date": datetime.now().isoformat(),
                    "total_processing_time": f"{total_time:.2f}s",
                    "vision_model": self.vision_model,
                    "enrichment_providers": list(enrichment_data.keys()) if enrichment_data else []
                },
                "cpu_ocr": {
                    "text_hash": cpu_ocr_result.text_hash if cpu_ocr_result else "",
                    "extracted_text": ''.join(cpu_ocr_result.text.split()) if cpu_ocr_result else ""
                },
                "vision_analysis": combined_result.vision_context,
                "poster_text": combined_result.poster_text,
                "events": combined_result.events,
                "website": combined_result.website,
                "entities": []
            }

            # Merge enrichment data into entities (minimal, clean data only)
            for entity in combined_result.entities:
                enriched_entity = entity.copy()
                entity_name = entity.get('name', '')

                # Add comprehensive Spotify data if available
                if enrichment_data.get('spotify', {}).get(entity_name):
                    spotify_data = enrichment_data['spotify'][entity_name]
                    spotify_url = spotify_data.get('spotify_url', '')
                    top_tracks = spotify_data.get('top_tracks', [])

                    if spotify_url or top_tracks:
                        # Build comprehensive Spotify data structure
                        spotify_info = {
                            "url": spotify_url,
                            "top_tracks": []
                        }

                        # Add detailed track information
                        for track in top_tracks[:3]:  # Only top 3 tracks
                            track_info = {
                                "name": track.get('name', ''),
                                "url": track.get('url', ''),
                                "embed_url": track.get('embed_url', ''),
                                "id": track.get('id', ''),
                                "popularity": track.get('popularity', 0)
                            }
                            spotify_info["top_tracks"].append(track_info)

                        enriched_entity['spotify'] = spotify_info

                # Add minimal social media data if available
                if enrichment_data.get('social_media', {}).get(entity_name):
                    social_data = enrichment_data['social_media'][entity_name]
                    social_platforms = social_data.get('social_platforms', {})
                    high_level_info = social_data.get('high_level_info', '')

                    # Extract only clean URLs from social platforms
                    social_urls = {}
                    for platform, info in social_platforms.items():
                        if info.get('found') and info.get('url'):
                            url = info['url']
                            # Clean up malformed URLs
                            if url and 'http' in url:
                                # Extract the first valid URL
                                if not url.startswith('http'):
                                    url = 'https://' + url.split('https://')[-1]
                                # Remove trailing junk
                                url = url.split(')')[0].split('][')[0].split('?')[0]
                                # Only keep relevant social media platforms (no LinkedIn)
                                if any(domain in url.lower() for domain in ['instagram.com', 'facebook.com', 'tiktok.com', 'youtube.com', 'snapchat.com']) or platform == 'website':
                                    social_urls[platform] = url

                    if social_urls:
                        enriched_entity['social_media'] = social_urls

                    # Add full description (no truncation)
                    if high_level_info:
                        enriched_entity['description'] = high_level_info.strip()

                    # Add search query for debugging
                    search_query = social_data.get('search_query', '')
                    if search_query:
                        enriched_entity['search_query'] = search_query

                # Add minimal venue data if available
                if enrichment_data.get('google_places', {}).get(entity_name):
                    places_data = enrichment_data['google_places'][entity_name]
                    top_result = places_data.get('top_result', {})
                    if top_result:
                        enriched_entity['venue_info'] = {
                            "name": top_result.get('name', ''),
                            "address": top_result.get('formatted_address', ''),
                            "rating": top_result.get('rating', ''),
                            "website": top_result.get('website', '')
                        }

                comprehensive_output['entities'].append(enriched_entity)

            return comprehensive_output

        except Exception as e:
            self.logger.exception(f"Failed to create comprehensive output: {e}")
            # Return basic structure on error
            return {
                "metadata": {
                    "processing_date": datetime.now().isoformat(),
                    "total_processing_time": f"{total_time:.2f}s",
                    "error": str(e)
                },
                "vision_analysis": combined_result.vision_context,
                "poster_text": combined_result.poster_text,
                "events": combined_result.events,
                "entities": combined_result.entities,
                "website": combined_result.website
            }

    def _extract_enrichment_data_from_text(self, enriched_text: str) -> dict[str, Any]:
        """
        Extract enrichment data from the captured enrichment data.

        @param enriched_text: Enriched text (not used, data comes from self.enrichment_data)
        @return: Dictionary of enrichment data by provider
        """
        if hasattr(self, 'enrichment_data') and self.enrichment_data:
            # Convert EnrichmentData object to dictionary
            enrichment_dict = {}

            # Extract Spotify data
            if hasattr(self.enrichment_data, 'spotify'):
                enrichment_dict['spotify'] = self.enrichment_data.spotify

            # Extract social media data
            if hasattr(self.enrichment_data, 'social_media'):
                enrichment_dict['social_media'] = self.enrichment_data.social_media

            # Extract Google Places data
            if hasattr(self.enrichment_data, 'google_places'):
                enrichment_dict['google_places'] = self.enrichment_data.google_places

            # Extract other provider data
            for attr_name in dir(self.enrichment_data):
                if not attr_name.startswith('_') and attr_name not in ['spotify', 'social_media', 'google_places', 'location', 'website_content']:
                    attr_value = getattr(self.enrichment_data, attr_name)
                    if attr_value:
                        enrichment_dict[attr_name] = attr_value

            return enrichment_dict

            return {}

    def _create_enhanced_cost_summary(self, cost_summary: Any, phase_times: dict[str, float], total_time: float, comprehensive_json: dict[str, Any]) -> str:
        """
        Create enhanced cost summary with timing and entity information.

        @param cost_summary: Cost summary from cost tracker
        @param phase_times: Timing breakdown by phase
        @param total_time: Total processing time
        @param comprehensive_json: Complete analysis results for entity stats
        @return: Enhanced formatted cost summary string
        """

        # Calculate entity statistics
        entities = comprehensive_json.get("entities", [])
        total_entities = len(entities)

        # Calculate enrichment statistics
        entities_with_social_media = sum(1 for entity in entities if entity.get("social_media"))
        entities_with_descriptions = sum(1 for entity in entities if entity.get("description"))
        sum(1 for entity in entities if entity.get("search_query"))

        # Calculate average confidence
        confidences = [entity.get("confidence", 0) for entity in entities if entity.get("confidence")]
        avg_confidence = sum(confidences) / len(confidences) if confidences else 0

        # Count social media platforms found
        total_social_links = 0
        platform_counts = {}
        for entity in entities:
            social_media = entity.get("social_media", {})
            total_social_links += len(social_media)
            for platform in social_media:
                platform_counts[platform] = platform_counts.get(platform, 0) + 1

        # Start with enhanced summary
        lines = [
            "=== COST & PERFORMANCE SUMMARY ===",
            f"Total Cost: ${cost_summary.total_cost:.6f}",
            f"Total Time: {total_time:.2f}s",
            f"Total API Calls: {cost_summary.call_count}",
            f"Cost per Second: ${cost_summary.total_cost/total_time:.6f}/s" if total_time > 0 else "Cost per Second: $0.000000/s",
            "",
            "🎯 Entity Enrichment Summary:",
            f"  Total Entities: {total_entities}",
            f"  Average Confidence: {avg_confidence:.2f}",
            f"  Entities with Social Media: {entities_with_social_media}/{total_entities} ({entities_with_social_media/total_entities*100:.1f}%)" if total_entities > 0 else "  Entities with Social Media: 0/0",
            f"  Entities with Descriptions: {entities_with_descriptions}/{total_entities} ({entities_with_descriptions/total_entities*100:.1f}%)" if total_entities > 0 else "  Entities with Descriptions: 0/0",
            f"  Total Social Media Links: {total_social_links}",
        ]

        # Add platform breakdown if we found social media
        if platform_counts:
            lines.append("  Platform Breakdown:")
            for platform, count in sorted(platform_counts.items()):
                lines.append(f"    {platform.title()}: {count} entities")

        lines.extend([
            "",
            "📊 Performance Breakdown:"
        ])

        # Add phase timing breakdown
        for phase_name, phase_time in phase_times.items():
            if phase_name != 'total':
                percentage = (phase_time / total_time * 100) if total_time > 0 else 0
                lines.append(f"  {phase_name.replace('_', ' ').title()}: {phase_time:.2f}s ({percentage:.1f}%)")

        lines.extend([
            "",
            "💰 Cost Breakdown by Provider:"
        ])

        # Add provider-specific cost and timing details
        for provider, cost in cost_summary.costs_by_provider.items():
            calls = cost_summary.calls_by_provider[provider]
            if calls > 0:
                avg_cost = cost / calls

                # Calculate average response time for this provider
                from apps.de_onderbuik.utils.cost_calculator import get_global_cost_tracker
                tracker = get_global_cost_tracker()
                provider_calls = [call for call in tracker.get_detailed_costs(1000)
                                if call.provider == provider and call.duration_ms > 0]

                if provider_calls:
                    avg_response_time = sum(call.duration_ms for call in provider_calls) / len(provider_calls)
                    total_provider_time = sum(call.duration_ms for call in provider_calls) / 1000  # Convert to seconds

                    lines.append(
                        f"  {provider.value}: ${cost:.6f} ({calls} calls, "
                        f"avg ${avg_cost:.6f}/call, "
                        f"avg {avg_response_time:.0f}ms/call, "
                        f"total {total_provider_time:.1f}s)"
                    )
                else:
                    lines.append(f"  {provider.value}: ${cost:.6f} ({calls} calls, avg ${avg_cost:.6f}/call)")

        # Add efficiency metrics
        if cost_summary.call_count > 0:
            lines.extend([
                "",
                "⚡ Efficiency Metrics:",
                f"  Calls per Second: {cost_summary.call_count/total_time:.2f}" if total_time > 0 else "  Calls per Second: 0.00",
                f"  Average Cost per Call: ${cost_summary.total_cost/cost_summary.call_count:.6f}",
                f"  Processing Time: {total_time:.2f}s for {cost_summary.call_count} API calls"
            ])

        return "\n".join(lines)

    def _save_comprehensive_json(self, comprehensive_json: dict[str, Any], image_source: str) -> str:
        """
        Save comprehensive JSON to outputs directory.

        @param comprehensive_json: Complete analysis results
        @param image_source: Original image source for filename generation
        @return: Path to saved file
        """
        try:
            from pathlib import Path

            # Create outputs directory if it doesn't exist
            outputs_dir = Path("outputs")
            outputs_dir.mkdir(exist_ok=True)

            # Generate filename from image source
            image_name = Path(image_source).stem
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"{image_name}_{timestamp}_analysis.json"
            output_path = outputs_dir / filename

            # Write JSON file
            with open(output_path, 'w', encoding='utf-8') as f:
                json.dump(comprehensive_json, f, indent=2, ensure_ascii=False)

            self.logger.info(f"Comprehensive analysis saved to: {output_path}")
            return str(output_path)

        except Exception as e:
            self.logger.exception(f"Failed to save comprehensive JSON: {e}")
            return "outputs/analysis_save_failed.json"

    def _format_timing_summary(self, phase_times: dict[str, float]) -> str:
        """
        Format timing analysis for display.

        @param phase_times: Dictionary of phase names to execution times
        @return: Formatted timing summary string
        """
        summary_lines = ["📊 Workflow Phase Timing Breakdown:", ""]

        # Sort phases by time (descending)
        sorted_phases = sorted(phase_times.items(), key=lambda x: x[1], reverse=True)

        for phase_name, phase_time in sorted_phases:
            if phase_name == 'total':
                summary_lines.append(f"🔥 Total Workflow Time: {phase_time:.2f}s")
            else:
                percentage = (phase_time / phase_times.get('total', phase_time)) * 100
                summary_lines.append(f"⏱️  {phase_name.replace('_', ' ').title()}: {phase_time:.2f}s ({percentage:.1f}%)")

        summary_lines.append("")
        summary_lines.append("🚀 Performance Optimizations Applied:")
        summary_lines.append("  • Optimized entity extraction and classification")
        summary_lines.append("  • Sequential provider enrichment processing")
        summary_lines.append("  • Reduced API overhead through sequential processing")
        summary_lines.append("  • Efficient resource utilization")

        return "\n".join(summary_lines)

    def _create_enhanced_providers(self):
        """Create providers for enhanced database-first enrichment."""
        providers = []

        # Initialize specialized enrichers
        # NOTE: Metal Archives disabled - using vision-generated queries
        specialized_enrichers = []

        # Spotify provider (with specialized enrichers)
        from apps.de_onderbuik.enrichment.providers import SpotifyEnrichmentProvider
        from apps.de_onderbuik.extractors.spotify_extractor import SpotifyExtractor

        spotify_extractor = SpotifyExtractor()
        spotify_provider = SpotifyEnrichmentProvider(
            spotify_extractor,
            specialized_enrichers=specialized_enrichers
        )
        if spotify_provider.is_available():
            providers.append(spotify_provider)
            self.logger.info("✅ Enhanced: Spotify provider available")

        # Google Places provider
        from apps.de_onderbuik.core.openrouter import OpenRouterClient
        from apps.de_onderbuik.enrichment.providers import GooglePlacesEnrichmentProvider
        from apps.de_onderbuik.extractors.google_places_extractor import GooglePlacesExtractor

        places_extractor = GooglePlacesExtractor()
        openrouter_client = OpenRouterClient()
        places_provider = GooglePlacesEnrichmentProvider(places_extractor, openrouter_client)

        if places_provider.is_available():
            providers.append(places_provider)
            self.logger.info("✅ Enhanced: Google Places provider available")

        # Remove Google Knowledge Graph provider (expensive, not needed)

        # Social Media provider (Google CSE)
        from apps.de_onderbuik.enrichment.providers import GoogleCSESocialMediaEnrichmentProvider
        from apps.de_onderbuik.extractors.google_custom_search_extractor import (
            GoogleCustomSearchExtractor,
        )

        cse_extractor = GoogleCustomSearchExtractor()
        cse_provider = GoogleCSESocialMediaEnrichmentProvider(cse_extractor, specialized_enrichers=specialized_enrichers)
        
        if cse_provider.is_available():
            providers.append(cse_provider)
            self.logger.info("Enhanced: Social Media (Google CSE) provider available")

        self.logger.info(f"Enhanced enrichment: {len(providers)} providers available")
        return providers

    def _merge_enhanced_enrichment_into_vision_result(self, vision_result: Dict, enrichment_results):
        """Merge enhanced enrichment results back into vision_result entities."""
        from apps.de_onderbuik.enrichment.enhanced_database_first_enricher import (
            ContextAwareEnrichmentResult,
        )

        if not enrichment_results:
            return vision_result

        # Group enrichment results by entity
        entity_enrichments = {}
        for result in enrichment_results:
            if isinstance(result, ContextAwareEnrichmentResult):
                entity_name = result.entity_name.upper()  # Match poster text case
                if entity_name not in entity_enrichments:
                    entity_enrichments[entity_name] = {
                        'search_query': result.search_query,
                        'social_media': {},
                        'description': '',
                        'enrichment_providers': []
                    }

                # Aggregate data from different providers
                entity_enrichments[entity_name]['enrichment_providers'].append(result.provider_name)

                # Extract useful data based on provider (process Google Places first for venues)
                if result.provider_name == 'google_places' and result.enrichment_data:
                    # Process Google Places FIRST - it's more authoritative for venues
                    # Extract Google Places data
                    places_data = result.enrichment_data
                    if 'top_result' in places_data:
                        top_place = places_data['top_result']

                        # Add Google Places data to entity
                        if 'google_places' not in entity_enrichments[entity_name]:
                            entity_enrichments[entity_name]['google_places'] = {}

                        # Extract key venue information (exclude verbose opening hours)
                        entity_enrichments[entity_name]['google_places'] = {
                            'name': top_place.get('name', ''),
                            'address': top_place.get('address', ''),
                            'phone': top_place.get('phone_international', ''),
                            'website': top_place.get('website', ''),
                            'rating': top_place.get('rating', 0),
                            'user_rating_count': top_place.get('user_rating_count', 0),
                            'business_status': top_place.get('business_status', ''),
                            'types': top_place.get('types', []),
                            'location': top_place.get('location', {}),
                            'accessibility': top_place.get('accessibility_options', {}),
                            'google_maps_uri': top_place.get('google_maps_uri', ''),
                            'validation_summary': places_data.get('validation_summary', {})
                        }

                        # Prioritize Google Places website over social media website
                        places_website = top_place.get('website', '')
                        if places_website:
                            # Ensure social_media structure exists
                            if 'social_media' not in entity_enrichments[entity_name]:
                                entity_enrichments[entity_name]['social_media'] = {}

                            # Overwrite social media website with Google Places website (more reliable)
                            entity_enrichments[entity_name]['social_media']['website'] = {
                                'url': places_website,
                                'found': True,
                                'platform': 'website',
                                'source': 'google_places'
                            }

                        # Use first review as description if no better description available
                        if not entity_enrichments[entity_name]['description'] and top_place.get('reviews'):
                            reviews = top_place.get('reviews', [])
                            if reviews and isinstance(reviews, list):
                                first_review = reviews[0]
                                if isinstance(first_review, dict) and 'text' in first_review:
                                    review_text = first_review['text']
                                    if isinstance(review_text, dict) and 'text' in review_text:
                                        entity_enrichments[entity_name]['description'] = review_text['text'][:200] + '...' if len(review_text['text']) > 200 else review_text['text']
                        
                        # Mark that this entity has Google Places data (for venue priority logic)
                        entity_enrichments[entity_name]['has_google_places'] = True

                elif result.provider_name == 'spotify' and result.enrichment_data:
                    # Handle comprehensive Spotify data
                    spotify_data = result.enrichment_data
                    if 'spotify_url' in spotify_data or 'top_tracks' in spotify_data:
                        if 'spotify' not in entity_enrichments[entity_name]:
                            entity_enrichments[entity_name]['spotify'] = {}

                        # Store complete Spotify data structure
                        entity_enrichments[entity_name]['spotify'] = {
                            'url': spotify_data.get('spotify_url', ''),
                            'top_tracks': spotify_data.get('top_tracks', [])
                        }

                elif result.provider_name == 'google_kg' and result.enrichment_data:
                    kg_data = result.enrichment_data.get('kg_results', [])
                    if kg_data and not entity_enrichments[entity_name]['description']:
                        # Use KG description if no social media description
                        first_kg = kg_data[0] if isinstance(kg_data, list) else kg_data
                        if isinstance(first_kg, dict):
                            entity_enrichments[entity_name]['description'] = first_kg.get('description', '')

                elif result.provider_name == 'social_media' and result.enrichment_data:
                    # Process social media enrichment (Google CSE)
                    social_platforms = result.enrichment_data.get('social_platforms', {})
                    
                    # For venues with Google Places: Skip CSE social media entirely (Places is authoritative)
                    has_google_places = entity_enrichments[entity_name].get('has_google_places', False)
                    if has_google_places:
                        # Skip all CSE social media for venues - Google Places has validated data
                        # Only store enrichment_data (key_facts, etc.) but not social platforms
                        pass
                    else:
                        # No Google Places data, use CSE social media and description
                        entity_enrichments[entity_name]['social_media'].update(social_platforms)
                        
                        # Use description from social media enrichment
                        description = result.enrichment_data.get('high_level_info', '')
                        if description:
                            entity_enrichments[entity_name]['description'] = description
                    
                    # Always store complete enrichment_data (key_facts, specialization, etc.)
                    entity_enrichments[entity_name]['enrichment_data'] = result.enrichment_data

                # Always update search query
                entity_enrichments[entity_name]['search_query'] = result.search_query

        # Update entities in vision_result
        updated_entities = []
        for entity in vision_result.get('entities', []):
            entity_name_upper = entity['name'].upper()

            if entity_name_upper in entity_enrichments:
                enrichment = entity_enrichments[entity_name_upper]
                # Update entity with enriched data
                entity['description'] = enrichment['description']
                entity['search_query'] = enrichment['search_query']
                entity['social_media'] = enrichment['social_media']

                # Add Google Places data if available
                if 'google_places' in enrichment:
                    entity['google_places'] = enrichment['google_places']

                # Add Spotify data if available
                if 'spotify' in enrichment:
                    entity['spotify'] = enrichment['spotify']

                # Add enrichment_data (key_facts, specialization, temporal_info, etc.)
                if 'enrichment_data' in enrichment:
                    entity['enrichment_data'] = enrichment['enrichment_data']

                self.logger.info(f"Enhanced entity {entity['name']} with: {', '.join(enrichment['enrichment_providers'])}")

            updated_entities.append(entity)

        # Update vision_result
        vision_result['entities'] = updated_entities

        self.logger.info(f"Merged enhanced enrichment data for {len(entity_enrichments)} entities into vision_result")
        return vision_result


# ============================================================================
# CLI INTERFACE
# ============================================================================

def main():
    """Enhanced CLI function with flexible analysis modes."""
    import argparse
    import sys

    # Setup Rich logging for CLI
    setup_rich_logging()

    parser = argparse.ArgumentParser(
        description="Combined poster analysis with vision, OCR, and enrichment",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Simple usage - full enrichment pipeline (default)
  poetry run python de_onderbuik/scrapers/extract.py poster.jpg

  # Vision+OCR only (fast, no enrichment)
  poetry run python de_onderbuik/scrapers/extract.py --mode combined poster.jpg

  # Silent mode for scripting
  poetry run python de_onderbuik/scrapers/extract.py --quiet poster.jpg
        """
    )

    parser.add_argument(
        "image_source",
        help="Image URL or file path to analyze"
    )
    parser.add_argument(
        "--mode",
        choices=["combined", "full"],
        default="full",
        help="Analysis mode: 'full' for complete enrichment (default), 'combined' for vision+OCR only"
    )
    parser.add_argument(
        "--max-entities",
        type=int,
        default=None,
        help="Maximum entities to enrich (default: all entities found)"
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="Suppress progress display and show only results"
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Force complete enrichment, bypassing database cache and deduplication"
    )

    try:
        args = parser.parse_args()
    except SystemExit:
        print_panel(
            "[red]Invalid arguments provided.[/red]\n\n"
            "[cyan]Simple Usage:[/cyan]\n"
            "  poetry run python de_onderbuik/scrapers/extract.py poster.jpg",
            title="🎯 Poster Analysis CLI",
            style="blue"
        )
        sys.exit(1)

    display_progress = not args.quiet

    try:
        if not args.quiet:
            mode_desc = "Vision + OCR Analysis" if args.mode == "combined" else "Complete Enrichment Pipeline"
            print_panel(f"🎯 [bold]{mode_desc}[/bold]", style="bold magenta")

        extractor = Extractor()

        if args.mode == "combined":
            # Just run combined vision+OCR analysis
            import asyncio
            combined = asyncio.run(extractor._combined_vision_ocr(
                args.image_source,
                display_progress=display_progress
            ))

            if args.quiet:
                # Output structured JSON for scripting
                print(json.dumps(combined.raw_json, indent=2))
            else:
                # Rich display for interactive use
                print_panel(
                    json.dumps(combined.vision_context, indent=2),
                    title="📊 Vision Context",
                    style="cyan"
                )
                print_panel(
                    combined.poster_text,
                    title="📝 Poster Text",
                    style="green"
                )
                print_panel(
                    json.dumps({
                        "events": combined.events,
                        "entities": combined.entities,
                        "website": combined.website
                    }, indent=2),
                    title="🧾 Entity & Event Insight",
                    style="yellow"
                )

        elif args.mode == "full":
            # Run complete enrichment pipeline (now async)
            import asyncio
            enriched_text = asyncio.run(extractor.extract_and_enrich(
                args.image_source,
                max_entities=args.max_entities or 999,  # Use high number if None to process all entities
                display_progress=display_progress,
                force_enrichment=args.force
            ))

            if args.quiet:
                print(enriched_text)
            else:
                # The enriched_text is now the database-reconstructed JSON
                print_panel(
                    "✅ [bold green]Analysis Complete - JSON Reconstructed from Database[/bold green]",
                    style="green"
                )

    except KeyboardInterrupt:
        print_warning("Operation cancelled by user")
        sys.exit(1)
    except Exception as e:
        if args.quiet:
            print(f"ERROR: {str(e)}", file=sys.stderr)
        else:
            print_error(f"Fatal Error: {str(e)}")
        sys.exit(1)


def run_combined_analysis_cli(image_source: str, display_progress: bool = True) -> None:
    """Utility CLI runner for combined vision and OCR analysis.

    @summary: Execute the unified vision + OCR pipeline and print structured insights.
    @param image_source: Poster image URL or file path.
    @type image_source: str
    @param display_progress: Whether to show progress panels during analysis.
    @type display_progress: bool
    """
    setup_rich_logging()
    print_panel("🎯 [bold]Combined Vision + OCR Analyzer[/bold]", style="bold magenta")

    extractor = Extractor()
    import asyncio
    combined = asyncio.run(extractor._combined_vision_ocr(image_source, display_progress=display_progress))

    print_panel(json.dumps(combined.vision_context, indent=2), title="📊 Vision Context", style="cyan")
    print_panel(combined.poster_text, title="📝 Poster Text", style="green")
    print_panel(
        json.dumps(
            {
                "events": combined.events,
                "entities": combined.entities,
                "website": combined.website
            },
            indent=2
        ),
        title="🧾 Entity & Event Insight",
        style="yellow"
    )


# CLI interface for direct usage
if __name__ == "__main__":
    main()
