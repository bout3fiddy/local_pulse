#!/usr/bin/env python3
"""
Complete Local Pipeline Test

Sets up local database, ingests poster, enriches it, and shows results.
Full end-to-end test without touching GCP.
"""

import asyncio
import asyncpg
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from dotenv import load_dotenv
load_dotenv()

async def main():
    print("=" * 80)
    print("COMPLETE LOCAL PIPELINE TEST")
    print("=" * 80)
    print()
    
    # Step 1: Check local database
    print("Step 1: Local Database Setup")
    print("-" * 80)
    
    local_db_url = os.getenv('LOCAL_DATABASE_URL', 'postgresql://localhost:5432/localpulse_local')
    print(f"Database URL: {local_db_url}")
    
    try:
        conn = await asyncpg.connect(local_db_url)
        version = await conn.fetchval('SELECT version()')
        print(f"✓ Connected: {version.split()[0:2]}")
        
        # Check if tables exist
        tables = await conn.fetch("""
            SELECT tablename FROM pg_tables 
            WHERE schemaname = 'public'
        """)
        table_names = [t['tablename'] for t in tables]
        
        if 'posters' in table_names and 'entities' in table_names:
            print(f"✓ Tables exist: {', '.join(table_names)}")
        else:
            print(f"✗ Missing tables. Run: python scripts/setup_local_db.py")
            await conn.close()
            return
        
        await conn.close()
        
    except Exception as e:
        print(f"✗ Database connection failed: {e}")
        print()
        print("To setup local database:")
        print("  1. Start PostgreSQL locally")
        print("  2. Create database: CREATE DATABASE localpulse_local;")
        print("  3. Run: python scripts/setup_local_db.py")
        print("  4. Set LOCAL_DATABASE_URL env var")
        return
    
    # Step 2: Ingest poster locally
    print()
    print("Step 2: Local Poster Ingestion")
    print("-" * 80)
    
    # Use an available test image
    test_image = 'images/village_coffee_poster_wall_16_aug_2025_cropped.jpg'
    
    if not Path(test_image).exists():
        print(f"✗ Test image not found: {test_image}")
        return
    
    print(f"Test image: {test_image}")
    
    # Import extractor
    from apps.de_onderbuik.scrapers.extract import Extractor
    
    # Override DATABASE_URL to use local
    os.environ['DATABASE_URL'] = local_db_url
    
    print("Running full extraction + enrichment...")
    print()
    
    extractor = Extractor(
        vision_model='google/gemini-2.5-flash-lite-preview-09-2025',
        enrichment_timeout=60.0
    )
    
    # Run full pipeline
    try:
        result_json = await extractor.extract_and_enrich(
            test_image,
            max_entities=10,
            display_progress=True,
            force_enrichment=True
        )
        
        result = json.loads(result_json)
        
        print()
        print("=" * 80)
        print("ENRICHMENT RESULTS")
        print("=" * 80)
        
        # Show vision analysis
        vision = result.get('vision_analysis', {})
        print()
        print("Vision Analysis:")
        print(f"  Theme: {vision.get('overall_theme', 'N/A')}")
        print(f"  Genre Hints: {vision.get('genre_hints', [])}")
        print()
        
        # Show enriched entities
        entities = result.get('entities', [])
        print(f"Enriched Entities: {len(entities)}")
        print()
        
        for i, entity in enumerate(entities[:5], 1):
            print(f"{i}. {entity.get('name', 'Unknown')}")
            print(f"   Search Query: \"{entity.get('search_query', 'N/A')}\"")
            
            # Check enrichment
            spotify = entity.get('spotify', {})
            if spotify and spotify.get('url'):
                print(f"   Spotify: {spotify.get('url')}")
            
            description = entity.get('description', '')
            if description:
                # Check if it's correct
                desc_lower = description.lower()
                has_music = any(w in desc_lower for w in ['band', 'music', 'album', 'metal', 'rock', 'punk'])
                has_wrong = any(w in desc_lower for w in ['watch', 'food', 'taco', 'actress'])
                
                if has_wrong:
                    print(f"   ❌ Description: {description[:50]}... (NON-MUSICAL!)")
                elif has_music:
                    print(f"   ✓ Description: {description[:50]}... (looks correct)")
                else:
                    print(f"   Description: {description[:50]}...")
            
            print()
        
        # Summary
        print("=" * 80)
        print("TEST SUMMARY")
        print("=" * 80)
        print()
        print(f"✓ Vision generated genre_hints: {vision.get('genre_hints', [])}")
        print(f"✓ Vision generated search queries for {len(entities)} entities")
        
        entities_with_spotify = sum(1 for e in entities if e.get('spotify', {}).get('url'))
        print(f"✓ Found Spotify for {entities_with_spotify}/{len(entities)} entities")
        
        # Check for wrong enrichment
        wrong_entities = []
        for e in entities:
            desc = e.get('description', '').lower()
            if any(w in desc for w in ['watch', 'food', 'taco', 'actress']):
                wrong_entities.append(e.get('name'))
        
        if wrong_entities:
            print(f"❌ Wrong enrichment for: {', '.join(wrong_entities)}")
        else:
            print(f"✅ No obvious wrong enrichment detected!")
        
        print()
        print("If results look good → Ready to deploy to GCP")
        print("If results still wrong → Need to debug Gemini synthesis")
        
    except Exception as e:
        print(f"✗ Enrichment failed: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    print()
    print("This script tests the COMPLETE local pipeline:")
    print("  1. Local PostgreSQL database")
    print("  2. Vision analysis with genre_hints + search_queries")
    print("  3. Multi-provider enrichment (Spotify, Google CSE)")
    print("  4. Database storage")
    print("  5. Results verification")
    print()
    print("Prerequisites:")
    print("  - PostgreSQL running locally")
    print("  - LOCAL_DATABASE_URL set (or uses default)")
    print("  - API keys configured (.env)")
    print()
    
    asyncio.run(main())

