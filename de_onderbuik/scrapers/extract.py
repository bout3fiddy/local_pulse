"""
Extract Service - Combined Vision Analysis and Enrichment Workflow

Purpose:
    Comprehensive poster analysis combining vision-based OCR/classification with
    multi-source enrichment. Uses a heavyweight vision model (Gemini 2.5 Pro) to
    extract general context from posters, then feeds this context into all subsequent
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
    - Uses heavyweight vision model (Gemini 2.5 Pro) for rich poster analysis
    - General context from vision analysis fed into all enrichment prompts
    - Maintains compatibility with existing enrichment architecture
    - Context-aware prompt engineering for better entity extraction
    - Comprehensive error handling with graceful degradation
    - Performance optimized for poster analysis workflow

Dependencies:
    - Used by: CLI tools, poster analysis pipelines
    - Depends on: ImageIngestor, TextEnrichmentOrchestrator, enrichment contracts
    - External: OpenRouter API with Gemini 2.5 Pro model

Example Usage:
    from de_onderbuik.scrapers.extract import Extractor

    extractor = Extractor()
    enriched_text = extractor.extract_and_enrich("poster_image.jpg")

Performance Notes:
    - Vision analysis: 5-15 seconds for comprehensive poster understanding
    - Context-aware enrichment: 10-25 seconds depending on entities found
    - Memory usage: ~50-150MB for complete workflow
    - Cost: Higher than text-only due to heavyweight vision model
"""

import logging
import time
import json
from dataclasses import dataclass, field
from typing import Optional, Dict, Any, List
from datetime import datetime

from de_onderbuik.scrapers.ingest_image import (
    ImageIngestor, ImageIngestionError, ImageLoadError, ImageProcessingError
)
from de_onderbuik.core.enrich_text import TextEnricher, TextEnrichmentError
from de_onderbuik.enrichment.orchestrator import ParallelizedTextEnrichmentOrchestrator
from de_onderbuik.enrichment.contracts import EnrichmentConfig
from de_onderbuik.utils.rich_utils import (
    setup_rich_logging, print_panel, print_success, print_error, print_warning
)
from de_onderbuik.utils.cost_calculator import get_global_cost_tracker, format_cost_summary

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
    "target_audience": str,
    "atmosphere": str,
    "notable_clues": [str]
  },
  "poster_text": str,
  "events": [
    {
      "title": str,
      "description": str,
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
      "is_musical": bool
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
- Ensure "confidence" is a numeric value between 0 and 1.
- Set "is_musical" to true for performers/artists in music events, false for art markets, exhibitions, etc.
- For website: if explicit URL found in poster text, use it; if QR code present but no URL, set source to "qr_code" and url to empty string for later extraction; if neither, set both to empty string.
- Do NOT include website URLs as entities - handle them separately in the website section.
- For events: create separate event objects for different time slots, dates, or distinct events on the same poster.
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
    """

    raw_json: Dict[str, Any]
    vision_context: Dict[str, Any] = field(default_factory=dict)
    poster_text: str = ""
    events: List[Dict[str, Any]] = field(default_factory=list)
    entities: List[Dict[str, Any]] = field(default_factory=list)
    website: Dict[str, str] = field(default_factory=dict)

    @staticmethod
    def from_payload(payload: Dict[str, Any]) -> "CombinedVisionOCRResult":
        """Create result from raw payload with safe defaults."""

        return CombinedVisionOCRResult(
            raw_json=payload,
            vision_context=payload.get("vision_context", {}),
            poster_text=payload.get("poster_text", ""),
            events=payload.get("events", []),
            entities=payload.get("entities", []),
            website=payload.get("website", {}),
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

        @param vision_model: Vision model name (defaults to heavy model for context)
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
        
        # Initialize vision ingestor with heavy model for comprehensive analysis
        self.vision_model = vision_model or "google/gemini-2.5-pro"
        self.vision_ingestor = ImageIngestor(model=self.vision_model)

        # Initialize parallelized enrichment orchestrator
        self.text_enricher = TextEnricher(timeout=enrichment_timeout)
        self.parallel_orchestrator = None  # Will be initialized when needed

        # Configuration
        self.max_vision_tokens = max_vision_tokens
        self.enrichment_timeout = enrichment_timeout
        self.max_workers = max_workers
        self.logger = logging.getLogger(__name__)

        self.logger.info(f"Extractor initialized with vision model: {self.vision_model}, max_workers: {max_workers}")

    def _configure_logging(self):
        """Configure logging levels for all modules to reduce verbosity."""
        logging.getLogger('de_onderbuik.extractors.spotify_extractor').setLevel(logging.WARNING)
        logging.getLogger('de_onderbuik.extractors.tavily_extractor').setLevel(logging.WARNING)
        logging.getLogger('de_onderbuik.core.openrouter').setLevel(logging.WARNING)
        logging.getLogger('de_onderbuik.utils.cost_calculator').setLevel(logging.WARNING)
        logging.getLogger('de_onderbuik.extractors.google_places_extractor').setLevel(logging.WARNING)
        logging.getLogger('de_onderbuik.extractors.google_kg_extractor').setLevel(logging.WARNING)
        logging.getLogger('de_onderbuik.extractors.google_custom_search_extractor').setLevel(logging.WARNING)
        logging.getLogger('de_onderbuik.enrichment.venue_validator').setLevel(logging.WARNING)
        logging.getLogger('de_onderbuik.enrichment.filtering').setLevel(logging.WARNING)
        logging.getLogger('de_onderbuik.enrichment.formatting').setLevel(logging.WARNING)
        logging.getLogger('de_onderbuik.enrichment.providers').setLevel(logging.WARNING)
        logging.getLogger('de_onderbuik.enrichment.orchestrator').setLevel(logging.WARNING)
        logging.getLogger('urllib3.connectionpool').setLevel(logging.WARNING)
        logging.getLogger('spotipy.client').setLevel(logging.WARNING)
        logging.getLogger('googleapiclient.discovery').setLevel(logging.WARNING)
        logging.getLogger('googleapiclient').setLevel(logging.WARNING)
        logging.getLogger('oauth2client').setLevel(logging.WARNING)
        logging.getLogger('httplib2').setLevel(logging.WARNING)
        logging.getLogger('de_onderbuik.scrapers.ingest_image').setLevel(logging.WARNING)
        logging.getLogger('de_onderbuik.core.enrich_text').setLevel(logging.WARNING)
        logging.getLogger('de_onderbuik.enrichment').setLevel(logging.WARNING)
        
        # Set root logger to WARNING to catch all other modules
        logging.getLogger().setLevel(logging.WARNING)

    def extract_and_enrich(
        self,
        image_source: str,
        max_entities: int = 10,
        display_progress: bool = False
    ) -> str:
        """
        Complete workflow: vision analysis → context-aware enrichment with optimized processing.

        @param image_source: Image URL or file path
        @type image_source: str
        @param max_entities: Maximum entities to extract and enrich
        @type max_entities: int
        @param display_progress: Whether to show progress indicators
        @type display_progress: bool
        @return: Enriched text with comprehensive event context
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
                f"🚀 [bold blue]Complete Optimized Poster Analysis Workflow[/bold blue]\n"
                f"Vision Model: {self.vision_model}\n"
                f"Max Workers: {self.max_workers}\n"
                f"Processing: {image_source}",
                title="🔥 Extraction Started"
            )

        try:
            # Combined Phase: Vision context + contextual OCR + entity inference
            phase_start = time.time()
            if display_progress:
                print_panel(
                    "🧠 [bold magenta]Unified Vision, OCR, and Entity Extraction[/bold magenta]",
                    style="magenta"
                )

            combined_result = self._combined_vision_ocr(
                image_source,
                display_progress=display_progress
            )
            phase_times['combined_vision_ocr'] = time.time() - phase_start


            poster_text = combined_result.poster_text
            vision_context = json.dumps(combined_result.vision_context, indent=2)

            if not poster_text or not poster_text.strip():
                print_warning("No text extracted from poster")
                return (
                    "Vision & Entity Insight:\n"
                    f"{json.dumps(combined_result.vision_context, indent=2)}\n\n"
                    f"Entities:\n{json.dumps(combined_result.entities, indent=2)}\n\n"
                    f"⏱️ Total Time: {time.time() - total_start_time:.2f}s"
                )

            # Phase 2: Optimized context-aware enrichment
            phase_start = time.time()

            # Create proper event context structure for enrichment
            event_context = {
                'events': combined_result.events,
                'website': combined_result.website
            }
            
            enriched_text = self._enrich_with_context_parallel(
                poster_text,
                vision_context,
                max_entities,
                display_progress,
                combined_entities=combined_result.entities,
                event_context=event_context
            )
            phase_times['optimized_enrichment'] = time.time() - phase_start

            # Calculate total time
            total_time = time.time() - total_start_time
            phase_times['total'] = total_time

            # Create comprehensive JSON output and save to file
            comprehensive_json = self._create_comprehensive_output(combined_result, enriched_text, total_time)
            
            # Save to outputs directory
            output_file = self._save_comprehensive_json(comprehensive_json, image_source)
            
            if display_progress:
                # Display comprehensive JSON in progress mode
                print_panel(
                    json.dumps(comprehensive_json, indent=2, ensure_ascii=False),
                    title="🎯 COMPREHENSIVE ANALYSIS RESULT",
                    style="bold green"
                )
                print_success(f"Analysis complete in {total_time:.2f}s | Saved to: {output_file}")
                
                # Get cost summary for display at the very end
                cost_tracker = get_global_cost_tracker()
                cost_summary = cost_tracker.get_cost_summary()
                
                # Create enhanced cost summary with timing and entity information
                enhanced_cost_summary = self._create_enhanced_cost_summary(cost_summary, phase_times, total_time, comprehensive_json)
                
                # Display consolidated cost summary at the very end
                print_panel(
                    enhanced_cost_summary,
                    title="💰 Complete Cost & Performance Breakdown",
                    style="yellow"
                )
            else:
                # In quiet mode, just show the file location and basic cost info
                print(f"Analysis complete in {total_time:.2f}s")
                print(f"Results saved to: {output_file}")
                
                # Show simple cost summary in quiet mode
                cost_tracker = get_global_cost_tracker()
                cost_summary = cost_tracker.get_cost_summary()
                print(f"Total cost: ${cost_summary.total_cost:.6f}")

            # Log detailed timing analysis
            logger.info(f"Workflow timing breakdown: {phase_times}")

            return json.dumps(comprehensive_json, indent=2)

        except Exception as e:
            total_time = time.time() - total_start_time
            error_msg = f"Optimized extraction workflow failed after {total_time:.2f}s: {e}"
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

    def analyze_poster(
        self,
        image_source: str,
        max_entities: int = 10,
        display_progress: bool = False
    ) -> Dict[str, Any]:
        """Run combined vision+OCR and enrichment, returning structured data.

        @summary: Convenience wrapper delivering both raw combined analysis and enrichment output.
        @param image_source: Image URL or local path to analyse.
        @type image_source: str
        @param max_entities: Maximum number of entities to enrich.
        @type max_entities: int
        @param display_progress: Whether to emit Rich progress panels.
        @type display_progress: bool
        @return: Dictionary containing combined JSON, poster text, and enriched narrative.
        @rtype: Dict[str, Any]
        """
        combined = self._combined_vision_ocr(
            image_source,
            display_progress=display_progress
        )

        vision_context_payload = combined.vision_context if isinstance(combined.vision_context, dict) else {"raw": combined.vision_context}
        vision_context = json.dumps(vision_context_payload, indent=2)
        enriched_text = self._enrich_with_context_parallel(
            combined.poster_text,
            vision_context,
            max_entities,
            display_progress,
                combined_entities=combined.entities,
                event_context={'events': combined.events, 'website': combined.website}
        )

        return {
            "combined": combined.raw_json,
            "poster_text": combined.poster_text,
            "enriched_text": enriched_text
        }

    @staticmethod
    def _sanitize_json_response(raw_response: str) -> str:
        """Strip Markdown code fences and surrounding whitespace from model output."""

        if not raw_response:
            return ""

        sanitized = raw_response.strip()

        if sanitized.startswith("```"):
            # Remove opening fence (e.g., ```json or ```)
            first_newline = sanitized.find("\n")
            if first_newline != -1:
                sanitized = sanitized[first_newline + 1 :]
            else:
                sanitized = ""

        if sanitized.endswith("```"):
            sanitized = sanitized[:-3]

        return sanitized.strip()

    def _combined_vision_ocr(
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
                    "Failed to parse combined vision-OCR JSON: %s", raw_response
                )
                raise VisionAnalysisError(
                    f"Combined output not valid JSON: {json_err}"
                ) from json_err

            result = CombinedVisionOCRResult.from_payload(parsed_payload)
            
            # Handle QR code extraction if needed
            if result.website.get("source") == "qr_code" and not result.website.get("url"):
                qr_url = self._extract_qr_url(image_source)
                if qr_url:
                    # Update the website info with extracted URL
                    updated_website = {"url": qr_url, "source": "qr_code"}
                    result = CombinedVisionOCRResult(
                        raw_json=result.raw_json,
                        vision_context=result.vision_context,
                        poster_text=result.poster_text,
                        events=result.events,
                        entities=result.entities,
                        website=updated_website
                    )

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

    def _extract_qr_url(self, image_source: str) -> Optional[str]:
        """Extract URL from QR code using the QR extractor utility."""
        try:
            # Import QR extractor from the extractors module
            from de_onderbuik.extractors.qr_extractor import QRExtractor
            
            qr_extractor = QRExtractor()
            results = qr_extractor.extract_qr_codes(image_source)
            
            if results['success'] and results['qr_codes']:
                # Find the first valid URL
                for qr in results['qr_codes']:
                    if qr.get('is_url', False):
                        logger.info(f"Extracted QR URL: {qr['data']}")
                        return qr['data']
            
            logger.info("No valid URLs found in QR codes")
            return None

        except ImportError as e:
            logger.warning(f"QR extractor import failed: {e}")
            return None
        except Exception as e:
            logger.warning(f"QR extraction failed: {e}")
            return None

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
        combined_entities: Optional[List[Dict[str, Any]]] = None,
        event_context: Optional[Dict[str, Any]] = None
    ) -> str:
        """
        Enrich text using parallelized context-aware enrichment.
        """
        try:
            # Initialize parallelized orchestrator if not already done
            if self.parallel_orchestrator is None:
                from de_onderbuik.enrichment.entity_extraction import ParallelizedEntityExtractor
                from de_onderbuik.enrichment.providers import (
                    SpotifyEnrichmentProvider, GoogleKGEnrichmentProvider,
                    GooglePlacesEnrichmentProvider, FirecrawlWebEnrichmentProvider,
                    SocialMediaEnrichmentProvider, GoogleCSESocialMediaEnrichmentProvider
                )
                from de_onderbuik.enrichment.filtering import RuleBasedEnrichmentFilter
                from de_onderbuik.enrichment.formatting import ComprehensiveEnrichmentFormatter
                from de_onderbuik.extractors.spotify_extractor import SpotifyExtractor
                from de_onderbuik.extractors.google_kg_extractor import GoogleKGExtractor
                from de_onderbuik.extractors.google_places_extractor import GooglePlacesExtractor
                from de_onderbuik.extractors.tavily_extractor import TavilyExtractor
                from de_onderbuik.core.openrouter import OpenRouterClient

                openrouter_client = OpenRouterClient()
                parallel_extractor = ParallelizedEntityExtractor(openrouter_client)

                spotify_extractor = SpotifyExtractor()
                kg_extractor = GoogleKGExtractor()
                places_extractor = GooglePlacesExtractor()
                # tavily_extractor = TavilyExtractor()  # Commented out - replaced with Google CSE
                
                # Replace Tavily with Google Custom Search + Gemini
                from de_onderbuik.extractors.google_custom_search_extractor import GoogleCustomSearchExtractor
                google_cse_extractor = GoogleCustomSearchExtractor()

                providers = [
                    SpotifyEnrichmentProvider(spotify_extractor),
                    GoogleKGEnrichmentProvider(kg_extractor),
                    GooglePlacesEnrichmentProvider(places_extractor, openrouter_client),
                    # FirecrawlWebEnrichmentProvider(tavily_extractor),  # Commented out - using Google CSE
                    # SocialMediaEnrichmentProvider(tavily_extractor)   # Commented out - using Google CSE
                    GoogleCSESocialMediaEnrichmentProvider(google_cse_extractor)
                ]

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

    def _create_comprehensive_output(self, combined_result: 'CombinedVisionOCRResult', enriched_text: str, total_time: float) -> Dict[str, Any]:
        """
        Create comprehensive JSON output merging vision analysis with enrichment data.
        
        @param combined_result: Results from vision + OCR analysis
        @param enriched_text: Enriched text output (contains enrichment data)
        @param total_time: Total processing time
        @return: Comprehensive JSON with merged enrichment data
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
                
                # Add minimal Spotify data if available
                if enrichment_data.get('spotify', {}).get(entity_name):
                    spotify_data = enrichment_data['spotify'][entity_name]
                    spotify_url = spotify_data.get('spotify_url', '')
                    top_tracks = spotify_data.get('top_tracks', [])
                    
                    if spotify_url or top_tracks:
                        enriched_entity['spotify'] = {
                            "url": spotify_url,
                            "top_tracks": top_tracks[:3]  # Only top 3 tracks
                        }
                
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

    def _extract_enrichment_data_from_text(self, enriched_text: str) -> Dict[str, Any]:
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

    def _create_enhanced_cost_summary(self, cost_summary: Any, phase_times: Dict[str, float], total_time: float, comprehensive_json: Dict[str, Any]) -> str:
        """
        Create enhanced cost summary with timing and entity information.
        
        @param cost_summary: Cost summary from cost tracker
        @param phase_times: Timing breakdown by phase
        @param total_time: Total processing time
        @param comprehensive_json: Complete analysis results for entity stats
        @return: Enhanced formatted cost summary string
        """
        from de_onderbuik.utils.cost_calculator import format_cost_summary
        
        # Calculate entity statistics
        entities = comprehensive_json.get("entities", [])
        total_entities = len(entities)
        
        # Calculate enrichment statistics
        entities_with_social_media = sum(1 for entity in entities if entity.get("social_media"))
        entities_with_descriptions = sum(1 for entity in entities if entity.get("description"))
        entities_with_search_queries = sum(1 for entity in entities if entity.get("search_query"))
        
        # Calculate average confidence
        confidences = [entity.get("confidence", 0) for entity in entities if entity.get("confidence")]
        avg_confidence = sum(confidences) / len(confidences) if confidences else 0
        
        # Count social media platforms found
        total_social_links = 0
        platform_counts = {}
        for entity in entities:
            social_media = entity.get("social_media", {})
            total_social_links += len(social_media)
            for platform in social_media.keys():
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
                from de_onderbuik.utils.cost_calculator import get_global_cost_tracker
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

    def _save_comprehensive_json(self, comprehensive_json: Dict[str, Any], image_source: str) -> str:
        """
        Save comprehensive JSON to outputs directory.
        
        @param comprehensive_json: Complete analysis results
        @param image_source: Original image source for filename generation
        @return: Path to saved file
        """
        try:
            import os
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

    def _format_timing_summary(self, phase_times: Dict[str, float]) -> str:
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


# ============================================================================
# CLI INTERFACE
# ============================================================================

def main():
    """Enhanced CLI function with flexible analysis modes."""
    import sys
    import os
    import argparse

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
            combined = extractor._combined_vision_ocr(
                args.image_source,
                display_progress=display_progress
            )
            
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
            # Run complete enrichment pipeline
            enriched_text = extractor.extract_and_enrich(
                args.image_source,
                max_entities=args.max_entities or 999,  # Use high number if None to process all entities
                display_progress=display_progress
            )
            
            if args.quiet:
                print(enriched_text)
            else:
                print_panel(
                    enriched_text,
                    title="📋 Complete Enrichment Result",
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
    combined = extractor._combined_vision_ocr(image_source, display_progress=display_progress)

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
