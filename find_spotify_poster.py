#!/usr/bin/env python3
"""
Find poster with Spotify data
"""

import asyncio
import asyncpg
from google.cloud import secretmanager


def get_secret_from_gcp(secret_name: str, project_id: str = "localpulse-469114") -> str:
    """Fetch secret from Google Cloud Secret Manager."""
    client = secretmanager.SecretManagerServiceClient()
    name = f"projects/{project_id}/secrets/{secret_name}/versions/latest"
    response = client.access_secret_version(request={"name": name})
    return response.payload.data.decode("UTF-8")


def parse_database_url(database_url: str) -> dict:
    """Parse DATABASE_URL into connection parameters."""
    if '?host=/cloudsql/' in database_url:
        # Cloud SQL Unix socket format
        parts = database_url.split('?')[0]
        parts = parts.replace('postgresql://', '').replace('postgres://', '')
        user_pass, db_part = parts.split('@/')
        user, password = user_pass.split(':')
        database = db_part
        
        # Extract Cloud SQL instance from query string
        socket_path = database_url.split('?host=')[1]
        
        return {
            'user': user,
            'password': password,
            'database': database,
            'host': socket_path
        }
    else:
        # Standard TCP connection format
        parts = database_url.replace('postgresql://', '').replace('postgres://', '')
        user_pass, rest = parts.split('@')
        user, password = user_pass.split(':')
        
        if '/' in rest:
            host_port, database = rest.split('/')
        else:
            host_port = rest
            database = 'postgres'
        
        if ':' in host_port:
            host, port = host_port.split(':')
        else:
            host = host_port
            port = '5432'
        
        return {
            'user': user,
            'password': password,
            'host': host,
            'port': int(port),
            'database': database
        }


async def find_spotify_poster():
    """Find poster with Spotify data."""
    # Get database connection
    database_url = get_secret_from_gcp("DATABASE_URL")
    db_config = parse_database_url(database_url)
    
    # Override for local development using Cloud SQL Proxy
    db_config = {
        'host': 'localhost',
        'port': 5433,
        'user': 'postgres',
        'password': db_config['password'],
        'database': db_config['database']
    }
    
    conn = await asyncpg.connect(**db_config)
    
    try:
        # Find poster with Spotify data
        poster = await conn.fetchrow("""
            SELECT p.poster_id, p.file_path, p.overall_theme, p.visual_style
            FROM posters p
            JOIN entities e ON p.poster_id = e.poster_id
            WHERE e.spotify IS NOT NULL AND e.spotify != '{}' AND e.spotify != 'null'
            LIMIT 1
        """)
        
        if poster:
            print(f'Poster ID: {poster["poster_id"]}')
            print(f'File: {poster["file_path"]}')
            print(f'Theme: {poster["overall_theme"]}')
            print(f'Style: {poster["visual_style"]}')
            
            # Also get the entity with Spotify data
            entity = await conn.fetchrow("""
                SELECT name, entity_type, spotify
                FROM entities
                WHERE poster_id = $1 AND spotify IS NOT NULL AND spotify != '{}' AND spotify != 'null'
                LIMIT 1
            """, poster["poster_id"])
            
            if entity:
                print(f'Entity: {entity["name"]} ({entity["entity_type"]})')
                print(f'Spotify data: {entity["spotify"]}')
        else:
            print('No poster with Spotify data found')
    
    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(find_spotify_poster())
