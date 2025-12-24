#!/usr/bin/env python3
"""
Simple script to compile remaining posters that don't have Pulse Script yet.
"""
import asyncio
import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from dotenv import load_dotenv
load_dotenv()

import os
os.environ['LOCAL_MODE'] = 'true'


async def main() -> None:
    # Lazy imports after env setup
    from apps.ingestion.core.database import get_database_pool
    from apps.enrichment.compiler import PulseScriptCompiler
    from apps.enrichment.config import load_config

    pool = await get_database_pool()
    config = load_config()
    
    # Get all enriched posters (not yet compiled)
    async with pool.acquire() as conn:
        rows = await conn.fetch("SELECT poster_id FROM posters WHERE status = 'enriched'")
        poster_ids = [str(r['poster_id']) for r in rows]
    
    print(f'Found {len(poster_ids)} posters to compile')
    
    if not poster_ids:
        print('All posters are already compiled!')
        await pool.close()
        return
    
    success = 0
    failed = 0
    
    for i, pid in enumerate(poster_ids, 1):
        print(f'[{i}/{len(poster_ids)}] Compiling {pid}...')
        
        # Create fresh compiler for each poster
        compiler = PulseScriptCompiler(pool, config)
        result = await compiler.compile(pid, force=True)
        
        if result.success:
            success += 1
            print(f'  ✅ Success ({result.processing_time:.1f}s, {len(result.pulse_script) if result.pulse_script else 0} chars)')
        else:
            failed += 1
            print(f'  ❌ Failed: {result.error}')
    
    print(f'\n=== COMPLETE ===')
    print(f'✅ Success: {success}')
    print(f'❌ Failed: {failed}')
    
    # Verify final state
    async with pool.acquire() as conn:
        stats = await conn.fetch('SELECT status, COUNT(*) FROM posters GROUP BY status')
        print('\nFinal status distribution:')
        for s in stats:
            print(f'  {s["status"]}: {s["count"]}')
    
    await pool.close()


if __name__ == "__main__":
    asyncio.run(main())

