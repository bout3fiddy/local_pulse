"""
Test database connection.

@summary: Quick script to verify Cloud SQL connection works.
"""

import asyncio
import asyncpg
import sys
import os

from apps.frontend.config import get_settings


async def test_connection():
    """
    Test connection to Cloud SQL database.
    
    @raise Exception: If connection fails
    """
    # Set flag to use Cloud SQL Proxy
    os.environ['USE_CLOUD_SQL_PROXY'] = 'true'
    
    # Get settings (fetches from Secret Manager)
    print("🔐 Fetching database credentials from Secret Manager...")
    settings = get_settings()
    database_url = settings.database_url
    
    print("🔌 Testing connection to Cloud SQL...")
    print(f"   URL: {database_url.split('@')[0]}@localhost:5433/***")
    print("")
    
    try:
        # Create connection
        conn = await asyncpg.connect(database_url, timeout=10)
        print("✅ Connected successfully!")
        print("")
        
        # Test query: count enriched posters
        count = await conn.fetchval("""
            SELECT COUNT(*) FROM posters WHERE status = 'enriched'
        """)
        print(f"📊 Found {count} enriched posters in database")
        
        # Test query: list events
        events = await conn.fetch("""
            SELECT e.title, p.poster_id
            FROM events e
            JOIN posters p ON e.poster_id = p.poster_id
            WHERE p.status = 'enriched'
            ORDER BY p.enriched_at DESC
            LIMIT 5
        """)
        
        print(f"🎫 Recent events:")
        for event in events:
            print(f"   - {event['title']} (ID: {event['poster_id']})")
        
        print("")
        print("✅ Database connection test passed!")
        print("")
        print("🚀 Ready to start frontend server:")
        print("   ./start.sh")
        
        await conn.close()
        return True
        
    except asyncpg.exceptions.PostgresError as e:
        print(f"❌ Database error: {e}")
        print("")
        print("💡 Make sure Cloud SQL Proxy is running:")
        print("   cloud-sql-proxy localpulse-469114:europe-west1:de-onderbuik-db --port 5433")
        return False
        
    except Exception as e:
        print(f"❌ Connection failed: {e}")
        print("")
        print("💡 Troubleshooting:")
        print("   1. Check if Cloud SQL Proxy is running: lsof -i :5433")
        print("   2. Check credentials: gcloud auth application-default login")
        print("   3. Check database exists: psql -h localhost -p 5433 -U postgres -l")
        return False


if __name__ == "__main__":
    result = asyncio.run(test_connection())
    sys.exit(0 if result else 1)

