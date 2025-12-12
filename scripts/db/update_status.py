#!/usr/bin/env python3
"""Update poster status."""
import asyncio
import os
import sys
from pathlib import Path

project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from dotenv import load_dotenv
import asyncpg

load_dotenv()

async def update_status(poster_id, new_status):
    db_url = os.getenv('DATABASE_URL_LOCAL') or os.getenv('DATABASE_URL')
    conn = await asyncpg.connect(db_url)
    try:
        await conn.execute(
            "UPDATE posters SET status = $1 WHERE poster_id = $2",
            new_status, poster_id
        )
        print(f'Status updated to {new_status}')
    finally:
        await conn.close()

if __name__ == '__main__':
    poster_id = sys.argv[1] if len(sys.argv) > 1 else '5e03b550-c31a-4f5b-9672-8c73f4f6fe35'
    new_status = sys.argv[2] if len(sys.argv) > 2 else 'enriched'
    asyncio.run(update_status(poster_id, new_status))
