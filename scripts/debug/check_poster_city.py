"""
Check why a poster has no city displayed.

This script checks the Google Places data stored for a venue entity
and verifies if the city extraction logic can find it.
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

from apps.frontend.database import extract_city_from_google_places

load_dotenv()


async def check_poster_city(poster_id: str):
    """Check city extraction for a specific poster."""
    conn = await asyncpg.connect(os.getenv('DATABASE_URL'))
    
    try:
        # Get venue entity
        venue = await conn.fetchrow("""
            SELECT name, google_places, entity_type 
            FROM entities 
            WHERE poster_id = $1 AND entity_type = $2
        """, poster_id, 'venue')
        
        if not venue:
            print(f"❌ No venue found for poster {poster_id}")
            return
        
        print(f"✅ Found venue: {venue['name']}")
        print(f"\n{'='*60}")
        print("Google Places Data Structure:")
        print(f"{'='*60}")
        
        if venue['google_places']:
            gp = venue['google_places']
            
            # Pretty print the structure
            print(json.dumps(gp, indent=2, default=str))
            
            # Check addressComponents
            addr_comp = gp.get('addressComponents', [])
            addr_comp_snake = gp.get('address_components', [])
            
            print(f"\n{'='*60}")
            print("Address Components Check:")
            print(f"{'='*60}")
            print(f"addressComponents (camelCase): {len(addr_comp)} components")
            print(f"address_components (snake_case): {len(addr_comp_snake)} components")
            
            if addr_comp:
                print("\naddressComponents (camelCase) contents:")
                for i, comp in enumerate(addr_comp):
                    types = comp.get('types', [])
                    print(f"  [{i}] types: {types}")
                    if 'locality' in types:
                        print(f"      ✅ Found locality!")
                        print(f"      longText: {comp.get('longText')}")
                        print(f"      longName: {comp.get('longName')}")
                        print(f"      shortText: {comp.get('shortText')}")
                        print(f"      shortName: {comp.get('shortName')}")
            
            if addr_comp_snake:
                print("\naddress_components (snake_case) contents:")
                for i, comp in enumerate(addr_comp_snake):
                    types = comp.get('types', [])
                    print(f"  [{i}] types: {types}")
                    if 'locality' in types:
                        print(f"      ✅ Found locality!")
                        print(f"      longText: {comp.get('longText')}")
                        print(f"      longName: {comp.get('longName')}")
                        print(f"      long_name: {comp.get('long_name')}")
                        print(f"      short_name: {comp.get('short_name')}")
            
            # Try extraction function
            print(f"\n{'='*60}")
            print("Testing extract_city_from_google_places():")
            print(f"{'='*60}")
            extracted_city = extract_city_from_google_places(gp)
            if extracted_city:
                print(f"✅ Extracted city: '{extracted_city}'")
            else:
                print("❌ No city extracted!")
                
                # Check formatted address
                address = gp.get('address', '') or gp.get('formattedAddress', '') or gp.get('formatted_address', '')
                if address:
                    print(f"\nFormatted address: {address}")
                    parts = [p.strip() for p in address.split(',')]
                    print(f"Address parts: {parts}")
        else:
            print("❌ No google_places data stored")
            
    finally:
        await conn.close()


if __name__ == "__main__":
    import sys
    poster_id = sys.argv[1] if len(sys.argv) > 1 else "df9d6682-6e29-46f1-a839-59549a4c03cf"
    asyncio.run(check_poster_city(poster_id))
