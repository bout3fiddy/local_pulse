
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
        config: EnrichmentConfig,
        seed_entities: Optional[List[Dict[str, Any]]] = None,
        event_context: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Enrich musical performers with targeted Spotify metadata.
        
        Only processes entities that are marked as is_musical=true in the vision model output.
        Returns minimal data: URL and top 3 songs for each entity.
        
        @param entities: List of entities to enrich (pre-filtered for musical entities)
        @param config: Enrichment configuration
        @param seed_entities: Seed entities from vision model (contains is_musical flag)
        @param event_context: Event context information
        @return: Dictionary of Spotify enrichment data with URL and top tracks
        """
        if not self.is_available():
            self.logger.warning("Spotify extractor not available - skipping enrichment")
            return {}
        
        # Entities should already be pre-filtered by orchestrator for is_musical=true
        if not entities:
            self.logger.info("No musical entities provided for Spotify enrichment")
            return {}
        
        self.logger.info(f"🎵 Enriching {len(entities)} musical entities with targeted Spotify data")
        
        spotify_data = {}
        
        # Process entities in parallel for better performance
        import concurrent.futures
        from concurrent.futures import ThreadPoolExecutor

        def enrich_spotify_entity_wrapper(entity):
            """Wrapper function for parallel Spotify processing."""
            try:
                enrichment = self._enrich_single_entity_minimal(entity)
                if enrichment:
                    return entity.name, enrichment
                return entity.name, None
            except SpotifyAPIError as e:
                self.logger.warning(f"Spotify API error for {entity.name}: {e}")
                return entity.name, None
            except Exception as e:
                self.logger.exception(f"Unexpected error enriching {entity.name}: {e}")
                return entity.name, None

        # Use parallel processing with limited workers to respect Spotify rate limits
        max_workers = min(3, len(entities))  # Limit to 3 concurrent Spotify calls
        
        try:
            with ThreadPoolExecutor(max_workers=max_workers) as executor:
                self.logger.info(f"Starting Spotify enrichment for {len(entities)} musical entities")
                
                # Submit all tasks
                future_to_entity = {
                    executor.submit(enrich_spotify_entity_wrapper, entity): entity
                    for entity in entities
                }
                
                # Process completed tasks
                for future in concurrent.futures.as_completed(future_to_entity):
                    entity = future_to_entity[future]
                    try:
                        entity_name, enrichment = future.result()
                        if enrichment:
                            spotify_data[entity_name] = enrichment
                    except Exception as e:
                        self.logger.warning(f"❌ Parallel Spotify processing failed for {entity.name}: {e}")
                        
        except Exception as e:
            self.logger.error(f"Spotify parallel execution failed, falling back to sequential processing: {e}")
            # Fallback to sequential processing
            for entity in entities:
                try:
                    enrichment = self._enrich_single_entity_minimal(entity)
                    if enrichment:
                        spotify_data[entity.name] = enrichment
                        self.logger.info(f"✅ Successfully enriched {entity.name} with Spotify data")
                except SpotifyAPIError as e:
                    self.logger.warning(f"❌ Spotify API error for {entity.name}: {e}")
                except Exception as e:
                    self.logger.exception(f"❌ Unexpected error enriching {entity.name}: {e}")
        
        self.logger.info(f"Spotify enrichment completed: {len(spotify_data)} entities")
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
    
    def _enrich_single_entity_minimal(self, entity: EntityData) -> Optional[Dict[str, Any]]:
        """
        Enrich a single entity with minimal Spotify data: URL and top 3 songs only.
        
        @param entity: Entity to enrich
        @return: Minimal Spotify data with URL and top tracks
        """
        try:
            # Search for the artist on Spotify
            artists = self.extractor.search_artists(
                query=entity.name,
                limit=3,
                market="US"
            )
            
            if not artists:
                self.logger.debug(f"No Spotify artists found for: {entity.name}")
                return None
            
            # Get the best match
            best_match = self._find_best_match(entity.name, artists)
            if not best_match:
                self.logger.debug(f"No good Spotify match found for: {entity.name}")
                return None
            
            # Get only top tracks (minimal API call)
            artist_details = self.extractor.get_artist_details(
                best_match['id'],
                include_albums=False,
                include_top_tracks=True,
                include_related_artists=False,
                market="US",
                max_albums=0,
                max_tracks=3
            )
            
            # Extract top 3 track names
            top_tracks = []
            if artist_details.get('top_tracks', {}).get('tracks'):
                for track in artist_details['top_tracks']['tracks'][:3]:
                    track_name = track.get('name', '')
                    if track_name:
                        top_tracks.append(track_name)
            
            # Return minimal data structure
            spotify_url = best_match.get('external_urls', {}).get('spotify', '')
            return {
                'spotify_url': spotify_url,
                'top_tracks': top_tracks,
                'match_confidence': 'exact' if best_match['name'].lower() == entity.name.lower() else 'fuzzy',
                'artist_name': best_match.get('name', entity.name)
            }
            
        except Exception as e:
            self.logger.exception(f"Failed to enrich {entity.name} with minimal Spotify data: {e}")
            return None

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
            
            # Get comprehensive artist details (limited to top 3 albums and tracks)
            artist_details = self.extractor.get_artist_details(
                best_match['id'],
                include_albums=True,
                include_top_tracks=True,
                include_related_artists=False,  # Skip related artists to reduce noise
                market="US",
                max_albums=3,
                max_tracks=3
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
                    'spotify_url': best_match.get('external_urls', {}).get('spotify', ''),
                    'albums': artist_details.get('albums', {}).get('items', [])[:3],  # Top 3 albums
                    'top_tracks': artist_details.get('top_tracks', {}).get('tracks', [])[:3]  # Top 3 tracks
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
        vision_context: str = "",
        seed_entities: Optional[List[Dict[str, Any]]] = None,
        event_context: Optional[Dict[str, Any]] = None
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

        if not places:
            return validated_places

        try:
            # Extract place names for batch validation
            place_names = [place.get('name', '') for place in places]

            # Use batch venue validation instead of individual calls
            validation_batch = self.venue_validator.validate_multiple_venues(
                place_names,
                poster_text,
                vision_context,
                location_context
            )

            # Process batch validation results
            for i, place in enumerate(places):
                if i < len(validation_batch.results):
                    validation_result = validation_batch.results[i]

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

                        self.logger.debug(f"Validated place '{place.get('name', '')}' as relevant: {validation_result.reasoning}")
                    else:
                        self.logger.debug(f"Filtered out place '{place.get('name', '')}': confidence={validation_result.confidence:.2f}, reason: {validation_result.reasoning}")
                else:
                    # Fallback: include place if validation didn't return enough results
                    self.logger.warning(f"No validation result for place {place.get('name', 'unknown')}, including by default")
                    validated_places.append(place)

            self.logger.info(f"Batch validation complete: {len(validated_places)}/{len(places)} places validated as relevant")

        except Exception as e:
            self.logger.warning(f"Batch validation failed, falling back to individual validation: {e}")
            # Fallback to individual validation if batch fails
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
            all_urls = []
            for result in search_results['search_results'][:3]:  # Top 3 results
                if result.get('url'):
                    all_urls.append(result['url'])

            # Filter URLs to only those supported by Firecrawl
            urls_to_scrape = []
            unsupported_urls = []
            for url in all_urls:
                if self.scraper.is_url_supported(url):
                    urls_to_scrape.append(url)
                    self.logger.info(f"URL supported by Firecrawl: {url}")
                else:
                    unsupported_urls.append(url)
                    self.logger.info(f"URL not supported by Firecrawl: {url}")

            # Log summary of URL filtering
            if unsupported_urls:
                self.logger.info(f"Filtered out {len(unsupported_urls)} unsupported URLs: {', '.join(unsupported_urls[:3])}")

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

            # Use fallback scraper for unsupported URLs
            if unsupported_urls and self.fallback_scraper:
                self.logger.info(f"Using fallback scraper for {len(unsupported_urls)} unsupported URLs")
                try:
                    fallback_results = self.fallback_scraper.scrape_multiple_urls(
                        urls=unsupported_urls,
                        query=search_query,
                        max_urls=2  # Limit to 2 URLs for efficiency
                    )

                    for result in fallback_results:
                        if result['success'] and result['content']:
                            scraped_content += result['content'] + "\n\n"
                            result['extraction_method'] = 'fallback_scraper'  # Mark as fallback result
                            scraped_results.append(result)

                    self.logger.info(f"Fallback scraper successfully processed {len(fallback_results)} URLs")
                except Exception as e:
                    self.logger.warning(f"Fallback scraper failed: {e}")
            
            return {
                'entity_info': entity.__dict__,
                'search_results': search_results,
                'scraped_content': scraped_content,
                'scraped_results': scraped_results,
                'content_length': len(scraped_content),
                'summary': search_results.get('ai_answer', {}).get('content', ''),
                'method': 'firecrawl_scraping_with_fallback' if self.fallback_scraper else 'firecrawl_scraping',
                'url_filtering': {
                    'total_urls_found': len(all_urls),
                    'supported_urls': len(urls_to_scrape),
                    'unsupported_urls': len(unsupported_urls),
                    'unsupported_urls_list': unsupported_urls,
                    'fallback_scraper_available': self.fallback_scraper is not None,
                    'fallback_scraper_used': len(unsupported_urls) > 0 and self.fallback_scraper is not None
                }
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
        """Initialize URL content provider with Firecrawl and fallback capabilities."""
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

        # Initialize fallback scraper if available
        try:
            from de_onderbuik.scrapers.fallback_scraper import FallbackScraper
            from de_onderbuik.utils.cost_calculator import get_global_cost_tracker
            self.fallback_scraper = FallbackScraper(cost_calculator=get_global_cost_tracker())
            self.logger.info("URL content provider initialized with fallback scraper")
        except Exception as e:
            self.fallback_scraper = None
            if self.scraper is None:
                self.logger = logging.getLogger(f"{__name__}.URLContentProvider")
                self.logger.warning(f"Fallback scraper initialization failed: {e}")
            else:
                self.logger.debug(f"Fallback scraper initialization failed: {e}")

    def is_available(self) -> bool:
        """Check if URL content provider is available."""
        return (self.scraper is not None and self.scraper.is_available()) or (self.fallback_scraper is not None)
    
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


# ============================================================================
# SOCIAL MEDIA ENRICHMENT PROVIDER
# ============================================================================

class SocialMediaEnrichmentProvider:
    """
    Social media enrichment provider using Tavily web search.

    Finds Instagram, Facebook, Twitter, TikTok, and other social media
    profiles and handles for performers, venues, and events through
    intelligent web search and content analysis.
    """

    def __init__(self, tavily_extractor: Optional[TavilyExtractor]):
        """
        Initialize social media enrichment provider.

        @param tavily_extractor: Configured Tavily extractor instance
        """
        self.extractor = tavily_extractor
        self.logger = logging.getLogger(f"{__name__}.SocialMediaProvider")

    def is_available(self) -> bool:
        """Check if social media provider is available and configured."""
        return self.extractor is not None

    def get_provider_name(self) -> str:
        """Get the name of this enrichment provider."""
        return "social_media"

    def enrich_entities(
        self,
        entities: List[EntityData],
        config: EnrichmentConfig,
        seed_entities: Optional[List[Dict[str, Any]]] = None,
        event_context: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Enrich entities with social media and high-level information for ALL entities.

        This provider now handles general entity enrichment to get:
        - Social media profiles and handles
        - High-level information about each entity
        - General context and background

        @param entities: List of entities to enrich (all entities)
        @param config: Enrichment configuration
        @param seed_entities: Seed entities from vision model
        @param event_context: Event context information
        @return: Dictionary of social media and general enrichment data
        """
        if not self.is_available():
            self.logger.warning("Tavily extractor not available - skipping social media enrichment")
            return {}

        if not entities:
            self.logger.info("No entities provided for social media enrichment")
            return {}

        self.logger.info(f"📱 Enriching {len(entities)} entities with social media and high-level info")

        social_media_data = {}

        # Process entities in parallel for better performance
        import concurrent.futures
        from concurrent.futures import ThreadPoolExecutor

        def enrich_single_entity_wrapper(entity):
            """Wrapper function for parallel processing."""
            try:
                enrichment = self._enrich_single_entity_comprehensive(entity)
                if enrichment:
                    return entity.name, enrichment
                return entity.name, None
            except Exception as e:
                self.logger.warning(f"Social media search failed for {entity.name}: {e}")
                return entity.name, None

        # Use parallel processing with optimized worker count
        max_workers = min(6, len(entities))  # Increase to 6 concurrent Tavily calls for better throughput
        
        try:
            with ThreadPoolExecutor(max_workers=max_workers) as executor:
                self.logger.info(f"Starting parallel social media enrichment for {len(entities)} entities")
                
                # Submit all tasks
                future_to_entity = {
                    executor.submit(enrich_single_entity_wrapper, entity): entity
                    for entity in entities
                }
                
                # Process completed tasks
                for future in concurrent.futures.as_completed(future_to_entity):
                    entity = future_to_entity[future]
                    try:
                        entity_name, enrichment = future.result()
                        if enrichment:
                            social_media_data[entity_name] = enrichment
                    except Exception as e:
                        self.logger.warning(f"❌ Parallel processing failed for {entity.name}: {e}")
                        
        except Exception as e:
            self.logger.error(f"Parallel execution failed, falling back to sequential processing: {e}")
            # Fallback to sequential processing
            for entity in entities:
                try:
                    enrichment = self._enrich_single_entity_comprehensive(entity)
                    if enrichment:
                        social_media_data[entity.name] = enrichment
                        self.logger.info(f"✅ Successfully enriched {entity.name} with social media and general data")
                except Exception as e:
                    self.logger.warning(f"❌ Social media search failed for {entity.name}: {e}")


        self.logger.info(f"Social media enrichment completed: {len(social_media_data)} entities")
        return social_media_data

    def _filter_social_media_entities(self, entities: List[EntityData]) -> List[EntityData]:
        """Filter entities to focus on those likely to have social media presence."""
        social_entities = []

        for entity in entities:
            entity_name = entity.name.lower()
            entity_type = entity.entity_type.lower()

            # Include performers, venues, events, and organizers
            if entity_type in ['performer', 'venue', 'event', 'organizer']:
                social_entities.append(entity)
            # Include entities with social media indicators in name
            elif any(social_indicator in entity_name for social_indicator in [
                '@', 'instagram', 'facebook', 'twitter', 'tiktok', 'social'
            ]):
                social_entities.append(entity)

        return social_entities

    def _enrich_single_entity_comprehensive(self, entity: EntityData) -> Optional[Dict[str, Any]]:
        """
        Enrich a single entity with comprehensive social media and high-level information.
        
        @param entity: Entity to enrich
        @return: Comprehensive data including social media and general information
        """
        try:
            # Build comprehensive search query for both social media and general info
            search_query = self._build_comprehensive_query(entity)

            # Search with Tavily for comprehensive content
            search_results = self.extractor.extract_maximum_information(
                search_query,
                max_results=8,  # Get good coverage for comprehensive info
                search_depth="advanced",
                topic="general"
            )

            if not search_results:
                self.logger.debug(f"No search results found for: {entity.name}")
                return None

            # Extract social media information
            social_media_info = self._extract_social_media_info(search_results, entity)
            
            # Extract high-level information from AI answer and search results
            high_level_info = self._extract_high_level_info(search_results, entity)

            return {
                'entity_name': entity.name,
                'entity_type': entity.entity_type,
                'social_platforms': social_media_info,
                'high_level_info': high_level_info,
                'search_query': search_query,
                'data_sources': len(search_results.get('search_results', []))
            }

        except Exception as e:
            self.logger.exception(f"Failed to enrich {entity.name} with comprehensive data: {e}")
            return None

    def _build_comprehensive_query(self, entity: EntityData) -> str:
        """Build comprehensive search query for both social media and general information."""
        entity_name = entity.name
        entity_type = entity.entity_type
        
        # Build context-aware search query that covers both social media and general info
        if entity_type == 'performer':
            return f'"{entity_name}" artist musician band instagram facebook twitter official website biography'
        elif entity_type == 'venue':
            return f'"{entity_name}" venue location instagram facebook twitter official website information'
        elif entity_type == 'event':
            return f'"{entity_name}" event festival instagram facebook twitter official website details'
        elif entity_type == 'organizer':
            return f'"{entity_name}" organizer promoter instagram facebook twitter official website company'
        else:
            return f'"{entity_name}" official instagram facebook twitter website information'

    def _extract_high_level_info(self, search_results: Dict[str, Any], entity: EntityData) -> str:
        """Extract high-level information about the entity from search results."""
        high_level_info = ""
        
        # First, try to get info from AI answer
        ai_answer = search_results.get('ai_answer', {})
        if ai_answer and ai_answer.get('content'):
            high_level_info = ai_answer['content']
        
        # If no AI answer, extract from search result snippets
        if not high_level_info:
            info_snippets = []
            for result in search_results.get('search_results', [])[:3]:  # Top 3 results
                content = result.get('content', '')
                if content and len(content) > 50:  # Only meaningful content
                    info_snippets.append(content)  # No truncation of snippets
            
            if info_snippets:
                high_level_info = " | ".join(info_snippets)
        
        # Clean up whitespace but don't limit length
        if high_level_info:
            # Remove excessive whitespace but keep full content
            high_level_info = " ".join(high_level_info.split())
        
        return high_level_info or f"No detailed information found for {entity.name}"

    def _enrich_single_entity(self, entity: EntityData) -> Optional[Dict[str, Any]]:
        """Enrich a single entity with social media data."""
        try:
            # Build targeted search query for social media
            search_query = self._build_social_media_query(entity)

            # Search with Tavily for social media content
            search_results = self.extractor.extract_maximum_information(
                search_query,
                max_results=10,  # Get more results for social media
                search_depth="advanced",
                topic="general"
            )

            if not search_results:
                return None

            # Extract and analyze social media links
            social_media_info = self._extract_social_media_info(search_results, entity)

            if social_media_info:
                return {
                    'entity_info': entity.__dict__,
                    'search_query': search_query,
                    'search_results': search_results,
                    'platforms': social_media_info,
                    'summary': self._build_social_summary(social_media_info)
                }

            return None

        except Exception as e:
            self.logger.exception(f"Failed to enrich {entity.name} with social media: {e}")
            return None

    def _build_social_media_query(self, entity: EntityData) -> str:
        """Build targeted search query for finding social media profiles."""
        entity_name = entity.name
        entity_type = entity.entity_type

        # Build context-aware search query
        if entity_type == 'performer':
            return f'"{entity_name}" instagram facebook twitter tiktok official social media music artist band'
        elif entity_type == 'venue':
            return f'"{entity_name}" instagram facebook twitter official social media venue location'
        elif entity_type == 'event':
            return f'"{entity_name}" instagram facebook twitter tiktok official event festival'
        elif entity_type == 'organizer':
            return f'"{entity_name}" instagram facebook twitter official promoter organizer'
        else:
            return f'"{entity_name}" instagram facebook twitter tiktok official social media'

    def _extract_social_media_info(self, search_results: Dict[str, Any], entity: EntityData) -> Dict[str, Any]:
        """Extract social media information from search results."""
        platforms = {
            'instagram': {'found': False, 'url': None, 'handle': None, 'confidence': 0.0},
            'facebook': {'found': False, 'url': None, 'handle': None, 'confidence': 0.0},
            'twitter': {'found': False, 'url': None, 'handle': None, 'confidence': 0.0},
            'tiktok': {'found': False, 'url': None, 'handle': None, 'confidence': 0.0},
            'youtube': {'found': False, 'url': None, 'handle': None, 'confidence': 0.0},
            'other': {'found': False, 'url': None, 'platform': None, 'confidence': 0.0}
        }

        # Extract URLs from search results
        all_urls = []
        for result in search_results.get('search_results', []):
            url = result.get('url', '')
            if url:
                all_urls.append(url)
            # Also check content for social media mentions
            content = (result.get('content') or '') + (result.get('raw_content') or '')
            if content:
                all_urls.extend(self._extract_social_urls_from_text(content))

        # Process URLs to identify social media platforms
        for url in all_urls:
            self._categorize_social_url(url, platforms, entity)

        return platforms

    def _extract_social_urls_from_text(self, text: str) -> List[str]:
        """Extract social media URLs from text content."""
        import re

        social_patterns = [
            r'https?://(?:www\.)?instagram\.com/[^\s\n\r]+',
            r'https?://(?:www\.)?facebook\.com/[^\s\n\r]+',
            r'https?://(?:www\.)?twitter\.com/[^\s\n\r]+',
            r'https?://(?:www\.)?tiktok\.com/[^\s\n\r]+',
            r'https?://(?:www\.)?youtube\.com/[^\s\n\r]+',
            r'https?://[^\s\n\r]+\.instagram\.com/[^\s\n\r]*',
            r'https?://[^\s\n\r]+\.facebook\.com/[^\s\n\r]*',
            r'https?://[^\s\n\r]+\.twitter\.com/[^\s\n\r]*',
            r'https?://[^\s\n\r]+\.tiktok\.com/[^\s\n\r]*',
            r'https?://[^\s\n\r]+\.youtube\.com/[^\s\n\r]*',
            # Handle patterns
            r'@[a-zA-Z0-9_]{1,15}',
            # Instagram web URLs
            r'instagram\.com/[^\s\n\r]+',
            r'fb\.com/[^\s\n\r]+',
            r'twitter\.com/[^\s\n\r]+',
            r'linkedin\.com/[^\s\n\r]+'
        ]

        found_urls = []
        text_lower = text.lower()

        for pattern in social_patterns:
            matches = re.findall(pattern, text_lower)
            for match in matches:
                # Normalize the URL
                normalized_url = self._normalize_social_url(match)
                if normalized_url:
                    found_urls.append(normalized_url)

        return list(set(found_urls))  # Remove duplicates

    def _categorize_social_url(self, url: str, platforms: Dict[str, Any], entity: EntityData) -> None:
        """Categorize a URL by social media platform."""
        url_lower = url.lower()

        # Instagram detection
        if 'instagram.com' in url_lower or 'instagr.am' in url_lower:
            if not platforms['instagram']['found']:
                platforms['instagram']['found'] = True
                platforms['instagram']['url'] = url
                platforms['instagram']['handle'] = self._extract_instagram_handle(url)
                platforms['instagram']['confidence'] = 0.9

        # Facebook detection
        elif 'facebook.com' in url_lower or 'fb.com' in url_lower:
            if not platforms['facebook']['found']:
                platforms['facebook']['found'] = True
                platforms['facebook']['url'] = url
                platforms['facebook']['handle'] = self._extract_facebook_handle(url)
                platforms['facebook']['confidence'] = 0.9

        # Twitter detection
        elif 'twitter.com' in url_lower or 'x.com' in url_lower:
            if not platforms['twitter']['found']:
                platforms['twitter']['found'] = True
                platforms['twitter']['url'] = url
                platforms['twitter']['handle'] = self._extract_twitter_handle(url)
                platforms['twitter']['confidence'] = 0.9

        # TikTok detection
        elif 'tiktok.com' in url_lower:
            if not platforms['tiktok']['found']:
                platforms['tiktok']['found'] = True
                platforms['tiktok']['url'] = url
                platforms['tiktok']['handle'] = self._extract_tiktok_handle(url)
                platforms['tiktok']['confidence'] = 0.9

        # YouTube detection
        elif 'youtube.com' in url_lower:
            if not platforms['youtube']['found']:
                platforms['youtube']['found'] = True
                platforms['youtube']['url'] = url
                platforms['youtube']['handle'] = self._extract_youtube_handle(url)
                platforms['youtube']['confidence'] = 0.8

        # Other social media platforms
        elif any(platform in url_lower for platform in [
            'linkedin.com', 'snapchat.com', 'pinterest.com', 'reddit.com',
            'discord.gg', 'twitch.tv', 'soundcloud.com', 'spotify.com'
        ]):
            if not platforms['other']['found']:
                platforms['other']['found'] = True
                platforms['other']['url'] = url
                platforms['other']['platform'] = self._identify_social_platform(url)
                platforms['other']['confidence'] = 0.7

    def _extract_instagram_handle(self, url: str) -> Optional[str]:
        """Extract Instagram handle from URL."""
        import re
        match = re.search(r'instagram\.com/([^/?]+)', url.lower())
        return match.group(1) if match else None

    def _extract_facebook_handle(self, url: str) -> Optional[str]:
        """Extract Facebook handle from URL."""
        import re
        match = re.search(r'facebook\.com/([^/?]+)', url.lower())
        return match.group(1) if match else None

    def _extract_twitter_handle(self, url: str) -> Optional[str]:
        """Extract Twitter handle from URL."""
        import re
        match = re.search(r'twitter\.com/([^/?]+)', url.lower())
        return match.group(1) if match else None

    def _extract_tiktok_handle(self, url: str) -> Optional[str]:
        """Extract TikTok handle from URL."""
        import re
        match = re.search(r'tiktok\.com/@([^/?]+)', url.lower())
        return match.group(1) if match else None

    def _extract_youtube_handle(self, url: str) -> Optional[str]:
        """Extract YouTube handle from URL."""
        import re
        match = re.search(r'youtube\.com/(?:c|channel|user)/([^/?]+)', url.lower())
        return match.group(1) if match else None

    def _identify_social_platform(self, url: str) -> str:
        """Identify the social media platform from URL."""
        url_lower = url.lower()
        if 'linkedin.com' in url_lower:
            return 'LinkedIn'
        elif 'snapchat.com' in url_lower:
            return 'Snapchat'
        elif 'pinterest.com' in url_lower:
            return 'Pinterest'
        elif 'reddit.com' in url_lower:
            return 'Reddit'
        elif 'discord.gg' in url_lower:
            return 'Discord'
        elif 'twitch.tv' in url_lower:
            return 'Twitch'
        elif 'soundcloud.com' in url_lower:
            return 'SoundCloud'
        elif 'spotify.com' in url_lower:
            return 'Spotify'
        else:
            return 'Other'

    def _normalize_social_url(self, url: str) -> str:
        """Normalize social media URL format."""
        url = url.strip()

        # Add protocol if missing
        if not url.startswith('http'):
            if url.startswith('www.'):
                url = 'https://' + url
            elif url.startswith('@'):
                url = 'https://instagram.com/' + url[1:]
            elif any(platform in url for platform in ['instagram.com', 'facebook.com', 'twitter.com', 'tiktok.com']):
                url = 'https://' + url
            else:
                url = 'https://' + url

        # Remove trailing punctuation
        url = url.rstrip('.,;:!?')

        return url

    def _build_social_summary(self, platforms: Dict[str, Any]) -> str:
        """Build a summary of found social media platforms."""
        found_platforms = []
        for platform, info in platforms.items():
            if info.get('found'):
                if info.get('handle'):
                    found_platforms.append(f"{platform.title()} (@{info['handle']})")
                elif info.get('platform'):
                    found_platforms.append(f"{info['platform']}")
                else:
                    found_platforms.append(f"{platform.title()}")

        if found_platforms:
            return f"Found social media: {', '.join(found_platforms)}"
        else:
            return "No social media profiles found"


class GoogleCSESocialMediaEnrichmentProvider:
    """
    Social media enrichment provider using Google Custom Search + Gemini AI synthesis.

    Replaces Tavily with Google CSE + Gemini for cost-effective entity enrichment
    while maintaining equivalent functionality and output quality.
    """

    def __init__(self, google_cse_extractor):
        """
        Initialize Google CSE social media enrichment provider.

        @param google_cse_extractor: Configured Google Custom Search extractor instance
        """
        self.extractor = google_cse_extractor
        self.logger = logging.getLogger(f"{__name__}.GoogleCSESocialMediaProvider")

    def is_available(self) -> bool:
        """Check if Google CSE provider is available and configured."""
        return self.extractor is not None and self.extractor.ai_synthesis_available

    def get_provider_name(self) -> str:
        """Get the name of this enrichment provider."""
        return "social_media"  # Use same name as Tavily for compatibility

    def enrich_entities(
        self,
        entities: List[EntityData],
        config: EnrichmentConfig,
        seed_entities: Optional[List[Dict[str, Any]]] = None,
        event_context: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Enrich entities with social media and comprehensive information using Google CSE + Gemini.
        
        Uses parallel processing to significantly speed up Google Custom Search calls.

        @param entities: List of entities to enrich
        @param config: Enrichment configuration
        @param seed_entities: Seed entities from vision model
        @param event_context: Event context information
        @return: Dictionary of enrichment data
        """
        if not self.is_available():
            self.logger.warning("Google CSE extractor not available - skipping social media enrichment")
            return {}

        if not entities:
            return {}

        # Use parallel processing for Google Custom Search calls
        import concurrent.futures
        from concurrent.futures import ThreadPoolExecutor
        import time
        
        start_time = time.time()
        self.logger.info(f"🚀 Starting PARALLEL Google CSE enrichment for {len(entities)} entities")

        def enrich_single_entity(entity):
            """Process a single entity with Google CSE + Gemini synthesis with thread-safe client."""
            entity_name = entity.name
            entity_type = entity.entity_type or "Unknown"
            
            # Create thread-safe Google CSE extractor instance for this thread
            # This is required because httplib2.Http() objects are NOT thread-safe
            try:
                from de_onderbuik.extractors.google_custom_search_extractor import GoogleCustomSearchExtractor
                thread_safe_extractor = GoogleCustomSearchExtractor()
            except Exception as e:
                self.logger.error(f"Failed to create thread-safe Google CSE extractor for '{entity_name}': {e}")
                raise RuntimeError(f"Thread-safe extractor creation failed for '{entity_name}': {e}") from e
            
            # Retry logic for network failures
            max_retries = 3
            for attempt in range(max_retries):
                try:
                    # Create comprehensive search query
                    query = self._create_enrichment_query(entity, event_context)
                    
                    # Use AI synthesis for comprehensive enrichment with thread-safe extractor
                    result = thread_safe_extractor.search_with_ai_synthesis(
                        query=query,
                        entity_name=entity_name,
                        entity_type=entity_type,
                        num_results=10
                    )
                    # If successful, break out of retry loop
                    break
                    
                except Exception as e:
                    error_msg = str(e).lower()
                    is_network_error = any(keyword in error_msg for keyword in [
                        'ssl', 'connection', 'timeout', 'network', 'socket', 'record layer failure',
                        'readline', 'nonetype'
                    ])
                    
                    if is_network_error and attempt < max_retries - 1:
                        # Wait with exponential backoff before retry
                        wait_time = (attempt + 1) * 2  # 2s, 4s, 6s
                        self.logger.warning(f"🔄 Network error for '{entity_name}' (attempt {attempt + 1}/{max_retries}): {e}. Retrying in {wait_time}s...")
                        time.sleep(wait_time)
                        continue
                    else:
                        # Non-network error or max retries exceeded - let it fail
                        raise
                
            # Extract enrichment data
            entity_data = result.get("entity", {})
            enrichment_data = entity_data.get("enrichment_data", {})
            
            # Structure the enrichment result to match Tavily format expected by extract.py
            social_media_links = entity_data.get("social_media", {})
            
            # Filter and convert social media links to the format expected by extract.py
            # Only include relevant platforms: Instagram, TikTok, YouTube, Snapchat, Facebook profiles, websites
            relevant_platforms = ["instagram", "tiktok", "youtube", "snapchat", "facebook", "website"]
            social_platforms = {}
            
            for platform, url in social_media_links.items():
                if platform in relevant_platforms and url:
                    # Additional filtering for Facebook to exclude groups/posts
                    if platform == "facebook":
                        if "/groups/" in url.lower() or "/posts/" in url.lower() or "/photo.php" in url.lower():
                            continue  # Skip Facebook groups and posts
                    
                    social_platforms[platform] = {
                        "found": True,
                        "url": url,
                        "platform": platform
                    }
            
            enrichment_result = {
                # Format expected by extract.py lines 708-734
                "social_platforms": social_platforms,
                "high_level_info": entity_data.get("description", ""),
                
                # Additional Google CSE specific data
                "entity_type": entity_data.get("entity_type", entity_type),
                "confidence": entity_data.get("confidence", 0.0),
                "insights": entity_data.get("insights", ""),
                "is_musical": entity_data.get("is_musical", False),
                "key_facts": enrichment_data.get("key_facts", []),
                "location_info": enrichment_data.get("location_info", {}),
                "temporal_info": enrichment_data.get("temporal_info", {}),
                "specialization": enrichment_data.get("specialization", []),
                "notable_associations": enrichment_data.get("notable_associations", []),
                "provider": "google_cse_gemini",
                "ai_generated_summary": result.get("ai_generated_summary", {}),
                "search_query": query  # Include search query for debugging
            }
            
            self.logger.info(f"✅ Successfully enriched '{entity_name}' with Google CSE + Gemini")
            return entity_name, enrichment_result

        # Execute parallel Google Custom Search calls with optimized worker count
        # Use min(6, len(entities)) for better parallelism now that thread-safety is resolved
        # Each worker gets its own Google CSE client instance to avoid httplib2 thread-safety issues
        max_workers = min(6, len(entities))
        enrichment_results = {}
        
        try:
            with ThreadPoolExecutor(max_workers=max_workers) as executor:
                # Submit all entity enrichment tasks
                future_to_entity = {
                    executor.submit(enrich_single_entity, entity): entity 
                    for entity in entities
                }
                
                # Process completed tasks as they finish
                for future in concurrent.futures.as_completed(future_to_entity):
                    entity = future_to_entity[future]
                    try:
                        entity_name, enrichment_result = future.result()
                        enrichment_results[entity_name] = enrichment_result
                    except Exception as e:
                        # Re-raise the exception to maintain fail-fast behavior
                        self.logger.error(f"❌ Parallel enrichment failed for {entity.name}: {e}")
                        raise RuntimeError(f"Parallel Google CSE enrichment failed for {entity.name}: {e}") from e
            
            total_time = time.time() - start_time
            self.logger.info(f"🎯 PARALLEL Google CSE enrichment completed in {total_time:.2f}s for {len(entities)} entities (avg: {total_time/len(entities):.2f}s per entity)")
            
        except Exception as e:
            total_time = time.time() - start_time
            self.logger.error(f"❌ Parallel Google CSE enrichment failed after {total_time:.2f}s: {e}")
            raise RuntimeError(f"Parallel Google CSE enrichment execution failed: {e}") from e

        # Return enrichment results directly (not wrapped) to match Tavily format
        return enrichment_results

    def _create_enrichment_query(self, entity: EntityData, event_context: Optional[Dict[str, Any]]) -> str:
        """
        Create optimized search query: <entity name> <entity_type> <location>
        
        @param entity: Entity to create query for
        @param event_context: Event context for location information
        @return: Optimized search query in format: name + type + location
        """
        query_parts = [entity.name]
        
        # Add entity type (simplified)
        if entity.entity_type:
            entity_type_lower = entity.entity_type.lower()
            if entity_type_lower in ["artist", "person"]:
                query_parts.append("artist")
            elif entity_type_lower == "venue":
                query_parts.append("venue")
            elif entity_type_lower in ["event", "festival"]:
                query_parts.append("event")
            elif entity_type_lower in ["organization", "collective", "group"]:
                query_parts.append("organization")
            else:
                query_parts.append(entity.entity_type)
        
        # Add location (city name) from event context or default to Netherlands
        location_added = False
        if event_context:
            location = event_context.get("location", "")
            # Also check in other event context fields
            all_location_text = f"{location} {event_context.get('events', [{}])[0].get('location', '') if event_context.get('events') else ''}".lower()
            
            if "utrecht" in all_location_text:
                query_parts.append("Utrecht")
                location_added = True
            elif "amsterdam" in all_location_text:
                query_parts.append("Amsterdam")
                location_added = True
            elif "rotterdam" in all_location_text:
                query_parts.append("Rotterdam")
                location_added = True
        
        # Default to Netherlands if no specific city found
        if not location_added:
            query_parts.append("Netherlands")
        
        return " ".join(query_parts)
