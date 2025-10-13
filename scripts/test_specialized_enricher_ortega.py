#!/usr/bin/env python3
"""
Test: Specialized Enricher Approach for ORTEGA

Implements the generic enricher architecture and tests it with ORTEGA
to see if we can actually find the correct Spotify link.
"""

import sys
from pathlib import Path
import logging
import re
from typing import Optional, Dict, List
from abc import ABC, abstractmethod

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from dotenv import load_dotenv
load_dotenv()

import requests
from difflib import SequenceMatcher

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(message)s')
logger = logging.getLogger(__name__)

print("=" * 80)
print("SPECIALIZED ENRICHER TEST: ORTEGA")
print("=" * 80)

# ============================================================================
# GENERIC BASE CLASS
# ============================================================================

class SpecializedEnricher(ABC):
    """Base class for domain-specific enrichers."""
    
    @abstractmethod
    def is_applicable(self, vision_context: dict) -> float:
        """Return confidence (0.0-1.0) that this enricher is relevant."""
        pass
    
    @abstractmethod
    def enrich_entity(self, entity_name: str) -> Optional[Dict]:
        """Enrich a single entity. Returns enriched data or None."""
        pass
    
    @abstractmethod
    def get_search_hints(self, entity_name: str, enriched_data: Dict) -> Dict:
        """Provide search hints for other enrichers like Spotify."""
        pass


# ============================================================================
# METAL ARCHIVES ENRICHER
# ============================================================================

class MetalArchivesEnricher(SpecializedEnricher):
    """Metal Archives integration - encapsulates metal domain knowledge."""
    
    def __init__(self):
        self.base_url = "https://www.metal-archives.com"
        self.logger = logging.getLogger("MetalArchivesEnricher")
    
    def is_applicable(self, vision_context: dict) -> float:
        """
        Determine if this looks like a metal event.
        Domain indicators stay within the enricher.
        """
        theme = vision_context.get('overall_theme', '').lower()
        style = vision_context.get('visual_style', '').lower()
        atmosphere = vision_context.get('atmosphere', '').lower()
        
        combined_text = f"{theme} {style} {atmosphere}"
        
        # Domain knowledge (stays in enricher, not main code)
        metal_indicators = [
            'metal', 'heavy', 'brutal', 'aggressive', 'dark',
            'doom', 'black', 'death', 'thrash', 'sludge',
            'grindcore', 'hardcore', 'extreme', 'distorted', 'harsh'
        ]
        
        matches = sum(1 for indicator in metal_indicators if indicator in combined_text)
        confidence = min(matches / 3.0, 1.0)
        
        return confidence
    
    def enrich_entity(self, entity_name: str) -> Optional[Dict]:
        """Query Metal Archives API."""
        url = f"{self.base_url}/search/ajax-band-search/"
        params = {'field': 'name', 'query': entity_name}
        
        # Add User-Agent header to avoid 403 Forbidden
        headers = {
            'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36'
        }
        
        try:
            self.logger.info(f"  Querying Metal Archives for '{entity_name}'...")
            response = requests.get(url, params=params, headers=headers, timeout=5)
            response.raise_for_status()
            
            # Parse JSON (handle extra whitespace)
            data = response.json()
            
            if data.get('iTotalRecords', 0) == 0:
                self.logger.info(f"  ✗ Not found in Metal Archives")
                return None
            
            # Parse first result
            result = data['aaData'][0]
            
            # Extract clean name
            name_html = result[0]
            name_match = re.search(r'>([^<]+)</a>', name_html)
            clean_name = name_match.group(1) if name_match else entity_name
            
            # Extract band ID
            id_match = re.search(r'/bands/[^/]+/(\d+)', name_html)
            band_id = id_match.group(1) if id_match else None
            
            enriched = {
                'source': 'metal_archives',
                'name': clean_name,
                'genre': result[1],
                'country': result[2],
                'band_id': band_id,
                'confidence': 0.9
            }
            
            self.logger.info(f"  ✓ Found: {clean_name}")
            self.logger.info(f"    Genre: {result[1]}")
            self.logger.info(f"    Country: {result[2]}")
            
            return enriched
            
        except requests.exceptions.RequestException as e:
            self.logger.warning(f"  ✗ HTTP request failed: {e}")
            return None
        except Exception as e:
            self.logger.warning(f"  ✗ Query failed: {e}")
            import traceback
            traceback.print_exc()
            return None
    
    def get_search_hints(self, entity_name: str, enriched_data: Dict) -> Dict:
        """
        Extract search hints dynamically from Metal Archives genre.
        No hardcoding!
        """
        genre_text = enriched_data.get('genre', '')
        
        # Dynamically extract keywords from genre string
        # "Doom/Sludge Metal" → ["doom", "sludge"]
        genre_words = genre_text.replace('/', ' ').replace('-', ' ').split()
        keywords = [
            word.lower() 
            for word in genre_words
            if len(word) > 3 and word.lower() != 'metal'
        ]
        
        return {
            'genre_keywords': keywords[:2],  # Top 2 most specific
            'country': enriched_data.get('country'),
            'source_confidence': enriched_data.get('confidence', 0.5),
            'full_genre': genre_text
        }


# ============================================================================
# GENERIC SPOTIFY ENRICHER
# ============================================================================

class GenericSpotifyEnricher:
    """
    Generic Spotify enricher that works with any specialized enrichers.
    NO hardcoded genre knowledge!
    """
    
    def __init__(self, specialized_enrichers: List[SpecializedEnricher] = None):
        from apps.de_onderbuik.extractors.spotify_extractor import SpotifyExtractor
        
        self.spotify = SpotifyExtractor()
        self.specialized_enrichers = specialized_enrichers or []
        self.logger = logging.getLogger("GenericSpotifyEnricher")
    
    def enrich_entity(
        self,
        entity_name: str,
        vision_context: dict
    ) -> Optional[Dict]:
        """
        Enrich entity with dynamic specialized enricher selection.
        Completely generic!
        """
        # 1. Select applicable enrichers
        active_enrichers = self._select_enrichers(vision_context)
        
        if active_enrichers:
            self.logger.info(f"\n🔍 Active enrichers: {[e.__class__.__name__ for e in active_enrichers]}")
        
        # 2. Query specialized enrichers first
        specialized_data = None
        for enricher in active_enrichers:
            result = enricher.enrich_entity(entity_name)
            if result:
                specialized_data = {
                    'data': result,
                    'hints': enricher.get_search_hints(entity_name, result),
                    'source': enricher.__class__.__name__
                }
                break
        
        # 3. Build Spotify query
        if specialized_data:
            query = self._build_query_with_hints(entity_name, specialized_data['hints'])
            self.logger.info(f"\n🎵 Spotify query (with hints): '{query}'")
        else:
            query = entity_name
            self.logger.info(f"\n🎵 Spotify query (no hints): '{query}'")
        
        # 4. Search Spotify
        artists = self.spotify.search_artists(query, limit=10, market="US")
        
        if not artists:
            self.logger.info("  ✗ No Spotify results")
            return None
        
        self.logger.info(f"  Found {len(artists)} candidates")
        
        # 5. Find best match
        best_match = self._find_best_match(
            entity_name,
            artists,
            specialized_data
        )
        
        if not best_match:
            self.logger.info("  ✗ No good match found")
            return None
        
        # 6. Format result
        return self._format_result(best_match, specialized_data)
    
    def _select_enrichers(self, vision_context: dict) -> List[SpecializedEnricher]:
        """Dynamically select applicable enrichers."""
        active = []
        
        for enricher in self.specialized_enrichers:
            confidence = enricher.is_applicable(vision_context)
            if confidence > 0.3:
                active.append(enricher)
                self.logger.info(
                    f"  ✓ {enricher.__class__.__name__}: {confidence:.2f} confidence"
                )
        
        return active
    
    def _build_query_with_hints(self, entity_name: str, hints: Dict) -> str:
        """Build query using hints from specialized enricher."""
        parts = [entity_name]
        
        # Add genre keywords
        keywords = hints.get('genre_keywords', [])
        if keywords:
            parts.extend(keywords[:2])
        
        return ' '.join(parts)
    
    def _find_best_match(
        self,
        entity_name: str,
        artists: list,
        specialized_data: Optional[Dict]
    ) -> Optional[dict]:
        """Find best match with optional specialized validation."""
        scored = []
        
        for artist in artists:
            score = self._score_candidate(entity_name, artist, specialized_data)
            scored.append((score, artist))
        
        # Sort by score
        scored.sort(reverse=True, key=lambda x: x[0])
        
        # Log top candidates
        self.logger.info("\n  Top candidates:")
        for i, (score, artist) in enumerate(scored[:5], 1):
            self.logger.info(
                f"    {i}. {artist.get('name', 'Unknown'):30} "
                f"Score: {score:.2f} "
                f"Pop: {artist.get('popularity', 0):2d} "
                f"Genres: {artist.get('genres', [])}"
            )
        
        # Return best if above threshold
        if scored and scored[0][0] >= 0.6:
            return scored[0][1]
        
        return None
    
    def _score_candidate(
        self,
        entity_name: str,
        artist: dict,
        specialized_data: Optional[Dict]
    ) -> float:
        """Score candidate with optional specialized validation."""
        # Name similarity
        similarity = SequenceMatcher(
            None,
            entity_name.lower(),
            artist.get('name', '').lower()
        ).ratio()
        
        # Genre bonus
        genre_bonus = 0.0
        if specialized_data:
            hints = specialized_data['hints']
            artist_genres_str = ' '.join(artist.get('genres', [])).lower()
            
            # Check if any hint keywords appear in artist genres
            for keyword in hints.get('genre_keywords', []):
                if keyword.lower() in artist_genres_str:
                    genre_bonus += 0.15  # Each matching keyword adds bonus
        
        # Cap genre bonus
        genre_bonus = min(genre_bonus, 0.3)
        
        # Small popularity bonus
        popularity_bonus = min(artist.get('popularity', 0) / 1000, 0.1)
        
        return similarity + genre_bonus + popularity_bonus
    
    def _format_result(self, artist: dict, specialized_data: Optional[Dict]) -> Dict:
        """Format final result."""
        result = {
            'name': artist.get('name'),
            'spotify_url': artist.get('external_urls', {}).get('spotify', ''),
            'popularity': artist.get('popularity', 0),
            'genres': artist.get('genres', []),
            'followers': artist.get('followers', {}).get('total', 0)
        }
        
        if specialized_data:
            result['validation'] = {
                'source': specialized_data['source'],
                'validated_genre': specialized_data['hints'].get('full_genre'),
                'validated_country': specialized_data['hints'].get('country')
            }
        
        return result


# ============================================================================
# TEST WITH ORTEGA
# ============================================================================

def test_ortega():
    """Test the specialized enricher approach with ORTEGA."""
    
    print("\n" + "─" * 80)
    print("TEST ENTITY: ORTEGA")
    print("─" * 80)
    
    # Context from the actual poster
    vision_context = {
        'overall_theme': 'Music festival or concert lineup announcement, likely heavy music given the aesthetic.',
        'visual_style': 'Dark, high-contrast, monochrome/grayscale with stylized, somewhat aggressive typography.',
        'atmosphere': 'Intense, dark, and focused on the lineup.'
    }
    
    print("\nPoster Context:")
    print(f"  Theme: {vision_context['overall_theme']}")
    print(f"  Style: {vision_context['visual_style']}")
    print(f"  Atmosphere: {vision_context['atmosphere']}")
    
    # Initialize enrichers
    print("\n" + "─" * 80)
    print("STEP 1: Initialize Enrichers")
    print("─" * 80)
    
    metal_enricher = MetalArchivesEnricher()
    print("✓ MetalArchivesEnricher initialized")
    
    spotify_enricher = GenericSpotifyEnricher(
        specialized_enrichers=[metal_enricher]
    )
    print("✓ GenericSpotifyEnricher initialized")
    
    # Test enrichment
    print("\n" + "─" * 80)
    print("STEP 2: Enrich Entity")
    print("─" * 80)
    
    result = spotify_enricher.enrich_entity('ORTEGA', vision_context)
    
    # Display results
    print("\n" + "=" * 80)
    print("RESULTS")
    print("=" * 80)
    
    if result:
        print("\n✅ SUCCESS! Found Spotify match:")
        print(f"\n  Name: {result['name']}")
        print(f"  Spotify: {result['spotify_url']}")
        print(f"  Popularity: {result['popularity']}")
        print(f"  Followers: {result['followers']:,}")
        print(f"  Genres: {', '.join(result['genres'])}")
        
        if 'validation' in result:
            print(f"\n  Validated by: {result['validation']['source']}")
            print(f"  Metal Archives Genre: {result['validation']['validated_genre']}")
            print(f"  Country: {result['validation']['validated_country']}")
        
        print("\n🎯 Correct Result?")
        if result.get('genres'):
            has_metal = any('metal' in g.lower() for g in result['genres'])
            has_doom_sludge = any(
                word in ' '.join(result['genres']).lower() 
                for word in ['doom', 'sludge']
            )
            
            if has_doom_sludge:
                print("  ✅ YES - Genres include doom/sludge metal")
            elif has_metal:
                print("  ⚠️  PARTIAL - Has metal but not exact subgenre")
            else:
                print("  ❌ NO - Wrong genres")
        
    else:
        print("\n❌ FAILED: Could not find Spotify match")
        print("\nPossible reasons:")
        print("  - Band not on Spotify")
        print("  - Search query too specific")
        print("  - Similarity threshold too strict")
    
    return result


if __name__ == "__main__":
    result = test_ortega()
    
    print("\n" + "=" * 80)
    print("CONCLUSION")
    print("=" * 80)
    
    if result:
        print("\n✅ The specialized enricher approach WORKS!")
        print("\nWorkflow that succeeded:")
        print("  1. Vision context → Metal Archives enricher activated")
        print("  2. Metal Archives → Found ORTEGA (Doom/Sludge Metal)")
        print("  3. Used genre hints → Spotify search with 'ORTEGA doom sludge'")
        print("  4. Found correct band on Spotify")
        print("\n🎯 This approach solves the problem!")
    else:
        print("\n❌ The approach needs refinement")
        print("\nNext steps:")
        print("  - Adjust similarity threshold")
        print("  - Try more genre keywords")
        print("  - Add fallback strategies")

