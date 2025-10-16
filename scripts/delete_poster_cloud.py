#!/usr/bin/env python3
"""Delete a specific poster from cloud database."""
import asyncio
import asyncpg
from google.cloud import secretmanager

def get_secret(secret_name, project_id='localpulse-469114'):
    client = secretmanager.SecretManagerServiceClient()
    name = f'projects/{project_id}/secrets/{secret_name}/versions/latest'
    response = client.access_secret_version(request={'name': name})
    return response.payload.data.decode('UTF-8')

def parse_db_url(url):
    """Parse DATABASE_URL."""
    if '?host=/cloudsql/' in url:
        # Cloud SQL Unix socket format
        parts = url.split('?')[0]
        parts = parts.replace('postgresql://', '').replace('postgres://', '')
        user_pass, db_part = parts.split('@/')
        user, password = user_pass.split(':')
        database = db_part
        return {'user': user, 'password': password, 'database': database}
    else:
        # TCP format
        parts = url.replace('postgresql://', '').replace('postgres://', '')
        user_pass, rest = parts.split('@')
        user, password = user_pass.split(':')
        host_port, database = rest.split('/')
        host, port = host_port.split(':')
        return {'user': user, 'password': password, 'host': host, 'port': int(port), 'database': database}

async def delete_poster(poster_id):
    db_url = get_secret('DATABASE_URL')
    conn_params = parse_db_url(db_url)
    
    # Override for local proxy
    conn_params['host'] = 'localhost'
    conn_params['port'] = 5433
    
    conn = await asyncpg.connect(**conn_params)
    
    try:
        # Delete entities first (foreign key constraint)
        entities_deleted = await conn.execute('DELETE FROM entities WHERE poster_id = $1', poster_id)
        print(f'✅ Deleted entities: {entities_deleted}')
        
        # Delete events
        events_deleted = await conn.execute('DELETE FROM events WHERE poster_id = $1', poster_id)
        print(f'✅ Deleted events: {events_deleted}')
        
        # Delete poster
        poster_deleted = await conn.execute('DELETE FROM posters WHERE poster_id = $1', poster_id)
        print(f'✅ Deleted poster: {poster_deleted}')
        
        print(f'\n🎯 Successfully cleaned poster {poster_id} from cloud database')
    finally:
        await conn.close()

if __name__ == '__main__':
    poster_id = 'fb2a91ef-9894-4fb0-9585-94176994d2d7'
    asyncio.run(delete_poster(poster_id))

