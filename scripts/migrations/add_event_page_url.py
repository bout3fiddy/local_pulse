#!/usr/bin/env python3
"""
Migration: Add event_page_url to events table.
"""
import asyncio
import asyncpg
import os
import sys
from dotenv import load_dotenv

load_dotenv()

async def migrate():
    """Add event_page_url column to events table."""
    db_url = os.getenv('DATABASE_URL_LOCAL') or os.getenv('DATABASE_URL')
    
    if not db_url:
        print("❌ Error: DATABASE_URL_LOCAL or DATABASE_URL environment variable not set", file=sys.stderr)
        sys.exit(1)
    
    print(f"🔌 Connecting to database...")
    conn = await asyncpg.connect(db_url)
    
    try:
        # Check if column already exists
        exists = await conn.fetchval("""
            SELECT EXISTS (
                SELECT 1 FROM information_schema.columns 
                WHERE table_name = 'events' 
                AND column_name = 'event_page_url'
            )
        """)
        
        if exists:
            print("✅ Column 'event_page_url' already exists in events table")
            return
        
        # Add column if not exists
        await conn.execute("""
            ALTER TABLE events 
            ADD COLUMN IF NOT EXISTS event_page_url TEXT;
        """)
        
        print("✅ Added event_page_url column to events table")
        
    except Exception as e:
        print(f"\n❌ Error: {e}", file=sys.stderr)
        raise
    finally:
        await conn.close()

if __name__ == '__main__':
    try:
        asyncio.run(migrate())
    except Exception as e:
        print(f"❌ Migration failed: {e}", file=sys.stderr)
        sys.exit(1)
