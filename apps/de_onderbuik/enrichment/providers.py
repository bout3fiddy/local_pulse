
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
from difflib import SequenceMatcher
from typing import Any, Optional, List

from apps.de_onderbuik.enrichment.contracts import (
    EnrichmentConfig,
    EntityData,
)
from apps.de_onderbuik.enrichment.specialized_enrichers import SpecializedEnricher
from apps.de_onderbuik.enrichment.venue_validator import VenueRelevanceValidator
from apps.de_onderbuik.extractors.google_kg_extractor import GoogleKGExtractor
from apps.de_onderbuik.extractors.google_places_extractor import GooglePlacesExtractor
from apps.de_onderbuik.extractors.spotify_extractor import SpotifyAPIError, SpotifyExtractor

# TavilyExtractor import removed - no longer used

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

    def __init__(
        self, 
        spotify_extractor: Optional[SpotifyExtractor],
        specialized_enrichers: Optional[List[SpecializedEnricher]] = None
    ):
        """
        Initialize Spotify enrichment provider.

        @param spotify_extractor: Configured Spotify extractor instance
        @param specialized_enrichers: Optional list of specialized enrichers (e.g., Metal Archives)
        """
        self.extractor = spotify_extractor
        self.specialized_enrichers = specialized_enrichers or []
        self.logger = logging.getLogger(f"{__name__}.SpotifyProvider")

    def is_available(self) -> bool:
        """Check if Spotify provider is available and configured."""
        return self.extractor is not None

    def get_provider_name(self) -> str:
        """Get the name of this enrichment provider."""
        return "spotify"

    def enrich_entities(
        self,
        entities: list[EntityData],
        config: EnrichmentConfig,
        seed_entities: Optional[list[dict[str, Any]]] = None,
        event_context: Optional[dict[str, Any]] = None
    ) -> dict[str, Any]:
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
                enrichment = self._enrich_single_entity_minimal(entity, event_context)
                if enrichment:
                    return entity.name, enrichment
                return entity.name, None
            except SpotifyAPIError as e:
                self.logger.error(f"Spotify API error for {entity.name}: {e}")
                raise
            except Exception as e:
                self.logger.error(f"Unexpected error enriching {entity.name}: {e}")
                raise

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
                        self.logger.error(f"❌ Parallel Spotify processing failed for {entity.name}: {e}")
                        raise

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
                    self.logger.error(f"❌ Spotify API error for {entity.name}: {e}")
                    raise
                except Exception as e:
                    self.logger.error(f"❌ Unexpected error enriching {entity.name}: {e}")
                    raise

        self.logger.info(f"Spotify enrichment completed: {len(spotify_data)} entities")
        return spotify_data

    def _filter_music_entities(self, entities: list[EntityData]) -> list[EntityData]:
        """Filter entities to focus on likely musical performers."""
        music_entities = []

        for entity in entities:
            entity_name = entity.name.lower()
            entity_type = entity.entity_type.lower()

            # Prioritize entities that are likely to be musical performers
            # FIXED: Don't assume all "artist" entities are musical - check is_musical flag or specific musical types
            is_likely_musical = (
                entity_type in ['performer', 'musician', 'band'] or  # Explicitly musical types
                any(music_word in entity_name for music_word in [
                    'band', 'dj', 'mc', 'feat', 'ft', 'live', 'tour', 'concert'
                ]) or
                # Skip obviously non-musical entities
                not any(non_music_word in entity_name for non_music_word in [
                    'venue', 'theater', 'hall', 'club', 'bar', 'cafe', 'restaurant',
                    'street', 'road', 'avenue', 'building', 'center', 'festival'
                ])
            )

            if is_likely_musical:
                music_entities.append(entity)

        return music_entities

    def _enrich_single_entity_minimal(
        self, 
        entity: EntityData,
        event_context: Optional[dict[str, Any]] = None
    ) -> Optional[dict[str, Any]]:
        """
        Enrich a single entity with minimal Spotify data: URL and top 3 songs only.
        
        Now uses specialized enrichers (e.g., Metal Archives) for context-aware search.

        @param entity: Entity to enrich
        @param event_context: Event context including vision analysis
        @return: Minimal Spotify data with URL and top tracks
        """
        try:
            # NEW: Query specialized enrichers first
            specialized_data = self._query_specialized_enrichers(entity.name, event_context)
            
            # Build context-aware search query
            if specialized_data:
                # Use hints from specialized enricher
                query = self._build_query_with_hints(entity.name, specialized_data['hints'])
                self.logger.info(f"🔍 Spotify search with specialized hints: '{query}'")
            else:
                # Fallback to generic query (can be enhanced later with vision context)
                query = entity.name
                self.logger.debug(f"🔍 Spotify search (no specialized enricher): '{query}'")
            
            # Search for the artist on Spotify (include external URLs)
            artists = self.extractor.search_artists(
                query=query,
                limit=7,  # Increased for better matching
                market="US",
                include_external=True
            )

            if not artists:
                self.logger.debug(f"No Spotify artists found for: {entity.name}")
                return None

            # Get the best match (with specialized validation if available)
            best_match = self._find_best_match(
                entity.name, 
                artists,
                event_context,
                specialized_data
            )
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

            # Extract top 3 tracks with URLs and embed data
            top_tracks = []
            if artist_details.get('top_tracks', {}).get('tracks'):
                for track in artist_details['top_tracks']['tracks'][:3]:
                    track_data = {
                        'name': track.get('name', ''),
                        'url': track.get('external_urls', {}).get('spotify', ''),
                        'embed_url': track.get('embed_urls', {}).get('spotify_embed', ''),
                        'id': track.get('id', ''),
                        'popularity': track.get('popularity', 0)
                    }
                    top_tracks.append(track_data)

            # Return data structure with genres
            spotify_url = best_match.get('external_urls', {}).get('spotify', '')
            genres = artist_details.get('genres', [])
            
            return {
                'url': spotify_url,
                'top_tracks': top_tracks,
                'genres': genres,
                'followers': artist_details.get('followers', {}).get('total', 0),
                'popularity': artist_details.get('popularity', 0)
            }

        except Exception as e:
            self.logger.error(f"Failed to enrich {entity.name} with minimal Spotify data: {e}")
            raise

    def _enrich_single_entity(self, entity: EntityData) -> Optional[dict[str, Any]]:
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
            self.logger.error(f"Failed to enrich {entity.name}: {e}")
            raise

    def _query_specialized_enrichers(
        self,
        entity_name: str,
        event_context: Optional[dict[str, Any]]
    ) -> Optional[dict[str, Any]]:
        """
        Query specialized enrichers for entity data.
        
        @param entity_name: Name of entity
        @param event_context: Event context with vision analysis
        @return: Enriched data with hints or None
        """
        if not self.specialized_enrichers or not event_context:
            return None
        
        vision_context = event_context.get('vision_context', {})
        
        # Find applicable enrichers
        for enricher in self.specialized_enrichers:
            confidence = enricher.is_applicable(vision_context)
            
            if confidence > 0.3:  # Activation threshold
                self.logger.info(
                    f"🎯 Activating {enricher.name} enricher "
                    f"(confidence={confidence:.2f})"
                )
                
                # Query the enricher
                result = enricher.enrich_entity(entity_name)
                
                if result:
                    # Get search hints
                    hints = enricher.get_search_hints(entity_name, result)
                    
                    return {
                        'data': result,
                        'hints': hints,
                        'enricher': enricher.name
                    }
        
        return None
    
    def _build_query_with_hints(
        self,
        entity_name: str,
        hints: dict[str, Any]
    ) -> str:
        """
        Build Spotify search query using hints from specialized enricher.
        
        @param entity_name: Entity name
        @param hints: Search hints from specialized enricher
        @return: Context-aware search query
        """
        parts = [entity_name]
        
        # Add genre keywords if provided
        genre_keywords = hints.get('genre_keywords', [])
        if genre_keywords:
            # Use top 1-2 most specific keywords
            parts.extend(genre_keywords[:2])
        
        return ' '.join(parts)
    
    def _find_best_match(
        self,
        entity_name: str,
        artists: list[dict[str, Any]],
        event_context: Optional[dict[str, Any]] = None,
        specialized_data: Optional[dict[str, Any]] = None
    ) -> Optional[dict[str, Any]]:
        """
        Find best matching artist using similarity-based scoring.
        
        Replaces broken popularity fallback with intelligent matching that considers:
        - Name similarity (fuzzy matching)
        - Genre alignment with event context
        - Validation against specialized enricher data
        - Popularity as minor tiebreaker only
        
        @param entity_name: Name to match against
        @param artists: List of Spotify artist candidates
        @param event_context: Event context for genre validation
        @param specialized_data: Optional data from specialized enricher
        @return: Best matching artist or None
        """
        if not artists:
            return None

        # First priority: exact name match
        for artist in artists:
            if artist['name'].lower() == entity_name.lower():
                self.logger.debug(f"✓ Exact match found: {artist['name']}")
                return artist

        # Second priority: Similarity-based scoring
        scored_artists = []
        
        for artist in artists:
            score = self._score_candidate(
                entity_name,
                artist,
                event_context,
                specialized_data
            )
            scored_artists.append((score, artist))
        
        # Sort by score
        scored_artists.sort(reverse=True, key=lambda x: x[0])
        
        # Log top candidates for debugging
        if scored_artists:
            self.logger.debug(f"Top Spotify candidates for '{entity_name}':")
            for i, (score, artist) in enumerate(scored_artists[:3], 1):
                self.logger.debug(
                    f"  {i}. {artist.get('name', 'Unknown'):30} "
                    f"Score: {score:.2f} "
                    f"Pop: {artist.get('popularity', 0):2d}"
                )
        
        # Return best match if above threshold AND passes validation
        best_score, best_artist = scored_artists[0]
        
        # Threshold: 0.6 for similarity-based matching
        if best_score >= 0.6:
            # Additional validation: If specialized enricher provided genre data,
            # ensure the match actually has relevant genres
            if self._validate_genre_match(best_artist, specialized_data):
                self.logger.info(
                    f"✓ Selected: {best_artist.get('name')} (score={best_score:.2f})"
                )
                return best_artist
            else:
                self.logger.warning(
                    f"✗ Match rejected: {best_artist.get('name')} has genres "
                    f"{best_artist.get('genres', [])} which don't match specialized enricher"
                )
                return None
        else:
            self.logger.debug(
                f"✗ No good match (best score: {best_score:.2f} < 0.6 threshold)"
            )
            return None
    
    def _validate_genre_match(
        self,
        artist: dict[str, Any],
        specialized_data: Optional[dict[str, Any]]
    ) -> bool:
        """
        Validate that artist genres match specialized enricher expectations.
        
        If specialized enricher says "doom metal", but artist has no metal genres,
        reject the match even if name similarity is high.
        
        @param artist: Spotify artist data
        @param specialized_data: Data from specialized enricher
        @return: True if genres match or no validation needed
        """
        # If no specialized data, no validation needed
        if not specialized_data or 'hints' not in specialized_data:
            return True
        
        hints = specialized_data['hints']
        genre_keywords = hints.get('genre_keywords', [])
        
        # If no genre keywords to validate against, accept
        if not genre_keywords:
            return True
        
        artist_genres = artist.get('genres', [])
        
        # If artist has no genres, we can't validate
        # In this case, be conservative: reject if we have strong genre expectations
        if not artist_genres:
            # If specialized enricher provided specific genre, reject artists with no genres
            self.logger.debug("Artist has no genres - cannot validate against specialized enricher")
            return False
        
        # Check if any genre keywords appear in artist's genres
        artist_genres_str = ' '.join(artist_genres).lower()
        has_match = any(
            keyword.lower() in artist_genres_str
            for keyword in genre_keywords
        )
        
        return has_match
    
    def _score_candidate(
        self,
        entity_name: str,
        artist: dict[str, Any],
        event_context: Optional[dict[str, Any]],
        specialized_data: Optional[dict[str, Any]]
    ) -> float:
        """
        Score a candidate artist using multiple signals.
        
        Scoring components:
        - Name similarity: 0.0 to 1.0 (primary factor)
        - Genre alignment: 0.0 to 0.3 (bonus for matching event/specialized data)
        - Popularity: 0.0 to 0.1 (tiny tiebreaker, doesn't override similarity)
        
        @param entity_name: Entity name to match
        @param artist: Spotify artist candidate
        @param event_context: Event context for genre hints
        @param specialized_data: Data from specialized enricher
        @return: Total score (higher is better)
        """
        # Component 1: Name similarity (0.0 to 1.0)
        similarity = SequenceMatcher(
            None,
            entity_name.lower(),
            artist.get('name', '').lower()
        ).ratio()
        
        # Component 2: Genre alignment bonus (0.0 to 0.3)
        genre_bonus = self._calculate_genre_alignment(
            artist,
            event_context,
            specialized_data
        )
        
        # Component 3: Popularity factor (0.0 to 0.1)
        # Small boost for established artists, but doesn't override relevance
        popularity_bonus = min(artist.get('popularity', 0) / 1000, 0.1)
        
        total_score = similarity + genre_bonus + popularity_bonus
        
        return total_score
    
    def _calculate_genre_alignment(
        self,
        artist: dict[str, Any],
        event_context: Optional[dict[str, Any]],
        specialized_data: Optional[dict[str, Any]]
    ) -> float:
        """
        Calculate genre alignment bonus.
        
        Checks if artist's Spotify genres align with:
        1. Specialized enricher data (highest priority)
        2. Vision context from event (fallback)
        
        @param artist: Spotify artist data
        @param event_context: Event context
        @param specialized_data: Data from specialized enricher
        @return: Genre bonus (0.0 to 0.3)
        """
        artist_genres_str = ' '.join(artist.get('genres', [])).lower()
        
        if not artist_genres_str:
            return 0.0  # No genre data to validate against
        
        # Priority 1: Validate against specialized enricher
        if specialized_data and 'hints' in specialized_data:
            hints = specialized_data['hints']
            genre_keywords = hints.get('genre_keywords', [])
            
            # Check if any specialized genre keywords appear in artist genres
            matches = sum(
                1 for keyword in genre_keywords 
                if keyword.lower() in artist_genres_str
            )
            
            if matches > 0:
                # Strong match: genres align with specialized database
                return 0.3 if matches >= 2 else 0.2
        
        # Priority 2: Validate against vision context (fallback)
        if event_context and 'vision_context' in event_context:
            vision = event_context['vision_context']
            theme = vision.get('overall_theme', '').lower()
            
            # Generic broad genre detection (no hardcoded list!)
            # Just check if words appear in both theme and artist genres
            theme_words = set(theme.split())
            genre_words = set(artist_genres_str.split())
            
            # Find overlapping words (generic similarity)
            overlap = theme_words & genre_words
            
            if overlap:
                return 0.15  # Weak alignment
        
        return 0.0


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
        entities: list[EntityData],
        config: EnrichmentConfig
    ) -> dict[str, Any]:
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
                self.logger.error(f"KG search failed for {entity.name}: {e}")
                raise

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
        entities: list[EntityData],
        config: EnrichmentConfig,
        poster_text: str = "",
        vision_context: str = "",
        seed_entities: Optional[list[dict[str, Any]]] = None,
        event_context: Optional[dict[str, Any]] = None
    ) -> dict[str, Any]:
        """Enrich venue entities with Google Places data and validation."""
        if not self.is_available():
            self.logger.warning("Google Places extractor not available")
            return {}

        places_data = {}

        # Focus on venue-type entities (substring matching for flexibility)
        venue_entities = [e for e in entities if 'venue' in e.entity_type.lower() or 'location' in e.entity_type.lower()]
        
        self.logger.info(f"Google Places: Processing {len(venue_entities)} venue entities from {len(entities)} total")

        for entity in venue_entities[:config.places_search_limit]:
            # Build location-aware search query
            # Critical fix: Google Places API from Cloud Run requires location context
            # The API uses geographic request origin to infer context - Cloud Run has no
            # geographic context, so bare queries like "Vogelfrei" return empty results
            # while "Vogelfrei Utrecht" works. Solution: Always include location from event data.
            
            # Extract location context from event_context (from vision model)
            location_context = ""
            if event_context and 'events' in event_context:
                events = event_context['events']
                if events and len(events) > 0:
                    # Get location from first event
                    event_location = events[0].get('location', '').strip()
                    if event_location:
                        location_context = event_location
            
            # Build enhanced search query with location context
            # If we have event location (from vision model), use it
            # Otherwise use entity name alone (will work locally, might fail in Cloud Run)
            if location_context:
                search_query = f"{entity.name} {location_context}"
            else:
                # Fallback: search poster_text for any location mentions
                # This is a last resort - vision model should provide location in events
                search_query = entity.name
                if poster_text:
                    # Simple heuristic: look for capitalized words that might be locations
                    # This is world-agnostic and works for any city
                    words = poster_text.split()
                    potential_locations = [w.strip('",.:;') for w in words if len(w) > 3 and w[0].isupper()]
                    if potential_locations:
                        # Add first few capitalized words as potential location hints
                        search_query = f"{entity.name} {' '.join(potential_locations[:2])}"
            
            self.logger.info(f"Google Places: Searching '{entity.name}' with location context: '{search_query}'")
            places = self.extractor.search_places(
                search_query,  # Use location-enhanced query
                max_results=config.max_places
            )
            
            self.logger.info(f"Google Places: Found {len(places)} results for '{entity.name}'")

            if places:
                # Validate each place for relevance
                validated_places = self._validate_places_relevance(
                    places, poster_text, vision_context, entity.name
                )
                
                self.logger.info(f"🔍 Google Places: Validation resulted in {len(validated_places)} relevant places for '{entity.name}'")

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
                    self.logger.info(f"✅ Google Places: Added data for '{entity.name}' - rating: {validated_places[0].get('rating', 'N/A')}")
                else:
                    self.logger.info(f"❌ Google Places: No relevant places for '{entity.name}' (filtered out by validation)")
            else:
                self.logger.info(f"❌ Google Places: No results from API for '{entity.name}'")

        self.logger.info(f"🔍 Google Places: Returning data for {len(places_data)} entities")
        return places_data

    def _validate_places_relevance(
        self,
        places: list[dict[str, Any]],
        poster_text: str,
        vision_context: str,
        entity_name: str
    ) -> list[dict[str, Any]]:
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
            self.logger.error(f"Batch validation failed: {e}")
            raise

        return validated_places


# ============================================================================
# FIRECRAWL WEB ENRICHMENT PROVIDER - REMOVED (DEAD CODE)
# This provider was replaced with GoogleCSESocialMediaEnrichmentProvider
# ============================================================================


# ============================================================================
# URL CONTENT PROVIDER - REMOVED (DEAD CODE)
# This provider was not actively used in the main pipeline
# ============================================================================


# ============================================================================
# SOCIAL MEDIA ENRICHMENT PROVIDER - REMOVED (DEAD CODE)
# This provider was replaced with GoogleCSESocialMediaEnrichmentProvider
# ============================================================================


class GoogleCSESocialMediaEnrichmentProvider:
    """
    Social media enrichment provider using Google Custom Search + Gemini AI synthesis.

    Replaces Tavily with Google CSE + Gemini for cost-effective entity enrichment
    while maintaining equivalent functionality and output quality.
    
    Now supports specialized enricher validation to prevent wrong results.
    """

    def __init__(
        self, 
        google_cse_extractor,
        specialized_enrichers: Optional[List[SpecializedEnricher]] = None
    ):
        """
        Initialize Google CSE social media enrichment provider.

        @param google_cse_extractor: Configured Google Custom Search extractor instance
        @param specialized_enrichers: Optional specialized enrichers for validation
        """
        self.extractor = google_cse_extractor
        self.specialized_enrichers = specialized_enrichers or []
        self.logger = logging.getLogger(f"{__name__}.GoogleCSESocialMediaProvider")

    def is_available(self) -> bool:
        """Check if Google CSE provider is available and configured."""
        return self.extractor is not None and self.extractor.ai_synthesis_available

    def get_provider_name(self) -> str:
        """Get the name of this enrichment provider."""
        return "social_media"  # Use same name as Tavily for compatibility

    def enrich_entities(
        self,
        entities: list[EntityData],
        config: EnrichmentConfig,
        seed_entities: Optional[list[dict[str, Any]]] = None,
        event_context: Optional[dict[str, Any]] = None
    ) -> dict[str, Any]:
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
        import time
        from concurrent.futures import ThreadPoolExecutor

        start_time = time.time()
        self.logger.info(f"🚀 Starting PARALLEL Google CSE enrichment for {len(entities)} entities")

        def enrich_single_entity(entity):
            """Process a single entity with Google CSE + Gemini synthesis with thread-safe client."""
            entity_name = entity.name
            entity_type = entity.entity_type or "Unknown"

            # Create thread-safe Google CSE extractor instance for this thread
            # This is required because httplib2.Http() objects are NOT thread-safe
            try:
                from apps.de_onderbuik.extractors.google_custom_search_extractor import (
                    GoogleCustomSearchExtractor,
                )
                thread_safe_extractor = GoogleCustomSearchExtractor()
            except Exception as e:
                self.logger.error(f"Failed to create thread-safe Google CSE extractor for '{entity_name}': {e}")
                raise RuntimeError(f"Thread-safe extractor creation failed for '{entity_name}': {e}") from e

            # Retry logic for network failures
            max_retries = 3
            for attempt in range(max_retries):
                try:
                    # NEW: Try to use vision-generated search query first
                    query = None
                    if seed_entities:
                        # Find this entity in seed_entities (has search_query from vision)
                        for seed_entity in seed_entities:
                            if seed_entity.get('name') == entity_name:
                                query = seed_entity.get('search_query', '').strip()
                                if query:
                                    self.logger.info(f"🎯 Using vision-generated query for {entity.name}: '{query}'")
                                break
                    
                    # Fallback: Create query ourselves if vision didn't provide one
                    if not query:
                        query = self._create_enrichment_query(entity, event_context)
                        self.logger.info(f"🔍 Fallback query for {entity.name}: '{query}'")

                    # Extract location context for better search targeting
                    location = "Utrecht"  # Default
                    if event_context:
                        events = event_context.get("events", [])
                        if events and events[0].get("location"):
                            event_location = events[0]["location"].lower()
                            if "amsterdam" in event_location:
                                location = "Amsterdam"
                            elif "rotterdam" in event_location:
                                location = "Rotterdam"
                            elif "utrecht" in event_location:
                                location = "Utrecht"
                    
                    # Use multi-query AI synthesis for improved accuracy with thread-safe extractor
                    # IMPORTANT: Pass the vision-generated query (or fallback) as base query
                    result = thread_safe_extractor.search_with_multi_query_ai_synthesis(
                        entity_name=entity_name,
                        entity_type=entity_type,
                        location=location,
                        base_query=query,  # NEW: Use vision query like "FARER musician doom metal"
                        num_results=5,
                        language="nl",  # Dutch language preference
                        country="NL"    # Netherlands geolocation bias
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

            # ENHANCEMENT: If we found a website, scrape it for more accurate social media links
            # This fixes the cross-contamination bug where search results contain other artists' social media
            website_url = social_platforms.get("website", {}).get("url")
            
            if website_url:
                try:
                    from apps.de_onderbuik.scrapers.simple_website_scraper import SimpleWebsiteScraper
                    scraper = SimpleWebsiteScraper(timeout=5)  # Short timeout for performance
                    
                    self.logger.info(f"🌐 Scraping website for accurate social media links: {website_url}")
                    scraped_links = scraper.scrape_social_media(website_url)
                    
                    # Replace unreliable search-based social media links with accurate website-scraped ones
                    for platform, scraped_url in scraped_links.items():
                        if platform in relevant_platforms and platform != "website":  # Don't replace the website itself
                            self.logger.info(f"✅ Replacing {platform} link with website-scraped version: {scraped_url}")
                            social_platforms[platform] = {
                                "found": True,
                                "url": scraped_url,
                                "platform": platform
                            }
                    
                    if scraped_links:
                        self.logger.info(f"🎯 Successfully scraped {len(scraped_links)} social media links from {entity_name}'s website")
                        
                except Exception as e:
                    self.logger.error(f"Website scraping failed for {entity_name} ({website_url}): {e}")
                    raise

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

    def _create_enrichment_query(self, entity: EntityData, event_context: Optional[dict[str, Any]]) -> str:
        """
        Create context-aware search query: <entity name> <specific_context> <location> <event_type>

        @param entity: Entity to create query for
        @param event_context: Event context for location and event type information
        @return: Context-aware search query with specific event and location context
        """
        query_parts = [entity.name]

        # Extract event type and location context for better search specificity
        event_type_context = ""
        location_context = ""
        venue_name = ""
        
        if event_context:
            # Get event type from events array
            events = event_context.get("events", [])
            if events:
                event = events[0]
                event_title = event.get("title", "").lower()
                event_location = event.get("location", "")
                
                # Determine event type context
                if "illustratie" in event_title or "illustration" in event_title or "art" in event_title:
                    event_type_context = "illustration"
                elif "festival" in event_title or "concert" in event_title or "music" in event_title:
                    event_type_context = "music"
                elif "market" in event_title or "markt" in event_title:
                    event_type_context = "market"
                
                # Extract venue name and city
                if event_location:
                    venue_name = event_location
                    if "utrecht" in event_location.lower():
                        location_context = "Utrecht"
                    elif "amsterdam" in event_location.lower():
                        location_context = "Amsterdam"
                    elif "rotterdam" in event_location.lower():
                        location_context = "Rotterdam"
            
            # Fallback location detection from general location field
            if not location_context:
                location = event_context.get("location", "").lower()
                if "utrecht" in location:
                    location_context = "Utrecht"
                elif "amsterdam" in location:
                    location_context = "Amsterdam"
                elif "rotterdam" in location:
                    location_context = "Rotterdam"

        # Use entity type intelligently for search context
        entity_type_for_search = ""
        if entity.entity_type:
            entity_type_lower = entity.entity_type.lower()
            
            # Map entity types to search-friendly terms
            if "artist" in entity_type_lower:
                entity_type_for_search = "illustrator" if event_type_context == "illustration" else "artist"
            elif "musician" in entity_type_lower:
                entity_type_for_search = "musician"
            elif "band" in entity_type_lower:
                entity_type_for_search = "band"
            elif "speaker" in entity_type_lower:
                entity_type_for_search = "speaker"
            elif "activist" in entity_type_lower:
                entity_type_for_search = "activist"
            elif "author" in entity_type_lower or "writer" in entity_type_lower:
                entity_type_for_search = "author"
            elif "venue" in entity_type_lower or "location" in entity_type_lower:
                entity_type_for_search = "venue"
            elif "organization" in entity_type_lower or "collective" in entity_type_lower:
                entity_type_for_search = "organization"
            else:
                # Use the entity type as-is, but clean it up
                entity_type_for_search = entity.entity_type.replace("/", " ").lower()

        # Build comprehensive search query
        if entity_type_for_search:
            query_parts.append(entity_type_for_search)
        
        # Add venue context for better local search (but only for venues, not individuals)
        if venue_name and venue_name.lower() != entity.name.lower():
            # Only add venue for venue-type entities, not for individual people
            if entity_type_for_search in ["venue", "organization", "event", "festival"]:
                query_parts.append(f'"{venue_name}"')
            # For individuals (artists, musicians, etc.), skip venue to avoid venue-dominated results
        
        # Add location context
        if location_context:
            query_parts.append(location_context)
        else:
            query_parts.append("Netherlands")
        
        # Add event type context for disambiguation
        if event_type_context:
            query_parts.append(event_type_context)

        return " ".join(query_parts)
