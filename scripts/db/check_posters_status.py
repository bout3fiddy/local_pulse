#!/usr/bin/env python3
"""
Query Cloud SQL database through public IP to check poster status.

Purpose:
    Check status of posters in the database and list what needs enrichment.
"""

import asyncio
import asyncpg
from google.cloud import secretmanager


def get_secret_from_gcp(secret_name: str, project_id: str = "localpulse-469114") -> str:
    """Fetch secret from Google Cloud Secret Manager."""
    try:
        client = secretmanager.SecretManagerServiceClient()
        name = f"projects/{project_id}/secrets/{secret_name}/versions/latest"
        response = client.access_secret_version(request={"name": name})
        return response.payload.data.decode("UTF-8")
    except Exception as e:
        print(f"❌ Failed to get secret '{secret_name}': {e}")
        raise


async def check_status():
    """Query the database for poster status."""
    database_url = get_secret_from_gcp("DATABASE_URL")
    
    # Parse DATABASE_URL - handle Cloud SQL format
    if '?host=/cloudsql/' in database_url:
        # Use TCP connection instead of Unix socket
        # Format: postgresql://user:password@/database?host=/cloudsql/instance
        parts = database_url.split('?')[0].replace('postgresql://', '')
        user_pass, db = parts.split('@/')
        user, password = user_pass.split(':')
        
        # Use public IP for Cloud SQL instance
        conn = await asyncpg.connect(
            user=user,
            password=password,
            database=db,
            host='104.155.57.169',  # Public IP of Cloud SQL instance
            port=5432
        )
    else:
        # Standard connection string
        conn = await asyncpg.connect(database_url)
    
    print("✅ Connected to Cloud SQL database\n")
    
    # Get overall stats
    stats = await conn.fetchrow("""
        SELECT 
            COUNT(*) as total,
            COUNT(*) FILTER (WHERE status = 'pending_enrichment') as pending,
            COUNT(*) FILTER (WHERE status = 'enriched') as enriched,
            COUNT(*) FILTER (WHERE status = 'failed') as failed,
            COUNT(*) FILTER (WHERE status IS NULL OR status NOT IN ('pending_enrichment', 'enriched', 'failed')) as other
        FROM posters
    """)
    
    print("📊 Poster Status Summary:")
    print(f"   Total: {stats['total']}")
    print(f"   Pending enrichment: {stats['pending']}")
    print(f"   Enriched: {stats['enriched']}")
    print(f"   Failed: {stats['failed']}")
    print(f"   Other/Unknown: {stats['other']}\n")
    
    # Check vision_analysis coverage
    vision_stats = await conn.fetchrow("""
        SELECT 
            COUNT(DISTINCT p.poster_id) as posters_with_vision,
            COUNT(DISTINCT p.poster_id) - COUNT(DISTINCT v.poster_id) as posters_without_vision
        FROM posters p
        LEFT JOIN vision_analysis v ON p.poster_id = v.poster_id
    """)
    
    print("👁️  Vision Analysis Coverage:")
    print(f"   Posters with vision data: {vision_stats['posters_with_vision']}")
    print(f"   Posters without vision data: {vision_stats['posters_without_vision']}\n")
    
    # Show sample of pending posters
    pending = await conn.fetch("""
        SELECT p.poster_id, p.file_path, p.status, 
               CASE WHEN v.poster_id IS NOT NULL THEN 'yes' ELSE 'no' END as has_vision
        FROM posters p
        LEFT JOIN vision_analysis v ON p.poster_id = v.poster_id
        WHERE p.status = 'pending_enrichment'
        LIMIT 5
    """)
    
    if pending:
        print(f"📋 Sample Pending Posters ({len(pending)} shown):")
        for p in pending:
            print(f"   • {p['poster_id']}")
            print(f"     Path: {p['file_path']}")
            print(f"     Has vision: {p['has_vision']}")
    else:
        print("⚠️  No pending posters found\n")
        
        # Show non-enriched posters that could be set to pending
        not_enriched = await conn.fetch("""
            SELECT p.poster_id, p.file_path, p.status,
                   CASE WHEN v.poster_id IS NOT NULL THEN 'yes' ELSE 'no' END as has_vision
            FROM posters p
            LEFT JOIN vision_analysis v ON p.poster_id = v.poster_id
            WHERE p.status != 'enriched' OR p.status IS NULL
            LIMIT 5
        """)
        
        if not_enriched:
            print(f"📝 Non-Enriched Posters ({len(not_enriched)} shown):")
            for p in not_enriched:
                status = p['status'] if p['status'] else 'NULL'
                print(f"   • {p['poster_id']}")
                print(f"     Path: {p['file_path']}")
                print(f"     Status: {status}")
                print(f"     Has vision: {p['has_vision']}")
    
    # Show sample enriched poster
    enriched = await conn.fetchrow("""
        SELECT poster_id, file_path, overall_theme, enriched_at
        FROM posters
        WHERE status = 'enriched'
        ORDER BY enriched_at DESC
        LIMIT 1
    """)
    
    if enriched:
        print(f"\n✅ Latest Enriched Poster:")
        print(f"   ID: {enriched['poster_id']}")
        print(f"   File: {enriched['file_path']}")
        print(f"   Theme: {enriched['overall_theme']}")
        print(f"   Enriched: {enriched['enriched_at']}")
        
        # Count entities
        entity_count = await conn.fetchval("""
            SELECT COUNT(*) FROM entities WHERE poster_id = $1
        """, enriched['poster_id'])
        print(f"   Entities: {entity_count}")
    
    await conn.close()


if __name__ == '__main__':
    asyncio.run(check_status())

