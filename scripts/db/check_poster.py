#!/usr/bin/env python3
"""Check poster details."""

import asyncio
import os
import sys
from pathlib import Path

project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

import asyncpg
from dotenv import load_dotenv

load_dotenv()


async def check_poster(poster_id):
    db_url = os.getenv("DATABASE_URL_LOCAL") or os.getenv("DATABASE_URL")
    conn = await asyncpg.connect(db_url)
    try:
        row = await conn.fetchrow(
            "SELECT poster_id, user_provided_url, status, file_path FROM posters WHERE poster_id = $1",
            poster_id,
        )
        if row:
            print(f'Poster ID: {row["poster_id"]}')
            print(f'User URL: {row["user_provided_url"]}')
            print(f'Status: {row["status"]}')
            print(f'File path: {row["file_path"]}')
        else:
            print("Poster not found")
    finally:
        await conn.close()


if __name__ == "__main__":
    poster_id = sys.argv[1] if len(sys.argv) > 1 else "b1d26350-078a-4e1f-be32-96c948018328"
    asyncio.run(check_poster(poster_id))
