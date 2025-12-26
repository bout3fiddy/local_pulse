import asyncio
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path.cwd()))
import asyncpg
from dotenv import load_dotenv

load_dotenv()


async def get_context(poster_id: str):
    db_url = os.getenv("DATABASE_URL_LOCAL") or os.getenv("DATABASE_URL")
    conn = await asyncpg.connect(db_url)
    try:
        row = await conn.fetchrow(
            """
            SELECT context_document
            FROM vision_analysis
            WHERE poster_id = $1
        """,
            poster_id,
        )

        if row and row["context_document"]:
            print(row["context_document"])
        else:
            print(f"No context document found for {poster_id}")

    finally:
        await conn.close()


if __name__ == "__main__":
    if len(sys.argv) > 1:
        asyncio.run(get_context(sys.argv[1]))
    else:
        print("Please provide a poster_id")
