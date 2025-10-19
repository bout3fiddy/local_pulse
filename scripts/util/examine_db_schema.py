#!/usr/bin/env python3
"""
Examine Cloud SQL Database Schema and Data

Purpose:
    Connects to Cloud SQL database and examines the complete schema,
    then queries existing data to understand what information is available.

Usage:
    python scripts/util/examine_db_schema.py --local
    python scripts/util/examine_db_schema.py --tcp-host <host>
"""

import argparse
import asyncio
import json
import sys
from typing import Dict, List, Any

import asyncpg
from google.cloud import secretmanager


def get_secret_from_gcp(secret_name: str, project_id: str = "localpulse-469114") -> str:
    """
    Fetch secret from Google Cloud Secret Manager.
    
    @param secret_name: Name of the secret in Secret Manager
    @type secret_name: str
    @param project_id: GCP project ID
    @type project_id: str
    @return: Secret value
    @rtype: str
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


async def get_database_schema(conn: asyncpg.Connection) -> Dict[str, List[Dict[str, Any]]]:
    """
    Get complete database schema including all tables and their columns.
    
    @param conn: Database connection
    @type conn: asyncpg.Connection
    @return: Schema information organized by table
    @rtype: Dict[str, List[Dict[str, Any]]]
    """
    schema = {}
    
    # Get all tables
    tables = await conn.fetch("""
        SELECT table_name, table_type
        FROM information_schema.tables 
        WHERE table_schema = 'public'
        ORDER BY table_name
    """)
    
    for table in tables:
        table_name = table['table_name']
        
        # Get columns for each table
        columns = await conn.fetch("""
            SELECT 
                column_name,
                data_type,
                is_nullable,
                column_default,
                character_maximum_length,
                numeric_precision,
                numeric_scale
            FROM information_schema.columns 
            WHERE table_schema = 'public' AND table_name = $1
            ORDER BY ordinal_position
        """, table_name)
        
        schema[table_name] = []
        for col in columns:
            schema[table_name].append({
                'name': col['column_name'],
                'type': col['data_type'],
                'nullable': col['is_nullable'] == 'YES',
                'default': col['column_default'],
                'max_length': col['character_maximum_length'],
                'precision': col['numeric_precision'],
                'scale': col['numeric_scale']
            })
    
    return schema


async def get_sample_data(conn: asyncpg.Connection, table_name: str, limit: int = 3) -> List[Dict[str, Any]]:
    """
    Get sample data from a table.
    
    @param conn: Database connection
    @type conn: asyncpg.Connection
    @param table_name: Name of the table
    @type table_name: str
    @param limit: Number of rows to fetch
    @type limit: int
    @return: Sample data rows
    @rtype: List[Dict[str, Any]]
    """
    try:
        rows = await conn.fetch(f"SELECT * FROM {table_name} LIMIT $1", limit)
        return [dict(row) for row in rows]
    except Exception as e:
        print(f"⚠️  Could not fetch sample data from {table_name}: {e}", file=sys.stderr)
        return []


async def get_table_counts(conn: asyncpg.Connection) -> Dict[str, int]:
    """
    Get row counts for all tables.
    
    @param conn: Database connection
    @type conn: asyncpg.Connection
    @return: Table name to count mapping
    @rtype: Dict[str, int]
    """
    counts = {}
    
    tables = await conn.fetch("""
        SELECT table_name
        FROM information_schema.tables 
        WHERE table_schema = 'public'
        ORDER BY table_name
    """)
    
    for table in tables:
        table_name = table['table_name']
        try:
            count = await conn.fetchval(f"SELECT COUNT(*) FROM {table_name}")
            counts[table_name] = count
        except Exception as e:
            print(f"⚠️  Could not count rows in {table_name}: {e}", file=sys.stderr)
            counts[table_name] = -1
    
    return counts


async def main():
    """Main CLI entry point."""
    parser = argparse.ArgumentParser(
        description="Examine Cloud SQL database schema and data"
    )
    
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
        
        print("🔍 Examining database schema...", file=sys.stderr)
        schema = await get_database_schema(conn)
        
        print("📊 Getting table row counts...", file=sys.stderr)
        counts = await get_table_counts(conn)
        
        print("\n" + "="*80)
        print("DATABASE SCHEMA")
        print("="*80)
        
        for table_name, columns in schema.items():
            count = counts.get(table_name, -1)
            count_str = f" ({count} rows)" if count >= 0 else " (count unavailable)"
            
            print(f"\n📋 Table: {table_name}{count_str}")
            print("-" * 60)
            
            for col in columns:
                nullable = "NULL" if col['nullable'] else "NOT NULL"
                default = f" DEFAULT {col['default']}" if col['default'] else ""
                print(f"  {col['name']:<25} {col['type']:<20} {nullable}{default}")
        
        print("\n" + "="*80)
        print("SAMPLE DATA")
        print("="*80)
        
        # Get sample data from key tables
        key_tables = ['posters', 'entities', 'events', 'google_places', 'spotify']
        
        for table_name in key_tables:
            if table_name in schema and counts.get(table_name, 0) > 0:
                print(f"\n📋 Sample data from {table_name}:")
                print("-" * 60)
                
                sample_data = await get_sample_data(conn, table_name, 2)
                for i, row in enumerate(sample_data, 1):
                    print(f"  Row {i}:")
                    for key, value in row.items():
                        # Truncate long values for readability
                        if isinstance(value, str) and len(value) > 100:
                            value = value[:100] + "..."
                        elif isinstance(value, dict):
                            value = json.dumps(value)[:100] + "..." if len(json.dumps(value)) > 100 else json.dumps(value)
                        print(f"    {key}: {value}")
                    print()
        
        # Look for enriched posters specifically
        print("\n" + "="*80)
        print("ENRICHED POSTERS ANALYSIS")
        print("="*80)
        
        enriched_posters = await conn.fetch("""
            SELECT poster_id, file_path, processing_date, status, enriched_at,
                   overall_theme, visual_style, target_audience, atmosphere
            FROM posters 
            WHERE status = 'enriched'
            ORDER BY enriched_at DESC
            LIMIT 5
        """)
        
        if enriched_posters:
            print(f"Found {len(enriched_posters)} enriched posters:")
            for poster in enriched_posters:
                print(f"\n📋 Poster: {poster['poster_id']}")
                print(f"  File: {poster['file_path']}")
                print(f"  Status: {poster['status']}")
                print(f"  Enriched: {poster['enriched_at']}")
                print(f"  Theme: {poster['overall_theme']}")
                print(f"  Style: {poster['visual_style']}")
                
                # Get entity count for this poster
                entity_count = await conn.fetchval("""
                    SELECT COUNT(*) FROM entities WHERE poster_id = $1
                """, poster['poster_id'])
                print(f"  Entities: {entity_count}")
                
                # Get event count for this poster
                event_count = await conn.fetchval("""
                    SELECT COUNT(*) FROM events WHERE poster_id = $1
                """, poster['poster_id'])
                print(f"  Events: {event_count}")
        else:
            print("No enriched posters found.")
        
        await conn.close()
        
    except Exception as e:
        print(f"❌ Error: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
