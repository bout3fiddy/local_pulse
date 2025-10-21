#!/usr/bin/env python3
"""Check newly enriched descriptions"""
import psycopg2
from google.cloud import secretmanager
import re


def get_secret(secret_name: str, project_id: str = "localpulse-469114") -> str:
    client = secretmanager.SecretManagerServiceClient()
    name = f"projects/{project_id}/secrets/{secret_name}/versions/latest"
    response = client.access_secret_version(request={"name": name})
    return response.payload.data.decode("UTF-8")


def main():
    db_url = get_secret("DATABASE_URL")
    
    match = re.search(r'postgresql://([^:]+):([^@]+)@', db_url)
    user = match.group(1)
    password = match.group(2)
    
    match = re.search(r'@/([^?]+)', db_url)
    database = match.group(1)
    
    conn = psycopg2.connect(
        host="104.155.57.169",
        port=5432,
        user=user,
        password=password,
        database=database
    )
    
    cursor = conn.cursor()
    
    # Check enrichment status
    cursor.execute("""
        SELECT 
            COUNT(*) as total,
            COUNT(*) FILTER (WHERE status = 'enriched') as enriched,
            COUNT(*) FILTER (WHERE status = 'pending_enrichment') as pending
        FROM posters
    """)
    total, enriched, pending = cursor.fetchone()
    
    print(f"\n📊 Enrichment Status:")
    print(f"   Total: {total}, Enriched: {enriched}, Pending: {pending}")
    
    # Get sample descriptions
    cursor.execute("""
        SELECT e.title, e.description, LENGTH(e.description) as len
        FROM events e
        JOIN posters p ON e.poster_id = p.poster_id
        WHERE p.status = 'enriched'
        ORDER BY p.enriched_at DESC
        LIMIT 5
    """)
    
    print(f"\n{'='*100}")
    print("SAMPLE NEW DESCRIPTIONS")
    print(f"{'='*100}\n")
    
    for i, (title, desc, length) in enumerate(cursor.fetchall(), 1):
        print(f"{i}. {title}")
        print(f"   Length: {length} chars ({len(desc.split())} words)")
        print(f"   Description:\n{desc}\n")
        print(f"{'─'*100}\n")
    
    cursor.close()
    conn.close()


if __name__ == '__main__':
    main()

