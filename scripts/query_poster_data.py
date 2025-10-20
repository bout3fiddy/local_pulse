#!/usr/bin/env python3
"""Query complete poster data from Cloud SQL"""
import asyncio
import asyncpg
import json
from google.cloud import secretmanager

POSTER_ID = "72291af6-ff75-42d9-83a0-aada93c38933"

def get_secret_from_gcp(secret_name: str, project_id: str = "localpulse-469114"):
    try:
        client = secretmanager.SecretManagerServiceClient()
        name = f"projects/{project_id}/secrets/{secret_name}/versions/latest"
        response = client.access_secret_version(request={"name": name})
        return response.payload.data.decode("UTF-8")
    except Exception as e:
        print(f"Error loading secret: {e}")
        raise

def parse_database_url(database_url: str) -> dict:
    # Handle Cloud SQL Unix socket format
    if '?host=/cloudsql/' in database_url:
        parts = database_url.split('?')[0]
        parts = parts.replace('postgresql://', '').replace('postgres://', '')
        user_pass, db_part = parts.split('@/')
        user, password = user_pass.split(':')
        database = db_part
        socket_path = database_url.split('?host=')[1]
        
        return {
            'user': user,
            'password': password,
            'database': database,
            'host': socket_path
        }
    else:
        # Standard TCP connection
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

async def query_poster_data():
    """Query all data for the poster"""
    database_url = get_secret_from_gcp("DATABASE_URL")
    conn_params = parse_database_url(database_url)
    
    conn = await asyncpg.connect(**conn_params)
    
    # Get poster data
    poster = await conn.fetchrow("""
        SELECT 
            poster_id, file_path, created_at, status, vision_status,
            poster_text, overall_theme, visual_style, target_audience,
            processing_date, total_processing_time, enriched_at
        FROM posters
        WHERE poster_id = $1
    """, POSTER_ID)
    
    # Get vision analysis
    vision = await conn.fetchrow("""
        SELECT 
            vision_model, prompt_version, poster_text, text_hash,
            extracted_entities, extracted_events, vision_context,
            processing_time, created_at
        FROM vision_analysis
        WHERE poster_id = $1
    """, POSTER_ID)
    
    # Get entities
    entities = await conn.fetch("""
        SELECT 
            entity_id, name, entity_type, confidence, insights,
            description, search_query, social_media, google_places,
            spotify, google_kg, google_cse, enriched_at
        FROM entities
        WHERE poster_id = $1
        ORDER BY confidence DESC
    """, POSTER_ID)
    
    # Get events
    events = await conn.fetch("""
        SELECT 
            event_id, title, description, schedule, location,
            performers, pricing, created_at
        FROM events
        WHERE poster_id = $1
    """, POSTER_ID)
    
    await conn.close()
    
    # Compile into JSON
    result = {
        "poster": dict(poster) if poster else None,
        "vision_analysis": dict(vision) if vision else None,
        "entities": [dict(e) for e in entities],
        "events": [dict(e) for e in events],
        "summary": {
            "poster_id": POSTER_ID,
            "total_entities": len(entities),
            "total_events": len(events),
            "status": poster['status'] if poster else "unknown",
            "vision_status": poster['vision_status'] if poster else "unknown"
        }
    }
    
    # Print formatted JSON
    print(json.dumps(result, indent=2, default=str))
    
    return result

if __name__ == '__main__':
    asyncio.run(query_poster_data())

