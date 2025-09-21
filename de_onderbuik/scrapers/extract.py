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
from typing import Optional, Dict, Any
from datetime import datetime

from de_onderbuik.scrapers.ingest_image import (
    ImageIngestor, ImageIngestionError, ImageLoadError, ImageProcessingError
)
from de_onderbuik.core.enrich_text import TextEnricher, TextEnrichmentError
from de_onderbuik.enrichment.orchestrator import TextEnrichmentOrchestrator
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
        max_vision_tokens: int = 4096
    ):
        """
        Initialize combined extractor with vision and enrichment capabilities.

        @param vision_model: Vision model name (defaults to heavy model for context)
        @type vision_model: Optional[str]
        @param enrichment_timeout: Timeout for enrichment operations
        @type enrichment_timeout: float
        @param max_vision_tokens: Maximum tokens for vision analysis
        @type max_vision_tokens: int
        """
        # Initialize vision ingestor with heavy model for comprehensive analysis
        self.vision_model = vision_model or "google/gemini-2.5-pro"
        self.vision_ingestor = ImageIngestor(model=self.vision_model)

        # Initialize enrichment orchestrator
        self.text_enricher = TextEnricher(timeout=enrichment_timeout)

        # Configuration
        self.max_vision_tokens = max_vision_tokens
        self.enrichment_timeout = enrichment_timeout

        logger.info(f"Extractor initialized with vision model: {self.vision_model}")

    def extract_and_enrich(
        self,
        image_source: str,
        max_entities: int = 10,
        display_progress: bool = False
    ) -> str:
        """
        Complete workflow: vision analysis → context-aware enrichment.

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

        if display_progress:
            print_panel(
                f"🎯 [bold blue]Complete Poster Analysis Workflow[/bold blue]\n"
                f"Vision Model: {self.vision_model}\n"
                f"Processing: {image_source}",
                title="Extraction Started"
            )

        try:
            # Phase 1: Vision analysis for general context
            if display_progress:
                print_panel("🔮 [bold magenta]Phase 1: Vision Analysis[/bold magenta]", style="magenta")

            vision_context = self._analyze_poster_with_vision(
                image_source, display_progress
            )

            if display_progress:
                print_panel(
                    f"📋 Vision Context Extracted:\n{vision_context}",
                    title="📊 General Context",
                    style="cyan"
                )

            # Phase 2: Context-aware text extraction (OCR)
            if display_progress:
                print_panel("📝 [bold magenta]Phase 2: OCR with Context[/bold magenta]", style="magenta")

            poster_text = self._extract_text_with_context(
                image_source, vision_context, display_progress
            )

            if not poster_text or not poster_text.strip():
                print_warning("No text extracted from poster")
                return f"Vision Context Analysis:\n{vision_context}"

            if display_progress:
                print_panel(
                    f"📄 OCR Result:\n{poster_text}",
                    title="📝 Extracted Text",
                    style="green"
                )

            # Phase 3: Context-aware enrichment
            if display_progress:
                print_panel("🌟 [bold magenta]Phase 3: Context-Aware Enrichment[/bold magenta]", style="magenta")

            enriched_text = self._enrich_with_context(
                poster_text, vision_context, max_entities, display_progress
            )

            # Display cost summary
            if display_progress:
                cost_tracker = get_global_cost_tracker()
                cost_summary = cost_tracker.get_cost_summary()

                print_success("Complete poster analysis workflow finished successfully")
                print_panel(
                    format_cost_summary(cost_summary),
                    title="💰 Total Workflow Cost",
                    style="yellow"
                )

            return enriched_text

        except Exception as e:
            error_msg = f"Extraction workflow failed: {e}"
            logger.exception(error_msg)
            if display_progress:
                print_error(str(e))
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
