#!/usr/bin/env python3
"""Run migration 007 only on local database."""

import asyncio
import sys
from pathlib import Path

import asyncpg


async def run_migration_007():
    """Run migration 007 on local database."""
    import os
    
    database_url = os.getenv("DATABASE_URL", "postgresql://swadhinnanda@localhost:5432/de_onderbuik_db")
    
    print(f"🗄️  Connecting to: {database_url.split('@')[1] if '@' in database_url else database_url}")
    
    conn = await asyncpg.connect(database_url)
    
    try:
        migration_file = Path("migrations/007_add_structured_datetimes.sql")
        
        print(f"📜 Running migration: {migration_file.name}")
        
        with open(migration_file, 'r') as f:
            sql = f.read()
        
        await conn.execute(sql)
        
        print(f"✅ Migration 007 completed successfully!")
        
    except asyncpg.exceptions.DuplicateObjectError as e:
        print(f"⚠️  Migration already applied (columns/indexes exist)")
    except Exception as e:
        print(f"❌ Migration failed: {e}")
        raise
    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(run_migration_007())

