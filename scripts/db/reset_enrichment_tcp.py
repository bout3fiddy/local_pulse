#!/usr/bin/env python3
"""
Reset Enrichment via TCP Connection

Simpler approach using TCP instead of Unix sockets.
"""
import psycopg2
from google.cloud import secretmanager


def get_secret(secret_name: str, project_id: str = "localpulse-469114") -> str:
    """Fetch secret from Secret Manager"""
    client = secretmanager.SecretManagerServiceClient()
    name = f"projects/{project_id}/secrets/{secret_name}/versions/latest"
    response = client.access_secret_version(request={"name": name})
    return response.payload.data.decode("UTF-8")


def main():
    # Get database credentials
    db_url = get_secret("DATABASE_URL")
    
    # Parse URL - expecting format: postgresql://user:pass@host:port/db?host=/cloudsql/instance
    # We'll extract user, pass, db and use the public IP
    import re
    match = re.search(r'postgresql://([^:]+):([^@]+)@', db_url)
    user = match.group(1)
    password = match.group(2)
    
    match = re.search(r'@/([^?]+)', db_url)
    database = match.group(1)
    
    # Cloud SQL public IP
    host = "104.155.57.169"  # de-onderbuik-db public IP
    port = 5432
    
    print(f"🔗 Connecting to {host}:{port} database {database}...")
    
    # Connect
    conn = psycopg2.connect(
        host=host,
        port=port,
        user=user,
        password=password,
        database=database,
        connect_timeout=10
    )
    
    cursor = conn.cursor()
    
    try:
        # Check current state
        cursor.execute("""
            SELECT 
                COUNT(*) as total,
                COUNT(*) FILTER (WHERE status = 'enriched') as enriched
            FROM posters
        """)
        total, enriched = cursor.fetchone()
        
        print(f"\n📊 Current state:")
        print(f"   Total posters: {total}")
        print(f"   Enriched posters: {enriched}")
        
        cursor.execute("SELECT COUNT(*) FROM entities")
        entities = cursor.fetchone()[0]
        
        cursor.execute("SELECT COUNT(*) FROM events")
        events = cursor.fetchone()[0]
        
        print(f"   Entities: {entities}")
        print(f"   Events: {events}")
        
        print(f"\n⚠️  Resetting...")
        
        # Reset
        cursor.execute("DELETE FROM entities")
        print(f"   ✓ Deleted entities")
        
        cursor.execute("DELETE FROM events")
        print(f"   ✓ Deleted events")
        
        cursor.execute("DELETE FROM enrichment_cache")
        print(f"   ✓ Cleared cache")
        
        cursor.execute("""
            UPDATE posters
            SET status = 'pending_enrichment',
                enriched_at = NULL,
                failed_reason = NULL
            WHERE status = 'enriched'
        """)
        print(f"   ✓ Reset poster statuses")
        
        conn.commit()
        
        # Check new state
        cursor.execute("""
            SELECT COUNT(*) FROM posters WHERE status = 'pending_enrichment'
        """)
        pending = cursor.fetchone()[0]
        
        print(f"\n✅ Reset complete!")
        print(f"   Posters pending enrichment: {pending}")
        print(f"\n🚀 Enrichment worker will now process all {pending} posters")
        
    finally:
        cursor.close()
        conn.close()


if __name__ == '__main__':
    main()

