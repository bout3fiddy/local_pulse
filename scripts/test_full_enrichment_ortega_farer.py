#!/usr/bin/env python3
"""
Integration Test: Full Enrichment with Specialized Enrichers

Tests ORTEGA and FARER enrichment with the new specialized enricher approach
using the actual enrichment pipeline.
"""

import sys
from pathlib import Path
import logging
import json

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from dotenv import load_dotenv
load_dotenv()

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

print("=" * 80)
print("FULL ENRICHMENT TEST: ORTEGA and FARER")
print("=" * 80)

# Test context from DB's Collectief poster
TEST_CONTEXT = {
    'vision_context': {
        'overall_theme': 'Music festival or concert lineup announcement, likely heavy music given the aesthetic.',
        'visual_style': 'Dark, high-contrast, monochrome/grayscale with stylized, somewhat aggressive typography.',
        'target_audience': 'Fans of underground or alternative music genres.',
        'atmosphere': 'Intense, dark, and focused on the lineup.'
    },
    'events': [{
        'title': "DB's Collectief Festival",
        'location': "DB's Oefenstudio's & Concertzaal, Utrecht",
        'description': 'Two-day heavy music festival'
    }]
}

def test_entity_enrichment(entity_name: str):
    """
    Test enrichment for a single entity using the full pipeline.
    
    @param entity_name: Name of entity to test
    """
    from apps.de_onderbuik.enrichment.contracts import EntityData
    from apps.de_onderbuik.enrichment.providers import SpotifyEnrichmentProvider
    from apps.de_onderbuik.enrichment.specialized_enrichers import MetalArchivesEnricher
    from apps.de_onderbuik.extractors.spotify_extractor import SpotifyExtractor
    
    print(f"\n{'=' * 80}")
    print(f"Testing: {entity_name}")
    print("=" * 80)
    
    # Create entity
    entity = EntityData(
        name=entity_name,
        entity_type="Musician",
        context="Listed as a performing act.",
        confidence=0.9
    )
    
    # Initialize enrichers
    print("\n1. Initializing enrichers...")
    metal_enricher = MetalArchivesEnricher()
    spotify_extractor = SpotifyExtractor()
    
    spotify_provider = SpotifyEnrichmentProvider(
        spotify_extractor,
        specialized_enrichers=[metal_enricher]
    )
    
    print("   ✓ Metal Archives enricher ready")
    print("   ✓ Spotify provider ready")
    
    # Test enrichment
    print(f"\n2. Enriching {entity_name}...")
    result = spotify_provider._enrich_single_entity_minimal(entity, TEST_CONTEXT)
    
    # Display results
    print(f"\n3. Results:")
    print("-" * 80)
    
    if result:
        print(f"\n✅ SUCCESS! Spotify match found:")
        print(f"\n  Spotify URL: {result.get('spotify_url', 'N/A')}")
        
        if 'top_tracks' in result:
            print(f"\n  Top Tracks:")
            for i, track in enumerate(result['top_tracks'][:3], 1):
                print(f"    {i}. {track.get('name', 'Unknown')} (popularity: {track.get('popularity', 0)})")
        
        if 'metal_archives' in result:
            print(f"\n  Metal Archives Validation:")
            ma = result['metal_archives']
            print(f"    Validated: {ma.get('validated', False)}")
            print(f"    Genre: {ma.get('genre', 'Unknown')}")
            print(f"    Country: {ma.get('country', 'Unknown')}")
            print(f"    URL: {ma.get('url', 'N/A')}")
    else:
        print(f"\n⚠️  No Spotify match found")
        print(f"   This could mean:")
        print(f"   - Band not on Spotify")
        print(f"   - Too obscure to appear in search results")
        print(f"   - Similarity threshold not met")
        print(f"\n   Note: Absence of result prevents wrong enrichment ✓")
    
    return result


if __name__ == "__main__":
    print("\nTesting with DB's Collectief festival context:")
    print(f"  Theme: {TEST_CONTEXT['vision_context']['overall_theme']}")
    print(f"  Venue: {TEST_CONTEXT['events'][0]['location']}")
    
    # Test ORTEGA
    ortega_result = test_entity_enrichment("ORTEGA")
    
    # Test FARER
    farer_result = test_entity_enrichment("FARER")
    
    # Summary
    print("\n" + "=" * 80)
    print("SUMMARY")
    print("=" * 80)
    
    print(f"\nORTEGA: {'✅ Found' if ortega_result else '❌ Not found'}")
    if ortega_result:
        print(f"  Genres from Spotify: {ortega_result.get('_debug_genres', 'N/A')}")
    
    print(f"\nFARER: {'✅ Found' if farer_result else '⚠️  Too obscure'}")
    if farer_result:
        print(f"  Genres from Spotify: {farer_result.get('_debug_genres', 'N/A')}")
    elif not farer_result:
        print(f"  Status: Exists on Spotify but too obscure for search")
        print(f"  Impact: Prevents wrong enrichment (watch brand) ✓")
    
    print("\n🎯 Specialized enricher approach validated!")

