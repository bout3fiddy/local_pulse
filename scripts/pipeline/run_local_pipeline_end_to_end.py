#!/usr/bin/env python3
"""
Local End-to-End Pipeline Execution

Purpose:
    Runs the complete poster pipeline locally, exactly as it works in cloud:
    1. Ingestion: Detection → Cropping → Deduplication → Storage → DB Insert
    2. Enrichment: Vision Analysis → Entity Extraction → Multi-Provider Enrichment
    3. Output: Final JSON with all enriched data
    
    This allows full local testing before deploying to GCP.

Usage:
    python scripts/run_local_pipeline_end_to_end.py [path/to/poster.jpg]
    
    If no path provided, picks a random poster from images/ folder.

Prerequisites:
    - Local PostgreSQL running
    - LOCAL_DATABASE_URL set in .env
    - API keys configured (MOONDREAM_API_KEY, OPENROUTER_API_KEY, etc.)
"""

import asyncio
import asyncpg
import json
import os
import random
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Optional

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from dotenv import load_dotenv
load_dotenv()

import logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class LocalPipelineRunner:
    """
    Orchestrates complete local pipeline execution.
    
    Mimics cloud deployment: Ingestion API → Enrichment Worker → Output
    """
    
    def __init__(self, database_url: str):
        """
        Initialize pipeline runner.
        
        @param database_url: PostgreSQL connection URL
        """
        self.database_url = database_url
        self.db_pool: Optional[asyncpg.Pool] = None
        self.ingestion_pipeline = None
        self.enrichment_extractor = None
        
    async def initialize(self):
        """Initialize database and pipeline components."""
        logger.info("=" * 80)
        logger.info("LOCAL PULSE - END-TO-END PIPELINE")
        logger.info("=" * 80)
        logger.info("")
        
        # Force local storage (not GCS) for this local pipeline
        if 'GCS_BUCKET_NAME' in os.environ:
            logger.info("🔧 Temporarily disabling GCS storage for local pipeline")
            self._original_gcs_bucket = os.environ.pop('GCS_BUCKET_NAME')
        else:
            self._original_gcs_bucket = None
        
        # Force local DATABASE_URL for enrichment extractor
        # Save original and set to local
        self._original_db_url = os.environ.get('DATABASE_URL')
        os.environ['DATABASE_URL'] = self.database_url
        logger.info(f"🔧 Set DATABASE_URL for enrichment: {self.database_url}")
        
        # Connect to database
        logger.info("📊 Connecting to local database...")
        self.db_pool = await asyncpg.create_pool(
            self.database_url,
            min_size=1,
            max_size=5,
            command_timeout=60
        )
        
        # Test connection
        async with self.db_pool.acquire() as conn:
            version = await conn.fetchval('SELECT version()')
            logger.info(f"✅ Database connected: {version.split()[0:2]}")
        
        # Initialize ingestion pipeline
        logger.info("🚀 Initializing ingestion pipeline...")
        from apps.ingestion.core.pipeline import PosterIngestionPipeline
        
        self.ingestion_pipeline = PosterIngestionPipeline(
            db_pool=self.db_pool,
            storage_dir="storage/posters",
            similarity_threshold=0.80,
            moondream_api_key=os.getenv('MOONDREAM_API_KEY')
        )
        logger.info("✅ Ingestion pipeline ready")
        
        # Initialize enrichment extractor
        logger.info("🔧 Initializing enrichment pipeline...")
        from apps.de_onderbuik.scrapers.extract import Extractor
        
        self.enrichment_extractor = Extractor(
            vision_model=os.getenv('MULTIMODAL_MODEL', 'google/gemini-2.5-flash-lite-preview-09-2025'),
            enrichment_timeout=60.0,
            max_workers=4
        )
        logger.info("✅ Enrichment pipeline ready")
        logger.info("")
        
    async def shutdown(self):
        """Cleanup resources."""
        if self.db_pool:
            await self.db_pool.close()
            logger.info("✅ Database connection closed")
        
        # Restore GCS_BUCKET_NAME if it was set
        if hasattr(self, '_original_gcs_bucket') and self._original_gcs_bucket:
            os.environ['GCS_BUCKET_NAME'] = self._original_gcs_bucket
        
        # Restore DATABASE_URL if it was set
        if hasattr(self, '_original_db_url'):
            if self._original_db_url:
                os.environ['DATABASE_URL'] = self._original_db_url
            elif 'DATABASE_URL' in os.environ:
                del os.environ['DATABASE_URL']
    
    async def run_ingestion(self, image_path: str) -> tuple[bool, Optional[str], dict]:
        """
        Run ingestion pipeline on image.
        
        @param image_path: Path to poster image
        @return: Tuple of (success, poster_id, ingestion_result)
        """
        logger.info("=" * 80)
        logger.info("STEP 1: INGESTION PIPELINE")
        logger.info("=" * 80)
        logger.info(f"📸 Input image: {image_path}")
        logger.info("")
        
        start_time = time.time()
        
        # Run ingestion
        result = await self.ingestion_pipeline.ingest(image_path)
        
        processing_time = time.time() - start_time
        
        logger.info("")
        logger.info(f"⏱️  Ingestion processing time: {processing_time:.2f}s")
        logger.info("")
        
        if not result.accepted:
            logger.error(f"❌ Ingestion rejected: {result.rejection_reason}")
            return False, None, {
                'accepted': False,
                'reason': result.rejection_reason,
                'processing_time': processing_time
            }
        
        # Extract poster_id from stored_path
        # Format: storage/posters/accepted/20251014_123456_abc123.jpg
        poster_id = result.stored_path
        
        logger.info(f"✅ Ingestion accepted!")
        logger.info(f"   Poster stored: {result.stored_path}")
        logger.info(f"   Is event poster: {result.is_event_poster}")
        similarity_str = f"{result.sscd_similarity:.4f}" if result.sscd_similarity is not None else "N/A"
        logger.info(f"   SSCD similarity: {similarity_str}")
        logger.info("")
        
        return True, poster_id, {
            'accepted': True,
            'poster_id': poster_id,
            'stored_path': result.stored_path,
            'sscd_similarity': result.sscd_similarity,
            'processing_time': processing_time
        }
    
    async def find_poster_record(self, stored_path: str) -> Optional[dict]:
        """
        Find poster record in database by stored path.
        
        @param stored_path: Path where poster was stored
        @return: Poster record or None
        """
        query = """
            SELECT poster_id, file_path, status, processing_date
            FROM posters
            WHERE file_path = $1
            ORDER BY processing_date DESC
            LIMIT 1
        """
        
        async with self.db_pool.acquire() as conn:
            row = await conn.fetchrow(query, stored_path)
            if row:
                return dict(row)
        
        return None
    
    async def run_enrichment(self, poster_record: dict) -> tuple[bool, Optional[dict], Optional[str]]:
        """
        Run enrichment pipeline on poster.
        
        @param poster_record: Poster database record
        @return: Tuple of (success, enrichment_data, error_message)
        """
        logger.info("=" * 80)
        logger.info("STEP 2: ENRICHMENT PIPELINE")
        logger.info("=" * 80)
        logger.info(f"🎨 Poster ID: {poster_record['poster_id']}")
        logger.info(f"📂 File path: {poster_record['file_path']}")
        logger.info("")
        
        poster_id = poster_record['poster_id']
        file_path = poster_record['file_path']
        
        try:
            start_time = time.time()
            
            # Handle local file path
            if not file_path.startswith('gs://'):
                # Local file - check if absolute or relative
                full_path = Path(file_path)
                
                # If path doesn't exist and is relative, try from project root
                if not full_path.is_absolute():
                    project_root = Path(__file__).parent.parent
                    full_path = project_root / file_path
                
                if not full_path.exists():
                    error_msg = f"File not found: {file_path} (tried: {full_path})"
                    logger.error(f"❌ {error_msg}")
                    return False, None, error_msg
                
                full_path = str(full_path.resolve())  # Get absolute path
                logger.info(f"📖 Reading from: {full_path}")
            else:
                # GCS path (not expected in local mode)
                logger.warning("⚠️  GCS path detected in local mode - this might fail")
                full_path = file_path
            
            # Run FULL enrichment pipeline
            logger.info("🚀 Running complete enrichment pipeline...")
            logger.info("   - Vision analysis")
            logger.info("   - Entity extraction")
            logger.info("   - Multi-provider enrichment (Spotify, Google CSE, Social Media)")
            logger.info("   - Database storage")
            logger.info("")
            
            result_json = await self.enrichment_extractor.extract_and_enrich(
                full_path,
                max_entities=20,
                display_progress=True,
                force_enrichment=True  # Skip duplicate check
            )
            
            processing_time = time.time() - start_time
            
            logger.info("")
            logger.info(f"⏱️  Enrichment processing time: {processing_time:.2f}s")
            logger.info("")
            
            # Parse result
            result = json.loads(result_json)
            
            # The extractor creates a NEW poster record - we can keep it or transfer data
            new_poster_id = result.get('_database_metadata', {}).get('poster_id')
            
            if new_poster_id and new_poster_id != str(poster_id):
                logger.info(f"🔄 Enrichment created new poster record: {new_poster_id}")
                logger.info(f"   Original ingestion record: {poster_id}")
                
                # Try to merge records if possible, but don't fail if schema is different
                try:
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
                            
                            # Update original poster with basic enrichment data
                            # Only update fields that exist in the schema
                            await conn.execute("""
                                UPDATE posters 
                                SET status = 'enriched',
                                    poster_text = $2,
                                    overall_theme = $3,
                                    visual_style = $4
                                WHERE poster_id = $1
                            """,
                                poster_id,
                                result.get('poster_text'),
                                result.get('vision_analysis', {}).get('overall_theme'),
                                result.get('vision_analysis', {}).get('visual_style')
                            )
                            
                            # Delete temp poster record
                            await conn.execute("""
                                DELETE FROM posters WHERE poster_id = $1
                            """, new_poster_id)
                    
                    logger.info("✅ Data merged successfully")
                except Exception as e:
                    logger.warning(f"⚠️  Could not merge records (schema mismatch?): {e}")
                    logger.info(f"   Using enrichment record {new_poster_id} instead")
                    # Use the new poster_id for output
                    poster_id = new_poster_id
            
            # Update result to use original poster_id
            if '_database_metadata' in result:
                result['_database_metadata']['poster_id'] = str(poster_id)
            
            logger.info("✅ Enrichment complete!")
            logger.info(f"   Entities found: {len(result.get('entities', []))}")
            logger.info(f"   Events found: {len(result.get('events', []))}")
            logger.info("")
            
            return True, result, None
            
        except Exception as e:
            error_msg = f"Enrichment failed: {str(e)}"
            logger.error(f"❌ {error_msg}", exc_info=True)
            return False, None, error_msg
    
    async def save_output(self, enrichment_data: dict, poster_id: str, image_path: str):
        """
        Save final enriched JSON to outputs folder.
        
        @param enrichment_data: Complete enrichment result
        @param poster_id: Poster UUID
        @param image_path: Original image path
        """
        logger.info("=" * 80)
        logger.info("STEP 3: SAVING OUTPUT")
        logger.info("=" * 80)
        
        # Create output filename
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        image_name = Path(image_path).stem
        output_filename = f"local_pipeline_{image_name}_{timestamp}.json"
        output_path = Path(__file__).parent.parent / "outputs" / output_filename
        
        # Ensure outputs directory exists
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        # Save JSON
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(enrichment_data, f, indent=2, ensure_ascii=False)
        
        logger.info(f"💾 Saved enriched JSON: {output_path}")
        logger.info("")
        
        return output_path
    
    async def run_complete_pipeline(self, image_path: str) -> bool:
        """
        Run complete end-to-end pipeline.
        
        @param image_path: Path to poster image
        @return: Success status
        """
        overall_start = time.time()
        
        # Step 1: Ingestion
        success, poster_id_or_path, ingestion_result = await self.run_ingestion(image_path)
        
        if not success:
            logger.error("Pipeline failed at ingestion stage")
            return False
        
        # Find poster record in database
        stored_path = ingestion_result['stored_path']
        
        # Wait a moment for DB commit
        await asyncio.sleep(0.5)
        
        poster_record = await self.find_poster_record(stored_path)
        
        if not poster_record:
            logger.error(f"❌ Could not find poster record in database: {stored_path}")
            return False
        
        # Step 2: Enrichment
        success, enrichment_data, error_msg = await self.run_enrichment(poster_record)
        
        if not success:
            logger.error(f"Pipeline failed at enrichment stage: {error_msg}")
            return False
        
        # Step 3: Save output
        output_path = await self.save_output(
            enrichment_data,
            poster_record['poster_id'],
            image_path
        )
        
        # Final summary
        overall_time = time.time() - overall_start
        
        logger.info("=" * 80)
        logger.info("PIPELINE COMPLETE!")
        logger.info("=" * 80)
        logger.info("")
        logger.info(f"✅ Total processing time: {overall_time:.2f}s")
        logger.info(f"✅ Output saved to: {output_path}")
        logger.info("")
        logger.info("Summary:")
        logger.info(f"  - Poster detected and cropped")
        sscd_sim = ingestion_result.get('sscd_similarity')
        sscd_str = f"{sscd_sim:.4f}" if sscd_sim is not None else "N/A"
        logger.info(f"  - SSCD similarity: {sscd_str}")
        logger.info(f"  - Entities enriched: {len(enrichment_data.get('entities', []))}")
        logger.info(f"  - Events extracted: {len(enrichment_data.get('events', []))}")
        logger.info("")
        
        # Show sample entities
        entities = enrichment_data.get('entities', [])
        if entities:
            logger.info("Sample enriched entities:")
            for i, entity in enumerate(entities[:5], 1):
                name = entity.get('name', 'Unknown')
                entity_type = entity.get('entity_type', 'Unknown')
                has_spotify = bool(entity.get('spotify', {}).get('url'))
                has_description = bool(entity.get('description'))
                
                status = "✅" if (has_spotify or has_description) else "⚠️"
                logger.info(f"  {status} {i}. {name} ({entity_type})")
        
        logger.info("")
        logger.info("🎉 Pipeline execution successful!")
        logger.info("")
        
        return True


async def main():
    """Main entry point."""
    # Check for command line argument
    if len(sys.argv) > 1:
        image_path = sys.argv[1]
        if not Path(image_path).exists():
            logger.error(f"❌ Image not found: {image_path}")
            return 1
    else:
        # Pick a random poster from images/
        images_dir = Path(__file__).parent.parent / "images"
        
        # Get all image files (excluding subdirectories)
        image_files = [
            f for f in images_dir.iterdir()
            if f.is_file() and f.suffix.lower() in ['.jpg', '.jpeg', '.png']
        ]
        
        if not image_files:
            logger.error(f"❌ No images found in {images_dir}")
            return 1
        
        # Pick random image
        image_path = str(random.choice(image_files))
        logger.info(f"📸 Randomly selected: {Path(image_path).name}")
        logger.info("")
    
    # Get database URL - use local database
    # Force local database URL (ignore GCP Cloud SQL URLs in .env)
    database_url = os.getenv('LOCAL_DATABASE_URL') or 'postgresql://swadhinnanda@localhost:5432/de_onderbuik_db'
    
    # If DATABASE_URL is set but looks like local (not Cloud SQL), use it
    db_url_env = os.getenv('DATABASE_URL', '')
    if db_url_env and 'localhost' in db_url_env and 'cloudsql' not in db_url_env:
        database_url = db_url_env
    
    logger.info(f"Using database: {database_url}")
    logger.info("")
    
    # Create runner
    runner = LocalPipelineRunner(database_url)
    
    try:
        # Initialize
        await runner.initialize()
        
        # Run complete pipeline
        success = await runner.run_complete_pipeline(image_path)
        
        return 0 if success else 1
        
    except Exception as e:
        logger.error(f"❌ Pipeline error: {e}", exc_info=True)
        return 1
        
    finally:
        # Cleanup
        await runner.shutdown()


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))

