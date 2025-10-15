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

import asyncpg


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
    
    parser.add_argument("--host", default="104.155.57.169", help="Database host")
    parser.add_argument("--user", default="postgres", help="Database user")
    parser.add_argument("--password", default="LocalPulse_2025_Secure", help="Database password")
    parser.add_argument("--database", default="de-onderbuik-db", help="Database name")
    parser.add_argument("--output", help="Output file path (optional)")
    
    args = parser.parse_args()
    
    db_config = {
        'host': args.host,
        'user': args.user,
        'password': args.password,
        'database': args.database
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

