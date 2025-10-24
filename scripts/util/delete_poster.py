#!/usr/bin/env python3
"""
Delete a poster by ID from the database.
"""

import asyncio
import asyncpg
import os
import sys
from dotenv import load_dotenv

load_dotenv()

async def delete_poster(poster_id: str):
    """Delete poster and all related data."""
    database_url = os.getenv('DATABASE_URL_LOCAL', 'postgresql://swadhinnanda@localhost:5432/de_onderbuik_db')
    
    pool = await asyncpg.create_pool(database_url)
    
    async with pool.acquire() as conn:
        # Delete from all tables (cascade should handle this)
        await conn.execute('DELETE FROM posters WHERE poster_id = $1', poster_id)
        print(f"✅ Deleted poster: {poster_id}")
    
    await pool.close()

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: poetry run python scripts/util/delete_poster.py <poster_id>")
        sys.exit(1)
    
    asyncio.run(delete_poster(sys.argv[1]))

