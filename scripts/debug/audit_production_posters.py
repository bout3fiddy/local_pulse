#!/usr/bin/env python3
"""
Audit production database to count past vs future events.

Purpose:
    Query production Cloud SQL to understand current state before cleanup.
"""

import asyncio
import asyncpg
import sys
from google.cloud import secretmanager
import re

PROJECT_ID = "localpulse-469114"


def get_database_url() -> str:
    """Get DATABASE_URL from Secret Manager."""
    client = secretmanager.SecretManagerServiceClient()
    name = f"projects/{PROJECT_ID}/secrets/DATABASE_URL/versions/latest"
    response = client.access_secret_version(request={"name": name})
    return response.payload.data.decode("UTF-8")


def parse_database_url(db_url: str) -> dict:
    """Parse DATABASE_URL into connection parameters."""
    # Handle Cloud SQL Unix socket format - use Cloud SQL Proxy
    if '?host=/cloudsql/' in db_url:
        parts = db_url.split('?')[0]
        parts = parts.replace('postgresql://', '').replace('postgres://', '')
        user_pass, db_part = parts.split('@/')
        user, password = user_pass.split(':')
        database = db_part
        
        return {
            'user': user,
            'password': password,
            'host': 'localhost',
            'port': 5433,
            'database': database
        }
    else:
        # Standard TCP connection format
        parts = db_url.replace('postgresql://', '').replace('postgres://', '')
        user_pass, rest = parts.split('@')
        user, password = user_pass.split(':')
        
        if '/' in rest:
            host_port, database = rest.split('/')
        else:
            host_port = rest
            database = 'postgres'
        
        if ':' in host_port:
            host, port = host_port.split(':')
        else:
            host = host_port
            port = '5432'
        
        return {
            'user': user,
            'password': password,
            'host': host,
            'port': int(port),
            'database': database
        }


async def audit_database():
    """Audit production database."""
    print("🔐 Fetching database credentials from Secret Manager...")
    db_url = get_database_url()
    conn_params = parse_database_url(db_url)
    
    print(f"🔌 Connecting to database: {conn_params['database']}@{conn_params['host']}:{conn_params['port']}")
    
    try:
        conn = await asyncpg.connect(**conn_params)
    except Exception as e:
        print(f"❌ Connection failed: {e}")
        print("\n💡 Make sure Cloud SQL Proxy is running:")
        print(f"   cloud-sql-proxy {PROJECT_ID}:europe-west1:de-onderbuik-db --port 5433")
        sys.exit(1)
    
    try:
        # Count posters by event date status
        print("\n📊 Analyzing production database...")
        
        result = await conn.fetchrow("""
            SELECT 
                COUNT(*) FILTER (WHERE e.event_datetime < '2025-12-11') as past_events,
                COUNT(*) FILTER (WHERE e.event_datetime >= '2025-12-11' OR e.event_datetime IS NULL) as future_or_no_date,
                COUNT(*) as total
            FROM posters p
            LEFT JOIN events e ON p.poster_id = e.poster_id
            WHERE p.status = 'enriched'
        """)
        
        past_events = result['past_events']
        future_or_no_date = result['future_or_no_date']
        total = result['total']
        
        print(f"\n📈 Results:")
        print(f"   Past events (before Dec 11, 2025): {past_events}")
        print(f"   Future/No date events: {future_or_no_date}")
        print(f"   Total enriched posters: {total}")
        
        # Get breakdown by status
        status_breakdown = await conn.fetch("""
            SELECT status, COUNT(*) as count
            FROM posters
            GROUP BY status
            ORDER BY count DESC
        """)
        
        print(f"\n📋 Status breakdown:")
        for row in status_breakdown:
            print(f"   {row['status']}: {row['count']}")
        
        # Get sample of past events
        if past_events > 0:
            past_samples = await conn.fetch("""
                SELECT p.poster_id, e.title, e.event_datetime, p.file_path
                FROM posters p
                JOIN events e ON p.poster_id = e.poster_id
                WHERE e.event_datetime < '2025-12-11'
                LIMIT 5
            """)
            
            print(f"\n📅 Sample past events to be deleted:")
            for row in past_samples:
                print(f"   - {row['title']} ({row['event_datetime']})")
        
    except Exception as e:
        print(f"\n❌ Error: {e}", file=sys.stderr)
        raise
    finally:
        await conn.close()


if __name__ == '__main__':
    try:
        asyncio.run(audit_database())
    except Exception as e:
        print(f"❌ Fatal error: {e}", file=sys.stderr)
        sys.exit(1)
