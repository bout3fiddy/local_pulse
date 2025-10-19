#!/usr/bin/env python3
"""
Run database migrations on local PostgreSQL.

Usage:
    export DATABASE_URL="postgresql://localhost:5432/local_pulse_dev"
    python scripts/db/run_local_migrations.py
"""

import asyncio
import sys
from pathlib import Path

import asyncpg


async def run_migrations(database_url: str):
    """
    Run all migration files in order on local database.
    
    @param database_url: PostgreSQL connection URL
    @type database_url: str
    """
    print(f"🔧 Connecting to database...")
    conn = await asyncpg.connect(database_url)
    
    try:
        # Get list of migration files
        migrations_dir = Path(__file__).parent.parent.parent / "migrations"
        migration_files = sorted(migrations_dir.glob("*.sql"))
        
        if not migration_files:
            print("❌ No migration files found in migrations/")
            return
        
        print(f"📁 Found {len(migration_files)} migration files\n")
        
        # Run each migration
        for migration_file in migration_files:
            print(f"📜 Running migration: {migration_file.name}")
            
            # Read migration SQL
            with open(migration_file, 'r') as f:
                sql = f.read()
            
            try:
                # Execute migration
                await conn.execute(sql)
                print(f"   ✅ {migration_file.name} completed\n")
            except asyncpg.exceptions.DuplicateObjectError as e:
                # Column or index already exists - that's ok
                print(f"   ⚠️  {migration_file.name} - already applied (skipping)\n")
            except Exception as e:
                print(f"   ❌ {migration_file.name} failed: {e}\n")
                raise
        
        print("✅ All migrations completed successfully!")
        
    finally:
        await conn.close()


async def main():
    """Main entry point."""
    import os
    
    database_url = os.getenv("DATABASE_URL")
    
    if not database_url:
        print("❌ DATABASE_URL environment variable not set")
        print("\nUsage:")
        print('  export DATABASE_URL="postgresql://localhost:5432/local_pulse_dev"')
        print("  python scripts/db/run_local_migrations.py")
        sys.exit(1)
    
    print(f"🗄️  Database: {database_url.split('@')[1] if '@' in database_url else database_url}")
    print()
    
    try:
        await run_migrations(database_url)
    except Exception as e:
        print(f"\n❌ Migration failed: {e}")
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())

