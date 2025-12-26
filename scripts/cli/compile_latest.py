#!/usr/bin/env python3
"""Compile the latest poster's Pulse Script."""
import asyncio
import os
import sys

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from dotenv import load_dotenv
load_dotenv()

import asyncpg
from apps.enrichment.config import load_config
from apps.enrichment.compiler.pulse_compiler import PulseScriptCompiler


async def compile_latest() -> None:
    config = load_config()
    # statement_cache_size=0 required for Supabase connection pooler
    pool = await asyncpg.create_pool(config.database_url, statement_cache_size=0)
    
    # Get the latest poster
    async with pool.acquire() as conn:
        poster = await conn.fetchrow("""
            SELECT poster_id, status, compiled_pulse_script IS NOT NULL as has_script
            FROM posters 
            ORDER BY created_at DESC 
            LIMIT 1
        """)
    
    if not poster:
        print("No posters found")
        await pool.close()
        return
    
    poster_id = str(poster["poster_id"])
    status = poster["status"]
    has_script = poster["has_script"]
    print(f"Latest poster: {poster_id}")
    print(f"Status: {status}, Has script: {has_script}")
    
    print("Compiling...")
    compiler = PulseScriptCompiler(pool, config)
    result = await compiler.compile(poster_id, force=True)
    print(f"Result: success={result.success}, time={result.processing_time:.2f}s")
    if result.error:
        print(f"Error: {result.error}")
    
    await pool.close()


if __name__ == "__main__":
    asyncio.run(compile_latest())
