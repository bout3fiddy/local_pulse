#!/usr/bin/env python3
"""
Setup Local Database for Enrichment

Purpose:
    Creates a local PostgreSQL database with the same schema as GCP,
    allowing local enrichment and testing without affecting production data.

Usage:
    # Create database and run migrations
    python scripts/setup_local_db.py
    
    # Drop and recreate (WARNING: deletes all data)
    python scripts/setup_local_db.py --reset
    
    # Check database status
    python scripts/setup_local_db.py --status

Environment:
    LOCAL_DATABASE_URL: PostgreSQL connection string for local database
    Example: postgresql://user:pass@localhost:5432/localpulse_local
"""

import argparse
import asyncio
import os
import sys
from pathlib import Path
from typing import List

import asyncpg
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

console = Console()


async def check_database_connection(db_url: str) -> bool:
    """
    Test database connection.
    
    @param db_url: Database connection string
    @return: True if connection successful
    """
    try:
        conn = await asyncpg.connect(db_url)
        version = await conn.fetchval('SELECT version()')
        await conn.close()
        console.print(f"[green]✅ Connected to PostgreSQL[/green]")
        console.print(f"[dim]{version.split('(')[0]}[/dim]")
        return True
    except Exception as e:
        console.print(f"[red]❌ Connection failed: {e}[/red]")
        return False


async def run_migrations(db_url: str, migrations_dir: str = "migrations") -> List[str]:
    """
    Run database migrations.
    
    @param db_url: Database connection string
    @param migrations_dir: Directory containing migration files
    @return: List of applied migrations
    """
    migrations_path = Path(migrations_dir)
    
    if not migrations_path.exists():
        console.print(f"[red]❌ Migrations directory not found: {migrations_dir}[/red]")
        return []
    
    # Get migration files in order
    migration_files = sorted([
        f for f in migrations_path.glob("*.sql")
        if not f.name.startswith('.')
    ])
    
    if not migration_files:
        console.print(f"[yellow]⚠️  No migration files found in {migrations_dir}[/yellow]")
        return []
    
    console.print(f"\n[bold]Found {len(migration_files)} migration file(s)[/bold]")
    
    conn = await asyncpg.connect(db_url)
    applied = []
    
    try:
        # Create migrations tracking table
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS schema_migrations (
                migration VARCHAR(255) PRIMARY KEY,
                applied_at TIMESTAMP DEFAULT NOW()
            )
        """)
        
        # Check which migrations are already applied
        existing_migrations = await conn.fetch(
            "SELECT migration FROM schema_migrations"
        )
        existing = {row['migration'] for row in existing_migrations}
        
        # Apply each migration
        for migration_file in migration_files:
            migration_name = migration_file.name
            
            if migration_name in existing:
                console.print(f"[dim]⏭️  Skipping {migration_name} (already applied)[/dim]")
                continue
            
            console.print(f"[cyan]▶️  Applying {migration_name}...[/cyan]")
            
            try:
                # Read migration file
                sql = migration_file.read_text()
                
                # Execute migration
                async with conn.transaction():
                    await conn.execute(sql)
                    await conn.execute(
                        "INSERT INTO schema_migrations (migration) VALUES ($1)",
                        migration_name
                    )
                
                console.print(f"[green]✅ Applied {migration_name}[/green]")
                applied.append(migration_name)
                
            except Exception as e:
                console.print(f"[red]❌ Failed to apply {migration_name}: {e}[/red]")
                raise
        
        if not applied:
            console.print("[green]✅ All migrations already applied[/green]")
        else:
            console.print(f"\n[bold green]✅ Applied {len(applied)} migration(s)[/bold green]")
        
        return applied
        
    finally:
        await conn.close()


async def drop_database(db_url: str):
    """
    Drop all tables from database.
    
    @param db_url: Database connection string
    """
    console.print("[yellow]⚠️  Dropping all tables...[/yellow]")
    
    conn = await asyncpg.connect(db_url)
    
    try:
        # Drop tables in correct order (respecting foreign keys)
        await conn.execute("DROP TABLE IF EXISTS events CASCADE")
        await conn.execute("DROP TABLE IF EXISTS entities CASCADE")
        await conn.execute("DROP TABLE IF EXISTS posters CASCADE")
        await conn.execute("DROP TABLE IF EXISTS enrichment_cache CASCADE")
        await conn.execute("DROP TABLE IF EXISTS schema_migrations CASCADE")
        
        console.print("[green]✅ All tables dropped[/green]")
        
    finally:
        await conn.close()


async def show_database_status(db_url: str):
    """
    Show database status and table statistics.
    
    @param db_url: Database connection string
    """
    conn = await asyncpg.connect(db_url)
    
    try:
        # Get table statistics
        tables_info = await conn.fetch("""
            SELECT 
                table_name,
                (SELECT COUNT(*) FROM information_schema.columns 
                 WHERE table_name = t.table_name) as column_count
            FROM information_schema.tables t
            WHERE table_schema = 'public'
            AND table_type = 'BASE TABLE'
            ORDER BY table_name
        """)
        
        if not tables_info:
            console.print("[yellow]⚠️  No tables found in database[/yellow]")
            return
        
        # Create status table
        status_table = Table(title="📊 Database Status")
        status_table.add_column("Table", style="cyan")
        status_table.add_column("Rows", justify="right", style="green")
        status_table.add_column("Columns", justify="right", style="yellow")
        
        for table_info in tables_info:
            table_name = table_info['table_name']
            
            # Get row count
            row_count = await conn.fetchval(
                f"SELECT COUNT(*) FROM {table_name}"
            )
            
            status_table.add_row(
                table_name,
                str(row_count),
                str(table_info['column_count'])
            )
        
        console.print()
        console.print(status_table)
        
        # Show applied migrations
        migrations = await conn.fetch("""
            SELECT migration, applied_at 
            FROM schema_migrations 
            ORDER BY applied_at
        """)
        
        if migrations:
            console.print(f"\n[bold]Applied Migrations:[/bold]")
            for m in migrations:
                console.print(f"  [dim]•[/dim] {m['migration']} [dim]({m['applied_at']})[/dim]")
        
    finally:
        await conn.close()


async def main():
    """Main CLI entry point."""
    parser = argparse.ArgumentParser(
        description="Setup local database for poster enrichment"
    )
    
    parser.add_argument("--reset", action="store_true",
                       help="Drop all tables and recreate (WARNING: deletes all data)")
    parser.add_argument("--status", action="store_true",
                       help="Show database status")
    parser.add_argument("--db-url", 
                       help="Database URL (defaults to LOCAL_DATABASE_URL env var)")
    
    args = parser.parse_args()
    
    # Get database URL
    db_url = args.db_url or os.getenv('LOCAL_DATABASE_URL') or os.getenv('DATABASE_URL')
    
    if not db_url:
        console.print(Panel(
            "[red]❌ Error:[/red] Database URL not set\n\n"
            "Set it in your environment:\n"
            "[cyan]export LOCAL_DATABASE_URL='postgresql://user:pass@localhost:5432/localpulse_local'[/cyan]\n\n"
            "Or use --db-url flag",
            title="Missing Database URL"
        ))
        sys.exit(1)
    
    console.print(Panel(
        f"[bold cyan]Local Database Setup[/bold cyan]\n\n"
        f"Database: [yellow]{db_url.split('@')[1] if '@' in db_url else 'localhost'}[/yellow]",
        title="🔧 Setup"
    ))
    
    try:
        # Test connection
        console.print("\n[bold]Testing connection...[/bold]")
        if not await check_database_connection(db_url):
            sys.exit(1)
        
        # Show status if requested
        if args.status:
            await show_database_status(db_url)
            return
        
        # Reset database if requested
        if args.reset:
            confirm = console.input(
                "\n[bold red]⚠️  WARNING:[/bold red] This will delete ALL data. Continue? (yes/no): "
            )
            if confirm.lower() != 'yes':
                console.print("[yellow]Cancelled[/yellow]")
                return
            
            await drop_database(db_url)
        
        # Run migrations
        console.print("\n[bold]Running migrations...[/bold]")
        applied = await run_migrations(db_url)
        
        # Show final status
        console.print()
        await show_database_status(db_url)
        
        console.print("\n" + Panel(
            "[green]✅ Local database is ready![/green]\n\n"
            "You can now run:\n"
            "[cyan]python scripts/enrich_from_gcs.py[/cyan]",
            title="🎉 Success"
        ))
        
    except Exception as e:
        console.print(f"\n[red]❌ Error: {e}[/red]")
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())

