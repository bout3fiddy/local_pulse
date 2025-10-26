#!/usr/bin/env python3
"""
Reset Enriched Posters for Re-enrichment

Purpose:
    Reset all enriched posters to pending_enrichment status to trigger re-enrichment.
    This is useful when enrichment logic has been fixed and needs to be re-run.

Usage:
    poetry run python scripts/db/reset_for_reenrichment.py --limit 10
    poetry run python scripts/db/reset_for_reenrichment.py --all
"""

import argparse
import asyncio
import sys

import asyncpg
from google.cloud import secretmanager


def get_secret(secret_name: str, project_id: str = "localpulse-469114") -> str:
    """
    Fetch secret from Google Cloud Secret Manager.
    
    @param secret_name: Name of the secret to fetch
    @type secret_name: str
    @param project_id: GCP project ID
    @type project_id: str
    @return: Secret value
    @rtype: str
    """
    client = secretmanager.SecretManagerServiceClient()
    name = f"projects/{project_id}/secrets/{secret_name}/versions/latest"
    response = client.access_secret_version(request={"name": name})
    return response.payload.data.decode("UTF-8")


async def reset_posters(limit: int = None):
    """
    Reset enriched posters to pending_enrichment status.
    
    @param limit: Maximum number of posters to reset (None for all)
    @type limit: int
    """
    print("🔐 Fetching database credentials from Secret Manager...")
    db_url = get_secret("DATABASE_URL")
    
    # Parse database URL
    parts = db_url.split('?')[0].replace('postgresql://', '')
    user_pass, db = parts.split('@/')
    user, password = user_pass.split(':')
    
    print("🔌 Connecting to database via Cloud SQL Proxy...")
    conn = await asyncpg.connect(
        host='localhost', 
        port=5433,
        user=user, 
        password=password, 
        database=db
    )
    
    try:
        # Count current enriched posters
        enriched_count = await conn.fetchval("""
            SELECT COUNT(*) FROM posters WHERE status = 'enriched'
        """)
        print(f"📊 Found {enriched_count} enriched posters")
        
        if enriched_count == 0:
            print("❌ No enriched posters found to reset")
            return
        
        # Build update query
        limit_clause = f"LIMIT {limit}" if limit else ""
        query = f"""
            UPDATE posters
            SET status = 'pending_enrichment'
            WHERE status = 'enriched'
            {limit_clause}
        """
        
        # Execute update
        print(f"🔄 Resetting posters to pending_enrichment...")
        result = await conn.execute(query)
        updated = int(result.split()[-1])
        
        print(f"✅ Reset {updated} posters to pending_enrichment")
        print(f"💡 Enrichment worker will process these posters automatically")
        
    finally:
        await conn.close()


async def main():
    """Main CLI entry point."""
    parser = argparse.ArgumentParser(
        description="Reset enriched posters for re-enrichment"
    )
    
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--all", action="store_true", help="Reset all enriched posters")
    group.add_argument("--limit", type=int, help="Limit number of posters to reset")
    
    args = parser.parse_args()
    
    limit = args.limit if not args.all else None
    await reset_posters(limit)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n\n⚠️  Interrupted by user")
        sys.exit(1)
    except Exception as e:
        print(f"\n❌ Error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

