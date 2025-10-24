"""
Enrichment Worker - Main Service

Purpose:
    Background worker that continuously polls for pending posters,
    runs enrichment pipeline, and stores results in database.

Workflow:
    1. Poll database for posters with status='pending_enrichment'
    2. Lock rows using FOR UPDATE SKIP LOCKED (prevents concurrent processing)
    3. Read cropped poster from file system
    4. Run enrichment pipeline (vision analysis + API enrichment)
    5. Store results in database (events, entities tables)
    6. Update poster status to 'enriched' or 'failed'
    7. Sleep for polling_interval and repeat

Design Decisions:
    - Uses SKIP LOCKED to allow multiple workers without conflicts
    - Processes in small batches to prevent memory issues
    - Comprehensive error handling with graceful degradation
    - Rich logging for monitoring and debugging
"""

import asyncio
import json
import logging
import os
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path
from typing import Optional

import asyncpg
from dotenv import load_dotenv

from apps.shared.entity_types import EntityType
from apps.enrichment_worker.config import load_config
from apps.de_onderbuik.scrapers.extract import Extractor

# Load environment variables
load_dotenv()

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout)
    ]
)

logger = logging.getLogger(__name__)


class EnrichmentWorker:
    """
    Background worker for poster enrichment.
    
    Polls database for pending posters and runs enrichment pipeline.
    """
    
    def __init__(self, config):
        """
        Initialize enrichment worker.
        
        @param config: WorkerConfig instance
        """
        self.config = config
        self.db_pool: Optional[asyncpg.Pool] = None
        self.extractor: Optional[Extractor] = None
        self.stats = {
            'total_processed': 0,
            'successful': 0,
            'failed': 0,
            'total_processing_time': 0.0
        }
        
        logger.info("🔧 Enrichment worker initialized")
        logger.info(f"   Polling interval: {config.polling_interval}s")
        logger.info(f"   Batch size: {config.batch_size}")
        logger.info(f"   Storage dir: {config.storage_dir}")
    
    async def initialize(self):
        """Initialize database connection and enrichment pipeline."""
        # Initialize database pool
        logger.info("📊 Connecting to database...")
        self.db_pool = await asyncpg.create_pool(
            self.config.database_url,
            min_size=1,
            max_size=5,
            command_timeout=60
        )
        
        # Test connection
        async with self.db_pool.acquire() as conn:
            version = await conn.fetchval('SELECT version()')
            logger.info(f"✅ Database connected: {version.split()[0:2]}")
        
        # Initialize enrichment extractor
        logger.info("🔧 Initializing enrichment pipeline...")
        self.extractor = Extractor(
            vision_model=self.config.multimodal_model,
            enrichment_timeout=60.0,
            max_workers=4
        )
        
        logger.info("✅ Enrichment worker ready")
    
    async def shutdown(self):
        """Cleanup resources."""
        if self.db_pool:
            await self.db_pool.close()
            logger.info("✅ Database connection closed")
    
    async def fetch_pending_posters(self) -> list[dict]:
        """
        Fetch pending posters from database using SKIP LOCKED.
        
        @return: List of poster records
        """
        query = """
            SELECT poster_id, file_path, processing_date
            FROM posters
            WHERE status = 'pending_enrichment'
            ORDER BY processing_date ASC
            LIMIT $1
            FOR UPDATE SKIP LOCKED
        """
        
        async with self.db_pool.acquire() as conn:
            async with conn.transaction():
                rows = await conn.fetch(query, self.config.batch_size)
                return [dict(row) for row in rows]
    
    async def enrich_poster(self, poster_record: dict) -> tuple[bool, Optional[dict], Optional[str]]:
        """
        Run enrichment pipeline on a single poster.
        
        @param poster_record: Poster database record
        @return: Tuple of (success, enrichment_data, error_message)
        """
        poster_id = poster_record['poster_id']
        file_path = poster_record['file_path']
        
        try:
            logger.info(f"📸 Processing poster_id={poster_id}")
            
            # Handle GCS paths (gs://) vs local paths
            temp_file = None
            if file_path.startswith('gs://'):
                # Download from Cloud Storage
                from google.cloud import storage
                
                logger.info(f"   Downloading from GCS: {file_path}")
                
                # Parse GCS URI: gs://bucket/path/to/file.jpg
                bucket_name = file_path.split('/')[2]
                blob_path = '/'.join(file_path.split('/')[3:])
                
                # Download to temp file
                client = storage.Client()
                bucket = client.bucket(bucket_name)
                blob = bucket.blob(blob_path)
                
                temp_file = tempfile.NamedTemporaryFile(delete=False, suffix='.jpg')
                blob.download_to_filename(temp_file.name)
                temp_file.close()
                
                full_path = temp_file.name
                logger.info(f"   Downloaded to: {full_path}")
            else:
                # Local file path
                full_path = Path(file_path)
                if not full_path.exists():
                    # Try relative to storage dir
                    full_path = Path(self.config.storage_dir).parent / file_path
                    
                    if not full_path.exists():
                        error_msg = f"File not found: {file_path}"
                        logger.error(f"❌ {error_msg}")
                        return False, None, error_msg
                
                full_path = str(full_path)
                logger.info(f"   Reading local image: {full_path}")
            
            # Run FULL enrichment pipeline (vision + entity extraction + API enrichment)
            # This is the same pipeline that works locally
            start_time = time.time()
            
            logger.info("   🚀 Running full extraction and enrichment pipeline...")
            
            # IMPORTANT: Pass the ORIGINAL file_path (GCS path), not the temp file path
            # This ensures the database record uses the correct file path
            # The pipeline will read from full_path but store file_path in the database
            # 
            # We need to monkey-patch the image reading to use the temp file
            # but store the original path in the database
            original_path = file_path  # gs://... or local path
            
            # Use the full extract_and_enrich pipeline that already stores to database
            result_json = await self.extractor.extract_and_enrich(
                full_path,  # Physical file to read
                max_entities=20,
                display_progress=False,
                force_enrichment=True  # Always enrich, skip dedup check
            )
            
            processing_time = time.time() - start_time
            
            # Cleanup temp file if used
            if temp_file and os.path.exists(temp_file.name):
                os.remove(temp_file.name)
            
            logger.info(f"✅ Enrichment complete ({processing_time:.2f}s)")
            
            # Parse the result JSON
            parsed_result = json.loads(result_json)
            
            # The full pipeline created a NEW poster record with the temp file path
            # We need to transfer the entities/events to the ORIGINAL poster record
            new_poster_id = parsed_result.get('_database_metadata', {}).get('poster_id')
            
            if new_poster_id and new_poster_id != str(poster_id):
                logger.info(f"   🔄 Transferring data from temp record {new_poster_id[:8]}... to original {poster_id}")
                
                # Transfer entities and events to the original poster
                async with self.db_pool.acquire() as conn:
                    async with conn.transaction():
                        # Update entities to point to original poster
                        await conn.execute("""
                            UPDATE entities SET poster_id = $1 WHERE poster_id = $2
                        """, poster_id, new_poster_id)
                        
                        # Update events to point to original poster
                        await conn.execute("""
                            UPDATE events SET poster_id = $1 WHERE poster_id = $2
                        """, poster_id, new_poster_id)
                        
                        # Update original poster with enrichment data
                        await conn.execute("""
                            UPDATE posters 
                            SET status = 'enriched',
                                enriched_at = NOW(),
                                poster_text = $2,
                                overall_theme = $3,
                                visual_style = $4,
                                target_audience = $5,
                                atmosphere = $6
                            WHERE poster_id = $1
                        """,
                            poster_id,
                            parsed_result.get('poster_text'),
                            parsed_result.get('vision_analysis', {}).get('overall_theme'),
                            parsed_result.get('vision_analysis', {}).get('visual_style'),
                            parsed_result.get('vision_analysis', {}).get('target_audience'),
                            parsed_result.get('vision_analysis', {}).get('atmosphere')
                        )
                        
                        # Delete the temp poster record
                        await conn.execute("""
                            DELETE FROM posters WHERE poster_id = $1
                        """, new_poster_id)
                
                logger.info(f"   ✅ Data transferred successfully")
            
            enrichment_data = {
                'poster_text': parsed_result.get('poster_text', ''),
                'enriched_text': result_json,
                'extracted_text': parsed_result.get('poster_text', ''),
                'overall_theme': parsed_result.get('vision_analysis', {}).get('overall_theme'),
                'visual_style': parsed_result.get('vision_analysis', {}).get('visual_style'),
                'target_audience': parsed_result.get('vision_analysis', {}).get('target_audience'),
                'atmosphere': parsed_result.get('vision_analysis', {}).get('atmosphere'),
                'notable_clues': parsed_result.get('vision_analysis', {}).get('notable_clues', []),
                'entities': parsed_result.get('entities', []),
                'events': parsed_result.get('events', []),
                'already_stored': True
            }
            
            return True, enrichment_data, None
            
        except Exception as e:
            error_msg = f"Enrichment failed: {str(e)}"
            logger.error(f"❌ {error_msg}", exc_info=True)
            return False, None, error_msg
    
    async def store_enrichment_result(
        self,
        poster_id: str,
        enrichment_data: dict
    ) -> bool:
        """
        Store enrichment results in database.
        
        @param poster_id: Poster UUID
        @param enrichment_data: Enrichment result data
        @return: Success status
        """
        try:
            # Check if data was already stored by the full pipeline
            if enrichment_data.get('already_stored'):
                logger.info(f"💾 Data already stored by pipeline for poster_id={poster_id}")
                logger.info(f"   Entities: {len(enrichment_data.get('entities', []))}")
                logger.info(f"   Events: {len(enrichment_data.get('events', []))}")
                return True
            
            # Legacy path: store manually (shouldn't reach here with new pipeline)
            async with self.db_pool.acquire() as conn:
                async with conn.transaction():
                    # Store entities if present
                    if 'entities' in enrichment_data:
                        for entity in enrichment_data.get('entities', []):
                            await conn.execute("""
                                INSERT INTO entities (
                                    poster_id, name, entity_type, confidence,
                                    insights, is_musical, description, search_query,
                                    social_media
                                ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)
                                ON CONFLICT (name, entity_type) DO NOTHING
                            """,
                                poster_id,
                                entity.get('name'),
                                entity.get('type'),
                                entity.get('confidence', 0.5),
                                entity.get('insights'),
                                entity.get('is_musical', False),
                                entity.get('description'),
                                entity.get('search_query'),
                                json.dumps(entity.get('social_media', {}))
                            )
                    
                    # Store events if present
                    if 'events' in enrichment_data:
                        for event in enrichment_data.get('events', []):
                            await conn.execute("""
                                INSERT INTO events (
                                    poster_id, title, description, schedule,
                                    location, performers, pricing
                                ) VALUES ($1, $2, $3, $4, $5, $6, $7)
                            """,
                                poster_id,
                                event.get('title', 'Untitled Event'),
                                event.get('description'),
                                event.get('schedule', []),
                                event.get('location'),
                                event.get('performers', []),
                                json.dumps(event.get('pricing', {}))
                            )
                    
                    # Update poster with enriched data
                    await conn.execute("""
                        UPDATE posters
                        SET 
                            status = 'enriched',
                            enriched_at = NOW(),
                            extracted_text = $2,
                            poster_text = $3,
                            overall_theme = $4,
                            visual_style = $5,
                            target_audience = $6,
                            atmosphere = $7,
                            notable_clues = $8
                        WHERE poster_id = $1
                    """,
                        poster_id,
                        enrichment_data.get('extracted_text'),
                        enrichment_data.get('poster_text'),
                        enrichment_data.get('overall_theme'),
                        enrichment_data.get('visual_style'),
                        enrichment_data.get('target_audience'),
                        enrichment_data.get('atmosphere'),
                        enrichment_data.get('notable_clues', [])
                    )
            
            logger.info(f"💾 Stored enrichment results for poster_id={poster_id}")
            return True
            
        except Exception as e:
            logger.error(f"❌ Failed to store enrichment results: {e}", exc_info=True)
            return False
    
    async def mark_failed(self, poster_id: str, error_message: str):
        """
        Mark poster as failed in database.
        
        @param poster_id: Poster UUID
        @param error_message: Error description
        """
        try:
            async with self.db_pool.acquire() as conn:
                await conn.execute("""
                    UPDATE posters
                    SET status = 'failed', failed_reason = $2
                    WHERE poster_id = $1
                """, poster_id, error_message[:500])  # Limit error message length
            
            logger.info(f"⚠️  Marked poster_id={poster_id} as failed")
            
        except Exception as e:
            logger.error(f"❌ Failed to mark poster as failed: {e}")
    
    async def process_batch(self):
        """
        Process one batch of pending posters.
        
        @return: Number of posters processed
        """
        # Fetch pending posters
        pending = await self.fetch_pending_posters()
        
        if not pending:
            return 0
        
        logger.info(f"📦 Found {len(pending)} pending poster(s)")
        
        # Process each poster
        for poster_record in pending:
            poster_id = poster_record['poster_id']
            
            # Run enrichment
            success, enrichment_data, error_message = await self.enrich_poster(poster_record)
            
            if success:
                # Store results
                stored = await self.store_enrichment_result(poster_id, enrichment_data)
                
                if stored:
                    self.stats['successful'] += 1
                else:
                    await self.mark_failed(poster_id, "Failed to store enrichment results")
                    self.stats['failed'] += 1
            else:
                # Mark as failed
                await self.mark_failed(poster_id, error_message)
                self.stats['failed'] += 1
            
            self.stats['total_processed'] += 1
        
        return len(pending)
    
    async def run_once(self):
        """
        Process one batch of pending posters and exit.
        
        For Cloud Run Jobs that need to complete, not run forever.
        """
        logger.info("🚀 Running enrichment worker (single batch mode)")
        
        try:
            # Process one batch
            processed = await self.process_batch()
            
            if processed > 0:
                logger.info(
                    f"📊 Batch complete: {processed} processed "
                    f"(Success: {self.stats['successful']}, "
                    f"Failed: {self.stats['failed']})"
                )
            else:
                logger.info("💤 No pending posters found")
            
            logger.info("✅ Worker completed successfully")
            
        except Exception as e:
            logger.error(f"❌ Error in worker: {e}", exc_info=True)
            raise
        
        finally:
            logger.info("📊 Statistics:")
            logger.info(f"   Total processed: {self.stats['total_processed']}")
            logger.info(f"   Successful: {self.stats['successful']}")
            logger.info(f"   Failed: {self.stats['failed']}")
    
    async def run(self):
        """
        Main worker loop (for local/long-running deployments).
        
        Continuously polls for pending posters and processes them.
        """
        logger.info("🚀 Starting enrichment worker loop")
        logger.info(f"   Polling every {self.config.polling_interval} seconds")
        
        try:
            while True:
                try:
                    # Process one batch
                    processed = await self.process_batch()
                    
                    if processed > 0:
                        logger.info(
                            f"📊 Batch complete: {processed} processed "
                            f"(Total: {self.stats['total_processed']}, "
                            f"Success: {self.stats['successful']}, "
                            f"Failed: {self.stats['failed']})"
                        )
                    else:
                        logger.debug("💤 No pending posters found")
                    
                    # Sleep before next poll
                    await asyncio.sleep(self.config.polling_interval)
                    
                except Exception as e:
                    logger.error(f"❌ Error in worker loop: {e}", exc_info=True)
                    # Continue after error (don't crash the worker)
                    await asyncio.sleep(self.config.polling_interval)
        
        except KeyboardInterrupt:
            logger.info("⚠️  Received shutdown signal")
        
        finally:
            logger.info("📊 Final statistics:")
            logger.info(f"   Total processed: {self.stats['total_processed']}")
            logger.info(f"   Successful: {self.stats['successful']}")
            logger.info(f"   Failed: {self.stats['failed']}")


async def main():
    """Main entry point for enrichment worker."""
    logger.info("=" * 80)
    logger.info("🎨 Local Pulse - Enrichment Worker")
    logger.info("=" * 80)
    
    # Load configuration
    try:
        config = load_config()
    except ValueError as e:
        logger.error(f"❌ Configuration error: {e}")
        sys.exit(1)
    
    # Create worker
    worker = EnrichmentWorker(config)
    
    try:
        # Initialize
        await worker.initialize()
        
        # Check if running in Cloud Run (one-shot mode) or locally (continuous mode)
        run_mode = os.getenv('K_SERVICE')  # K_SERVICE exists in Cloud Run
        
        if run_mode:
            logger.info("🔹 Running in Cloud Run Job mode (single batch)")
            await worker.run_once()
        else:
            logger.info("🔹 Running in continuous mode (polling loop)")
            await worker.run()
        
    finally:
        # Cleanup
        await worker.shutdown()


if __name__ == "__main__":
    asyncio.run(main())

