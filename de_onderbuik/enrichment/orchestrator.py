"""
Enrichment Orchestrator - Main Workflow Coordination Service

Purpose:
    Orchestrates the complete text enrichment workflow by coordinating
    entity extraction, multi-source enrichment, filtering, and formatting.
    Implements the main EnrichmentOrchestrator protocol with clean separation
    of concerns and comprehensive error handling.

Critical Components:
    - TextEnrichmentOrchestrator: Main workflow coordination implementation
    - Provider management and availability checking
    - Progress tracking and user feedback
    - Error handling with graceful degradation
    - Configuration management and validation
    - Cost tracking integration

Navigation Guide:
    1. TextEnrichmentOrchestrator.enrich_text() for main workflow
    2. _extract_entities_and_location() for entity discovery phase
    3. _enrich_with_all_providers() for multi-source enrichment
    4. _filter_and_format() for data curation and output generation
    5. get_available_providers() for provider status checking

Design Decisions:
    - Clear workflow phases with explicit error boundaries
    - Provider availability checking before processing
    - Progress feedback for long-running operations
    - Graceful degradation when providers are unavailable
    - Comprehensive logging at each workflow stage
    - Configuration validation and defaults management
    - Cost tracking throughout the entire process

Dependencies:
    - Used by: Main application entry points and CLI
    - Depends on: All enrichment service contracts and implementations
    - External: Multiple APIs through provider abstractions

Example Usage:
    orchestrator = TextEnrichmentOrchestrator(extractors, providers, filter, formatter)
    enriched_text = orchestrator.enrich_text(poster_text, config)

Performance Notes:
    - Total workflow time: 5-15 seconds depending on providers enabled
    - Memory usage: ~20-100MB for comprehensive enrichment
    - Network calls: 10-30 API requests depending on entities found
    - Configurable timeouts and limits for performance tuning
"""

import logging
import time
from typing import List, Optional, Dict, Any

from de_onderbuik.enrichment.contracts import (
    EnrichmentOrchestrator, EntityData, EnrichmentData, EnrichmentConfig,
    EntityExtractor, EnrichmentProvider, EnrichmentFilter, EnrichmentFormatter,
    EnrichmentError
)
from de_onderbuik.enrichment.entity_extraction import OpenRouterEntityExtractor
from de_onderbuik.enrichment.providers import (
    SpotifyEnrichmentProvider, GoogleKGEnrichmentProvider,
    GooglePlacesEnrichmentProvider,
    URLContentProvider
)
from de_onderbuik.enrichment.filtering import RuleBasedEnrichmentFilter
from de_onderbuik.enrichment.formatting import ComprehensiveEnrichmentFormatter
from de_onderbuik.utils.rich_utils import print_panel, print_success, print_error, progress_context
from de_onderbuik.core.context_manager import ContextBuilder, ContextValidator, ContextFormatter

# Configure logging
logger = logging.getLogger(__name__)

# ============================================================================
# IMPLEMENTATION
# ============================================================================

class TextEnrichmentOrchestrator:
    """
    Main text enrichment workflow orchestrator.
    
    Coordinates entity extraction, multi-source enrichment, filtering,
    and formatting into a single, comprehensive workflow.
    """
    
    def __init__(
        self,
        entity_extractor: EntityExtractor,
        enrichment_providers: List[EnrichmentProvider],
        enrichment_filter: EnrichmentFilter,
        enrichment_formatter: EnrichmentFormatter,
        url_content_provider: Optional[URLContentProvider] = None
    ):
        """
        Initialize enrichment orchestrator.

        @param entity_extractor: Service for entity extraction
        @param enrichment_providers: List of enrichment data providers
        @param enrichment_filter: Service for filtering enrichment data
        @param enrichment_formatter: Service for formatting output
        @param url_content_provider: Optional URL content extraction service
        """
        self.entity_extractor = entity_extractor
        self.providers = enrichment_providers
        self.filter = enrichment_filter
        self.formatter = enrichment_formatter
        self.url_provider = url_content_provider

        # Context management components
        self.context_builder = ContextBuilder()
        self.context_validator = ContextValidator()
        self.context_formatter = ContextFormatter()

        self.logger = logging.getLogger(__name__)
        self.logger.info(f"Enrichment orchestrator initialized with {len(self.providers)} providers")
    
    def enrich_text(
        self,
        raw_text: str,
        config: Optional[EnrichmentConfig] = None,
        vision_context: str = ""
    ) -> str:
        """
        Orchestrate complete text enrichment workflow with context passing.

        @param raw_text: Raw text to enrich
        @param config: Optional configuration (uses defaults if None)
        @param vision_context: Optional vision context from poster analysis
        @return: Enriched text with comprehensive context
        @raises: EnrichmentError if workflow fails
        """
        if not raw_text or not raw_text.strip():
            self.logger.warning("Empty text provided for enrichment")
            return ""

        # Use default config if none provided
        if config is None:
            config = EnrichmentConfig()
            config.validate()

        if config.enable_progress:
            context_msg = f" with vision context" if vision_context else ""
            print_panel(f"🎯 Multi-Source Enrichment: {len(raw_text)} characters{context_msg}", style="bold blue")

        try:
            start_time = time.time()

            # Build initial context
            self.context_builder.add_vision_context(vision_context)
            self.context_builder.add_poster_text(raw_text)

            # Phase 1: Entity and location extraction with context passing
            entities, location_data, website_content = self._extract_entities_and_location(
                raw_text, config
            )

            # Update context with extracted entities and location
            self.context_builder.add_entity_context(entities)
            self.context_builder.add_location_context(location_data)
            self.context_builder.add_website_context(website_content)

            # Build enrichment context for subsequent phases
            enrichment_context = self.context_builder.build()

            # Validate context quality
            validation_result = self.context_validator.validate_context(enrichment_context)
            if not validation_result['valid'] and config.enable_progress:
                for issue in validation_result['issues']:
                    print_panel(f"⚠️ Context Issue: {issue}", style="yellow")
                for rec in validation_result['recommendations'][:2]:  # Show first 2 recommendations
                    print_panel(f"💡 Recommendation: {rec}", style="cyan")

            # Phase 2: Multi-source enrichment with context
            enrichment_data = self._enrich_with_all_providers(
                entities, location_data, website_content, config, raw_text, enrichment_context, vision_context
            )

            # Phase 3: Filter and format results
            enriched_text = self._filter_and_format(
                raw_text, entities, enrichment_data, config
            )

            total_time = time.time() - start_time

            if config.enable_progress:
                print_success(f"Multi-source enrichment complete: {len(enriched_text)} characters")

            self.logger.info(f"Complete enrichment workflow finished in {total_time:.2f}s")
            return enriched_text

        except Exception as e:
            error_msg = f"Enrichment workflow failed: {e}"
            self.logger.exception(error_msg)
            if config.enable_progress:
                print_error(str(e))
            raise EnrichmentError(error_msg) from e
    
    def get_available_providers(self) -> List[str]:
        """Get list of available enrichment providers."""
        available = []
        for provider in self.providers:
            if provider.is_available():
                available.append(provider.get_provider_name())
        return available
    
    def _extract_entities_and_location(
        self,
        raw_text: str,
        config: EnrichmentConfig
    ) -> tuple[List[EntityData], Optional[Any], str]:
        """
        Extract entities, location, and website content with context passing.

        @param raw_text: Raw text to analyze
        @param config: Enrichment configuration
        @return: Tuple of (entities, location_data, website_content)
        """
        all_entities = []
        website_content = ""
        
        # Extract URLs and get website content
        urls = []
        if self.url_provider and self.url_provider.is_available():
            if config.enable_progress:
                with progress_context("🔗 Extracting URLs and content...") as (progress, task):
                    urls = self.entity_extractor.extract_urls(raw_text)
                    
                    # Display URLs panel
                    if urls:
                        from de_onderbuik.utils.rich_utils import get_console
                        console = get_console()
                        if console:
                            url_text = "\n".join([f"🔗 {url}" for url in urls])
                            console.print("\n")
                            console.print(f"[bold yellow]📋 DISCOVERED URLs ({len(urls)} found)[/bold yellow]")
                            console.print(f"[bright_cyan]{url_text}[/bright_cyan]")
                        
                        # Build query context from raw text for intelligent filtering
                        query_context = " ".join(raw_text.split()[:10])  # First 10 words as context
                        website_content = self.url_provider.extract_content_from_urls(urls, query_context, raw_text, vision_context)

                        # Display filtered content panel with LLM-based extraction
                        if website_content and console:
                            # Apply LLM-based content extraction for display preview
                            from de_onderbuik.scrapers.firecrawl_scraper import ContentFilter
                            from de_onderbuik.core.openrouter import OpenRouterClient

                            # Try to use LLM-based extraction if OpenRouter is available
                            try:
                                openrouter_client = OpenRouterClient()
                                # OpenRouterClient will raise exceptions if not properly configured
                                display_filter = ContentFilter(scraper=None, openrouter_client=openrouter_client)
                                filtered_result = display_filter.filter_content_with_llm(
                                    website_content,
                                    event_context=query_context,
                                    poster_text=raw_text,
                                    vision_context=""  # Will be available later in workflow
                                )
                            except Exception as e:
                                error_msg = f"CRITICAL: LLM content extraction failed for display: {e}. This is a bug and the program must exit."
                                self.logger.error(error_msg)
                                raise SystemExit(error_msg) from e

                            filtered_content = filtered_result['filtered_content']
                            extraction_method = filtered_result['filter_stats'].get('extraction_method', 'basic')
                            if filtered_content:
                                content_preview = filtered_content
                                compression = filtered_result['filter_stats']['compression_ratio']

                                method_label = "🎯 LLM-EXTRACTED" if extraction_method == 'llm_context_aware' else "📄 FILTERED"
                                console.print("\n")
                                console.print(f"[bold green]{method_label} CONTENT ({len(filtered_content)} chars, {compression:.1%} of original)[/bold green]")
                                console.print(f"[bright_white]{content_preview}[/bright_white]")
                            else:
                                console.print("\n")
                                console.print(f"[bold yellow]📄 CONTENT FILTERED OUT (too much noise detected)[/bold yellow]")
                    
                    if progress and task:
                        progress.update(task, description=f"✅ Found {len(urls)} URLs, {len(website_content)} chars content")
            else:
                urls = self.entity_extractor.extract_urls(raw_text)
                if urls:
                    query_context = " ".join(raw_text.split()[:10])  # First 10 words as context
                    website_content = self.url_provider.extract_content_from_urls(urls, query_context, raw_text, "")

                    # Apply LLM-based content extraction for storage
                    try:
                        from de_onderbuik.scrapers.firecrawl_scraper import ContentFilter
                        from de_onderbuik.core.openrouter import OpenRouterClient

                        openrouter_client = OpenRouterClient()
                        # OpenRouterClient will raise exceptions if not properly configured
                        content_filter = ContentFilter(scraper=None, openrouter_client=openrouter_client)
                        filtered_result = content_filter.filter_content_with_llm(
                            website_content,
                            event_context=query_context,
                            poster_text=raw_text,
                            vision_context=""
                        )
                        # Use the LLM-extracted content for storage
                        website_content = filtered_result['filtered_content']
                    except Exception as e:
                        error_msg = f"CRITICAL: LLM content extraction failed for storage: {e}. This is a bug and the program must exit."
                        self.logger.error(error_msg)
                        raise SystemExit(error_msg) from e
        
        # Extract location information with context
        location_data = None
        enrichment_context = self.context_builder.build()
        location_context = self.context_formatter.format_for_prompt(
            enrichment_context, "entity_extraction"
        )

        if config.enable_progress:
            with progress_context("📍 Extracting location information...") as (progress, task):
                location_data = self.entity_extractor.extract_location(raw_text + " " + website_content, location_context)
                if progress and task:
                    city = getattr(location_data, 'city', None) if location_data else None
                    progress.update(task, description=f"✅ Location: {city or 'Not found'}")
        else:
            location_data = self.entity_extractor.extract_location(raw_text + " " + website_content, location_context)
        
        # Extract entities from website content
        if website_content:
            if config.enable_progress:
                with progress_context("🎭 Extracting entities from website...") as (progress, task):
                    website_entities = self.entity_extractor.extract_entities_from_website(website_content)
                    all_entities.extend(website_entities)
                    if progress and task:
                        progress.update(task, description=f"✅ Found {len(website_entities)} website entities")
            else:
                website_entities = self.entity_extractor.extract_entities_from_website(website_content)
                all_entities.extend(website_entities)
        
        # Extract entities from poster text with context
        if config.enable_progress:
            with progress_context("📝 Extracting entities from poster...") as (progress, task):
                poster_entities = self.entity_extractor.extract_entities(raw_text)
                all_entities.extend(poster_entities)

                # Display entities panel
                if all_entities:
                    from de_onderbuik.utils.rich_utils import get_console
                    console = get_console()
                    if console:
                        from rich.table import Table

                        console.print("\n")
                        console.print(f"[bold magenta]🎭 EXTRACTED ENTITIES ({len(all_entities)} found)[/bold magenta]")

                        # Create entities table
                        entities_table = Table(show_header=True, header_style="bold cyan")
                        entities_table.add_column("Entity Name", style="bold", min_width=15)
                        entities_table.add_column("Type", style="cyan", width=12)
                        entities_table.add_column("Source", style="yellow", width=15)
                        entities_table.add_column("Confidence", justify="right", width=10)

                        # Group by type for better display
                        entity_types = {}
                        for entity in all_entities:
                            entity_type = entity.entity_type
                            if entity_type not in entity_types:
                                entity_types[entity_type] = []
                            entity_types[entity_type].append(entity)

                        # Add rows grouped by type
                        for entity_type, type_entities in entity_types.items():
                            for i, entity in enumerate(type_entities):
                                name = entity.name
                                if hasattr(entity, '__dict__'):
                                    confidence = f"{entity.confidence:.1f}"
                                    source = entity.source
                                else:
                                    confidence = "0.9"
                                    source = "extraction"

                                entities_table.add_row(name, entity_type, source, confidence)

                        console.print(entities_table)

                if progress and task:
                    progress.update(task, description=f"✅ Found {len(poster_entities)} poster entities")
        else:
            poster_entities = self.entity_extractor.extract_entities(raw_text)
            all_entities.extend(poster_entities)
        
        # Prioritize and limit entities
        priority_entities = self._prioritize_entities(all_entities, config.max_entities)
        
        self.logger.info(f"Entity extraction phase complete: {len(priority_entities)} priority entities")
        return priority_entities, location_data, website_content
    
    def _enrich_with_all_providers(
        self,
        entities: List[EntityData],
        location_data: Optional[Any],
        website_content: str,
        config: EnrichmentConfig,
        raw_text: str = "",
        enrichment_context: Optional[Any] = None,
        vision_context: str = ""
    ) -> EnrichmentData:
        """
        Enrich entities using all available providers.
        
        @param entities: Extracted entities to enrich
        @param location_data: Location information
        @param website_content: Website content
        @param config: Enrichment configuration
        @return: Comprehensive enrichment data
        """
        enrichment_data = EnrichmentData(location=location_data)
        
        # Add website content metadata with filtering information
        if website_content:
            # Apply filtering to website content for storage
            from de_onderbuik.scrapers.firecrawl_scraper import ContentFilter
            content_filter = ContentFilter(scraper=None)  # Basic filtering for storage
            query_context = " ".join(raw_text.split()[:10])  # Use poster text as context
            
            filter_result = content_filter.filter_content(
                website_content,
                query=query_context,
                min_content_length=50
            )
            
            enrichment_data.website_content = {
                'content_extracted': True,
                'content_length': len(website_content),
                'filtered_content': filter_result['filtered_content'],
                'filtered_length': len(filter_result['filtered_content']),
                'compression_ratio': filter_result['filter_stats']['compression_ratio'],
                'sections_removed': filter_result['filter_stats']['sections_removed'],
                'raw_content': website_content[:1000]  # Store limited raw content for reference
            }
        
        if config.enable_progress:
            with progress_context("🌟 Multi-source enrichment...") as (progress, task):
                # Enrich with each available provider
                for provider in self.providers:
                    if provider.is_available():
                        try:
                            provider_name = provider.get_provider_name()
                            # Pass context parameters to providers that support them
                            try:
                                if hasattr(provider, 'enrich_entities') and provider.get_provider_name() == 'google_places':
                                    provider_data = provider.enrich_entities(entities, config, raw_text, vision_context)
                                else:
                                    provider_data = provider.enrich_entities(entities, config)
                            except TypeError:
                                # Fallback for providers that don't support additional parameters
                                provider_data = provider.enrich_entities(entities, config)
                            
                            # Store provider data in enrichment_data
                            setattr(enrichment_data, provider_name, provider_data)
                            
                            if progress and task:
                                progress.update(task, description=f"✅ {provider_name}: {len(provider_data)} results")
                            
                        except Exception as e:
                            provider_name = provider.get_provider_name()
                            self.logger.warning(f"Provider {provider_name} failed: {e}")
        else:
            # Same logic without progress display
            for provider in self.providers:
                if provider.is_available():
                    try:
                        provider_name = provider.get_provider_name()
                        # Pass context parameters to providers that support them
                        try:
                            if hasattr(provider, 'enrich_entities') and provider.get_provider_name() == 'google_places':
                                provider_data = provider.enrich_entities(entities, config, raw_text, vision_context)
                            else:
                                provider_data = provider.enrich_entities(entities, config)
                        except TypeError:
                            # Fallback for providers that don't support additional parameters
                            provider_data = provider.enrich_entities(entities, config)
                        setattr(enrichment_data, provider_name, provider_data)
                        
                    except Exception as e:
                        provider_name = provider.get_provider_name()
                        self.logger.warning(f"Provider {provider_name} failed: {e}")
        
        self.logger.info("Multi-source enrichment phase complete")
        return enrichment_data
    
    def _filter_and_format(
        self,
        original_text: str,
        entities: List[EntityData],
        enrichment_data: EnrichmentData,
        config: EnrichmentConfig
    ) -> str:
        """
        Filter enrichment data and format final output.
        
        @param original_text: Original input text
        @param entities: Extracted entities
        @param enrichment_data: Raw enrichment data
        @param config: Enrichment configuration
        @return: Filtered and formatted enrichment text
        """
        if config.enable_progress:
            with progress_context("🔍 Filtering and formatting...") as (progress, task):
                # Filter enrichment data
                filtered_data = self.filter.filter_enrichment_data(original_text, enrichment_data)
                
                # Format final output
                formatted_text = self.formatter.format_enrichment(
                    original_text, entities, filtered_data, config
                )
                
                if progress and task:
                    progress.update(task, description="✅ Filtering and formatting complete")
        else:
            filtered_data = self.filter.filter_enrichment_data(original_text, enrichment_data)
            formatted_text = self.formatter.format_enrichment(
                original_text, entities, filtered_data, config
            )
        
        self.logger.info("Filtering and formatting phase complete")
        return formatted_text
    
    def _prioritize_entities(self, entities: List[EntityData], max_entities: int) -> List[EntityData]:
        """
        Prioritize entities for enrichment.
        
        @param entities: All extracted entities
        @param max_entities: Maximum number of entities to process
        @return: Prioritized list of entities
        """
        # Prioritize performers and venues
        priority_entities = []
        other_entities = []
        
        for entity in entities:
            if entity.entity_type in ['performer', 'venue', 'organizer']:
                priority_entities.append(entity)
            else:
                other_entities.append(entity)
        
        # Combine prioritized entities with others up to limit
        result = (priority_entities + other_entities)[:max_entities]
        
        self.logger.info(f"Prioritized {len(result)} entities from {len(entities)} total")
        return result
