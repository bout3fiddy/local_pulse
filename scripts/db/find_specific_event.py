import asyncio
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path.cwd()))
import asyncpg
from dotenv import load_dotenv

load_dotenv()


async def find_events(pattern: str):
    db_url = os.getenv("DATABASE_URL_LOCAL") or os.getenv("DATABASE_URL")
    conn = await asyncpg.connect(db_url)
    try:
        query = """
            SELECT poster_id, title FROM events
            WHERE LOWER(title) LIKE LOWER($1)
        """
        rows = await conn.fetch(query, f"%{pattern}%")
        for row in rows:
            print(f"{row['poster_id']} | {row['title']}")
    finally:
        await conn.close()


if __name__ == "__main__":
    if len(sys.argv) > 1:
        asyncio.run(find_events(sys.argv[1]))
    else:
        print("Please provide a search pattern")
