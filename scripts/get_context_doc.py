#!/usr/bin/env python3
"""
Script to retrieve and display the context document for a poster.
"""
import asyncio
import sys
import os

# Add parent directory to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from apps.enrichment.config import load_config
import asyncpg

async def get_context_document():
    """Get the most recent context document for Omar Souleyman event."""
    config = load_config()
    
    conn = await asyncpg.connect(config.database_url)
    
    try:
        # Find the most recent poster with Omar Souleyman URLs
        rows = await conn.fetch("""
            SELECT va.poster_id, va.created_at, va.context_document, p.user_provided_urls
            FROM vision_analysis va
            JOIN posters p ON va.poster_id = p.poster_id
            WHERE p.user_provided_urls::text LIKE '%tivoli%'
               OR p.user_provided_urls::text LIKE '%omar%'
               OR p.user_provided_urls::text LIKE '%souleyman%'
            ORDER BY va.created_at DESC
            LIMIT 1
        """)
        
        if rows:
            poster_id = rows[0]['poster_id']
            context_doc = rows[0]['context_document']
            urls = rows[0]['user_provided_urls']
            
            print(f"Poster ID: {poster_id}")
            print(f"User Provided URLs: {urls}")
            print(f"Context Document Length: {len(context_doc) if context_doc else 0} characters")
            print("\n" + "="*80)
            print("CONTEXT DOCUMENT")
            print("="*80 + "\n")
            print(context_doc if context_doc else "No context document found")
            return context_doc
        else:
            print("No matching poster found")
            return None
            
    finally:
        await conn.close()

if __name__ == "__main__":
    asyncio.run(get_context_document())
