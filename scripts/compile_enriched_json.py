#!/usr/bin/env python3
"""
Compile Enriched JSON from GCP Database

Purpose:
    Fetches enriched poster data from Cloud SQL and compiles it into
    the standard JSON format (like outputs/IMG_8257_20250926_193938_analysis.json)

Usage:
    python scripts/compile_enriched_json.py --poster-id <uuid>
    python scripts/compile_enriched_json.py --latest
    python scripts/compile_enriched_json.py --file-path "gs://..."
"""

import argparse
import asyncio
import json
import sys
from datetime import datetime
from typing import Optional

import asyncpg
from google.cloud import secretmanager


def get_secret_from_gcp(secret_name: str, project_id: str = "localpulse-469114") -> Optional[str]:
    """
    Fetch secret from Google Cloud Secret Manager.
    
    @param secret_name: Name of the secret in Secret Manager
    @type secret_name: str
    @param project_id: GCP project ID
    @type project_id: str
    @return: Secret value or None if not found
    @rtype: Optional[str]
    """
    try:
        client = secretmanager.SecretManagerServiceClient()
        name = f"projects/{project_id}/secrets/{secret_name}/versions/latest"
        
        response = client.access_secret_version(request={"name": name})
        secret_value = response.payload.data.decode("UTF-8")
        
        print(f"✅ Loaded secret '{secret_name}' from Secret Manager", file=sys.stderr)
        return secret_value
        
    except Exception as e:
        print(f"❌ Failed to load secret '{secret_name}' from Secret Manager: {e}", file=sys.stderr)
        raise


def parse_database_url(database_url: str) -> dict:
    """
    Parse DATABASE_URL into connection parameters.
    
    @param database_url: PostgreSQL connection URL
    @type database_url: str
    @return: Connection parameters dict
    @rtype: dict
    """
    # Format: postgresql://user:password@host:port/database
    # or: postgresql://user:password@/database?host=/cloudsql/instance
    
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


async def compile_enriched_json(poster_id: str, db_config: dict) -> dict:
    """
    Compile enriched poster data into standard JSON format.
    
    @param poster_id: Poster UUID
    @param db_config: Database connection config
    @return: Compiled JSON matching the standard format
    """
    conn = await asyncpg.connect(**db_config)
    
    try:
        # Fetch poster data
        poster = await conn.fetchrow("""
            SELECT 
                poster_id, file_path, processing_date, total_processing_time,
                vision_model, status, extracted_text, poster_text,
                overall_theme, visual_style, target_audience, atmosphere,
                notable_clues, enriched_at, text_hash
            FROM posters
            WHERE poster_id = $1
        """, poster_id)
        
        if not poster:
            print(f"❌ Poster not found: {poster_id}", file=sys.stderr)
            return None
        
        # Fetch entities
        entities = await conn.fetch("""
            SELECT 
                name, entity_type, confidence, insights, is_musical,
                description, search_query, social_media, google_places, spotify, google_cse
            FROM entities
            WHERE poster_id = $1
            ORDER BY confidence DESC
        """, poster_id)
        
        # Fetch events
        events = await conn.fetch("""
            SELECT title, description, schedule, location, performers, pricing
            FROM events
            WHERE poster_id = $1
        """, poster_id)
        
        # Compile JSON in standard format
        compiled = {
            "metadata": {
                "processing_date": poster['processing_date'].isoformat() if poster['processing_date'] else None,
                "total_processing_time": str(poster['total_processing_time']) if poster['total_processing_time'] else None,
                "vision_model": poster['vision_model'],
                "enrichment_providers": ["spotify", "google_places", "google_kg", "google_cse"] if entities else []
            },
            "cpu_ocr": {
                "text_hash": poster['text_hash'] or "",
                "extracted_text": poster['extracted_text'] or ""
            },
            "vision_analysis": {
                "overall_theme": poster['overall_theme'],
                "visual_style": poster['visual_style'],
                "target_audience": poster['target_audience'],
                "atmosphere": poster['atmosphere'],
                "notable_clues": poster['notable_clues'] or []
            },
            "poster_text": poster['poster_text'] or "",
            "events": [],
            "website": {},
            "entities": []
        }
        
        # Add events
        for event in events:
            compiled["events"].append({
                "title": event['title'],
                "description": event['description'],
                "schedule": event['schedule'] or [],
                "location": event['location'],
                "performers": event['performers'] or [],
                "pricing": json.loads(event['pricing']) if isinstance(event['pricing'], str) else event['pricing']
            })
        
        # Add entities
        for entity in entities:
            entity_data = {
                "name": entity['name'],
                "entity_type": entity['entity_type'],
                "confidence": float(entity['confidence']),
                "insights": entity['insights'],
                "is_musical": entity['is_musical'],
                "description": entity['description'],
                "search_query": entity['search_query']
            }
            
            # Add social media (parse from JSONB)
            if entity['social_media']:
                if isinstance(entity['social_media'], str):
                    entity_data['social_media'] = json.loads(entity['social_media'])
                else:
                    entity_data['social_media'] = entity['social_media']
            else:
                entity_data['social_media'] = {}
            
            # Add provider-specific data if present
            if entity['google_places']:
                if isinstance(entity['google_places'], str):
                    entity_data['google_places'] = json.loads(entity['google_places'])
                else:
                    entity_data['google_places'] = entity['google_places']
            
            if entity['spotify']:
                if isinstance(entity['spotify'], str):
                    entity_data['spotify'] = json.loads(entity['spotify'])
                else:
                    entity_data['spotify'] = entity['spotify']
            
            # Add google_cse enrichment_data (key_facts, specialization, temporal_info, etc.)
            if entity['google_cse']:
                if isinstance(entity['google_cse'], str):
                    entity_data['enrichment_data'] = json.loads(entity['google_cse'])
                else:
                    entity_data['enrichment_data'] = entity['google_cse']
            
            compiled["entities"].append(entity_data)
        
        return compiled
        
    finally:
        await conn.close()


async def main():
    """Main CLI entry point."""
    parser = argparse.ArgumentParser(
        description="Compile enriched poster data from GCP database into JSON"
    )
    
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--poster-id", help="Poster UUID")
    group.add_argument("--latest", action="store_true", help="Latest enriched poster")
    group.add_argument("--file-path", help="GCS file path (gs://...)")
    
    parser.add_argument("--output", help="Output file path (optional)")
    parser.add_argument("--local", action="store_true", help="Use local Cloud SQL Proxy (port 5433)")
    parser.add_argument("--tcp-host", help="Use direct TCP connection with this host")
    parser.add_argument("--tcp-port", type=int, default=5432, help="TCP port (default: 5432)")
    
    args = parser.parse_args()
    
    # Fetch database credentials from Secret Manager
    database_url = get_secret_from_gcp("DATABASE_URL")
    db_config = parse_database_url(database_url)
    
    # Override for local development using Cloud SQL Proxy
    if args.local:
        print(f"🔹 Using local Cloud SQL Proxy on port 5433", file=sys.stderr)
        db_config = {
            'host': 'localhost',
            'port': 5433,
            'user': 'postgres',
            'password': db_config['password'],
            'database': db_config['database']
        }
    elif args.tcp_host:
        print(f"🔹 Using direct TCP connection to {args.tcp_host}:{args.tcp_port}", file=sys.stderr)
        db_config = {
            'host': args.tcp_host,
            'port': args.tcp_port,
            'user': 'postgres',
            'password': db_config['password'],
            'database': db_config['database']
        }
    
    try:
        conn = await asyncpg.connect(**db_config)
        
        # Determine poster_id
        if args.latest:
            poster_id = await conn.fetchval("""
                SELECT poster_id FROM posters 
                WHERE status = 'enriched'
                ORDER BY enriched_at DESC LIMIT 1
            """)
            if not poster_id:
                print("❌ No enriched posters found", file=sys.stderr)
                sys.exit(1)
            print(f"🔍 Latest enriched poster: {poster_id}", file=sys.stderr)
            
        elif args.file_path:
            poster_id = await conn.fetchval("""
                SELECT poster_id FROM posters WHERE file_path = $1
            """, args.file_path)
            if not poster_id:
                print(f"❌ Poster not found with file_path: {args.file_path}", file=sys.stderr)
                sys.exit(1)
        else:
            poster_id = args.poster_id
        
        await conn.close()
        
        # Compile JSON
        print(f"📦 Compiling enriched data for {poster_id}...", file=sys.stderr)
        compiled = await compile_enriched_json(poster_id, db_config)
        
        if compiled:
            output_json = json.dumps(compiled, indent=2)
            
            if args.output:
                with open(args.output, 'w') as f:
                    f.write(output_json)
                print(f"✅ Saved to: {args.output}", file=sys.stderr)
            else:
                print(output_json)
        else:
            sys.exit(1)
            
    except Exception as e:
        print(f"❌ Error: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())

