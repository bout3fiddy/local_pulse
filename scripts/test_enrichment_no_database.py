#!/usr/bin/env python3
"""
Test Enrichment Without Database

Tests vision + enrichment logic without requiring database.
Saves results to JSON for verification.
"""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

from dotenv import load_dotenv
load_dotenv()

import asyncio
import json

async def test():
    print("=" * 80)
    print("LOCAL ENRICHMENT TEST (No Database)")
    print("=" * 80)
    print()
    
    from apps.de_onderbuik.scrapers.extract import Extractor
    from apps.de_onderbuik.enrichment.contracts import EntityData
    from apps.de_onderbuik.enrichment import create_text_enricher
    
    # Step 1: Vision analysis
    print("Step 1: Vision Analysis")
    print("-" * 80)
    
    extractor = Extractor()
    test_image = 'images/village_coffee_poster_wall_16_aug_2025_cropped.jpg'
    
    print(f"Analyzing: {test_image}")
    
    vision_result = extractor._combined_vision_ocr(test_image, display_progress=False)
    
    genre_hints = vision_result.vision_context.get('genre_hints', [])
    print(f"✓ Genre hints: {genre_hints}")
    print(f"✓ Entities: {len(vision_result.entities)}")
    print()
    
    # Step 2: Enrichment (without database)
    print("Step 2: Multi-Provider Enrichment")
    print("-" * 80)
    
    # Create enrichment orchestrator
    from apps.de_onderbuik.enrichment.orchestrator import ParallelizedTextEnrichmentOrchestrator
    from apps.de_onderbuik.core.openrouter import OpenRouterClient
    from apps.de_onderbuik.enrichment.providers import SpotifyEnrichmentProvider
    from apps.de_onderbuik.extractors.spotify_extractor import SpotifyExtractor
    from apps.de_onderbuik.enrichment.filtering import RuleBasedEnrichmentFilter
    from apps.de_onderbuik.enrichment.formatting import ComprehensiveEnrichmentFormatter
    from apps.de_onderbuik.core.entity_extraction import ParallelizedEntityExtractor
    
    # Create minimal orchestrator for testing
    openrouter = OpenRouterClient()
    entity_extractor = ParallelizedEntityExtractor(openrouter)
    
    spotify = SpotifyExtractor()
    spotify_provider = SpotifyEnrichmentProvider(spotify, specialized_enrichers=[])
    
    text_enricher = ParallelizedTextEnrichmentOrchestrator(
        entity_extractor=entity_extractor,
        enrichment_providers=[spotify_provider],
        enrichment_filter=RuleBasedEnrichmentFilter(),
        enrichment_formatter=ComprehensiveEnrichmentFormatter(),
        max_workers=2
    )
    
    # Prepare entities
    entity_data_list = [
        EntityData(
            name=e.get('name', ''),
            entity_type=e.get('entity_type', 'Unknown'),
            context=e.get('insights', ''),
            confidence=float(e.get('confidence', 0.9)),
            metadata={'search_query': e.get('search_query', '')}
        )
        for e in vision_result.entities[:5]  # Test first 5
    ]
    
    # Event context for enrichment
    event_context = {
        'vision_context': vision_result.vision_context,
        'events': vision_result.events
    }
    
    print("Enriching entities...")
    print(f"  Using search queries from vision model")
    print()
    
    # Enrich (this calls Spotify, Google CSE, etc.)
    from apps.de_onderbuik.enrichment.contracts import EnrichmentConfig
    
    config = EnrichmentConfig(
        enable_progress=False,
        max_entities=5,
        spotify_search_limit=5,
        kg_search_limit=2,
        places_search_limit=1
    )
    
    enrichment_result = text_enricher._enrich_with_all_providers_parallel(
        entities=entity_data_list,
        location_data=None,
        website_content="",
        config=config,
        raw_text=vision_result.poster_text,
        vision_context=vision_result.vision_context,
        seed_entities=vision_result.entities,
        event_context=event_context
    )
    
    # Step 3: Analyze results
    print()
    print("=" * 80)
    print("ENRICHMENT RESULTS")
    print("=" * 80)
    print()
    
    spotify_data = getattr(enrichment_result, 'spotify', {})
    social_data = getattr(enrichment_result, 'social_media', {})
    
    for entity in vision_result.entities[:5]:
        name = entity.get('name', 'Unknown')
        search_query = entity.get('search_query', 'N/A')
        
        print(f"{name}:")
        print(f"  Vision query: \"{search_query}\"")
        
        # Check Spotify
        if name in spotify_data:
            spotify_info = spotify_data[name]
            spotify_url = spotify_info.get('spotify_url', 'N/A')
            print(f"  Spotify: {spotify_url}")
        
        # Check Google CSE description
        if name in social_data:
            social_info = social_data[name]
            description = social_info.get('high_level_info', '')
            
            if description:
                # Validate
                desc_lower = description.lower()
                has_music = any(w in desc_lower for w in ['band', 'music', 'album', 'rock', 'metal', 'punk'])
                has_wrong = any(w in desc_lower for w in ['watch', 'watches', 'food', 'taco', 'salsa', 'actress'])
                
                if has_wrong:
                    print(f"  ❌ Description: {description[:60]}... (WRONG!)")
                elif has_music:
                    print(f"  ✅ Description: {description[:60]}...")
                else:
                    print(f"  ⚠️  Description: {description[:60]}...")
        
        print()
    
    # Save full results
    output_file = 'outputs/local_enrichment_test.json'
    
    # Build output
    output = {
        'vision_analysis': vision_result.vision_context,
        'poster_text': vision_result.poster_text,
        'entities': []
    }
    
    for entity in vision_result.entities[:5]:
        name = entity.get('name')
        enriched_entity = {
            'name': name,
            'entity_type': entity.get('entity_type'),
            'search_query': entity.get('search_query'),
            'spotify': spotify_data.get(name, {}),
            'social_media': social_data.get(name, {}).get('social_platforms', {}),
            'description': social_data.get(name, {}).get('high_level_info', '')
        }
        output['entities'].append(enriched_entity)
    
    with open(output_file, 'w') as f:
        json.dump(output, f, indent=2)
    
    print("=" * 80)
    print(f"✓ Results saved to: {output_file}")
    print()
    print("Check the file to verify:")
    print("  - Vision generated good search queries?")
    print("  - Spotify found correct artists?")
    print("  - Descriptions are music-related (not watches/food)?")
    print()
    print("If all checks pass → Ready to deploy to GCP!")


if __name__ == "__main__":
    asyncio.run(test())

