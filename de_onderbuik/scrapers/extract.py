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
    2. Vision analysis in _analyze_poster_with_vision() using Gemini 2.5 Pro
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
from typing import Optional, Dict, Any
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
# VISION ANALYSIS PROMPTS - Heavyweight poster understanding
# ============================================================================

VISION_POSTER_ANALYSIS_PROMPT = """
Analyze ONLY the content within the poster boundaries in this image. Ignore any text, elements, or content that appears outside the poster.

IMPORTANT: Focus exclusively on the main poster area. Do not consider:
- Text or elements outside the poster border/frame
- Background elements not part of the poster
- Other posters, flyers, or promotional materials in the image
- Environmental context or surrounding areas

Your task is to understand the poster's overall purpose, theme, and context to help subsequent
entity extraction and enrichment processes work more effectively.

Provide a structured analysis covering:

1. **OVERALL CONTEXT**: What type of event/promotion is this? What's the general theme/genre?
2. **VISUAL THEME**: Describe the overall visual style, colors, and design aesthetic
3. **TARGET AUDIENCE**: Who seems to be the intended audience for this poster?
4. **CULTURAL CONTEXT**: Any cultural, social, or community context evident?
5. **ATMOSPHERE/VIBE**: What's the overall mood or atmosphere the poster conveys?
6. **EVENT TYPE HINTS**: Any clues about whether this is a concert, festival, exhibition, etc.?
7. **ADDITIONAL CONTEXT**: Any other relevant context that could help understand this poster

Focus on providing general, high-level context that will help other AI models better understand
and extract specific entities from the poster text. Be comprehensive but concise.

Poster context analysis (ONLY content within poster boundaries):
"""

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

        logger.info(f"Extractor initialized with vision model: {self.vision_model}, max_workers: {max_workers}")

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
            # Phase 1: Vision analysis for general context
            phase_start = time.time()
            if display_progress:
                print_panel("🔮 [bold magenta]Phase 1: Vision Analysis[/bold magenta]", style="magenta")

            vision_context = self._analyze_poster_with_vision(
                image_source, display_progress
            )
            phase_times['vision_analysis'] = time.time() - phase_start

            if display_progress:
                print_panel(
                    f"📋 Vision Context Extracted:\n{vision_context}\n"
                    f"⏱️ Time: {phase_times['vision_analysis']:.2f}s",
                    title="📊 General Context",
                    style="cyan"
                )

            # Phase 2: Context-aware text extraction (OCR)
            phase_start = time.time()
            if display_progress:
                print_panel("📝 [bold magenta]Phase 2: OCR with Context[/bold magenta]", style="magenta")

            poster_text = self._extract_text_with_context(
                image_source, vision_context, display_progress
            )
            phase_times['ocr_extraction'] = time.time() - phase_start

            if not poster_text or not poster_text.strip():
                print_warning("No text extracted from poster")
                return f"Vision Context Analysis:\n{vision_context}\n\n⏱️ Total Time: {time.time() - total_start_time:.2f}s"

            if display_progress:
                print_panel(
                    f"📄 OCR Result:\n{poster_text}\n"
                    f"⏱️ Time: {phase_times['ocr_extraction']:.2f}s",
                    title="📝 Extracted Text",
                    style="green"
                )

            # Phase 3: Optimized context-aware enrichment
            phase_start = time.time()
            if display_progress:
                print_panel("🚀 [bold magenta]Phase 3: Optimized Context-Aware Enrichment[/bold magenta]", style="magenta")

            enriched_text = self._enrich_with_context_parallel(
                poster_text, vision_context, max_entities, display_progress
            )
            phase_times['optimized_enrichment'] = time.time() - phase_start

            # Calculate total time
            total_time = time.time() - total_start_time
            phase_times['total'] = total_time

            # Display comprehensive timing analysis
            if display_progress:
                timing_summary = self._format_timing_summary(phase_times)
                print_panel(
                    timing_summary,
                    title="⏱️ Workflow Timing Analysis",
                    style="cyan"
                )

                # Display cost summary with timing info
                cost_tracker = get_global_cost_tracker()
                cost_summary = cost_tracker.get_cost_summary()

                print_success(f"Complete optimized poster analysis workflow finished in {total_time:.2f}s")
                print_panel(
                    f"{format_cost_summary(cost_summary)}\n\n⏱️ Total Processing Time: {total_time:.2f}s",
                    title="💰 Total Workflow Cost & Performance",
                    style="yellow"
                )

            # Log detailed timing analysis
            logger.info(f"Workflow timing breakdown: {phase_times}")

            return enriched_text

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

    def _analyze_poster_with_vision(
        self,
        image_source: str,
        display_progress: bool
    ) -> str:
        """
        Use heavyweight vision model to extract general poster context.

        @param image_source: Image source for analysis
        @param display_progress: Whether to show progress
        @return: General context about the poster
        @raises: VisionAnalysisError if analysis fails
        """
        try:
            if display_progress:
                print_panel("🤖 Analyzing poster with heavyweight vision model...", style="bold blue")

            # Use vision model for comprehensive poster understanding
            vision_context = self.vision_ingestor.ingest_and_extract(
                image_source=image_source,
                custom_prompt=VISION_POSTER_ANALYSIS_PROMPT,
                max_tokens=self.max_vision_tokens,
                temperature=0.3,  # Lower temperature for analytical tasks
                display_progress=False  # We handle our own progress
            )

            if not vision_context or not vision_context.strip():
                logger.warning("Empty vision context received")
                return "General poster analysis - context extraction failed"

            logger.info(f"Vision analysis complete: {len(vision_context)} characters")
            return vision_context

        except Exception as e:
            error_msg = f"Vision analysis failed for '{image_source}': {e}"
            logger.error(error_msg)
            raise VisionAnalysisError(error_msg) from e

    def _extract_text_with_context(
        self,
        image_source: str,
        vision_context: str,
        display_progress: bool
    ) -> str:
        """
        Extract text from poster with vision context awareness.

        @param image_source: Image source for OCR
        @param vision_context: General context from vision analysis
        @param display_progress: Whether to show progress
        @return: Extracted text from poster
        """
        # Enhanced OCR prompt using vision context
        context_aware_ocr_prompt = f"""
        {VISION_POSTER_ANALYSIS_PROMPT}

        Based on the poster context analysis above, extract ALL text from this poster image.
        Use the context information to better understand and extract text elements:

        CONTEXT FROM VISION ANALYSIS:
        {vision_context}

        OCR RULES:
        - Extract text ONLY from the main poster - ignore background elements and text outside poster
        - Do not extract text from other posters, flyers, or promotional materials in the image
        - Focus exclusively on the main poster content within its boundaries
        - Use the context above to identify which text elements are most important
        - Focus on: event titles, performer names, dates, venues, contact info
        - Clean format: one piece of text per line
        - Remove decorative symbols but keep essential formatting
        - Consider the context when interpreting ambiguous text

        Extract poster text (ONLY from main poster):
        """

        try:
            if display_progress:
                print_panel("🔍 Extracting text with context awareness...", style="bold blue")

            extracted_text = self.vision_ingestor.ingest_and_extract(
                image_source=image_source,
                custom_prompt=context_aware_ocr_prompt,
                max_tokens=2048,
                temperature=0.1,  # Low temperature for accurate OCR
                display_progress=False
            )

            logger.info(f"Context-aware OCR complete: {len(extracted_text)} characters")
            return extracted_text

        except Exception as e:
            error_msg = f"CRITICAL: Context-aware OCR failed: {e}. This is a bug and the program must exit."
            logger.error(error_msg)
            raise SystemExit(error_msg) from e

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
        @param vision_context: General context from vision analysis
        @param max_entities: Maximum entities to process
        @param display_progress: Whether to show progress
        @return: Enriched text with comprehensive context
        @raises: EnrichmentWorkflowError if enrichment fails
        """
        try:
            # Create context-aware enrichment configuration
            config = EnrichmentConfig(
                max_entities=max_entities,
                enable_progress=display_progress
            )

            # Store vision context for use in enrichment prompts
            if not hasattr(config, 'vision_context'):
                config.vision_context = vision_context

            # Use context-aware enrichment
            enriched_text = self.text_enricher.orchestrator.enrich_text(
                poster_text,
                vision_context=vision_context
            )

            logger.info("Context-aware enrichment complete")
            return enriched_text

        except Exception as e:
            error_msg = f"Context-aware enrichment failed: {e}"
            logger.error(error_msg)
            raise EnrichmentWorkflowError(error_msg) from e

    def _enrich_with_context_parallel(
        self,
        poster_text: str,
        vision_context: str,
        max_entities: int,
        display_progress: bool
    ) -> str:
        """
        Enrich text using parallelized context-aware enrichment.

        @param poster_text: Text extracted from poster
        @param vision_context: General context from vision analysis
        @param max_entities: Maximum entities to process
        @param display_progress: Whether to show progress
        @return: Enriched text with comprehensive context
        @raises: EnrichmentWorkflowError if enrichment fails
        """
        try:
            # Initialize parallelized orchestrator if not already done
            if self.parallel_orchestrator is None:
                # Import here to avoid circular imports
                from de_onderbuik.enrichment.entity_extraction import ParallelizedEntityExtractor
                from de_onderbuik.enrichment.providers import (
                    SpotifyEnrichmentProvider, GoogleKGEnrichmentProvider,
                    GooglePlacesEnrichmentProvider, FirecrawlWebEnrichmentProvider,
                    SocialMediaEnrichmentProvider
                )
                from de_onderbuik.enrichment.filtering import RuleBasedEnrichmentFilter
                from de_onderbuik.enrichment.formatting import ComprehensiveEnrichmentFormatter
                from de_onderbuik.extractors.spotify_extractor import SpotifyExtractor
                from de_onderbuik.extractors.google_kg_extractor import GoogleKGExtractor
                from de_onderbuik.extractors.google_places_extractor import GooglePlacesExtractor
                from de_onderbuik.extractors.tavily_extractor import TavilyExtractor
                from de_onderbuik.core.openrouter import OpenRouterClient

                # Initialize components
                openrouter_client = OpenRouterClient()
                parallel_extractor = ParallelizedEntityExtractor(openrouter_client)

                spotify_extractor = SpotifyExtractor()
                kg_extractor = GoogleKGExtractor()
                places_extractor = GooglePlacesExtractor()
                tavily_extractor = TavilyExtractor()

                # Initialize providers
                providers = [
                    SpotifyEnrichmentProvider(spotify_extractor),
                    GoogleKGEnrichmentProvider(kg_extractor),
                    GooglePlacesEnrichmentProvider(places_extractor, openrouter_client),
                    FirecrawlWebEnrichmentProvider(tavily_extractor),
                    SocialMediaEnrichmentProvider(tavily_extractor)
                ]

                # Initialize orchestrator with parallel processing
                self.parallel_orchestrator = ParallelizedTextEnrichmentOrchestrator(
                    entity_extractor=parallel_extractor,
                    enrichment_providers=providers,
                    enrichment_filter=RuleBasedEnrichmentFilter(),
                    enrichment_formatter=ComprehensiveEnrichmentFormatter(),
                    max_workers=self.max_workers
                )

            # Create context-aware enrichment configuration
            config = EnrichmentConfig(
                max_entities=max_entities,
                enable_progress=display_progress
            )

            # Store vision context for use in enrichment prompts
            if not hasattr(config, 'vision_context'):
                config.vision_context = vision_context

            # Use parallelized enrichment
            enriched_text = self.parallel_orchestrator.enrich_text(
                poster_text,
                vision_context=vision_context
            )

            logger.info("Parallelized context-aware enrichment complete")
            return enriched_text

        except Exception as e:
            error_msg = f"Parallelized context-aware enrichment failed: {e}"
            logger.error(error_msg)
            raise EnrichmentWorkflowError(error_msg) from e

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
    """Main CLI function for combined poster extraction and enrichment."""
    import sys
    import os

    # Setup Rich logging for CLI
    setup_rich_logging()

    if len(sys.argv) < 2:
        print_panel(
            "[cyan]Usage:[/cyan] python -m de_onderbuik.scrapers.extract <image_source> [max_entities]\n\n"
            "[yellow]Examples:[/yellow]\n"
            "  python -m de_onderbuik.scrapers.extract poster.jpg\n"
            "  python -m de_onderbuik.scrapers.extract https://example.com/poster.png\n"
            "  python -m de_onderbuik.scrapers.extract poster.jpg 15\n\n"
            "[yellow]Or via main CLI:[/yellow]\n"
            "  python -m de_onderbuik extract poster.jpg",
            title="🎯 Combined Poster Analysis Tool",
            style="blue"
        )
        sys.exit(1)

    image_source = sys.argv[1]
    max_entities = int(sys.argv[2]) if len(sys.argv) > 2 else 10

    try:
        # Display welcome header
        print_panel("🎯 [bold]Combined Poster Analysis Tool[/bold]", style="bold magenta")

        # Process with progress display
        extractor = Extractor()
        enriched_text = extractor.extract_and_enrich(
            image_source,
            max_entities=max_entities,
            display_progress=True
        )

        # Display final result
        print_panel(
            enriched_text,
            title="📋 Complete Analysis Result",
            style="green"
        )

    except KeyboardInterrupt:
        print_warning("Operation cancelled by user")
        sys.exit(1)
    except Exception as e:
        print_error(f"Fatal Error: {str(e)}")
        sys.exit(1)


# CLI interface for direct usage
if __name__ == "__main__":
    main()
