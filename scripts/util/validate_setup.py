#!/usr/bin/env python3
"""
Validate Local Enrichment Pipeline Setup

Purpose:
    Checks that all dependencies, credentials, and services are properly
    configured before running the enrichment pipeline.

Usage:
    python scripts/validate_setup.py
"""

import os
import sys
from pathlib import Path

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

console = Console()


def check_environment_variable(name: str, required: bool = True) -> tuple[bool, str]:
    """
    Check if environment variable is set.
    
    @param name: Variable name
    @param required: Whether variable is required
    @return: (success, message)
    """
    value = os.getenv(name)
    if value:
        masked_value = value[:10] + "..." if len(value) > 10 else value
        return True, f"[green]✅[/green] {masked_value}"
    else:
        if required:
            return False, "[red]❌ Not set (required)[/red]"
        else:
            return True, "[yellow]⚠️  Not set (optional)[/yellow]"


def check_file_exists(path: str) -> tuple[bool, str]:
    """
    Check if file exists.
    
    @param path: File path
    @return: (success, message)
    """
    if os.path.exists(path):
        return True, f"[green]✅[/green] Found"
    else:
        return False, f"[red]❌ Not found[/red]"


async def check_database_connection(db_url: str) -> tuple[bool, str]:
    """
    Check database connection.
    
    @param db_url: Database URL
    @return: (success, message)
    """
    try:
        import asyncpg
        conn = await asyncpg.connect(db_url)
        version = await conn.fetchval('SELECT version()')
        await conn.close()
        pg_version = version.split()[1]
        return True, f"[green]✅ Connected[/green] [dim](PostgreSQL {pg_version})[/dim]"
    except ImportError:
        return False, "[red]❌ asyncpg not installed[/red]"
    except Exception as e:
        return False, f"[red]❌ Connection failed: {str(e)[:50]}[/red]"


async def check_gcs_access(bucket_name: str = "localpulse-posters") -> tuple[bool, str]:
    """
    Check GCS access.
    
    @param bucket_name: Bucket name
    @return: (success, message)
    """
    try:
        from google.cloud import storage
        client = storage.Client()
        bucket = client.bucket(bucket_name)
        
        # Try to list objects
        blobs = list(bucket.list_blobs(max_results=1))
        return True, f"[green]✅ Access granted[/green] [dim]({bucket_name})[/dim]"
    except ImportError:
        return False, "[red]❌ google-cloud-storage not installed[/red]"
    except Exception as e:
        return False, f"[red]❌ Access failed: {str(e)[:50]}[/red]"


def check_python_package(package_name: str) -> tuple[bool, str]:
    """
    Check if Python package is installed.
    
    @param package_name: Package name
    @return: (success, message)
    """
    try:
        __import__(package_name)
        return True, "[green]✅ Installed[/green]"
    except ImportError:
        return False, "[red]❌ Not installed[/red]"


async def main():
    """Main validation entry point."""
    console.print(Panel(
        "[bold cyan]Local Enrichment Pipeline - Setup Validation[/bold cyan]\n\n"
        "This script checks that all dependencies and credentials are properly configured.",
        title="🔍 Validation"
    ))
    
    all_checks_passed = True
    
    # Check Python packages
    console.print("\n[bold]1. Python Dependencies[/bold]")
    packages_table = Table()
    packages_table.add_column("Package", style="cyan")
    packages_table.add_column("Status")
    
    packages = [
        "asyncpg",
        "google.cloud.storage",
        "rich",
        "PIL",
        "numpy"
    ]
    
    for package in packages:
        success, message = check_python_package(package.replace(".", "_"))
        packages_table.add_row(package, message)
        if not success:
            all_checks_passed = False
    
    console.print(packages_table)
    
    # Check environment variables
    console.print("\n[bold]2. Environment Variables[/bold]")
    env_table = Table()
    env_table.add_column("Variable", style="cyan")
    env_table.add_column("Status")
    
    env_vars = [
        ("DATABASE_URL", True),
        ("GOOGLE_APPLICATION_CREDENTIALS", True),
        ("OPENROUTER_API_KEY", True),
        ("MOONDREAM_API_KEY", True),
        ("GOOGLE_PLACES_API_KEY", True),
        ("SPOTIFY_CLIENT_ID", True),
        ("SPOTIFY_CLIENT_SECRET", True),
        ("GOOGLE_KG_API_KEY", False),
        ("GOOGLE_CSE_ID", False),
        ("GOOGLE_CSE_API_KEY", False),
        ("MULTIMODAL_MODEL", False)
    ]
    
    for var_name, required in env_vars:
        success, message = check_environment_variable(var_name, required)
        env_table.add_row(var_name, message)
        if not success:
            all_checks_passed = False
    
    console.print(env_table)
    
    # Check files
    console.print("\n[bold]3. Required Files[/bold]")
    files_table = Table()
    files_table.add_column("File", style="cyan")
    files_table.add_column("Status")
    
    gcp_creds_path = os.getenv('GOOGLE_APPLICATION_CREDENTIALS', 'secrets/localpulse-469114-506965ea42a6.json')
    
    files = [
        gcp_creds_path,
        "apps/de_onderbuik/scrapers/extract.py",
        "migrations/001_initial_schema.sql"
    ]
    
    for file_path in files:
        success, message = check_file_exists(file_path)
        files_table.add_row(file_path, message)
        if not success:
            all_checks_passed = False
    
    console.print(files_table)
    
    # Check database connection
    console.print("\n[bold]4. Database Connection[/bold]")
    db_url = os.getenv('DATABASE_URL')
    
    if db_url:
        success, message = await check_database_connection(db_url)
        console.print(f"Database: {message}")
        if not success:
            all_checks_passed = False
    else:
        console.print("[red]❌ DATABASE_URL not set[/red]")
        all_checks_passed = False
    
    # Check GCS access
    console.print("\n[bold]5. Google Cloud Storage Access[/bold]")
    
    if os.getenv('GOOGLE_APPLICATION_CREDENTIALS'):
        success, message = await check_gcs_access()
        console.print(f"GCS Bucket: {message}")
        if not success:
            all_checks_passed = False
    else:
        console.print("[red]❌ GOOGLE_APPLICATION_CREDENTIALS not set[/red]")
        all_checks_passed = False
    
    # Final summary
    console.print("\n" + "="*60)
    
    if all_checks_passed:
        console.print(Panel(
            "[bold green]✅ All checks passed![/bold green]\n\n"
            "You're ready to run the enrichment pipeline:\n"
            "[cyan]python scripts/enrich_from_gcs.py[/cyan]",
            title="🎉 Ready"
        ))
        return 0
    else:
        console.print(Panel(
            "[bold red]❌ Some checks failed[/bold red]\n\n"
            "Please fix the issues above before running the pipeline.\n\n"
            "See [cyan]scripts/QUICKSTART.md[/cyan] for setup instructions.",
            title="⚠️  Setup Incomplete"
        ))
        return 1


if __name__ == "__main__":
    import asyncio
    exit_code = asyncio.run(main())
    sys.exit(exit_code)

