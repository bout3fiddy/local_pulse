#!/usr/bin/env python3
"""
Update event date for a specific poster.

@summary: Script to update event_datetime to 2024 for testing past event badge
"""

import asyncio
import asyncpg
import sys
import os
from datetime import datetime
from zoneinfo import ZoneInfo
from typing import Optional
from google.cloud import secretmanager
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()


def get_secret_from_gcp(secret_name: str, project_id: str = "localpulse-469114") -> Optional[str]:
    """
    Fetch secret from Google Cloud Secret Manager.
    
    @param secret_name: Name of the secret in Secret Manager
    @type secret_name: str
    @param project_id: GCP project ID
    @type project_id: str
    @return: Secret value or None if not found
    @rtype: Optional[str]
    """
    try:
        client = secretmanager.SecretManagerServiceClient()
        name = f"projects/{project_id}/secrets/{secret_name}/versions/latest"
        
        response = client.access_secret_version(request={"name": name})
        secret_value = response.payload.data.decode("UTF-8")
        
        print(f"✅ Loaded secret '{secret_name}' from Secret Manager")
        return secret_value
        
    except Exception as e:
        print(f"❌ Failed to load secret '{secret_name}' from Secret Manager: {e}")
        raise


def parse_database_url_for_proxy(database_url: str) -> str:
    """
    Parse DATABASE_URL and rebuild for Cloud SQL Proxy connection.
    
    @param database_url: PostgreSQL connection URL from Secret Manager
    @type database_url: str
    @return: Modified connection URL for localhost:5433
    @rtype: str
    """
    # Handle Cloud SQL Unix socket format
    if '?host=/cloudsql/' in database_url:
        # Extract credentials
        parts = database_url.split('?')[0]
        parts = parts.replace('postgresql://', '').replace('postgres://', '')
        user_pass, db_part = parts.split('@/')
        user, password = user_pass.split(':')
        database = db_part
        
        # Rebuild for proxy
        return f"postgresql://{user}:{password}@localhost:5433/{database}"
    else:
        # Standard TCP format - extract and rebuild
        parts = database_url.replace('postgresql://', '').replace('postgres://', '')
        user_pass, rest = parts.split('@')
        
        if '/' in rest:
            database = rest.split('/')[-1].split('?')[0]
        else:
            database = 'postgres'
        
        # Rebuild for proxy
        return f"postgresql://{user_pass}@localhost:5433/{database}"


async def update_event_date(poster_id: str, new_date_str: str = "2024-12-12"):
    """
    Update event date for a specific poster.
    
    @type poster_id: str
    @param poster_id: Poster UUID (can be partial, e.g., first 8 chars)
    
    @type new_date_str: str
    @param new_date_str: New date in YYYY-MM-DD format
    
    @rtype: None
    @return: None
    """
    # Check for local database URL first (for local development)
    database_url = os.getenv('DATABASE_URL_LOCAL')
    
    if database_url:
        # Use local database directly
        print(f"🔌 Using local database connection: {database_url.split('@')[1] if '@' in database_url else 'local'}")
    else:
        # Fall back to GCP Secret Manager and Cloud SQL Proxy
        database_url = get_secret_from_gcp("DATABASE_URL")
        database_url = parse_database_url_for_proxy(database_url)
        print(f"🔌 Using Cloud SQL Proxy connection: localhost:5433")
    
    # Parse new date
    new_datetime = datetime.strptime(new_date_str, "%Y-%m-%d")
    new_datetime = new_datetime.replace(tzinfo=ZoneInfo('Europe/Amsterdam'))
    
    print(f"\n📊 Updating event date:")
    print(f"   Poster ID: {poster_id}")
    print(f"   New date: {new_date_str} ({new_datetime})")
    
    # Connect to database
    conn = await asyncpg.connect(database_url)
    
    try:
        # Find full poster_id if partial
        if len(poster_id) < 36:
            # Partial ID - find full one
            result = await conn.fetchrow(
                "SELECT poster_id FROM posters WHERE poster_id::text LIKE $1 || '%' LIMIT 1",
                poster_id
            )
            if not result:
                print(f"❌ No poster found starting with: {poster_id}")
                return
            full_poster_id = str(result['poster_id'])
            print(f"   Found full poster_id: {full_poster_id}")
        else:
            full_poster_id = poster_id
        
        # Get current event info
        events = await conn.fetch(
            """
            SELECT event_id, title, event_datetime 
            FROM events 
            WHERE poster_id = $1
            ORDER BY event_datetime
            """,
            full_poster_id
        )
        
        if not events:
            print(f"❌ No events found for poster: {full_poster_id}")
            return
        
        print(f"\n📋 Found {len(events)} event(s):")
        for i, event in enumerate(events, 1):
            print(f"   {i}. {event['title']}")
            print(f"      Event ID: {event['event_id']}")
            print(f"      Current date: {event['event_datetime']}")
        
        # Update all events for this poster
        print(f"\n🔄 Updating event datetime to {new_date_str}...")
        result = await conn.execute(
            """
            UPDATE events 
            SET event_datetime = $1
            WHERE poster_id = $2
            """,
            new_datetime,
            full_poster_id
        )
        
        print(f"✅ Updated {result.split()[-1]} event(s)")
        
        # Verify update
        updated_events = await conn.fetch(
            """
            SELECT event_id, title, event_datetime 
            FROM events 
            WHERE poster_id = $1
            ORDER BY event_datetime
            """,
            full_poster_id
        )
        
        print(f"\n✨ Verified updated events:")
        for i, event in enumerate(updated_events, 1):
            print(f"   {i}. {event['title']}")
            print(f"      Event ID: {event['event_id']}")
            print(f"      New date: {event['event_datetime']}")
        
    finally:
        await conn.close()
        print(f"\n🔌 Database connection closed")


if __name__ == "__main__":
    # Default to the poster ID from the URL
    poster_id = "053d0e72"
    new_date = "2024-12-12"  # Past date to test badge
    
    if len(sys.argv) > 1:
        poster_id = sys.argv[1]
    if len(sys.argv) > 2:
        new_date = sys.argv[2]
    
    print(f"🎯 Updating event date for poster {poster_id} to {new_date}")
    asyncio.run(update_event_date(poster_id, new_date))
