#!/usr/bin/env python3
"""
Local Full Enrichment Test

Tests the complete enrichment pipeline locally with vision-generated
search queries to verify it works before deploying to GCP.
"""

import sys
from pathlib import Path
sys.path.insert(0, str(Path.cwd()))

from dotenv import load_dotenv
load_dotenv()

import asyncio
import json

async def test_full_enrichment(image_path):
    """Run full enrichment pipeline locally and analyze results."""
    from apps.de_onderbuik.scrapers.extract import Extractor
    
    print(f"Testing: {image_path}")
    print("=" * 80)
    print()
    
    extractor = Extractor(
        vision_model='google/gemini-2.5-flash-lite-preview-09-2025',
        enrichment_timeout=60.0
    )
    
    # Run full extraction and enrichment
    print("Running full enrichment pipeline...")
    print("(Vision analysis + entity extraction + multi-provider enrichment)")
    print()
    
    result_json = await extractor.extract_and_enrich(
        image_path,
        max_entities=10,
        display_progress=False,
        force_enrichment=True
    )
    
    result = json.loads(result_json)
    
    # Analyze vision analysis
    print("\n" + "=" * 80)
    print("VISION ANALYSIS")
    print("=" * 80)
    
    vision = result.get('vision_analysis', {})
    print(f"\nTheme: {vision.get('overall_theme', 'N/A')}")
    print(f"Style: {vision.get('visual_style', 'N/A')}")
    print(f"Genre Hints: {vision.get('genre_hints', [])}")
    
    # Analyze entities and their enrichment
    print("\n" + "=" * 80)
    print("ENTITY ENRICHMENT RESULTS")
    print("=" * 80)
    
    entities = result.get('entities', [])
    print(f"\nTotal entities: {len(entities)}")
    print()
    
    for i, entity in enumerate(entities[:8], 1):
        print(f"{i}. {entity.get('name', 'Unknown')}")
        print(f"   Type: {entity.get('entity_type', 'Unknown')}")
        
        # Show search query
        search_query = entity.get('search_query', 'N/A')
        print(f"   Search Query: \"{search_query}\"")
        
        # Show Spotify result
        spotify = entity.get('spotify', {})
        if spotify and spotify.get('url'):
            print(f"   Spotify: {spotify.get('url')}")
            
            # Check if description mentions correct type
            description = entity.get('description', '').lower()
            
            # Simple validation
            if entity.get('is_musical'):
                has_music = any(word in description for word in ['band', 'music', 'album', 'metal', 'rock'])
                has_wrong = any(word in description for word in ['watch', 'food', 'taco', 'actress'])
                
                if has_wrong:
                    print(f"   ❌ WRONG: Description mentions non-musical entity")
                    print(f"      \"{description[:60]}...\"")
                elif has_music:
                    print(f"   ✅ Looks correct (mentions music/band)")
                else:
                    print(f"   ⚠️  Description: {description[:60]}...")
        else:
            print(f"   Spotify: Not found")
        
        print()
    
    return result


if __name__ == "__main__":
    # Test with Village Coffee poster (similar aesthetic)
    print("LOCAL ENRICHMENT TEST")
    print("=" * 80)
    print()
    print("Testing with available local poster...")
    print("(Village Coffee has noise rock/experimental bands - similar to metal)")
    print()
    
    result = asyncio.run(test_full_enrichment(
        'images/village_coffee_poster_wall_16_aug_2025_cropped.jpg'
    ))
    
    print("\n" + "=" * 80)
    print("ANALYSIS")
    print("=" * 80)
    
    genre_hints = result.get('vision_analysis', {}).get('genre_hints', [])
    entities_with_spotify = sum(
        1 for e in result.get('entities', []) 
        if e.get('spotify', {}).get('url')
    )
    
    print(f"\nGenre hints generated: {genre_hints}")
    print(f"Entities with Spotify: {entities_with_spotify}/{len(result.get('entities', []))}")
    
    print("\n✅ If this works well, we're ready to deploy to GCP!")
    print("✅ No Metal Archives needed!")
    print("✅ Vision-generated queries should work for all event types!")

