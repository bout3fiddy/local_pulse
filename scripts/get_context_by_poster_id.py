#!/usr/bin/env python3
"""
Script to retrieve and display the context document for a specific poster ID.
"""
import asyncio
import sys
import os
import json
from pathlib import Path

# Add parent directory to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from dotenv import load_dotenv
load_dotenv()

import asyncpg

PROJECT_ID = "localpulse-469114"

def get_production_database_url() -> str:
    """
    Get production database URL from Google Cloud Secret Manager.
    
    @return: Database connection string
    @rtype: str
    """
    try:
        from google.cloud import secretmanager
        
        client = secretmanager.SecretManagerServiceClient()
        # Try SUPABASE_DATABASE_URL first (production uses Supabase)
        name = f"projects/{PROJECT_ID}/secrets/SUPABASE_DATABASE_URL/versions/latest"
        response = client.access_secret_version(request={"name": name})
        return response.payload.data.decode("UTF-8")
    except Exception as e:
        print(f"Failed to fetch SUPABASE_DATABASE_URL, trying DATABASE_URL: {e}")
        try:
            # Fallback to DATABASE_URL
            name = f"projects/{PROJECT_ID}/secrets/DATABASE_URL/versions/latest"
            response = client.access_secret_version(request={"name": name})
            return response.payload.data.decode("UTF-8")
        except Exception as e2:
            raise ValueError(f"Failed to fetch database URL from Secret Manager: {e2}")

async def get_context_document(uuid: str):
    """
    Get the context document for a specific UUID (could be poster_id or event_id).
    
    @param uuid: UUID that could be a poster_id or event_id
    @type uuid: str
    """
    # Get production database URL from Secret Manager
    database_url = get_production_database_url()
    print(f"✅ Connected to production database")
    
    # Disable statement cache for pgbouncer compatibility (Supabase uses pgbouncer)
    conn = await asyncpg.connect(
        database_url,
        statement_cache_size=0
    )
    
    try:
        # First, check if it's an event_id
        event_row = await conn.fetchrow("""
            SELECT poster_id, event_id, title, location as event_location
            FROM events
            WHERE event_id::text = $1
        """, uuid)
        
        if event_row:
            poster_id = event_row['poster_id']
            print(f"Found as EVENT_ID: {uuid}")
            print(f"Associated POSTER_ID: {poster_id}")
            print(f"Event Title: {event_row['title']}")
            print(f"Event Location: {event_row['event_location']}")
        else:
            # Try as poster_id
            poster_id = uuid
            print(f"Trying as POSTER_ID: {uuid}")
        
        # Get context document and related data
        row = await conn.fetchrow("""
            SELECT 
                va.poster_id, 
                va.created_at, 
                va.context_document,
                va.poster_text,
                va.extracted_events::text as extracted_events_json,
                va.extracted_entities::text as extracted_entities_json,
                p.user_provided_urls,
                p.location_hint,
                p.extra_context,
                e.title,
                e.location as event_location,
                e.description,
                e.event_datetime,
                e.event_id
            FROM vision_analysis va
            JOIN posters p ON va.poster_id = p.poster_id
            LEFT JOIN events e ON p.poster_id = e.poster_id
            WHERE va.poster_id = $1
            ORDER BY e.event_datetime DESC NULLS LAST
            LIMIT 1
        """, poster_id)
        
        if row:
            print("\n" + "="*80)
            print(f"POSTER ID: {row['poster_id']}")
            if event_row:
                print(f"EVENT ID (from URL): {uuid}")
                print(f"EVENT ID (from DB): {row['event_id']}")
            print("="*80)
            print(f"\nCreated At: {row['created_at']}")
            print(f"Title: {row['title']}")
            print(f"Event Location: {row['event_location']}")
            print(f"Event DateTime: {row['event_datetime']}")
            print(f"User Provided URLs: {row['user_provided_urls']}")
            print(f"Location Hint: {row['location_hint']}")
            print(f"Extra Context: {row['extra_context']}")
            
            print("\n" + "="*80)
            print("POSTER TEXT")
            print("="*80)
            print(row['poster_text'] if row['poster_text'] else "No poster text")
            
            if row['extracted_events_json']:
                print("\n" + "="*80)
                print("EXTRACTED EVENTS")
                print("="*80)
                events = json.loads(row['extracted_events_json'])
                print(json.dumps(events, indent=2))
            
            if row['extracted_entities_json']:
                print("\n" + "="*80)
                print("EXTRACTED ENTITIES")
                print("="*80)
                entities = json.loads(row['extracted_entities_json'])
                print(json.dumps(entities, indent=2))
            
            print("\n" + "="*80)
            print("CONTEXT DOCUMENT")
            print("="*80)
            context_doc = row['context_document']
            if context_doc:
                print(f"\nLength: {len(context_doc)} characters\n")
                print(context_doc)
            else:
                print("\nNo context document found")
            
            return context_doc
        else:
            print(f"\nNo poster found with ID: {poster_id}")
            print(f"UUID provided: {uuid}")
            
            # Try to find events without location that might match
            print("\n" + "="*80)
            print("SEARCHING FOR EVENTS WITHOUT LOCATION")
            print("="*80)
            events_without_location = await conn.fetch("""
                SELECT 
                    e.poster_id,
                    e.event_id::text as event_id_str,
                    e.title,
                    e.location,
                    e.event_datetime,
                    p.user_provided_urls,
                    p.location_hint
                FROM events e
                JOIN posters p ON e.poster_id = p.poster_id
                WHERE e.location IS NULL OR e.location = ''
                ORDER BY e.event_datetime DESC NULLS LAST
                LIMIT 10
            """)
            
            if events_without_location:
                print(f"\nFound {len(events_without_location)} events without location:")
                for evt in events_without_location:
                    print(f"\n  Poster ID: {evt['poster_id']}")
                    print(f"  Event ID: {evt['event_id_str']}")
                    print(f"  Title: {evt['title']}")
                    print(f"  Location: {evt['location']}")
                    print(f"  DateTime: {evt['event_datetime']}")
                    print(f"  Location Hint: {evt['location_hint']}")
                    print(f"  URLs: {evt['user_provided_urls']}")
                    print("-" * 80)
            else:
                print("No events without location found")
            
            return None
            
    finally:
        await conn.close()

if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description='Get context document for a poster ID or event ID')
    parser.add_argument('uuid', help='Poster UUID or Event UUID')
    args = parser.parse_args()
    
    asyncio.run(get_context_document(args.uuid))



