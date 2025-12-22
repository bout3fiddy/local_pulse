#!/usr/bin/env python3
"""Quick verification script to check if a poster was deleted."""

import asyncio
import os

import asyncpg
from dotenv import load_dotenv

load_dotenv()
database_url = (
    os.getenv("SUPABASE_DATABASE_URL")
    or os.getenv("DATABASE_URL_LOCAL")
    or os.getenv("DATABASE_URL")
)


async def check():
    conn = await asyncpg.connect(database_url)
    try:
        poster = await conn.fetchrow(
            "SELECT poster_id FROM posters WHERE poster_id = $1",
            "0b9c40ac-bc1a-4c9e-86df-0ba00b0d6528",
        )
        if poster:
            print("❌ Poster still exists!")
        else:
            print("✅ Poster successfully deleted - no longer in database")
    finally:
        await conn.close()


asyncio.run(check())
