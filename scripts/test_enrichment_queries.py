#!/usr/bin/env python3
"""
Test Enrichment Queries

Purpose:
    Shows what queries are actually being sent to Google CSE for entity enrichment
    without running the full pipeline. Helps debug enrichment quality issues.

Usage:
    python scripts/test_enrichment_queries.py
"""

import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from dotenv import load_dotenv
load_dotenv()

import logging
logging.basicConfig(
    level=logging.INFO,
    format='%(levelname)s - %(name)s - %(message)s'
)

async def test_queries():
    """Test what queries are generated for IMG_8257 entities."""
    
    # Sample entities from IMG_8257 poster
    test_entities = [
        {
            "name": "NASTIA CISTAKOVA",
            "entity_type": "Illustrator",
            "search_query": "NASTIA CISTAKOVA Illustrator Utrecht"
        },
        {
            "name": "ZUZA LOCH", 
            "entity_type": "Illustrator",
            "search_query": "ZUZA LOCH illustrator graphic design"
        },
        {
            "name": "BOB MOLLEMA",
            "entity_type": "Illustrator",
            "search_query": "BOB MOLLEMA artist graphic design"
        }
    ]
    
    print("=" * 80)
    print("GOOGLE CSE ENRICHMENT QUERIES")
    print("=" * 80)
    print()
    
    from apps.de_onderbuik.extractors.google_custom_search_extractor import GoogleCustomSearchExtractor
    
    extractor = GoogleCustomSearchExtractor()
    
    for entity in test_entities:
        entity_name = entity['name']
        entity_type = entity['entity_type']
        vision_query = entity['search_query']
        
        print(f"Entity: {entity_name}")
        print(f"Type: {entity_type}")
        print(f"Vision-generated query: '{vision_query}'")
        print()
        
        # Show what query would be sent to Google CSE
        location = "Utrecht"
        
        print(f"📡 Query sent to Google CSE:")
        print(f"   Base query: '{vision_query}'")
        print(f"   Location: {location}")
        print(f"   Num results: 5")
        print()
        
        # Actually run the search to see results
        try:
            result = extractor.search_with_multi_query_ai_synthesis(
                entity_name=entity_name,
                entity_type=entity_type,
                location=location,
                base_query=vision_query,
                num_results=5
            )
            
            print(f"✅ Search successful!")
            print(f"   Description: {result.get('entity', {}).get('enrichment_data', {}).get('description', 'N/A')[:100]}...")
            print()
            
            social_media = result.get('entity', {}).get('social_media', {})
            if social_media:
                print(f"   Social media found:")
                for platform, url in social_media.items():
                    print(f"     - {platform}: {url}")
            else:
                print(f"   No social media found")
                
        except Exception as e:
            print(f"❌ Search failed: {e}")
        
        print()
        print("-" * 80)
        print()

if __name__ == "__main__":
    asyncio.run(test_queries())

