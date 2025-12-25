#!/usr/bin/env python3
"""
Harmonize Production Schema to Match Staging Schema.

Purpose:
    Compare staging and production database schemas and generate/apply
    migrations to bring production schema in line with staging.

Usage:
    # Dry run (compare schemas only)
    poetry run python scripts/db/harmonize_prod_schema.py --dry-run

    # Generate migration SQL file
    poetry run python scripts/db/harmonize_prod_schema.py --generate-migration

    # Apply migration to production
    poetry run python scripts/db/harmonize_prod_schema.py --apply
"""

import argparse
import asyncio
import json
import logging
import os
import sys
from pathlib import Path
from typing import Any, Optional

import asyncpg
from google.cloud import secretmanager

# Add project root to path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from apps.frontend.config import PROJECT_ID, get_supabase_database_url

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)


async def get_table_schema(conn: asyncpg.Connection, table_name: str) -> list[dict[str, Any]]:
    """
    Get schema information for a table.

    @type conn: asyncpg.Connection
    @param conn: Database connection

    @type table_name: str
    @param table_name: Name of the table

    @rtype: list[dict[str, Any]]
    @return: List of column definitions
    """
    query = """
        SELECT
            c.column_name,
            c.data_type,
            c.character_maximum_length,
            c.is_nullable,
            c.column_default,
            c.udt_name,
            format_type(a.atttypid, a.atttypmod) as full_type
        FROM information_schema.columns c
        JOIN pg_class cls ON cls.relname = c.table_name
        JOIN pg_namespace nsp ON nsp.oid = cls.relnamespace AND nsp.nspname = c.table_schema
        JOIN pg_attribute a ON a.attrelid = cls.oid AND a.attname = c.column_name
        WHERE c.table_schema = 'public'
          AND c.table_name = $1
          AND a.attnum > 0
          AND NOT a.attisdropped
        ORDER BY c.ordinal_position
    """
    rows = await conn.fetch(query, table_name)
    result = []
    for row in rows:
        col_dict = dict(row)
        # Extract vector dimension from full_type if it's a vector
        if col_dict["udt_name"] == "vector" and col_dict["full_type"]:
            # full_type will be like "vector(960)"
            import re
            match = re.search(r'vector\((\d+)\)', col_dict["full_type"])
            if match:
                col_dict["vector_dimension"] = int(match.group(1))
        result.append(col_dict)
    return result


async def get_indexes(conn: asyncpg.Connection, table_name: str) -> list[dict[str, Any]]:
    """
    Get index information for a table.

    @type conn: asyncpg.Connection
    @param conn: Database connection

    @type table_name: str
    @param table_name: Name of the table

    @rtype: list[dict[str, Any]]
    @return: List of index definitions
    """
    query = """
        SELECT
            indexname,
            indexdef
        FROM pg_indexes
        WHERE schemaname = 'public'
          AND tablename = $1
        ORDER BY indexname
    """
    rows = await conn.fetch(query, table_name)
    return [dict(row) for row in rows]


async def get_tables(conn: asyncpg.Connection) -> list[str]:
    """
    Get list of all tables in the public schema.

    @type conn: asyncpg.Connection
    @param conn: Database connection

    @rtype: list[str]
    @return: List of table names
    """
    query = """
        SELECT table_name
        FROM information_schema.tables
        WHERE table_schema = 'public'
          AND table_type = 'BASE TABLE'
        ORDER BY table_name
    """
    rows = await conn.fetch(query)
    return [row["table_name"] for row in rows]


async def get_constraints(conn: asyncpg.Connection, table_name: str) -> list[dict[str, Any]]:
    """
    Get constraint information for a table.

    @type conn: asyncpg.Connection
    @param conn: Database connection

    @type table_name: str
    @param table_name: Name of the table

    @rtype: list[dict[str, Any]]
    @return: List of constraint definitions
    """
    query = """
        SELECT
            constraint_name,
            constraint_type,
            table_name
        FROM information_schema.table_constraints
        WHERE table_schema = 'public'
          AND table_name = $1
        ORDER BY constraint_name
    """
    rows = await conn.fetch(query, table_name)
    return [dict(row) for row in rows]


async def get_foreign_keys(conn: asyncpg.Connection, table_name: str) -> list[dict[str, Any]]:
    """
    Get foreign key information for a table.

    @type conn: asyncpg.Connection
    @param conn: Database connection

    @type table_name: str
    @param table_name: Name of the table

    @rtype: list[dict[str, Any]]
    @return: List of foreign key definitions
    """
    query = """
        SELECT
            tc.constraint_name,
            tc.table_name,
            kcu.column_name,
            ccu.table_name AS foreign_table_name,
            ccu.column_name AS foreign_column_name
        FROM information_schema.table_constraints AS tc
        JOIN information_schema.key_column_usage AS kcu
          ON tc.constraint_name = kcu.constraint_name
          AND tc.table_schema = kcu.table_schema
        JOIN information_schema.constraint_column_usage AS ccu
          ON ccu.constraint_name = tc.constraint_name
          AND ccu.table_schema = tc.table_schema
        WHERE tc.constraint_type = 'FOREIGN KEY'
          AND tc.table_schema = 'public'
          AND tc.table_name = $1
        ORDER BY tc.constraint_name
    """
    rows = await conn.fetch(query, table_name)
    return [dict(row) for row in rows]


async def get_table_comments(conn: asyncpg.Connection, table_name: str) -> Optional[str]:
    """
    Get table comment.

    @type conn: asyncpg.Connection
    @param conn: Database connection

    @type table_name: str
    @param table_name: Name of the table

    @rtype: Optional[str]
    @return: Table comment or None
    """
    # Use OID lookup instead of regclass cast to avoid type issues
    query = """
        SELECT obj_description(c.oid, 'pg_class')
        FROM pg_class c
        JOIN pg_namespace n ON c.relnamespace = n.oid
        WHERE n.nspname = 'public'
          AND c.relname = $1
    """
    result = await conn.fetchval(query, table_name)
    return result


async def get_column_comments(conn: asyncpg.Connection, table_name: str) -> dict[str, Optional[str]]:
    """
    Get column comments for a table.

    @type conn: asyncpg.Connection
    @param conn: Database connection

    @type table_name: str
    @param table_name: Name of the table

    @rtype: dict[str, Optional[str]]
    @return: Dictionary mapping column names to comments
    """
    query = """
        SELECT
            a.attname AS column_name,
            col_description(a.attrelid, a.attnum) AS comment
        FROM pg_attribute a
        JOIN pg_class c ON a.attrelid = c.oid
        JOIN pg_namespace n ON c.relnamespace = n.oid
        WHERE n.nspname = 'public'
          AND c.relname = $1
          AND a.attnum > 0
          AND NOT a.attisdropped
    """
    rows = await conn.fetch(query, table_name)
    return {row["column_name"]: row["comment"] for row in rows}


def compare_schemas(
    staging_schema: dict[str, Any], prod_schema: dict[str, Any]
) -> dict[str, Any]:
    """
    Compare two database schemas and identify differences.

    @type staging_schema: dict[str, Any]
    @param staging_schema: Staging database schema

    @type prod_schema: dict[str, Any]
    @param prod_schema: Production database schema

    @rtype: dict[str, Any]
    @return: Differences found between schemas
    """
    differences = {
        "missing_tables": [],
        "extra_tables": [],
        "table_differences": {},
    }

    staging_tables = set(staging_schema.get("tables", {}).keys())
    prod_tables = set(prod_schema.get("tables", {}).keys())

    # Tables in staging but not in prod
    differences["missing_tables"] = list(staging_tables - prod_tables)

    # Tables in prod but not in staging (informational)
    differences["extra_tables"] = list(prod_tables - staging_tables)

    # Compare common tables
    common_tables = staging_tables & prod_tables
    for table_name in common_tables:
        staging_table = staging_schema["tables"][table_name]
        prod_table = prod_schema["tables"][table_name]

        table_diff = {
            "missing_columns": [],
            "extra_columns": [],
            "column_differences": {},
            "missing_indexes": [],
            "extra_indexes": [],
        }

        # Compare columns
        staging_cols = {col["column_name"]: col for col in staging_table["columns"]}
        prod_cols = {col["column_name"]: col for col in prod_table["columns"]}

        staging_col_names = set(staging_cols.keys())
        prod_col_names = set(prod_cols.keys())

        table_diff["missing_columns"] = [
            staging_cols[col] for col in staging_col_names - prod_col_names
        ]
        table_diff["extra_columns"] = [
            prod_cols[col] for col in prod_col_names - staging_col_names
        ]

        # Compare column definitions for common columns
        common_cols = staging_col_names & prod_col_names
        for col_name in common_cols:
            staging_col = staging_cols[col_name]
            prod_col = prod_cols[col_name]

            # Compare data type, nullable, default
            if (
                staging_col["data_type"] != prod_col["data_type"]
                or staging_col["is_nullable"] != prod_col["is_nullable"]
                or staging_col["column_default"] != prod_col["column_default"]
            ):
                table_diff["column_differences"][col_name] = {
                    "staging": staging_col,
                    "prod": prod_col,
                }

        # Compare indexes
        staging_indexes = {idx["indexname"]: idx for idx in staging_table["indexes"]}
        prod_indexes = {idx["indexname"]: idx for idx in prod_table["indexes"]}

        staging_idx_names = set(staging_indexes.keys())
        prod_idx_names = set(prod_indexes.keys())

        table_diff["missing_indexes"] = [
            staging_indexes[idx] for idx in staging_idx_names - prod_idx_names
        ]
        table_diff["extra_indexes"] = [
            prod_indexes[idx] for idx in prod_idx_names - staging_idx_names
        ]

        if any(
            [
                table_diff["missing_columns"],
                table_diff["extra_columns"],
                table_diff["column_differences"],
                table_diff["missing_indexes"],
                table_diff["extra_indexes"],
            ]
        ):
            differences["table_differences"][table_name] = table_diff

    return differences


def generate_migration_sql(differences: dict[str, Any]) -> str:
    """
    Generate SQL migration to harmonize production schema.

    @type differences: dict[str, Any]
    @param differences: Schema differences from compare_schemas

    @rtype: str
    @return: SQL migration script
    """
    sql_lines = [
        "-- Migration: Harmonize Production Schema to Match Staging",
        "-- Generated automatically by harmonize_prod_schema.py",
        "",
    ]

    # Add missing tables (this would require CREATE TABLE statements)
    # For now, we'll focus on columns and indexes
    if differences["missing_tables"]:
        sql_lines.append("-- WARNING: Missing tables detected:")
        for table in differences["missing_tables"]:
            sql_lines.append(f"--   - {table}")
        sql_lines.append(
            "-- These tables need to be created manually or via existing migrations"
        )
        sql_lines.append("")

    # Add missing columns
    for table_name, table_diff in differences["table_differences"].items():
        if table_diff["missing_columns"]:
            sql_lines.append(f"-- Add missing columns to {table_name}")
            for col in table_diff["missing_columns"]:
                col_def = f"ALTER TABLE {table_name} ADD COLUMN IF NOT EXISTS {col['column_name']}"
                col_type = col["data_type"].upper()

                # Handle character varying with length
                if col["character_maximum_length"]:
                    col_type = f"{col_type}({col['character_maximum_length']})"

                # Handle vector type (pgvector) - use vector_dimension if available
                if col["udt_name"] == "vector":
                    if "vector_dimension" in col and col["vector_dimension"]:
                        col_type = f"vector({col['vector_dimension']})"
                    elif col.get("character_maximum_length"):
                        col_type = f"vector({col['character_maximum_length']})"
                    else:
                        # Fallback: try to parse from full_type or use default
                        # Default to 960 for mobilenet embeddings
                        col_type = "vector(960)"

                col_def += f" {col_type}"

                # Handle nullable
                if col["is_nullable"] == "NO":
                    col_def += " NOT NULL"

                # Handle default
                if col["column_default"]:
                    col_def += f" DEFAULT {col['column_default']}"

                sql_lines.append(col_def + ";")

            sql_lines.append("")

        # Modify column differences
        if table_diff["column_differences"]:
            sql_lines.append(f"-- Modify columns in {table_name}")
            for col_name, col_diff in table_diff["column_differences"].items():
                staging_col = col_diff["staging"]
                prod_col = col_diff["prod"]

                # Type changes
                if staging_col["data_type"] != prod_col["data_type"]:
                    sql_lines.append(
                        f"-- WARNING: Type change for {table_name}.{col_name}: "
                        f"{prod_col['data_type']} -> {staging_col['data_type']}"
                    )
                    sql_lines.append(
                        f"-- ALTER TABLE {table_name} ALTER COLUMN {col_name} "
                        f"TYPE {staging_col['data_type'].upper()};"
                    )

                # Nullable changes
                if staging_col["is_nullable"] != prod_col["is_nullable"]:
                    if staging_col["is_nullable"] == "NO":
                        sql_lines.append(
                            f"ALTER TABLE {table_name} ALTER COLUMN {col_name} SET NOT NULL;"
                        )
                    else:
                        sql_lines.append(
                            f"ALTER TABLE {table_name} ALTER COLUMN {col_name} DROP NOT NULL;"
                        )

                # Default changes
                if staging_col["column_default"] != prod_col["column_default"]:
                    if staging_col["column_default"]:
                        sql_lines.append(
                            f"ALTER TABLE {table_name} ALTER COLUMN {col_name} "
                            f"SET DEFAULT {staging_col['column_default']};"
                        )
                    else:
                        sql_lines.append(
                            f"ALTER TABLE {table_name} ALTER COLUMN {col_name} DROP DEFAULT;"
                        )

            sql_lines.append("")

        # Add missing indexes
        if table_diff["missing_indexes"]:
            sql_lines.append(f"-- Add missing indexes to {table_name}")
            for idx in table_diff["missing_indexes"]:
                # Extract CREATE INDEX statement
                idx_def = idx["indexdef"]
                # Add IF NOT EXISTS if not present
                if "IF NOT EXISTS" not in idx_def:
                    idx_def = idx_def.replace("CREATE INDEX", "CREATE INDEX IF NOT EXISTS")
                sql_lines.append(idx_def + ";")
            sql_lines.append("")

    return "\n".join(sql_lines)


async def fetch_schema(conn: asyncpg.Connection) -> dict[str, Any]:
    """
    Fetch complete schema from database.

    @type conn: asyncpg.Connection
    @param conn: Database connection

    @rtype: dict[str, Any]
    @return: Complete database schema
    """
    schema = {"tables": {}}

    tables = await get_tables(conn)
    logger.info(f"Found {len(tables)} tables")

    for table_name in tables:
        logger.debug(f"Fetching schema for table: {table_name}")
        columns = await get_table_schema(conn, table_name)
        indexes = await get_indexes(conn, table_name)
        constraints = await get_constraints(conn, table_name)
        foreign_keys = await get_foreign_keys(conn, table_name)
        table_comment = await get_table_comments(conn, table_name)
        column_comments = await get_column_comments(conn, table_name)

        schema["tables"][table_name] = {
            "columns": columns,
            "indexes": indexes,
            "constraints": constraints,
            "foreign_keys": foreign_keys,
            "table_comment": table_comment,
            "column_comments": column_comments,
        }

    return schema


async def apply_migration(conn: asyncpg.Connection, sql: str) -> None:
    """
    Apply migration SQL to database.

    @type conn: asyncpg.Connection
    @param conn: Database connection

    @type sql: str
    @param sql: SQL migration script
    """
    # Split by semicolon and execute each statement
    statements = [s.strip() for s in sql.split(";") if s.strip() and not s.strip().startswith("--")]

    for statement in statements:
        logger.info(f"Executing: {statement[:100]}...")
        await conn.execute(statement)


async def main() -> None:
    """Main function."""
    parser = argparse.ArgumentParser(
        description="Harmonize production schema to match staging"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Compare schemas without making changes",
    )
    parser.add_argument(
        "--generate-migration",
        action="store_true",
        help="Generate migration SQL file",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Apply migration to production (requires confirmation)",
    )
    parser.add_argument(
        "--output",
        type=str,
        default="migrations/018_harmonize_prod_schema.sql",
        help="Output file for generated migration",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Show detailed schema information",
    )
    parser.add_argument(
        "--dump-schemas",
        action="store_true",
        help="Dump full schemas to JSON files for manual comparison",
    )

    args = parser.parse_args()

    if not any([args.dry_run, args.generate_migration, args.apply]):
        parser.print_help()
        sys.exit(1)

    # Get staging database URL from .env ONLY (don't fall back to Secret Manager)
    logger.info("🔌 Connecting to staging database (from .env ONLY)...")
    staging_url = os.getenv("SUPABASE_DATABASE_URL")
    if not staging_url:
        logger.error("❌ SUPABASE_DATABASE_URL not found in .env")
        logger.error("   Staging database must be configured in .env file")
        sys.exit(1)

    # Detect Supabase and disable statement caching for pgbouncer compatibility
    is_staging_supabase = (
        ".supabase.co" in staging_url or "pooler.supabase.com" in staging_url
    )
    staging_conn = await asyncpg.connect(
        staging_url, statement_cache_size=0 if is_staging_supabase else 256
    )
    
    # Verify staging connection
    staging_db = await staging_conn.fetchval("SELECT current_database()")
    staging_host = await staging_conn.fetchval("SELECT inet_server_addr()")
    logger.info(f"✅ Connected to staging: {staging_db} @ {staging_host}")

    # Get production database URL from Secret Manager ONLY (don't check .env)
    logger.info("🔌 Connecting to production database (from Secret Manager ONLY)...")
    client = secretmanager.SecretManagerServiceClient()
    secret_name = f"projects/{PROJECT_ID}/secrets/SUPABASE_DATABASE_URL/versions/latest"
    try:
        response = client.access_secret_version(request={"name": secret_name})
        prod_url = response.payload.data.decode("UTF-8")
        logger.info("✅ Retrieved production URL from Secret Manager")
    except Exception as e:
        logger.error(f"❌ SUPABASE_DATABASE_URL not found in Secret Manager: {e}")
        await staging_conn.close()
        sys.exit(1)
    
    if not prod_url:
        logger.error("❌ SUPABASE_DATABASE_URL is empty in Secret Manager")
        await staging_conn.close()
        sys.exit(1)

    # Detect Supabase and disable statement caching for pgbouncer compatibility
    is_prod_supabase = ".supabase.co" in prod_url or "pooler.supabase.com" in prod_url
    prod_conn = await asyncpg.connect(
        prod_url, statement_cache_size=0 if is_prod_supabase else 256
    )
    
    # Verify production connection
    prod_db = await prod_conn.fetchval("SELECT current_database()")
    prod_host = await prod_conn.fetchval("SELECT inet_server_addr()")
    logger.info(f"✅ Connected to production: {prod_db} @ {prod_host}")
    
    # Verify they're different
    if staging_url == prod_url:
        logger.warning("⚠️  WARNING: Staging and production URLs are identical!")
        logger.warning("   This might mean they're pointing to the same database.")
        logger.warning("   Staging should use .env, production should use Secret Manager.")
    elif staging_db == prod_db and staging_host == prod_host:
        logger.warning("⚠️  WARNING: Staging and production appear to be the same database!")
        logger.warning(f"   Both connected to: {prod_db} @ {prod_host}")
    else:
        logger.info(f"✅ Verified: Staging and production are different databases")

    try:
        # Fetch schemas
        logger.info("\n📊 Fetching staging schema...")
        staging_schema = await fetch_schema(staging_conn)

        logger.info("📊 Fetching production schema...")
        prod_schema = await fetch_schema(prod_conn)

        # Dump schemas to JSON files if requested
        if args.dump_schemas:
            staging_file = Path("staging_schema.json")
            prod_file = Path("prod_schema.json")

            logger.info(f"\n💾 Dumping staging schema to {staging_file}...")
            staging_file.write_text(json.dumps(staging_schema, indent=2, default=str))

            logger.info(f"💾 Dumping production schema to {prod_file}...")
            prod_file.write_text(json.dumps(prod_schema, indent=2, default=str))

            logger.info("✅ Schema dumps complete - compare files manually if needed")

        # Show verbose table information if requested
        if args.verbose:
            logger.info("\n📋 Staging Schema Summary:")
            for table_name, table_info in staging_schema["tables"].items():
                logger.info(
                    f"  {table_name}: {len(table_info['columns'])} columns, "
                    f"{len(table_info['indexes'])} indexes, "
                    f"{len(table_info['foreign_keys'])} foreign keys"
                )

            logger.info("\n📋 Production Schema Summary:")
            for table_name, table_info in prod_schema["tables"].items():
                logger.info(
                    f"  {table_name}: {len(table_info['columns'])} columns, "
                    f"{len(table_info['indexes'])} indexes, "
                    f"{len(table_info['foreign_keys'])} foreign keys"
                )

        # Compare schemas
        logger.info("\n🔍 Comparing schemas...")
        differences = compare_schemas(staging_schema, prod_schema)

        # Report differences
        logger.info("\n📋 Schema Differences:")
        logger.info(f"  Missing tables in prod: {len(differences['missing_tables'])}")
        logger.info(f"  Extra tables in prod: {len(differences['extra_tables'])}")
        logger.info(
            f"  Tables with differences: {len(differences['table_differences'])}"
        )

        if differences["missing_tables"]:
            logger.info("\n  Missing tables:")
            for table in differences["missing_tables"]:
                logger.info(f"    - {table}")

        if differences["extra_tables"]:
            logger.info("\n  Extra tables in prod (not in staging):")
            for table in differences["extra_tables"]:
                logger.info(f"    - {table}")

        if differences["table_differences"]:
            logger.info("\n  Table differences:")
            for table_name, table_diff in differences["table_differences"].items():
                logger.info(f"\n    {table_name}:")
                if table_diff["missing_columns"]:
                    logger.info(
                        f"      Missing columns: {len(table_diff['missing_columns'])}"
                    )
                    for col in table_diff["missing_columns"]:
                        logger.info(
                            f"        - {col['column_name']} ({col['data_type']})"
                        )
                if table_diff["extra_columns"]:
                    logger.info(
                        f"      Extra columns in prod: {len(table_diff['extra_columns'])}"
                    )
                    for col in table_diff["extra_columns"]:
                        logger.info(
                            f"        - {col['column_name']} ({col['data_type']})"
                        )
                if table_diff["column_differences"]:
                    logger.info(
                        f"      Column differences: {len(table_diff['column_differences'])}"
                    )
                    for col_name, col_diff in table_diff["column_differences"].items():
                        logger.info(f"\n        {col_name}:")
                        logger.info(
                            f"          Staging: {col_diff['staging']['data_type']} "
                            f"(nullable: {col_diff['staging']['is_nullable']}, "
                            f"default: {col_diff['staging']['column_default']})"
                        )
                        logger.info(
                            f"          Prod:    {col_diff['prod']['data_type']} "
                            f"(nullable: {col_diff['prod']['is_nullable']}, "
                            f"default: {col_diff['prod']['column_default']})"
                        )
                if table_diff["missing_indexes"]:
                    logger.info(
                        f"      Missing indexes: {len(table_diff['missing_indexes'])}"
                    )
                    for idx in table_diff["missing_indexes"]:
                        logger.info(f"        - {idx['indexname']}")
                if table_diff["extra_indexes"]:
                    logger.info(
                        f"      Extra indexes in prod: {len(table_diff['extra_indexes'])}"
                    )
                    for idx in table_diff["extra_indexes"]:
                        logger.info(f"        - {idx['indexname']}")
        else:
            logger.info("\n✅ No schema differences found - schemas are identical!")

        # Generate migration SQL
        if args.generate_migration or args.apply:
            logger.info("\n📝 Generating migration SQL...")
            migration_sql = generate_migration_sql(differences)

            if args.generate_migration:
                output_path = Path(args.output)
                output_path.parent.mkdir(parents=True, exist_ok=True)
                output_path.write_text(migration_sql)
                logger.info(f"✅ Migration SQL written to: {output_path}")

            if args.apply:
                logger.warning("\n⚠️  WARNING: This will modify the production database!")
                logger.warning("   Review the migration SQL carefully before proceeding.")
                response = input("\n   Type 'APPLY' to confirm: ")
                if response != "APPLY":
                    logger.info("❌ Migration cancelled")
                    return

                logger.info("\n🚀 Applying migration to production...")
                await apply_migration(prod_conn, migration_sql)
                logger.info("✅ Migration applied successfully")

    except Exception as e:
        logger.error(f"❌ Error: {e}", exc_info=True)
        raise
    finally:
        await staging_conn.close()
        await prod_conn.close()


if __name__ == "__main__":
    asyncio.run(main())

