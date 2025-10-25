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
                notable_clues, enriched_at, text_hash, word_count,
                ocr_confidence, ocr_processing_time, ocr_strategy,
                website_url, website_source, perceptual_hash,
                sscd_embedding, embedding_model, embedding_extracted_at,
                failed_reason, atmosphere_tags, audience_tags,
                website_content, enrichment_providers, created_at, updated_at,
                vision_status, vision_completed_at
            FROM posters
            WHERE poster_id = $1
        """, poster_id)
        
        # Fetch vision_analysis data (new three-stage pipeline)
        vision_analysis = await conn.fetchrow("""
            SELECT 
                vision_model, prompt_version, vision_result, poster_text,
                extracted_entities, extracted_events, vision_context,
                event_type, processing_time, created_at
            FROM vision_analysis
            WHERE poster_id = $1
        """, poster_id)
        
        if not poster:
            print(f"❌ Poster not found: {poster_id}", file=sys.stderr)
            return None
        
        # Fetch entities
        entities = await conn.fetch("""
            SELECT 
                entity_id, name, entity_type, confidence, insights, is_musical,
                description, search_query, social_media, google_places, spotify, 
                google_cse, google_kg, tavily, enrichment_queries,
                enriched_at, enrichment_version,
                created_at, updated_at
            FROM entities
            WHERE poster_id = $1
            ORDER BY confidence DESC
        """, poster_id)
        
        # Fetch events
        events = await conn.fetch("""
            SELECT event_id, title, description, schedule, location, performers, 
                   pricing, event_datetime, event_datetimes, created_at, updated_at
            FROM events
            WHERE poster_id = $1
        """, poster_id)
        
        # Compile JSON in standard format
        compiled = {
            "metadata": {
                "processing_date": poster['processing_date'].isoformat() if poster['processing_date'] else None,
                "total_processing_time": str(poster['total_processing_time']) if poster['total_processing_time'] else None,
                "vision_model": poster['vision_model'],
                "status": poster['status'],
                "vision_status": poster.get('vision_status'),
                "vision_completed_at": poster['vision_completed_at'].isoformat() if poster.get('vision_completed_at') else None,
                "enriched_at": poster['enriched_at'].isoformat() if poster['enriched_at'] else None,
                "failed_reason": poster['failed_reason'],
                "enrichment_providers": poster['enrichment_providers'] or [],
                "created_at": poster['created_at'].isoformat() if poster['created_at'] else None,
                "updated_at": poster['updated_at'].isoformat() if poster['updated_at'] else None
            },
            "vision_analysis_v3": None if not vision_analysis else {
                "vision_model": vision_analysis['vision_model'],
                "prompt_version": vision_analysis['prompt_version'],
                "event_type": vision_analysis['event_type'],
                "extracted_entities": json.loads(vision_analysis['extracted_entities']) if vision_analysis['extracted_entities'] else [],
                "extracted_events": json.loads(vision_analysis['extracted_events']) if vision_analysis['extracted_events'] else [],
                "vision_context": json.loads(vision_analysis['vision_context']) if vision_analysis['vision_context'] else {},
                "processing_time": vision_analysis['processing_time'],
                "created_at": vision_analysis['created_at'].isoformat() if vision_analysis['created_at'] else None
            },
            "cpu_ocr": {
                "text_hash": poster['text_hash'] or "",
                "extracted_text": poster['extracted_text'] or "",
                "word_count": poster['word_count'],
                "ocr_confidence": poster['ocr_confidence'],
                "ocr_processing_time": str(poster['ocr_processing_time']) if poster['ocr_processing_time'] else None,
                "ocr_strategy": poster['ocr_strategy']
            },
            "vision_analysis": {
                "overall_theme": poster['overall_theme'],
                "visual_style": poster['visual_style'],
                "target_audience": poster['target_audience'],
                "atmosphere": poster['atmosphere'],
                "notable_clues": poster['notable_clues'] or [],
                "atmosphere_tags": poster['atmosphere_tags'] or [],
                "audience_tags": poster['audience_tags'] or []
            },
            "poster_text": poster['poster_text'] or "",
            "poster_metadata": {
                "file_path": poster['file_path'],
                "perceptual_hash": poster['perceptual_hash'],
                "sscd_embedding": poster['sscd_embedding'],
                "embedding_model": poster['embedding_model'],
                "embedding_extracted_at": poster['embedding_extracted_at'].isoformat() if poster['embedding_extracted_at'] else None
            },
            "website": {
                "url": poster['website_url'],
                "source": poster['website_source'],
                "content": poster['website_content']
            },
            "events": [],
            "entities": []
        }
        
        # Add events
        for event in events:
            event_data = {
                "event_id": str(event['event_id']),
                "title": event['title'],
                "description": event['description'],
                "schedule": event['schedule'] or [],
                "location": event['location'],
                "performers": event['performers'] or [],
                "pricing": json.loads(event['pricing']) if isinstance(event['pricing'], str) else event['pricing'],
                "event_datetime": event['event_datetime'].isoformat() if event['event_datetime'] else None,
                "event_datetimes": [dt.isoformat() for dt in event['event_datetimes']] if event['event_datetimes'] else [],
                "created_at": event['created_at'].isoformat() if event['created_at'] else None,
                "updated_at": event['updated_at'].isoformat() if event['updated_at'] else None
            }
            compiled["events"].append(event_data)
        
        # Add entities
        for entity in entities:
            entity_data = {
                "entity_id": str(entity['entity_id']),
                "name": entity['name'],
                "entity_type": entity['entity_type'],
                "confidence": float(entity['confidence']),
                "insights": entity['insights'],
                "is_musical": entity['is_musical'],
                "description": entity['description'],
                "search_query": entity['search_query'],
                "enriched_at": entity['enriched_at'].isoformat() if entity['enriched_at'] else None,
                "enrichment_version": entity['enrichment_version'],
                "created_at": entity['created_at'].isoformat() if entity['created_at'] else None,
                "updated_at": entity['updated_at'].isoformat() if entity['updated_at'] else None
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
            
            # Add google_kg data if present
            if entity['google_kg']:
                if isinstance(entity['google_kg'], str):
                    entity_data['google_kg'] = json.loads(entity['google_kg'])
                else:
                    entity_data['google_kg'] = entity['google_kg']
            
            # Add tavily data if present
            if entity['tavily']:
                if isinstance(entity['tavily'], str):
                    entity_data['tavily'] = json.loads(entity['tavily'])
                else:
                    entity_data['tavily'] = entity['tavily']
            
            # Add enrichment_queries (new three-stage pipeline)
            if entity.get('enrichment_queries'):
                if isinstance(entity['enrichment_queries'], str):
                    entity_data['enrichment_queries'] = json.loads(entity['enrichment_queries'])
                else:
                    entity_data['enrichment_queries'] = entity['enrichment_queries']
            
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
    parser.add_argument("--use-proxy", action="store_true", help="Use Cloud SQL Proxy on localhost:5432 (recommended)")
    
    args = parser.parse_args()
    
    # Fetch database credentials from Secret Manager
    print("🔐 Fetching database credentials from Secret Manager...", file=sys.stderr)
    database_url = get_secret_from_gcp("DATABASE_URL")
    db_config = parse_database_url(database_url)
    
    # Check if we should use Cloud SQL Proxy
    if args.use_proxy:
        print("🔹 Using Cloud SQL Proxy on localhost:5433", file=sys.stderr)
        print("   Using existing proxy (port 5433)", file=sys.stderr)
        # Keep the original user from DATABASE_URL, just override host and port
        db_config['host'] = 'localhost'
        db_config['port'] = 5433
    elif '?host=/cloudsql/' in database_url:
        # Running in Cloud environment with Unix socket
        print("🔹 Using Cloud SQL Unix socket connection", file=sys.stderr)
        pass  # db_config already set correctly
    else:
        # Attempt direct TCP connection
        print(f"🔹 Attempting direct connection to {db_config.get('host', 'Cloud SQL')}...", file=sys.stderr)
        print("   Note: If this fails, use --use-proxy flag with Cloud SQL Proxy", file=sys.stderr)
    
    try:
        print("🔌 Connecting to database...", file=sys.stderr)
        conn = await asyncpg.connect(**db_config, timeout=10)
        print("✅ Database connection established", file=sys.stderr)
        
        # Determine poster_id
        if args.latest:
            print("🔍 Finding latest enriched poster...", file=sys.stderr)
            poster_id = await conn.fetchval("""
                SELECT poster_id FROM posters 
                WHERE status = 'enriched'
                ORDER BY enriched_at DESC LIMIT 1
            """)
            if not poster_id:
                print("❌ No enriched posters found", file=sys.stderr)
                await conn.close()
                sys.exit(1)
            print(f"✅ Latest enriched poster: {poster_id}", file=sys.stderr)
            
        elif args.file_path:
            print(f"🔍 Looking up poster with file_path: {args.file_path}", file=sys.stderr)
            poster_id = await conn.fetchval("""
                SELECT poster_id FROM posters WHERE file_path = $1
            """, args.file_path)
            if not poster_id:
                print(f"❌ Poster not found with file_path: {args.file_path}", file=sys.stderr)
                await conn.close()
                sys.exit(1)
            print(f"✅ Found poster: {poster_id}", file=sys.stderr)
        else:
            poster_id = args.poster_id
            print(f"🔍 Fetching poster: {poster_id}", file=sys.stderr)
        
        await conn.close()
        
        # Compile JSON
        print(f"📦 Compiling enriched data...", file=sys.stderr)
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
            
    except asyncpg.exceptions.InvalidPasswordError as e:
        print(f"❌ Authentication failed: Invalid password", file=sys.stderr)
        print(f"   Check your database credentials in Secret Manager", file=sys.stderr)
        sys.exit(1)
    except asyncpg.exceptions.CannotConnectNowError as e:
        print(f"❌ Database connection refused", file=sys.stderr)
        print(f"   The database might be starting up or unavailable", file=sys.stderr)
        sys.exit(1)
    except asyncio.TimeoutError:
        print(f"❌ Connection timeout", file=sys.stderr)
        print(f"   Could not reach the database within 10 seconds", file=sys.stderr)
        if not args.use_proxy:
            print(f"   💡 Try using Cloud SQL Proxy: --use-proxy", file=sys.stderr)
            print(f"      Run: cloud-sql-proxy localpulse-469114:europe-west1:de-onderbuik-db", file=sys.stderr)
        sys.exit(1)
    except ConnectionRefusedError:
        print(f"❌ Connection refused", file=sys.stderr)
        if args.use_proxy:
            print(f"   Cloud SQL Proxy is not running on localhost:5432", file=sys.stderr)
            print(f"   Start it with: cloud-sql-proxy localpulse-469114:europe-west1:de-onderbuik-db", file=sys.stderr)
        else:
            print(f"   Direct connection to Cloud SQL failed", file=sys.stderr)
            print(f"   💡 Use Cloud SQL Proxy instead: --use-proxy", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"❌ Unexpected error: {type(e).__name__}: {e}", file=sys.stderr)
        import traceback
        print(traceback.format_exc(), file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())

