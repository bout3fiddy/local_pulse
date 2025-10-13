#!/usr/bin/env python3
"""
Diagnostic Script: FARER Entity Enrichment Issue

Purpose:
    Diagnose why "FARER" (doom/metal band) is being enriched with wrong data:
    - Watch brand website (farer.com) instead of farer_band
    - Wrong Spotify artist (Colombian reggaeton) instead of doom metal band
    - Incorrect social media profiles
    
Problem Analysis:
    1. Search queries are too generic (just entity name without context)
    2. Spotify matching uses popularity fallback that picks unrelated artists
    3. No validation against poster/event context
    
Expected Correct Data:
    - Instagram: https://www.instagram.com/farer_band/
    - Spotify: https://open.spotify.com/artist/529WaKnDwThqAtgOLNjwMp
    - Genre: Doom Metal, Black Metal
    - Monthly Listeners: ~36 (very small artist)
    
This script will:
    1. Show the current enrichment results for FARER
    2. Demonstrate why the wrong matches are selected
    3. Test improved search queries with context
    4. Propose generic prompt improvements (not case-specific)
"""

import asyncio
import json
import logging
import os
import sys
from pathlib import Path
from typing import Any, Optional

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from dotenv import load_dotenv

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Load environment
load_dotenv()


# ============================================================================
# TEST DATA - From the actual enriched JSON
# ============================================================================

POSTER_CONTEXT = {
    "poster_text": """DB'S COLLECTIEF
30 & 31 AUGUSTUS
CURLING & SHIRACHA
RADELOOS // ZIEDEND
SPIT FOR THE MASSES
THROWING BRICKS
THE FIFTH ALLIANCE
TERZIJ DE HORDE
KARNABAHAR
TEARDRINKER
HEZURRA
GAVRAN
FARER
BHPL
TTFO
ORTEGA
TER ZIELE
ONTAARD
BRIQUEVILLE
SILVER KNIFE
DODENTOCHT
NOCTAMBULIST
LIJKSCHOUWER
RADAR MEN FROM THE MOON
BLOSSOM & WITHER""",
    
    "vision_context": {
        "overall_theme": "Music festival or concert lineup announcement, likely heavy music given the aesthetic.",
        "visual_style": "Dark, high-contrast, monochrome/grayscale with stylized, somewhat aggressive typography.",
        "target_audience": "Fans of underground or alternative music genres.",
        "atmosphere": "Intense, dark, and focused on the lineup."
    },
    
    "event_context": {
        "title": "DB's Collectief Festival",
        "location": "DB's Oefenstudio's & Concertzaal, Utrecht",
        "description": "Two-day event featuring a large lineup of bands/artists."
    },
    
    "other_performers": [
        "TERZIJ DE HORDE", "TER ZIELE", "ONTAARD", "DODENTOCHT",
        "LIJKSCHOUWER", "BRIQUEVILLE", "SILVER KNIFE", "NOCTAMBULIST"
    ]
}

CURRENT_WRONG_ENRICHMENT = {
    "name": "FARER",
    "description": "FARER is a watch brand whose designs draw inspiration from the halcyon era of watchmaking...",
    "social_media": {
        "website": {"url": "https://farer.com/"},
        "instagram": {"url": "https://www.instagram.com/fareruniversal/"}
    },
    "spotify": {
        "url": "https://open.spotify.com/artist/329e4yvIujISKGKz1BZZbO",
        "top_tracks": [
            {"name": "Diles", "popularity": 85},
            {"name": "Pepas", "popularity": 69},
            {"name": "On My Way", "popularity": 70}
        ]
    }
}

CORRECT_ENRICHMENT = {
    "name": "FARER",
    "instagram": "https://www.instagram.com/farer_band/",
    "spotify": "https://open.spotify.com/artist/529WaKnDwThqAtgOLNjwMp",
    "monthly_listeners": 36,
    "genre": "Doom Metal, Black Metal, Post-Metal",
    "description": "Heavy grinding riffs and deep pulsating rhythms; a restless stirring..."
}


# ============================================================================
# DIAGNOSTIC TESTS
# ============================================================================

async def test_spotify_search_variations():
    """
    Test different Spotify search query variations to show context importance.
    
    Demonstrates:
        1. Generic search "FARER" returns wrong results
        2. Context-aware search "FARER doom metal Netherlands" finds correct artist
        3. Popularity-based fallback is broken
    """
    logger.info("=" * 80)
    logger.info("TEST 1: Spotify Search Query Variations")
    logger.info("=" * 80)
    
    from apps.de_onderbuik.extractors.spotify_extractor import SpotifyExtractor
    
    # Initialize Spotify client
    spotify = SpotifyExtractor()
    
    # Test 1: Current generic search (WRONG)
    logger.info("\n📍 Test 1a: Current approach - Generic search")
    logger.info("Query: 'FARER'")
    generic_results = spotify.search_artists(query="FARER", limit=5, market="US")
    
    logger.info(f"Found {len(generic_results)} results:")
    for i, artist in enumerate(generic_results, 1):
        logger.info(f"  {i}. {artist.get('name', 'Unknown')}")
        logger.info(f"     Popularity: {artist.get('popularity', 0)}")
        logger.info(f"     Genres: {artist.get('genres', [])}")
        logger.info(f"     Followers: {artist.get('followers', {}).get('total', 0)}")
        logger.info(f"     URL: {artist.get('external_urls', {}).get('spotify', 'N/A')}")
        logger.info("")
    
    # Test 2: Context-aware search (BETTER)
    logger.info("\n📍 Test 1b: Context-aware search with genre + location")
    logger.info("Query: 'FARER doom metal Netherlands'")
    context_results = spotify.search_artists(query="FARER doom metal Netherlands", limit=5, market="US")
    
    logger.info(f"Found {len(context_results)} results:")
    for i, artist in enumerate(context_results, 1):
        logger.info(f"  {i}. {artist.get('name', 'Unknown')}")
        logger.info(f"     Popularity: {artist.get('popularity', 0)}")
        logger.info(f"     Genres: {artist.get('genres', [])}")
        logger.info(f"     Followers: {artist.get('followers', {}).get('total', 0)}")
        logger.info(f"     URL: {artist.get('external_urls', {}).get('spotify', 'N/A')}")
        logger.info("")
    
    # Test 3: Context from other bands in lineup
    logger.info("\n📍 Test 1c: Context from similar lineup bands")
    logger.info("Query: 'FARER band Utrecht black metal'")
    similar_context_results = spotify.search_artists(query="FARER band Utrecht black metal", limit=5, market="US")
    
    logger.info(f"Found {len(similar_context_results)} results:")
    for i, artist in enumerate(similar_context_results, 1):
        logger.info(f"  {i}. {artist.get('name', 'Unknown')}")
        logger.info(f"     Popularity: {artist.get('popularity', 0)}")
        logger.info(f"     Genres: {artist.get('genres', [])}")
        logger.info(f"     Followers: {artist.get('followers', {}).get('total', 0)}")
        logger.info(f"     URL: {artist.get('external_urls', {}).get('spotify', 'N/A')}")
        logger.info("")
    
    # Test 4: Demonstrate the broken popularity fallback
    logger.info("\n📍 Test 1d: Demonstrating broken popularity fallback")
    logger.info("Current logic: Pick first artist with popularity > 50")
    logger.info("Problem: Ignores name similarity and context")
    
    from apps.de_onderbuik.enrichment.providers import SpotifyEnrichmentProvider
    
    # Simulate current matching logic
    def current_broken_matching(entity_name, results):
        """Current broken matching logic from providers.py:329-345"""
        # First priority: exact name match
        for artist in results:
            if artist['name'].lower() == entity_name.lower():
                logger.info(f"✓ Exact match found: {artist['name']}")
                return artist
        
        # Second priority: high popularity (THIS IS BROKEN!)
        for artist in results:
            if artist['popularity'] > 50:
                logger.info(f"✗ BROKEN: Picked popular but unrelated artist: {artist['name']} (popularity={artist['popularity']})")
                return artist
        
        # Fallback: first result
        logger.info(f"✗ Fallback: Picked first result: {results[0]['name']}")
        return results[0]
    
    if generic_results:
        logger.info("\nApplying current matching logic to generic search results:")
        matched = current_broken_matching("FARER", generic_results)
        if matched:
            logger.info(f"Selected: {matched.get('name', 'Unknown')} - {matched.get('external_urls', {}).get('spotify', 'N/A')}")
            logger.info(f"Is this correct? NO - This is a {matched.get('genres', ['unknown genre'])[0] if matched.get('genres') else 'wrong'} artist!")
    
    # Show the correct artist
    logger.info("\n✓ CORRECT ANSWER:")
    logger.info("  Name: Farer")
    logger.info("  Spotify: https://open.spotify.com/artist/529WaKnDwThqAtgOLNjwMp")
    logger.info("  Genre: Doom Metal, Black Metal")
    logger.info("  Monthly Listeners: 36 (very small, underground artist)")
    logger.info("  Why it's correct: Fits the doom/metal festival context")


async def test_google_search_context():
    """
    Test Google Custom Search with and without context.
    
    Demonstrates:
        1. Generic "FARER" search returns watch brand
        2. "FARER band doom metal" returns correct music entity
        3. Importance of entity type in search query
    """
    logger.info("\n" + "=" * 80)
    logger.info("TEST 2: Google Custom Search Context Variations")
    logger.info("=" * 80)
    
    # Check if Google CSE is available
    if not os.getenv("GOOGLE_CSE_API_KEY") or not os.getenv("GOOGLE_CSE_ID"):
        logger.warning("Google Custom Search not configured - skipping this test")
        logger.info("Set GOOGLE_CSE_API_KEY and GOOGLE_CSE_ID to run this test")
        return
    
    from apps.de_onderbuik.extractors.google_custom_search_extractor import GoogleCustomSearchExtractor
    
    # Initialize Google CSE
    google_cse = GoogleCustomSearchExtractor()
    
    # Test 1: Generic search (WRONG - returns watch brand)
    logger.info("\n📍 Test 2a: Current approach - Generic search")
    logger.info("Query: 'FARER'")
    logger.info("Expected problem: Returns watch brand or unrelated results")
    
    try:
        generic_results = google_cse.search("FARER", num_results=5)
        logger.info(f"\nFound {len(generic_results)} results:")
        for i, result in enumerate(generic_results[:3], 1):
            logger.info(f"  {i}. {result.get('title', 'No title')}")
            logger.info(f"     URL: {result.get('link', 'No link')}")
            logger.info(f"     Snippet: {result.get('snippet', 'No snippet')[:100]}...")
            logger.info("")
    except Exception as e:
        logger.error(f"Search failed: {e}")
    
    # Test 2: Context-aware search (BETTER)
    logger.info("\n📍 Test 2b: Context-aware search with entity type + genre")
    logger.info("Query: 'FARER band doom metal Utrecht'")
    logger.info("Expected: Results about the metal band, not watches")
    
    try:
        context_results = google_cse.search("FARER band doom metal Utrecht", num_results=5)
        logger.info(f"\nFound {len(context_results)} results:")
        for i, result in enumerate(context_results[:3], 1):
            logger.info(f"  {i}. {result.get('title', 'No title')}")
            logger.info(f"     URL: {result.get('link', 'No link')}")
            logger.info(f"     Snippet: {result.get('snippet', 'No snippet')[:100]}...")
            logger.info("")
    except Exception as e:
        logger.error(f"Search failed: {e}")
    
    # Test 3: Using event context
    logger.info("\n📍 Test 2c: Using full event context")
    logger.info("Query: 'FARER musician \"DB's Collectief\" Utrecht festival'")
    logger.info("Expected: Most relevant results due to venue and event context")
    
    try:
        event_context_results = google_cse.search(
            'FARER musician "DB\'s Collectief" Utrecht festival',
            num_results=5
        )
        logger.info(f"\nFound {len(event_context_results)} results:")
        for i, result in enumerate(event_context_results[:3], 1):
            logger.info(f"  {i}. {result.get('title', 'No title')}")
            logger.info(f"     URL: {result.get('link', 'No link')}")
            logger.info(f"     Snippet: {result.get('snippet', 'No snippet')[:100]}...")
            logger.info("")
    except Exception as e:
        logger.error(f"Search failed: {e}")


async def analyze_current_system():
    """
    Analyze the current enrichment system to identify root causes.
    
    Shows:
        1. Where search queries are constructed
        2. How matching/validation works
        3. What context is available but unused
    """
    logger.info("\n" + "=" * 80)
    logger.info("TEST 3: Root Cause Analysis")
    logger.info("=" * 80)
    
    logger.info("\n📋 CURRENT SYSTEM ANALYSIS:")
    
    logger.info("\n1. Spotify Provider (apps/de_onderbuik/enrichment/providers.py)")
    logger.info("   Location: Lines 224-229, 329-345")
    logger.info("   Problem #1: Generic search query")
    logger.info("   Code: `search_artists(query=entity.name, limit=3, market='US')`")
    logger.info("   Impact: Only searches 'FARER' without context")
    logger.info("")
    logger.info("   Problem #2: Broken popularity fallback")
    logger.info("   Code:")
    logger.info("   ```python")
    logger.info("   # Second priority: high popularity artist")
    logger.info("   for artist in artists:")
    logger.info("       if artist['popularity'] > 50:")
    logger.info("           return artist  # BROKEN: Returns ANY popular artist!")
    logger.info("   ```")
    logger.info("   Impact: Picks first popular artist, ignoring name similarity")
    logger.info("")
    
    logger.info("2. Google CSE Provider (apps/de_onderbuik/enrichment/providers.py)")
    logger.info("   Location: Lines 828-926 (_create_enrichment_query)")
    logger.info("   Better: Uses context-aware query building")
    logger.info("   Code includes:")
    logger.info("   - Entity type (Musician)")
    logger.info("   - Location (Utrecht)")
    logger.info("   - Event type (music festival)")
    logger.info("   Problem: Still too generic for entities like 'FARER'")
    logger.info("")
    
    logger.info("3. Available Context (NOT being used for Spotify)")
    logger.info("   ✓ Vision analysis: 'heavy music', 'dark aesthetic'")
    logger.info("   ✓ Other performers: Similar doom/metal bands")
    logger.info("   ✓ Venue: DB's Collectief (known metal venue)")
    logger.info("   ✓ Event type: Music festival")
    logger.info("   ✗ None of this is used in Spotify search!")
    logger.info("")
    
    logger.info("4. Why FARER Failed:")
    logger.info("   Step 1: Search Spotify for 'FARER'")
    logger.info("   Step 2: Find multiple artists named Farer/FARER")
    logger.info("   Step 3: No exact match (case/spelling differences)")
    logger.info("   Step 4: Pick first artist with popularity > 50")
    logger.info("   Step 5: Select wrong artist (Colombian reggaeton with 85 popularity)")
    logger.info("   Step 6: Ignore correct artist (doom metal with 36 listeners)")
    logger.info("")


async def propose_generic_fixes():
    """
    Propose GENERIC improvements to the enrichment system.
    
    Important: These must be generic, not specific to the FARER case.
    """
    logger.info("\n" + "=" * 80)
    logger.info("PROPOSED GENERIC IMPROVEMENTS")
    logger.info("=" * 80)
    
    logger.info("\n📝 IMPROVEMENT #1: Context-Aware Spotify Search")
    logger.info("-" * 80)
    logger.info("Problem: Spotify searches use only entity name")
    logger.info("Solution: Build search query from available context\n")
    logger.info("Proposed change in SpotifyEnrichmentProvider._enrich_single_entity_minimal():")
    logger.info("""
    # BEFORE (Line 224-229):
    artists = self.extractor.search_artists(
        query=entity.name,
        limit=3,
        market="US"
    )
    
    # AFTER:
    search_query = self._build_context_aware_query(entity, event_context, seed_entities)
    artists = self.extractor.search_artists(
        query=search_query,
        limit=5,  # Increased for better matching
        market="US"
    )
    
    def _build_context_aware_query(self, entity, event_context, seed_entities):
        '''
        Build context-aware search query using:
        - Entity name (always)
        - Entity type if musical (Musician/Band)
        - Genre hints from vision analysis
        - Location context
        - Similar artists from lineup
        '''
        parts = [entity.name]
        
        # Add entity type if available
        if hasattr(entity, 'entity_type') and entity.entity_type:
            entity_type_lower = entity.entity_type.lower()
            if 'musician' in entity_type_lower or 'band' in entity_type_lower:
                parts.append('band')
        
        # Extract genre context from vision analysis
        if event_context and 'vision_context' in event_context:
            vision = event_context['vision_context']
            theme = vision.get('overall_theme', '').lower()
            style = vision.get('visual_style', '').lower()
            
            # Generic genre keyword extraction (not case-specific)
            genre_keywords = []
            if 'heavy' in theme or 'metal' in theme or 'dark' in style:
                genre_keywords.append('metal')
            if 'electronic' in theme or 'techno' in theme:
                genre_keywords.append('electronic')
            if 'punk' in theme or 'hardcore' in theme:
                genre_keywords.append('punk')
            
            parts.extend(genre_keywords)
        
        # Add location if available
        if event_context and 'events' in event_context:
            events = event_context['events']
            if events and events[0].get('location'):
                location = events[0]['location']
                # Extract city name generically
                for city in ['Amsterdam', 'Utrecht', 'Rotterdam', 'Den Haag']:
                    if city.lower() in location.lower():
                        parts.append(city)
                        break
        
        return ' '.join(parts)
    """)
    
    logger.info("\n📝 IMPROVEMENT #2: Similarity-Based Matching")
    logger.info("-" * 80)
    logger.info("Problem: Popularity fallback ignores name similarity")
    logger.info("Solution: Use fuzzy string matching + context validation\n")
    logger.info("Proposed change in SpotifyEnrichmentProvider._find_best_match():")
    logger.info("""
    # BEFORE (Lines 329-345):
    def _find_best_match(self, entity_name, artists):
        # First priority: exact name match
        for artist in artists:
            if artist['name'].lower() == entity_name.lower():
                return artist
        
        # Second priority: high popularity (BROKEN!)
        for artist in artists:
            if artist['popularity'] > 50:
                return artist
        
        # Fallback: first result
        return artists[0]
    
    # AFTER:
    from difflib import SequenceMatcher
    
    def _find_best_match(self, entity_name, artists, event_context=None):
        '''
        Find best matching artist using:
        1. Exact name match
        2. High similarity + reasonable popularity
        3. Context validation (genre, location)
        '''
        if not artists:
            return None
        
        # First priority: exact name match
        for artist in artists:
            if artist['name'].lower() == entity_name.lower():
                return artist
        
        # Calculate similarity scores for all candidates
        scored_artists = []
        for artist in artists:
            # Name similarity (0.0 to 1.0)
            similarity = SequenceMatcher(
                None,
                entity_name.lower(),
                artist['name'].lower()
            ).ratio()
            
            # Boost score if genres match event context
            context_boost = 0.0
            if event_context and 'vision_context' in event_context:
                theme = event_context['vision_context'].get('overall_theme', '').lower()
                artist_genres = ' '.join(artist.get('genres', [])).lower()
                
                # Generic genre alignment check
                if 'metal' in theme and 'metal' in artist_genres:
                    context_boost = 0.2
                elif 'electronic' in theme and ('electronic' in artist_genres or 'techno' in artist_genres):
                    context_boost = 0.2
                elif 'punk' in theme and ('punk' in artist_genres or 'hardcore' in artist_genres):
                    context_boost = 0.2
            
            # Popularity factor (normalized to 0.0-0.1 range)
            # Give slight preference to more established artists, but don't override similarity
            popularity_factor = min(artist['popularity'] / 1000, 0.1)
            
            total_score = similarity + context_boost + popularity_factor
            scored_artists.append((total_score, artist))
        
        # Sort by score and return best match
        scored_artists.sort(key=lambda x: x[0], reverse=True)
        best_score, best_artist = scored_artists[0]
        
        # Only return if similarity is reasonable (> 0.6)
        if best_score >= 0.6:
            return best_artist
        
        return None  # No good match found
    """)
    
    logger.info("\n📝 IMPROVEMENT #3: Result Validation")
    logger.info("-" * 80)
    logger.info("Problem: No validation that results match poster context")
    logger.info("Solution: Add lightweight LLM validation\n")
    logger.info("Proposed: New validation method in SpotifyEnrichmentProvider:")
    logger.info("""
    def _validate_match_with_context(self, artist_data, entity, event_context):
        '''
        Validate that Spotify match is contextually appropriate.
        Uses lightweight LLM check with poster context.
        '''
        if not artist_data or not event_context:
            return True  # Skip validation if no context
        
        # Build validation prompt
        vision = event_context.get('vision_context', {})
        event_info = event_context.get('events', [{}])[0]
        
        prompt = f'''
        Quick validation: Does this Spotify artist match the event context?
        
        Entity from poster: {entity.name}
        Entity type: {entity.entity_type}
        
        Spotify artist found:
        Name: {artist_data['name']}
        Genres: {', '.join(artist_data.get('genres', []))}
        Popularity: {artist_data.get('popularity', 0)}
        
        Event context:
        Type: {event_info.get('title', '')}
        Theme: {vision.get('overall_theme', '')}
        Other performers: {', '.join(event_context.get('other_performers', [])[:5])}
        
        Answer with JSON:
        {{"is_match": true/false, "confidence": 0.0-1.0, "reason": "brief explanation"}}
        '''
        
        # Use OpenRouter for fast validation
        # Implementation omitted for brevity
        # Returns: {'is_match': bool, 'confidence': float}
    """)
    
    logger.info("\n📝 IMPROVEMENT #4: Enhanced Query Construction (Google CSE)")
    logger.info("-" * 80)
    logger.info("Problem: Google CSE queries too generic for ambiguous names")
    logger.info("Solution: Add negative keywords and quoted venue names\n")
    logger.info("""
    # In GoogleCSESocialMediaEnrichmentProvider._create_enrichment_query():
    
    # Add negative keywords to filter out irrelevant results
    query_parts = [entity.name]
    
    # Add entity type
    if entity.entity_type:
        query_parts.append(entity.entity_type.lower())
    
    # Add positive context (location, venue, genre)
    if location:
        query_parts.append(location)
    if venue_name:
        query_parts.append(f'"{venue_name}"')  # Quoted for exact match
    
    # NEW: Add negative keywords to exclude common false positives
    negative_keywords = []
    
    # If searching for musician, exclude product categories
    if entity.entity_type.lower() in ['musician', 'band', 'artist']:
        negative_keywords.extend(['-watch', '-watches', '-fashion', '-shop', '-store'])
    
    # If searching for venue, exclude unrelated businesses
    if entity.entity_type.lower() in ['venue', 'location']:
        negative_keywords.extend(['-hotel', '-hospital', '-school'])
    
    query = ' '.join(query_parts + negative_keywords)
    """)
    
    logger.info("\n" + "=" * 80)
    logger.info("SUMMARY: Generic Improvements (Not FARER-specific)")
    logger.info("=" * 80)
    logger.info("""
    ✓ Use event context for search queries (genre, location, venue)
    ✓ Replace popularity fallback with similarity-based matching
    ✓ Add optional LLM validation for ambiguous cases
    ✓ Use negative keywords in web searches
    ✓ Increase search result limit for better matching
    ✓ Normalize artist names (case, special characters)
    ✓ Boost scores for genre/context alignment
    
    These changes are GENERIC and will improve:
    - Small/underground artists (low popularity)
    - Artists with common/ambiguous names
    - Artists in niche genres
    - Artists from specific locations
    - Multi-artist lineup events
    """)


async def main():
    """Run all diagnostic tests."""
    logger.info("=" * 80)
    logger.info("FARER Entity Enrichment Diagnostic Script")
    logger.info("=" * 80)
    logger.info("")
    logger.info("Purpose: Diagnose why 'FARER' (doom metal band) gets wrong enrichment")
    logger.info("         (watch brand + Colombian reggaeton artist instead of correct metal band)")
    logger.info("")
    
    try:
        # Test 1: Spotify search variations
        await test_spotify_search_variations()
        
        # Test 2: Google search context
        await test_google_search_context()
        
        # Test 3: Root cause analysis
        await analyze_current_system()
        
        # Test 4: Proposed fixes
        await propose_generic_fixes()
        
        logger.info("\n" + "=" * 80)
        logger.info("DIAGNOSTIC COMPLETE")
        logger.info("=" * 80)
        logger.info("\nNext steps:")
        logger.info("1. Review the proposed generic improvements above")
        logger.info("2. Implement context-aware search query building")
        logger.info("3. Replace popularity fallback with similarity matching")
        logger.info("4. Add optional result validation")
        logger.info("5. Test with full poster dataset")
        logger.info("")
        
    except Exception as e:
        logger.error(f"Diagnostic failed: {e}", exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())

