#!/usr/bin/env python3
"""
Re-Enrich Posters via Pub/Sub

Purpose:
    Trigger re-enrichment for posters by publishing to Pub/Sub topic.
    Much simpler than manual API calls and supports batch operations.

Usage:
    # Re-enrich all posters
    python scripts/pipeline/reenrich_posters.py --all
    
    # Re-enrich failed posters
    python scripts/pipeline/reenrich_posters.py --status failed
    
    # Re-enrich by date
    python scripts/pipeline/reenrich_posters.py --enriched-before "2025-10-20"
    
    # Re-enrich specific poster
    python scripts/pipeline/reenrich_posters.py --poster-id <uuid>
    
    # Test with limit
    python scripts/pipeline/reenrich_posters.py --all --limit 5
"""

import argparse
import asyncio
import sys
from datetime import datetime

import asyncpg
from google.cloud import pubsub_v1, secretmanager


def get_secret(secret_name: str, project_id: str = "localpulse-469114") -> str:
    """Fetch secret from Google Cloud Secret Manager."""
    client = secretmanager.SecretManagerServiceClient()
    name = f"projects/{project_id}/secrets/{secret_name}/versions/latest"
    response = client.access_secret_version(request={"name": name})
    return response.payload.data.decode("UTF-8")


async def get_posters_to_reenrich(filters: dict) -> list[str]:
    """
    Query database for posters matching filters.
    
    @param filters: Dict with filter criteria
    @return: List of poster_ids
    """
    db_url = get_secret("DATABASE_URL")
    parts = db_url.split('?')[0].replace('postgresql://', '')
    user_pass, db = parts.split('@/')
    user, password = user_pass.split(':')
    
    conn = await asyncpg.connect(
        host='localhost', port=5433,
        user=user, password=password, database=db
    )
    
    # Build query based on filters
    conditions = []
    params = []
    param_idx = 1
    
    if filters.get('poster_id'):
        conditions.append(f"poster_id = ${param_idx}")
        params.append(filters['poster_id'])
        param_idx += 1
    
    if filters.get('status'):
        conditions.append(f"status = ${param_idx}")
        params.append(filters['status'])
        param_idx += 1
    
    if filters.get('enriched_before'):
        conditions.append(f"enriched_at < ${param_idx}")
        params.append(filters['enriched_before'])
        param_idx += 1
    
    if filters.get('enriched_after'):
        conditions.append(f"enriched_at > ${param_idx}")
        params.append(filters['enriched_after'])
        param_idx += 1
    
    where_clause = " AND ".join(conditions) if conditions else "TRUE"
    limit_clause = f"LIMIT {filters.get('limit')}" if filters.get('limit') else ""
    
    query = f"""
        SELECT poster_id 
        FROM posters 
        WHERE {where_clause}
        ORDER BY processing_date ASC
        {limit_clause}
    """
    
    rows = await conn.fetch(query, *params)
    await conn.close()
    
    return [str(row['poster_id']) for row in rows]


def publish_to_pubsub(poster_ids: list[str], project_id: str = "localpulse-469114", 
                      topic_name: str = "poster-enrichment"):
    """
    Publish poster_ids to Pub/Sub for enrichment.
    
    @param poster_ids: List of poster UUIDs
    @param project_id: GCP project ID
    @param topic_name: Pub/Sub topic name
    """
    publisher = pubsub_v1.PublisherClient()
    topic_path = publisher.topic_path(project_id, topic_name)
    
    print(f"\n📨 Publishing {len(poster_ids)} messages to Pub/Sub...")
    
    futures = []
    for poster_id in poster_ids:
        future = publisher.publish(
            topic_path,
            b'',  # Empty payload
            poster_id=poster_id  # Attribute
        )
        futures.append(future)
    
    # Wait for all publishes to complete
    for i, future in enumerate(futures, 1):
        try:
            message_id = future.result(timeout=5.0)
            print(f"  [{i}/{len(poster_ids)}] Published: {poster_ids[i-1][:8]}... → message_id={message_id}")
        except Exception as e:
            print(f"  [{i}/{len(poster_ids)}] ❌ Failed: {poster_ids[i-1][:8]}... → {e}")
    
    print(f"\n✅ Published {len(poster_ids)} enrichment triggers!")


async def main():
    """Main CLI entry point."""
    parser = argparse.ArgumentParser(
        description="Re-enrich posters by publishing to Pub/Sub"
    )
    
    # Filter options
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--all", action="store_true", help="Re-enrich all posters")
    group.add_argument("--poster-id", help="Re-enrich specific poster")
    
    parser.add_argument("--status", help="Filter by status (e.g., 'failed', 'enriched')")
    parser.add_argument("--enriched-before", help="Re-enrich posters enriched before date (ISO format)")
    parser.add_argument("--enriched-after", help="Re-enrich posters enriched after date (ISO format)")
    parser.add_argument("--limit", type=int, help="Limit number of posters to re-enrich")
    parser.add_argument("--dry-run", action="store_true", help="Show what would be re-enriched without publishing")
    
    args = parser.parse_args()
    
    # Build filters
    filters = {}
    
    if args.poster_id:
        filters['poster_id'] = args.poster_id
    
    if args.status:
        filters['status'] = args.status
    
    if args.enriched_before:
        filters['enriched_before'] = args.enriched_before
    
    if args.enriched_after:
        filters['enriched_after'] = args.enriched_after
    
    if args.limit:
        filters['limit'] = args.limit
    
    # Get posters
    print("🔍 Finding posters to re-enrich...")
    poster_ids = await get_posters_to_reenrich(filters)
    
    if not poster_ids:
        print("❌ No posters found matching criteria")
        return 1
    
    print(f"✅ Found {len(poster_ids)} posters to re-enrich")
    
    if args.dry_run:
        print("\n🔍 DRY RUN - Would re-enrich:")
        for i, pid in enumerate(poster_ids[:10], 1):
            print(f"  {i}. {pid}")
        if len(poster_ids) > 10:
            print(f"  ... and {len(poster_ids) - 10} more")
        return 0
    
    # Publish to Pub/Sub
    publish_to_pubsub(poster_ids)
    
    print("\n💡 Enrichment workers will process these posters immediately")
    print(f"   Monitor: gcloud logging read 'resource.labels.service_name=enrichment-worker'")
    
    return 0


if __name__ == "__main__":
    try:
        sys.exit(asyncio.run(main()))
    except KeyboardInterrupt:
        print("\n\n⚠️  Interrupted by user")
        sys.exit(1)
    except Exception as e:
        print(f"\n❌ Error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

