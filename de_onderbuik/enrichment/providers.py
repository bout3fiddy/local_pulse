
"""
Enrichment Providers - External Data Source Integration Services

Purpose:
    Implements enrichment providers for different external data sources.
    Each provider follows the EnrichmentProvider protocol and handles
    a specific type of data enrichment (Spotify, Google KG, Places, etc.).

Critical Components:
    - SpotifyEnrichmentProvider: Music metadata from Spotify API
    - GoogleKGEnrichmentProvider: Entity information from Knowledge Graph
    - GooglePlacesEnrichmentProvider: Venue details from Places API
    - TavilyWebEnrichmentProvider: Web search and content extraction
    - URLContentProvider: Website content extraction and processing

Navigation Guide:
    1. Each provider implements EnrichmentProvider protocol
    2. is_available() checks if provider is configured and ready
    3. enrich_entities() performs the actual enrichment work
    4. Provider-specific logic in _enrich_* methods
    5. Error handling with graceful degradation

Design Decisions:
    - Protocol-based design for consistent interfaces
    - Individual providers for separation of concerns
    - Graceful degradation when providers are unavailable
    - Entity filtering to focus on relevant data
    - Comprehensive error handling with detailed logging
    - Cost tracking integration for API usage monitoring

Dependencies:
    - Used by: EnrichmentOrchestrator for data enrichment
    - Depends on: Individual extractor clients, enrichment contracts
    - External: Spotify, Google KG/Places, Tavily APIs

Example Usage:
    spotify_provider = SpotifyEnrichmentProvider(spotify_extractor)
    if spotify_provider.is_available():
        data = spotify_provider.enrich_entities(entities, config)

Performance Notes:
    - Spotify: ~500ms per artist, free within rate limits
    - Google KG: ~300ms per entity, free within quota
    - Google Places: ~400ms per venue, paid per request
    - Tavily: ~1-2s per search, free/paid tiers available
    - Concurrent processing where possible for performance
"""

import logging
from typing import List, Dict, Any, Optional

from de_onderbuik.enrichment.contracts import (
    EnrichmentProvider, EntityData, EnrichmentConfig,
    EnrichmentProviderError
)
from de_onderbuik.extractors.spotify_extractor import SpotifyExtractor, SpotifyAPIError
from de_onderbuik.extractors.google_kg_extractor import GoogleKGExtractor, APIKeyMissingError as KGAPIError
from de_onderbuik.extractors.google_places_extractor import GooglePlacesExtractor, APIKeyMissingError as PlacesAPIError
from de_onderbuik.extractors.tavily_extractor import TavilyExtractor, TavilyAPIError
from de_onderbuik.enrichment.venue_validator import VenueRelevanceValidator
# Removed tavily_crawl import - now using firecrawl for web scraping

# Configure logging
logger = logging.getLogger(__name__)

# ============================================================================
# SPOTIFY ENRICHMENT PROVIDER
# ============================================================================

class SpotifyEnrichmentProvider:
    """
    Spotify music metadata enrichment provider.
    
    Enriches musical performers and artists with comprehensive Spotify data
    including popularity, followers, genres, discography, and related artists.
    """
    
    def __init__(self, spotify_extractor: Optional[SpotifyExtractor]):
        """
        Initialize Spotify enrichment provider.
        
        @param spotify_extractor: Configured Spotify extractor instance
        """
        self.extractor = spotify_extractor
        self.logger = logging.getLogger(f"{__name__}.SpotifyProvider")
    
    def is_available(self) -> bool:
        """Check if Spotify provider is available and configured."""
        return self.extractor is not None
    
    def get_provider_name(self) -> str:
        """Get the name of this enrichment provider."""
        return "spotify"
    
    def enrich_entities(
        self, 
        entities: List[EntityData], 
        config: EnrichmentConfig
    ) -> Dict[str, Any]:
        """
        Enrich musical performers with Spotify metadata.
        
        @param entities: List of entities to enrich
        @param config: Enrichment configuration
        @return: Dictionary of Spotify enrichment data
        """
        if not self.is_available():
            self.logger.warning("Spotify extractor not available - skipping enrichment")
            return {}
        
        # Filter entities to focus on likely musical performers
        music_entities = self._filter_music_entities(entities)
        
        if not music_entities:
            self.logger.info("No musical entities found for Spotify enrichment")
            return {}
        
        self.logger.info(f"Enriching {len(music_entities)} entities with Spotify data")
        
        spotify_data = {}
        
        # Limit to configured number of searches
        priority_entities = music_entities[:config.spotify_search_limit]
        
        for entity in priority_entities:
            try:
                enrichment = self._enrich_single_entity(entity)
                if enrichment:
                    spotify_data[entity.name] = enrichment
                    self.logger.info(f"Successfully enriched {entity.name} with Spotify data")
                
            except SpotifyAPIError as e:
                self.logger.warning(f"Spotify API error for {entity.name}: {e}")
            except Exception as e:
                self.logger.exception(f"Unexpected error enriching {entity.name}: {e}")
        
        # Display Spotify results panel
        if spotify_data:
            try:
                from de_onderbuik.utils.rich_utils import get_console
                console = get_console()
                if console:
                    from rich.panel import Panel
                    
                    console.print("\n")
                    spotify_results = []
                    for entity_name, data in spotify_data.items():
                        summary = data.get('summary', {})
                        match_confidence = data.get('match_confidence', 'unknown')
                        popularity = summary.get('popularity', 0)
                        followers = summary.get('followers', 0)
                        genres = ', '.join(summary.get('genres', [])[:3])
                        top_track = summary.get('top_track', 'N/A')
                        
                        # Color based on match confidence
                        if match_confidence == 'exact':
                            color = 'bright_green'
                        elif popularity > 50:
                            color = 'bright_yellow'
                        else:
                            color = 'bright_red'
                        
                        spotify_results.append(
                            f"[{color}]🎤 {entity_name} → {summary.get('name', 'Unknown')}[/{color}]\n"
                            f"[white]   Match: {match_confidence.title()} | Popularity: {popularity}/100 | Followers: {followers:,}[/white]\n"
                            f"[cyan]   Genres: {genres}[/cyan]\n"
                            f"[white]   Top Track: {top_track}[/white]"
                        )
                    
                    spotify_text = "\n\n".join(spotify_results)
                    console.print(Panel(
                        spotify_text,
                        title=f"[bold blue]🎵 SPOTIFY ENRICHMENT ({len(spotify_data)} artists)[/bold blue]",
                        border_style="blue",
                        padding=(1, 2)
                    ))
            except Exception as e:
                logger.warning(f"Failed to display Spotify results panel: {e}")
        
        logger.info(f"Spotify enrichment completed: {len(spotify_data)} entities enriched")
        return spotify_data
    
    def _filter_music_entities(self, entities: List[EntityData]) -> List[EntityData]:
        """Filter entities to focus on likely musical performers."""
        music_entities = []
        
        for entity in entities:
            entity_name = entity.name.lower()
            entity_type = entity.entity_type.lower()
            
            # Prioritize entities that are likely to be musical performers
            is_likely_artist = (
                entity_type in ['performer', 'artist', 'entity'] or
                any(music_word in entity_name for music_word in [
                    'band', 'dj', 'mc', 'feat', 'ft', 'live', 'tour', 'concert'
                ]) or
                # Skip obviously non-musical entities
                not any(non_music_word in entity_name for non_music_word in [
                    'venue', 'theater', 'hall', 'club', 'bar', 'cafe', 'restaurant',
                    'street', 'road', 'avenue', 'building', 'center', 'festival'
                ])
            )
            
            if is_likely_artist:
                music_entities.append(entity)
        
        return music_entities
    
    def _enrich_single_entity(self, entity: EntityData) -> Optional[Dict[str, Any]]:
        """Enrich a single entity with Spotify data."""
        try:
            # Search for the artist on Spotify
            artists = self.extractor.search_artists(
                query=entity.name,
                limit=3,
                market="US"
            )
            
            if not artists:
                return None
            
            # Get the best match
            best_match = self._find_best_match(entity.name, artists)
            if not best_match:
                return None
            
            # Get comprehensive artist details
            artist_details = self.extractor.get_artist_details(
                best_match['id'],
                include_albums=True,
                include_top_tracks=True,
                include_related_artists=True,
                market="US"
            )
            
            return {
                'entity_info': entity.__dict__,
                'search_results': artists,
                'best_match': best_match,
                'detailed_info': artist_details,
                'match_confidence': 'exact' if best_match['name'].lower() == entity.name.lower() else 'fuzzy',
                'spotify_url': best_match.get('external_urls', {}).get('spotify', ''),
                'summary': {
                    'name': artist_details['name'],
                    'popularity': artist_details['popularity'],
                    'followers': artist_details['followers']['total'],
                    'genres': artist_details['genres'],
                    'top_track': artist_details.get('top_tracks', {}).get('tracks', [{}])[0].get('name', 'N/A') if artist_details.get('top_tracks', {}).get('tracks') else 'N/A',
                    'album_count': len(artist_details.get('albums', {}).get('items', [])),
                    'related_artists_count': len(artist_details.get('related_artists', {}).get('artists', []))
                }
            }
            
        except Exception as e:
            self.logger.exception(f"Failed to enrich {entity.name}: {e}")
            return None
    
    def _find_best_match(self, entity_name: str, artists: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        """Find the best matching artist from search results."""
        if not artists:
            return None
        
        # First priority: exact name match
        for artist in artists:
            if artist['name'].lower() == entity_name.lower():
                return artist
        
        # Second priority: high popularity artist
        for artist in artists:
            if artist['popularity'] > 50:
                return artist
        
        # Fallback: first result
        return artists[0]


# ============================================================================
# GOOGLE KNOWLEDGE GRAPH PROVIDER
# ============================================================================

class GoogleKGEnrichmentProvider:
    """Google Knowledge Graph enrichment provider for entity information."""
    
    def __init__(self, kg_extractor: Optional[GoogleKGExtractor]):
        """Initialize Google KG enrichment provider."""
        self.extractor = kg_extractor
        self.logger = logging.getLogger(f"{__name__}.GoogleKGProvider")
    
    def is_available(self) -> bool:
        """Check if Google KG provider is available."""
        return self.extractor is not None
    
    def get_provider_name(self) -> str:
        """Get provider name."""
        return "google_kg"
    
    def enrich_entities(
        self, 
        entities: List[EntityData], 
        config: EnrichmentConfig
    ) -> Dict[str, Any]:
        """Enrich entities with Google Knowledge Graph data."""
        if not self.is_available():
            self.logger.warning("Google KG extractor not available")
            return {}
        
        kg_data = {}
        
        # Limit KG searches to avoid quota issues
        target_entities = entities[:config.kg_search_limit]
        
        for entity in target_entities:
            try:
                kg_entities = self.extractor.extract_entities(
                    f"{entity.name} {entity.entity_type}", 
                    limit=2
                )
                
                if kg_entities:
                    kg_data[entity.name] = {
                        'entity_info': entity.__dict__,
                        'kg_results': kg_entities,
                        'top_result': kg_entities[0]
                    }
                    self.logger.info(f"Found KG data for: {entity.name}")
                    
            except Exception as e:
                self.logger.warning(f"KG search failed for {entity.name}: {e}")
        
        return kg_data


# ============================================================================
# GOOGLE PLACES PROVIDER
# ============================================================================

class GooglePlacesEnrichmentProvider:
    """Google Places enrichment provider for venue information with validation."""

    def __init__(self, places_extractor: Optional[GooglePlacesExtractor], openrouter_client: Optional[Any] = None):
        """Initialize Google Places enrichment provider."""
        self.extractor = places_extractor
        self.venue_validator = VenueRelevanceValidator(openrouter_client)
        self.logger = logging.getLogger(f"{__name__}.GooglePlacesProvider")
    
    def is_available(self) -> bool:
        """Check if Google Places provider is available."""
        return self.extractor is not None
    
    def get_provider_name(self) -> str:
        """Get provider name."""
        return "google_places"
    
    def enrich_entities(
        self,
        entities: List[EntityData],
        config: EnrichmentConfig,
        poster_text: str = "",
        vision_context: str = ""
    ) -> Dict[str, Any]:
        """Enrich venue entities with Google Places data and validation."""
        if not self.is_available():
            self.logger.warning("Google Places extractor not available")
            return {}

        places_data = {}

        # Focus on venue-type entities
        venue_entities = [e for e in entities if e.entity_type in ['venue', 'location']]

        for entity in venue_entities[:config.places_search_limit]:
            try:
                places = self.extractor.search_places(
                    entity.name,
                    max_results=config.max_places
                )

                if places:
                    # Validate each place for relevance
                    validated_places = self._validate_places_relevance(
                        places, poster_text, vision_context, entity.name
                    )

                    if validated_places:
                        places_data[entity.name] = {
                            'entity_info': entity.__dict__,
                            'places_results': validated_places,
                            'top_result': validated_places[0],
                            'validation_summary': {
                                'total_found': len(places),
                                'relevant_found': len(validated_places),
                                'validation_method': 'llm_context_aware' if self.venue_validator.client else 'keyword_fallback'
                            }
                        }
                        self.logger.info(f"Found {len(validated_places)}/{len(places)} relevant places for: {entity.name}")
                    else:
                        self.logger.info(f"No relevant places found for: {entity.name} (filtered out by validation)")

            except Exception as e:
                self.logger.warning(f"Places search failed for {entity.name}: {e}")

        return places_data

    def _validate_places_relevance(
        self,
        places: List[Dict[str, Any]],
        poster_text: str,
        vision_context: str,
        entity_name: str
    ) -> List[Dict[str, Any]]:
        """Validate places for relevance using LLM-based validation."""
        if not places:
            return []

        # Build location context from poster
        location_context = ""
        if poster_text:
            location_context = f"Poster context: {poster_text}"

        validated_places = []
        for place in places:
            try:
                place_name = place.get('name', '')

                # Validate venue relevance
                validation_result = self.venue_validator.validate_venue_relevance(
                    place_name,
                    poster_text,
                    vision_context,
                    location_context
                )

                if validation_result.is_relevant and validation_result.confidence > 0.4:  # Confidence threshold
                    # Add validation info to place data
                    place_with_validation = place.copy()
                    place_with_validation['_validation'] = {
                        'is_relevant': validation_result.is_relevant,
                        'confidence': validation_result.confidence,
                        'reasoning': validation_result.reasoning,
                        'validation_method': validation_result.validation_method
                    }
                    validated_places.append(place_with_validation)

                    self.logger.debug(f"Validated place '{place_name}' as relevant: {validation_result.reasoning}")
                else:
                    self.logger.debug(f"Filtered out place '{place_name}': confidence={validation_result.confidence:.2f}, reason: {validation_result.reasoning}")

            except Exception as e:
                self.logger.warning(f"Validation failed for place {place.get('name', 'unknown')}: {e}")
                # Include place if validation fails (better to include potentially relevant data)
                validated_places.append(place)

        return validated_places


# ============================================================================
# FIRECRAWL WEB ENRICHMENT PROVIDER - Clean single-page scraping
# ============================================================================

class FirecrawlWebEnrichmentProvider:
    """
    Web enrichment provider using Firecrawl for clean single-page scraping.
    
    Replaces the complex tavily_crawl approach with simple, efficient
    single-page content extraction using Firecrawl API.
    """
    
    def __init__(self, tavily_extractor: Optional[TavilyExtractor]):
        """Initialize Firecrawl web enrichment provider."""
        self.extractor = tavily_extractor  # For search, not crawling
        self.scraper = None

        # Initialize Firecrawl scraper with global cost tracker
        try:
            from de_onderbuik.scrapers.firecrawl_scraper import FirecrawlScraper
            from de_onderbuik.utils.cost_calculator import get_global_cost_tracker
            self.scraper = FirecrawlScraper(cost_calculator=get_global_cost_tracker())
            self.logger = logging.getLogger(f"{__name__}.FirecrawlProvider")
            self.logger.info("Firecrawl provider initialized for single-page scraping")
        except Exception as e:
            self.logger = logging.getLogger(f"{__name__}.FirecrawlProvider")
            self.logger.warning(f"Firecrawl scraper initialization failed: {e}")
            self.scraper = None
    
    def is_available(self) -> bool:
        """Check if Firecrawl provider is available."""
        return self.extractor is not None and self.scraper is not None
    
    def get_provider_name(self) -> str:
        """Get provider name."""
        return "firecrawl_web"
    
    def enrich_entities(
        self, 
        entities: List[EntityData], 
        config: EnrichmentConfig
    ) -> Dict[str, Any]:
        """Enrich entities with clean web scraping data."""
        if not self.is_available():
            self.logger.warning("Firecrawl services not available")
            return {}
        
        web_data = {}
        
        # Focus on performers and events for web search
        relevant_entities = [
            e for e in entities 
            if e.entity_type in ['performer', 'event', 'venue', 'organizer']
        ]
        
        for entity in relevant_entities[:config.web_search_limit]:
            try:
                web_results = self._enrich_with_firecrawl(entity, config)
                
                if web_results:
                    web_data[entity.name] = web_results
                    self.logger.info(f"Found scraped web data for: {entity.name}")
                    
            except Exception as e:
                self.logger.warning(f"Web scraping failed for {entity.name}: {e}")
        
        return web_data
    
    def _enrich_with_firecrawl(
        self, 
        entity: EntityData, 
        config: EnrichmentConfig
    ) -> Optional[Dict[str, Any]]:
        """Enrich entity using Firecrawl single-page scraping."""
        try:
            # Create context-aware search query
            search_query = self._build_search_query(entity)
            
            # Use Tavily search first to find relevant URLs
            search_results = self.extractor.extract_maximum_information(
                search_query,
                max_results=config.max_web_results,
                search_depth="basic"
            )
            
            if not search_results or not search_results.get('search_results'):
                return None
            
            # Extract URLs from search results for scraping
            urls_to_scrape = []
            for result in search_results['search_results'][:3]:  # Top 3 results
                if result.get('url'):
                    urls_to_scrape.append(result['url'])
            
            # Use Firecrawl to scrape the pages
            scraped_content = ""
            scraped_results = []
            if urls_to_scrape:
                scrape_results = self.scraper.scrape_multiple_urls(
                    urls=urls_to_scrape,
                    query=search_query,
                    max_urls=2  # Limit to 2 URLs for efficiency
                )
                
                for result in scrape_results:
                    if result['success'] and result['content']:
                        scraped_content += result['content'] + "\n\n"
                        scraped_results.append(result)
            
            return {
                'entity_info': entity.__dict__,
                'search_results': search_results,
                'scraped_content': scraped_content,
                'scraped_results': scraped_results,
                'content_length': len(scraped_content),
                'summary': search_results.get('ai_answer', {}).get('content', ''),
                'method': 'firecrawl_scraping'
            }
            
        except Exception as e:
            self.logger.warning(f"Firecrawl enrichment failed for {entity.name}: {e}")
            return None
    
    def _build_search_query(self, entity: EntityData) -> str:
        """Build context-aware search query for entity."""
        entity_name = entity.name
        entity_type = entity.entity_type
        
        if entity_type == 'performer':
            return f"{entity_name} band music tour concert artist"
        elif entity_type == 'venue':
            return f"{entity_name} venue location events concerts"
        elif entity_type == 'event':
            return f"{entity_name} event festival concert details"
        elif entity_type == 'organizer':
            return f"{entity_name} event organizer promoter"
        else:
            return f"{entity_name} music event"


# ============================================================================
# URL CONTENT PROVIDER
# ============================================================================

class URLContentProvider:
    """
    Provider for extracting content from URLs using Firecrawl.
    
    Uses Firecrawl for clean, efficient single-page content extraction
    without the complexity of multi-page crawling or redundant filtering.
    """
    
    def __init__(self, tavily_extractor: Optional[TavilyExtractor]):
        """Initialize URL content provider with Firecrawl capabilities."""
        self.extractor = tavily_extractor
        # Removed crawler - now using scraper
        
        # Initialize Firecrawl scraper if available
        try:
            from de_onderbuik.scrapers.firecrawl_scraper import FirecrawlScraper
            from de_onderbuik.utils.cost_calculator import get_global_cost_tracker
            self.scraper = FirecrawlScraper(cost_calculator=get_global_cost_tracker())
            self.logger = logging.getLogger(f"{__name__}.URLContentProvider")
            self.logger.info("URL content provider initialized with Firecrawl")
        except Exception as e:
            self.logger = logging.getLogger(f"{__name__}.URLContentProvider")
            self.logger.warning(f"Firecrawl initialization failed: {e}")
            self.scraper = None
    
    def is_available(self) -> bool:
        """Check if URL content provider is available."""
        return self.scraper is not None and self.scraper.is_available()
    
    def extract_content_from_urls(self, urls: List[str], query: str = "", poster_text: str = "", vision_context: str = "") -> str:
        """
        Extract and filter content from a list of URLs with context-aware LLM extraction.

        @param urls: List of URLs to extract content from
        @param query: Optional query context for relevance filtering
        @param poster_text: Original poster text for context
        @param vision_context: Vision context from poster analysis
        @return: Combined filtered content from all URLs
        """
        if not self.is_available() or not urls:
            return ""
        
        # Use Firecrawl for content extraction
        return self._extract_with_firecrawl(urls, query)
    
    def _extract_with_firecrawl(self, urls: List[str], query: str = "", poster_text: str = "", vision_context: str = "") -> str:
        """Extract content from URLs using Firecrawl with LLM-based filtering."""
        try:
            # Filter URLs using Firecrawl's built-in URL validation
            supported_urls = []
            for url in urls:
                from urllib.parse import urlparse
                # Add protocol if missing for proper parsing
                if not url.startswith(('http://', 'https://')):
                    url = 'https://' + url

                # Use Firecrawl's URL validation to check if supported
                if self.scraper.is_url_supported(url):
                    supported_urls.append(url)
                    self.logger.info(f"URL supported by Firecrawl: {url}")
                else:
                    self.logger.info(f"URL not supported by Firecrawl: {url}")

            if not supported_urls:
                self.logger.info("No supported URLs found for Firecrawl scraping")
                return ""

            self.logger.info(f"Extracting content from {len(supported_urls)} supported URLs with Firecrawl")

            # Use Firecrawl to scrape the URLs
            scrape_results = self.scraper.scrape_multiple_urls(
                urls=supported_urls[:3],  # Limit to first 3 URLs
                query=query,
                max_urls=3
            )

            # Combine successful results
            combined_raw_content = ""
            successful_extractions = 0

            for result in scrape_results:
                if result['success'] and result['content']:
                    combined_raw_content += result['content'] + "\n\n"
                    successful_extractions += 1

            # Apply LLM-based content extraction if we have raw content
            if combined_raw_content.strip():
                try:
                    # Import ContentFilter for LLM-based extraction
                    from de_onderbuik.scrapers.firecrawl_scraper import ContentFilter
                    from de_onderbuik.core.openrouter import OpenRouterClient

                    # Initialize OpenRouter client for LLM processing
                    openrouter_client = OpenRouterClient()
                    content_filter = ContentFilter(scraper=None, openrouter_client=openrouter_client)

                    # Use LLM-based extraction with context
                    filtered_result = content_filter.filter_content_with_llm(
                        combined_raw_content,
                        event_context=query,
                        poster_text=poster_text,
                        vision_context=vision_context
                    )

                    filtered_content = filtered_result['filtered_content']
                    extraction_method = filtered_result['filter_stats'].get('extraction_method', 'basic')

                    self.logger.info(f"Applied {extraction_method} content extraction: {len(filtered_content)} chars from {len(combined_raw_content)} chars")

                    if filtered_content.strip():
                        return filtered_content.strip()

                except Exception as e:
                    error_msg = f"CRITICAL: LLM content extraction failed: {e}. This is a bug and the program must exit."
                    self.logger.error(error_msg)
                    raise SystemExit(error_msg) from e

            # This should never be reached if LLM extraction fails
            self.logger.info(f"Successfully extracted content from {successful_extractions}/{len(urls)} URLs")
            return combined_raw_content.strip()

        except Exception as e:
            error_msg = f"CRITICAL: Firecrawl URL content extraction failed: {e}. This is a bug and the program must exit."
            self.logger.error(error_msg)
            raise SystemExit(error_msg) from e
