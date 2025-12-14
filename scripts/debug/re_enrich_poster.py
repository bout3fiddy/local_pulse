#!/usr/bin/env python3
"""
Re-enrich an existing poster to test the new context document features.
"""
import asyncio
import os
import sys
from pathlib import Path

project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

os.environ["LOCAL_MODE"] = "true"

from dotenv import load_dotenv
import asyncpg
from apps.ingestion.core.database import get_database_pool
from apps.enrichment.pre_enrichment import PreEnrichmentProcessor
from apps.enrichment.config import load_config
from apps.enrichment.enrichment.enrichment_with_vision import EnrichmentWithVision

load_dotenv()

async def re_enrich_poster(poster_id: str):
    """Re-enrich a poster."""
    db_pool = await get_database_pool()
    
    try:
        # Get poster metadata
        async with db_pool.acquire() as conn:
            row = await conn.fetchrow("""
                SELECT poster_id, user_provided_urls, file_path, location_hint, extra_context, ticketing_url
                FROM posters
                WHERE poster_id = $1
            """, poster_id)
            
            if not row:
                print(f"❌ Poster {poster_id} not found")
                return
            
            print(f"📋 Re-enriching poster: {poster_id}")
            print(f"   URLs: {row['user_provided_urls']}")
            print(f"   File: {row['file_path']}")
            
            # Prepare metadata
            metadata = {
                'user_provided_urls': row['user_provided_urls'],
                'location_hint': row.get('location_hint'),
                'extra_context': row.get('extra_context'),
                'ticketing_url': row.get('ticketing_url'),
                'file_path': row['file_path']
            }
            
            # Stage 2: Pre-enrichment
            print("\n" + "="*60)
            print("STAGE 2: PRE-ENRICHMENT")
            print("="*60)
            
            enrichment_config = load_config()
            pre_enricher = PreEnrichmentProcessor(db_pool, enrichment_config)
            
            pre_result = await pre_enricher.process(poster_id)
            
            if not pre_result.success:
                print(f"❌ Stage 2 failed: {pre_result.error}")
                return
            
            print(f"✅ Stage 2 complete: {pre_result.processing_time:.2f}s")
            print(f"   Context Doc: {len(pre_result.context_doc)} characters")
            
            # Stage 3: Deep enrichment
            print("\n" + "="*60)
            print("STAGE 3: DEEP ENRICHMENT")
            print("="*60)
            
            enricher = EnrichmentWithVision(db_pool)
            success, enrichment_data, error = await enricher.enrich_poster(poster_id)
            
            if not success:
                print(f"❌ Stage 3 failed: {error}")
                return
            
            print(f"✅ Stage 3 complete")
            print(f"   Event page URL: {enrichment_data.get('event_page_url')}")
            print(f"   Context Doc length: {len(enrichment_data.get('context_document', ''))} characters")
            
            # Store results
            stored = await enricher.store_enrichment_results(poster_id, enrichment_data)
            if stored:
                print(f"✅ Results stored")
            else:
                print(f"❌ Failed to store results")
            
            # Show context document
            print("\n" + "="*60)
            print("CONTEXT DOCUMENT (first 2000 chars)")
            print("="*60)
            context_doc = enrichment_data.get('context_document', '')
            print(context_doc[:2000])
            if len(context_doc) > 2000:
                print(f"\n... ({len(context_doc) - 2000} more characters)")
            
            # Check event_page_url in database
            async with db_pool.acquire() as conn:
                event_row = await conn.fetchrow("""
                    SELECT event_id, title, event_page_url
                    FROM events
                    WHERE poster_id = $1
                    LIMIT 1
                """, poster_id)
                
                if event_row:
                    print("\n" + "="*60)
                    print("EVENT IN DATABASE")
                    print("="*60)
                    print(f"Title: {event_row['title']}")
                    print(f"Event page URL: {event_row.get('event_page_url')}")
            
    finally:
        await db_pool.close()

if __name__ == '__main__':
    poster_id = sys.argv[1] if len(sys.argv) > 1 else '053d0e72-3fa5-4871-b6e2-6ec673a7dda5'
    asyncio.run(re_enrich_poster(poster_id))
