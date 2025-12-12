#!/usr/bin/env python3
"""
Diagnostic script to investigate why city badge is missing on poster cards.

This script:
1. Queries the entities table for specific poster IDs
2. Prints the full Google Places data structure
3. Tests each extraction strategy and shows where it fails
4. Compares working vs non-working posters
"""

import asyncio
import asyncpg
import json
import os
import sys
from pathlib import Path
from dotenv import load_dotenv

# Add project root to path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

# Set LOCAL_MODE before importing
os.environ["LOCAL_MODE"] = "true"

from apps.frontend.database import extract_city_from_google_places
from apps.ingestion.core.database import get_database_pool

load_dotenv()


async def diagnose_poster(poster_id: str, db_pool):
    """
    Diagnose city extraction for a specific poster.
    
    @param poster_id: Poster UUID
    @type poster_id: str
    @param db_pool: Database connection pool
    @type db_pool: asyncpg.Pool
    """
    async with db_pool.acquire() as conn:
        # Get venue entity
        venue = await conn.fetchrow("""
            SELECT entity_id, name, google_places, poster_id
            FROM entities 
            WHERE poster_id = $1 AND entity_type = 'venue'
            ORDER BY confidence DESC NULLS LAST
            LIMIT 1
        """, poster_id)
        
        if not venue:
            print(f"\n❌ No venue found for poster {poster_id}")
            return
        
        print(f"\n{'='*80}")
        print(f"POSTER: {poster_id}")
        print(f"VENUE: {venue['name']}")
        print(f"{'='*80}")
        
        if not venue['google_places']:
            print("❌ No google_places data stored")
            return
        
        # Parse JSONB - asyncpg returns it as dict or str depending on version
        gp_raw = venue['google_places']
        if isinstance(gp_raw, str):
            gp = json.loads(gp_raw)
        else:
            gp = gp_raw
        
        # Print structure
        print(f"\n📋 Google Places Data Structure:")
        print(f"   Keys: {list(gp.keys())}")
        
        # Check addressComponents
        addr_comp_camel = gp.get('addressComponents', [])
        addr_comp_snake = gp.get('address_components', [])
        
        print(f"\n📍 Address Components:")
        print(f"   addressComponents (camelCase): {len(addr_comp_camel)} components")
        print(f"   address_components (snake_case): {len(addr_comp_snake)} components")
        
        if addr_comp_camel:
            print(f"\n   addressComponents details:")
            for i, comp in enumerate(addr_comp_camel):
                types = comp.get('types', [])
                print(f"      [{i}] types: {types}")
                print(f"          longText: {comp.get('longText')}")
                print(f"          shortText: {comp.get('shortText')}")
                print(f"          longName: {comp.get('longName')}")
                print(f"          shortName: {comp.get('shortName')}")
                if 'locality' in types:
                    print(f"          ✅ FOUND LOCALITY!")
        
        if addr_comp_snake:
            print(f"\n   address_components details:")
            for i, comp in enumerate(addr_comp_snake):
                types = comp.get('types', [])
                print(f"      [{i}] types: {types}")
                print(f"          longText: {comp.get('longText')}")
                print(f"          long_name: {comp.get('long_name')}")
                print(f"          short_name: {comp.get('short_name')}")
                if 'locality' in types:
                    print(f"          ✅ FOUND LOCALITY!")
        
        # Check formatted address
        address = gp.get('address', '') or gp.get('formattedAddress', '') or gp.get('formatted_address', '')
        print(f"\n📮 Formatted Address:")
        print(f"   address: {gp.get('address', 'NOT FOUND')}")
        print(f"   formattedAddress: {gp.get('formattedAddress', 'NOT FOUND')}")
        print(f"   formatted_address: {gp.get('formatted_address', 'NOT FOUND')}")
        if address:
            print(f"   ✅ Using: {address}")
            parts = [p.strip() for p in address.split(',')]
            print(f"   Parts: {parts}")
        
        # Test extraction function
        print(f"\n🔍 Testing extract_city_from_google_places():")
        print(f"{'='*80}")
        extracted_city = extract_city_from_google_places(gp)
        
        if extracted_city:
            print(f"✅ SUCCESS: Extracted city: '{extracted_city}'")
        else:
            print(f"❌ FAILED: No city extracted!")
            print(f"\n   Full Google Places data:")
            print(json.dumps(gp, indent=2, default=str))
        
        # Manual strategy testing
        print(f"\n🔬 Manual Strategy Testing:")
        print(f"{'='*80}")
        
        # Strategy 1: addressComponents
        if addr_comp_camel:
            for comp in addr_comp_camel:
                types = comp.get('types', [])
                if isinstance(types, list) and 'locality' in types:
                    city = comp.get('longText') or comp.get('longName') or comp.get('long_name')
                    if city:
                        print(f"✅ Strategy 1 (addressComponents): Found '{city}'")
                        break
            else:
                print(f"❌ Strategy 1 (addressComponents): No locality found")
        else:
            print(f"❌ Strategy 1 (addressComponents): No addressComponents array")
        
        # Strategy 2: address_components
        if addr_comp_snake:
            for comp in addr_comp_snake:
                types = comp.get('types', [])
                if isinstance(types, list) and 'locality' in types:
                    city = comp.get('longText') or comp.get('long_name')
                    if city:
                        print(f"✅ Strategy 2 (address_components): Found '{city}'")
                        break
            else:
                print(f"❌ Strategy 2 (address_components): No locality found")
        else:
            print(f"❌ Strategy 2 (address_components): No address_components array")
        
        # Strategy 3: Formatted address parsing
        if address:
            parts = [p.strip() for p in address.split(',')]
            found_city = None
            for i, part in enumerate(parts[1:], start=1):
                words = part.split()
                if not words:
                    continue
                
                first_word = words[0]
                if first_word.isdigit() or (len(first_word) <= 6 and any(c.isdigit() for c in first_word)):
                    # Postal code format - extract city from remaining words
                    city_words = []
                    for word in words[1:]:
                        if len(word) <= 3 and word.isupper() and word.isalpha():
                            continue
                        if word.lower() in ['nl', 'nederland', 'netherlands']:
                            continue
                        city_words.append(word)
                    if city_words:
                        found_city = ' '.join(city_words)
                        print(f"✅ Strategy 3 (formatted address - postal code): Found '{found_city}' from part '{part}'")
                        break
                    continue
                
                if first_word.lower() in ['nl', 'nederland', 'netherlands', 'the']:
                    continue
                
                # Regular city part
                city_words = []
                for word in words:
                    if word.isdigit() or (len(word) <= 6 and any(c.isdigit() for c in word)):
                        continue
                    if len(word) <= 3 and word.isupper() and word.isalpha():
                        continue
                    if word.lower() in ['nl', 'nederland', 'netherlands']:
                        continue
                    city_words.append(word)
                if city_words:
                    found_city = ' '.join(city_words)
                    print(f"✅ Strategy 3 (formatted address - regular): Found '{found_city}' from part '{part}'")
                    break
            
            if not found_city:
                print(f"❌ Strategy 3 (formatted address): Could not extract city from '{address}'")
        else:
            print(f"❌ Strategy 3 (formatted address): No address available")


async def main():
    """Main entry point."""
    import sys
    
    # Poster IDs to test
    poster_ids = [
        'df9d6682-6e29-46f1-a839-59549a4c03cf',  # De Sering (Amsterdam) - FAILING
        '86fc06c2-b9cc-4052-94d3-cc0204cc7482',  # Second poster to compare
    ]
    
    # Allow command line override
    if len(sys.argv) > 1:
        poster_ids = sys.argv[1:]
    
    db_pool = await get_database_pool()
    
    try:
        for poster_id in poster_ids:
            await diagnose_poster(poster_id, db_pool)
        
        print(f"\n{'='*80}")
        print("DIAGNOSIS COMPLETE")
        print(f"{'='*80}")
        
    finally:
        await db_pool.close()


if __name__ == "__main__":
    asyncio.run(main())
