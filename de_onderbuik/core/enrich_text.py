"""
Text Enrichment Service - Clean Interface Using Modular Architecture

Purpose:
    Provides a simple, clean interface for text enrichment using the modular
    enrichment system. Acts as a facade over the enrichment module while
    maintaining backward compatibility with existing code.

Critical Components:
    - TextEnricher: Main interface class (thin wrapper over orchestrator)
    - enrich_text(): Primary method delegating to modular system
    - Configuration management and validation
    - Progress display and error handling
    - Cost tracking integration

Navigation Guide:
    1. TextEnricher.enrich_text() delegates to enrichment.create_text_enricher()
    2. Configuration mapping between old and new interfaces
    3. Error handling and logging coordination
    4. CLI interface for standalone usage

Design Decisions:
    - Thin facade pattern over modular architecture
    - Backward compatibility with existing API
    - Clean separation: interface vs implementation
    - Delegate all business logic to enrichment module
    - Maintain existing error types for compatibility
    - Simple configuration with sensible defaults

Dependencies:
    - Used by: Event analysis pipelines, CLI tools
    - Depends on: enrichment module (orchestrator and providers)
    - External: All APIs through enrichment providers

Example Usage:
    from de_onderbuik.core.enrich_text import TextEnricher
    
    enricher = TextEnricher()
    enriched = enricher.enrich_text("RADIOHEAD LIVE AT ZIGGO DOME")

Performance Notes:
    - Initialization: <200ms (delegates to providers)
    - Enrichment time: 5-15 seconds (depends on enabled providers)
    - Memory usage: ~20-100MB (depends on enrichment data volume)
    - All performance characteristics inherited from modular system
"""

import logging
from typing import Optional, Any
from datetime import datetime

import de_onderbuik.enrichment as enrichment_module
from de_onderbuik.enrichment import (
    enrich_text as modular_enrich_text,
    EnrichmentConfig
)
from de_onderbuik.utils.rich_utils import setup_rich_logging, print_panel, print_success, print_error
from de_onderbuik.utils.cost_calculator import get_global_cost_tracker, format_cost_summary

# Configure logging
logger = logging.getLogger(__name__)

# ============================================================================
# BACKWARD COMPATIBILITY ERRORS
# ============================================================================

class TextEnrichmentError(Exception):
    """Base exception for text enrichment related errors."""
    pass


class EntityExtractionError(TextEnrichmentError):
    """Raised when entity extraction fails."""
    pass


class EnrichmentAggregationError(TextEnrichmentError):
    """Raised when enrichment data aggregation fails."""
    pass


# ============================================================================
# MAIN INTERFACE - Clean facade over modular system
# ============================================================================

class TextEnricher:
    """
    Text enrichment processor using modular architecture.
    
    Provides a clean interface over the modular enrichment system while
    maintaining backward compatibility with existing code.
    """
    
    def __init__(
        self,
        openrouter_api_key: Optional[str] = None,
        openrouter_model: Optional[str] = None,
        google_kg_api_key: Optional[str] = None,
        google_places_api_key: Optional[str] = None,
        tavily_api_key: Optional[str] = None,
        spotify_client_id: Optional[str] = None,
        spotify_client_secret: Optional[str] = None,
        timeout: float = 30.0
    ):
        """
        Initialize text enricher using modular architecture.
        
        @param openrouter_api_key: OpenRouter API key
        @param openrouter_model: OpenRouter model name
        @param google_kg_api_key: Google Knowledge Graph API key
        @param google_places_api_key: Google Places API key
        @param tavily_api_key: Tavily API key
        @param spotify_client_id: Spotify API Client ID
        @param spotify_client_secret: Spotify API Client Secret
        @param timeout: Request timeout in seconds
        """
        try:
            # Create the modular orchestrator
            self.orchestrator = enrichment_module.create_text_enricher(
                openrouter_api_key=openrouter_api_key,
                openrouter_model=openrouter_model,
                google_kg_api_key=google_kg_api_key,
                google_places_api_key=google_places_api_key,
                tavily_api_key=tavily_api_key,
                spotify_client_id=spotify_client_id,
                spotify_client_secret=spotify_client_secret,
                timeout=timeout
            )
            
            # Store available providers for reporting
            self.available_providers = self.orchestrator.get_available_providers()
            
            logger.info(f"Text enricher initialized with providers: {self.available_providers}")
            
        except Exception as e:
            logger.exception(f"Failed to initialize text enricher: {e}")
            raise TextEnrichmentError(f"Failed to initialize text enricher: {e}") from e
    
    def enrich_text(
        self,
        raw_text: str,
        max_entities: int = 10,
        max_places: int = 5,
        max_web_results: int = 3,
        display_progress: bool = False,
        vision_context: str = "",
        seed_entities: Optional[list[dict[str, Any]]] = None,
        event_context: Optional[dict[str, Any]] = None
    ) -> str:
        """
        Enrich raw text using modular multi-source enrichment.
        
        @param raw_text: Raw text extracted from poster/source
        @param max_entities: Maximum entities to extract and enrich
        @param max_places: Maximum places to search and enrich
        @param max_web_results: Maximum web search results per entity
        @param display_progress: Whether to show progress indicators
        @return: Enriched text with comprehensive event context
        @raises: TextEnrichmentError if enrichment fails
        """
        if not raw_text or not raw_text.strip():
            logger.warning("Empty text provided for enrichment")
            return ""
        
        try:
            # Create configuration
            config = EnrichmentConfig(
                max_entities=max_entities,
                max_places=max_places,
                max_web_results=max_web_results,
                enable_progress=display_progress
            )
            config.validate()
            
            if display_progress:
                print_panel(
                    f"🎯 [bold blue]Multi-Source Text Enrichment[/bold blue]\n"
                    f"Available providers: {', '.join(self.available_providers)}\n"
                    f"Processing {len(raw_text)} characters with {config.max_entities} max entities",
                    title="Enrichment Started"
                )
            
            # Delegate to modular orchestrator
            enriched_text = self.orchestrator.enrich_text(
                raw_text,
                config,
                vision_context,
                seed_entities=seed_entities,
                event_context=event_context
            )
            
            # Display cost summary if progress enabled
            if display_progress:
                cost_tracker = get_global_cost_tracker()
                cost_summary = cost_tracker.get_cost_summary()
                
                print_success(f"Enrichment complete: {len(enriched_text)} characters generated")
                print_panel(
                    format_cost_summary(cost_summary),
                    title="💰 Enrichment Cost Summary",
                    style="yellow"
                )
            else:
                cost_tracker = get_global_cost_tracker()
                cost_summary = cost_tracker.get_cost_summary()
                logger.info(f"Enrichment cost summary: ${cost_summary.total_cost:.6f} total, {cost_summary.call_count} API calls")
            
            return enriched_text
            
        except Exception as e:
            error_msg = f"Text enrichment failed: {e}"
            logger.exception(error_msg)
            if display_progress:
                print_error(str(e))
            raise TextEnrichmentError(error_msg) from e
    
    def get_available_providers(self) -> list[str]:
        """Get list of available enrichment providers."""
        return self.available_providers.copy()


# ============================================================================
# CONVENIENCE FUNCTION - Simple usage
# ============================================================================

def enrich_text(
    raw_text: str,
    max_entities: int = 10,
    display_progress: bool = False
) -> str:
    """
    Convenience function for simple text enrichment using modular architecture.
    
    @param raw_text: Raw text to enrich
    @param max_entities: Maximum entities to extract and enrich
    @param display_progress: Whether to show progress indicators
    @return: Enriched text with comprehensive context
    @raises: TextEnrichmentError if enrichment fails
    """
    config = EnrichmentConfig(
        max_entities=max_entities,
        enable_progress=display_progress
    )
    
    # Use the modular system directly
    return modular_enrich_text(raw_text, max_entities, display_progress)


# ============================================================================
# CLI INTERFACE - Standalone usage
# ============================================================================

def main():
    """Main CLI function for text enrichment tool using modular architecture."""
    import sys
    import os
    
    # Setup Rich logging for CLI
    setup_rich_logging()
    
    if len(sys.argv) < 2:
        print_panel(
            "[cyan]Usage:[/cyan] python -m de_onderbuik.core.enrich_text <text_file_or_text> [max_entities]\n\n"
            "[yellow]Examples:[/yellow]\n"
            "  python -m de_onderbuik.core.enrich_text 'RADIOHEAD LIVE AT ZIGGO DOME'\n"
            "  python -m de_onderbuik.core.enrich_text extracted_text.txt\n"
            "  python -m de_onderbuik.core.enrich_text 'text' 5\n\n"
            "[yellow]Or via main CLI:[/yellow]\n"
            "  python -m de_onderbuik enrich_text 'RADIOHEAD LIVE AT ZIGGO DOME'",
            title="📝 Modular Text Enrichment Tool",
            style="blue"
        )
        sys.exit(1)
    
    text_input = sys.argv[1]
    max_entities = int(sys.argv[2]) if len(sys.argv) > 2 else 10
    
    # Determine if input is a file or direct text
    if os.path.exists(text_input) and os.path.isfile(text_input):
        try:
            with open(text_input, 'r', encoding='utf-8') as f:
                raw_text = f.read()
            print_panel(f"📁 Loaded text from file: {text_input}", style="blue")
        except Exception as e:
            print_error(f"Failed to read file: {e}")
            sys.exit(1)
    else:
        raw_text = text_input
        print_panel("📝 Processing direct text input", style="blue")
    
    try:
        # Display welcome header
        print_panel("🤖 [bold]Modular Text Enrichment Tool[/bold]", style="bold magenta")
        
        # Process the text with progress display
        enricher = TextEnricher()
        enriched_text = enricher.enrich_text(
            raw_text, 
            max_entities=max_entities, 
            display_progress=True
        )
        
        # Display final result
        print_panel(enriched_text, title="📋 Enriched Text Output", style="green")
        
    except KeyboardInterrupt:
        print_error("Operation cancelled by user")
        sys.exit(1)
    except Exception as e:
        print_error(f"Fatal Error: {str(e)}")
        sys.exit(1)


# CLI interface for direct usage
if __name__ == "__main__":
    main()
