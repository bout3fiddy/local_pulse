#!/usr/bin/env python3
"""
Local Enrichment Pipeline from GCS Posters

Purpose:
    Downloads segmented posters from GCP Cloud Storage bucket and enriches them
    locally using the full extraction pipeline. Stores results in local database
    with the same format as the old pipeline (outputs/IMG_8257_20250926_193938_analysis.json).

Usage:
    # Process all pending posters from GCS
    python scripts/enrich_from_gcs.py

    # Process specific poster
    python scripts/enrich_from_gcs.py --poster-id <uuid>
    
    # Process specific GCS file
    python scripts/enrich_from_gcs.py --gcs-path "gs://localpulse-posters/posters/accepted/xyz.jpg"
    
    # Export enriched JSON to file
    python scripts/enrich_from_gcs.py --poster-id <uuid> --export

Environment:
    DATABASE_URL: Local PostgreSQL connection string
    GOOGLE_APPLICATION_CREDENTIALS: Path to GCS service account key
    
Architecture:
    GCS Bucket (Cloud) → Download → Local Extraction Pipeline → Local Database
"""

import argparse
import asyncio
import json
import logging
import os
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from typing import List, Optional

import asyncpg
from google.cloud import storage
from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.table import Table

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from apps.de_onderbuik.core.database import get_database_pool, close_database_pool
from apps.de_onderbuik.core.deduplication import DatabaseReconstructor
from apps.de_onderbuik.scrapers.extract import Extractor

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

console = Console()


class GCSDownloader:
    """
    Downloads posters from GCS bucket for local processing.
    """
    
    def __init__(self, bucket_name: str = "localpulse-posters"):
        """
        Initialize GCS downloader.
        
        @param bucket_name: Name of the GCS bucket
        """
        self.bucket_name = bucket_name
        self.client = None
        self.bucket = None
        
    def initialize(self):
        """Initialize GCS client and bucket."""
        try:
            self.client = storage.Client()
            self.bucket = self.client.bucket(self.bucket_name)
            logger.info(f"✅ Connected to GCS bucket: {self.bucket_name}")
        except Exception as e:
            logger.error(f"❌ Failed to connect to GCS: {e}")
            raise
    
    def download_poster(self, gcs_path: str, local_path: str) -> str:
        """
        Download a poster from GCS to local filesystem.
        
        @param gcs_path: Full GCS path (gs://bucket/path/file.jpg)
        @param local_path: Local file path to save to
        @return: Local file path
        """
        # Parse GCS path
        if gcs_path.startswith('gs://'):
            # Remove gs://bucket/ prefix
            blob_path = gcs_path.replace(f'gs://{self.bucket_name}/', '')
        else:
            blob_path = gcs_path
        
        try:
            blob = self.bucket.blob(blob_path)
            blob.download_to_filename(local_path)
            logger.info(f"📥 Downloaded: {gcs_path} → {local_path}")
            return local_path
        except Exception as e:
            logger.error(f"❌ Failed to download {gcs_path}: {e}")
            raise


async def fetch_pending_posters(db_url: str) -> List[dict]:
    """
    Fetch posters from GCP database that are pending enrichment.
    
    @param db_url: GCP database connection string
    @return: List of poster records
    """
    conn = await asyncpg.connect(db_url)
    
    try:
        posters = await conn.fetch("""
            SELECT poster_id, file_path, processing_date, status
            FROM posters
            WHERE status = 'pending_enrichment'
            ORDER BY processing_date DESC
        """)
        
        return [dict(p) for p in posters]
    finally:
        await conn.close()


async def fetch_poster_by_id(db_url: str, poster_id: str) -> Optional[dict]:
    """
    Fetch specific poster by ID from GCP database.
    
    @param db_url: GCP database connection string
    @param poster_id: Poster UUID
    @return: Poster record or None
    """
    conn = await asyncpg.connect(db_url)
    
    try:
        poster = await conn.fetchrow("""
            SELECT poster_id, file_path, processing_date, status
            FROM posters
            WHERE poster_id = $1
        """, poster_id)
        
        return dict(poster) if poster else None
    finally:
        await conn.close()


async def enrich_poster_locally(
    image_path: str,
    extractor: Extractor,
    force_update: bool = False
) -> str:
    """
    Run full extraction and enrichment pipeline on a poster.
    
    @param image_path: Path to local poster image
    @param extractor: Extractor instance
    @param force_update: Force re-enrichment even if exists
    @return: Poster ID (UUID)
    """
    logger.info(f"🎨 Starting local enrichment for: {image_path}")
    
    try:
        # Run full extraction pipeline
        # This returns JSON string from database
        json_output = await extractor.extract_and_enrich(
            image_source=image_path,
            max_entities=20,
            display_progress=True,
            force_enrichment=force_update
        )
        
        # Parse JSON to get poster_id
        result = json.loads(json_output)
        
        # The JSON should contain metadata with poster info
        logger.info(f"✅ Local enrichment completed")
        
        return json_output
        
    except Exception as e:
        logger.error(f"❌ Enrichment failed: {e}")
        raise


async def export_enriched_json(poster_id: str, output_dir: str = "outputs"):
    """
    Export enriched poster data to JSON file.
    
    @param poster_id: Poster UUID
    @param output_dir: Directory to save JSON files
    """
    db_pool = await get_database_pool()
    reconstructor = DatabaseReconstructor(db_pool)
    
    try:
        json_output = await reconstructor.reconstruct_poster_json(poster_id)
        result = json.loads(json_output)
        
        # Generate filename
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"{poster_id[:8]}_{timestamp}_analysis.json"
        filepath = Path(output_dir) / filename
        
        # Ensure output directory exists
        filepath.parent.mkdir(parents=True, exist_ok=True)
        
        # Write JSON
        with open(filepath, 'w') as f:
            f.write(json_output)
        
        logger.info(f"📄 Exported JSON: {filepath}")
        
        # Print summary
        console.print(Panel(
            f"[green]✅ Exported enriched data[/green]\n\n"
            f"[cyan]Poster ID:[/cyan] {poster_id}\n"
            f"[cyan]Entities:[/cyan] {len(result.get('entities', []))}\n"
            f"[cyan]Events:[/cyan] {len(result.get('events', []))}\n"
            f"[cyan]Output:[/cyan] {filepath}",
            title="📦 Export Complete"
        ))
        
        return filepath
        
    except Exception as e:
        logger.error(f"❌ Export failed: {e}")
        raise


async def main():
    """Main CLI entry point."""
    parser = argparse.ArgumentParser(
        description="Enrich GCS posters locally with full extraction pipeline"
    )
    
    # Input options
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--poster-id", help="Specific poster ID to enrich")
    group.add_argument("--gcs-path", help="Specific GCS path (gs://...)")
    group.add_argument("--all-pending", action="store_true", 
                      help="Process all pending posters (default)")
    
    # Database options
    parser.add_argument("--gcp-db", 
                       default="postgresql://postgres:LocalPulse_2025_Secure@104.155.57.169:5432/de-onderbuik-db",
                       help="GCP database URL")
    parser.add_argument("--local-db", 
                       help="Local database URL (defaults to DATABASE_URL env var)")
    
    # Processing options
    parser.add_argument("--force", action="store_true",
                       help="Force re-enrichment even if already enriched")
    parser.add_argument("--export", action="store_true",
                       help="Export enriched JSON to outputs/ folder")
    parser.add_argument("--max-posters", type=int, default=10,
                       help="Maximum number of posters to process (default: 10)")
    
    args = parser.parse_args()
    
    # Validate environment
    if not os.getenv('GOOGLE_APPLICATION_CREDENTIALS'):
        console.print(Panel(
            "[red]❌ Error:[/red] GOOGLE_APPLICATION_CREDENTIALS not set\n\n"
            "Set it to your GCS service account key:\n"
            "[cyan]export GOOGLE_APPLICATION_CREDENTIALS='path/to/key.json'[/cyan]",
            title="Missing Credentials"
        ))
        sys.exit(1)
    
    # Set local database URL
    local_db = args.local_db or os.getenv('DATABASE_URL')
    if not local_db:
        console.print(Panel(
            "[red]❌ Error:[/red] Local DATABASE_URL not set\n\n"
            "Set it in your environment:\n"
            "[cyan]export DATABASE_URL='postgresql://user:pass@localhost:5432/dbname'[/cyan]",
            title="Missing Database URL"
        ))
        sys.exit(1)
    
    # Override DATABASE_URL to use local database
    os.environ['DATABASE_URL'] = local_db
    
    try:
        # Initialize GCS downloader
        downloader = GCSDownloader()
        downloader.initialize()
        
        # Initialize extractor
        console.print("🔧 Initializing local extraction pipeline...")
        extractor = Extractor(
            vision_model=os.getenv('MULTIMODAL_MODEL', 'google/gemini-2.5-pro')
        )
        
        # Determine what to process
        posters_to_process = []
        
        if args.poster_id:
            # Fetch specific poster
            poster = await fetch_poster_by_id(args.gcp_db, args.poster_id)
            if poster:
                posters_to_process = [poster]
            else:
                console.print(f"[red]❌ Poster not found: {args.poster_id}[/red]")
                sys.exit(1)
                
        elif args.gcs_path:
            # Process specific GCS file (create minimal poster dict)
            posters_to_process = [{
                'poster_id': 'manual',
                'file_path': args.gcs_path,
                'status': 'manual'
            }]
            
        else:
            # Fetch all pending posters
            console.print(f"🔍 Fetching pending posters from GCP database...")
            posters = await fetch_pending_posters(args.gcp_db)
            posters_to_process = posters[:args.max_posters]
            
            if not posters_to_process:
                console.print("[yellow]⚠️  No pending posters found[/yellow]")
                sys.exit(0)
        
        # Display summary
        table = Table(title="📋 Posters to Process")
        table.add_column("Poster ID", style="cyan")
        table.add_column("GCS Path", style="green")
        table.add_column("Status", style="yellow")
        
        for poster in posters_to_process:
            table.add_row(
                poster['poster_id'][:8] + "..." if len(poster['poster_id']) > 8 else poster['poster_id'],
                poster['file_path'],
                poster.get('status', 'manual')
            )
        
        console.print(table)
        console.print(f"\n[bold]Processing {len(posters_to_process)} poster(s)...[/bold]\n")
        
        # Process each poster
        results = []
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            console=console
        ) as progress:
            
            for i, poster in enumerate(posters_to_process, 1):
                task = progress.add_task(
                    f"[cyan]Processing {i}/{len(posters_to_process)}...",
                    total=None
                )
                
                try:
                    # Download to temp file
                    with tempfile.NamedTemporaryFile(suffix='.jpg', delete=False) as tmp:
                        local_path = tmp.name
                    
                    downloader.download_poster(poster['file_path'], local_path)
                    
                    # Enrich locally
                    json_output = await enrich_poster_locally(
                        local_path,
                        extractor,
                        force_update=args.force
                    )
                    
                    result_data = json.loads(json_output)
                    results.append({
                        'poster_id': poster['poster_id'],
                        'success': True,
                        'entities': len(result_data.get('entities', [])),
                        'events': len(result_data.get('events', []))
                    })
                    
                    # Export if requested
                    if args.export:
                        # Get poster_id from result if available
                        # The JSON reconstruction should include metadata
                        await export_enriched_json(poster['poster_id'])
                    
                    # Cleanup temp file
                    os.unlink(local_path)
                    
                    progress.update(task, description=f"[green]✅ Completed {i}/{len(posters_to_process)}")
                    
                except Exception as e:
                    logger.error(f"❌ Failed to process {poster['poster_id']}: {e}")
                    results.append({
                        'poster_id': poster['poster_id'],
                        'success': False,
                        'error': str(e)
                    })
                    progress.update(task, description=f"[red]❌ Failed {i}/{len(posters_to_process)}")
        
        # Display final summary
        success_count = sum(1 for r in results if r['success'])
        failed_count = len(results) - success_count
        
        summary_table = Table(title="📊 Processing Summary")
        summary_table.add_column("Poster ID", style="cyan")
        summary_table.add_column("Status", style="green")
        summary_table.add_column("Entities", justify="right")
        summary_table.add_column("Events", justify="right")
        
        for result in results:
            status = "✅ Success" if result['success'] else f"❌ {result.get('error', 'Failed')}"
            entities = str(result.get('entities', '-'))
            events = str(result.get('events', '-'))
            
            summary_table.add_row(
                result['poster_id'][:8] + "...",
                status,
                entities,
                events
            )
        
        console.print("\n")
        console.print(summary_table)
        console.print(f"\n[bold green]✅ Success:[/bold green] {success_count}")
        console.print(f"[bold red]❌ Failed:[/bold red] {failed_count}")
        
    except KeyboardInterrupt:
        console.print("\n[yellow]⚠️  Interrupted by user[/yellow]")
        sys.exit(1)
    except Exception as e:
        console.print(f"\n[red]❌ Error: {e}[/red]")
        logger.exception("Fatal error:")
        sys.exit(1)
    finally:
        # Cleanup
        await close_database_pool()


if __name__ == "__main__":
    asyncio.run(main())

