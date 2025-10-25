#!/usr/bin/env python3
"""Clear local database for fresh testing."""

import asyncio
import asyncpg
import sys

async def clear_database():
    """Clear all poster-related tables."""
    database_url = "postgresql://swadhinnanda@localhost:5432/de_onderbuik_db"
    
    try:
        conn = await asyncpg.connect(database_url)
        print("🔌 Connected to local database")
        
        await conn.execute(
            "TRUNCATE posters, entities, events, vision_analysis, enrichment_cache CASCADE;"
        )
        
        print("✅ Database cleared successfully!")
        
        await conn.close()
        return 0
        
    except Exception as e:
        print(f"❌ Failed to clear database: {e}")
        return 1

if __name__ == "__main__":
    sys.exit(asyncio.run(clear_database()))

