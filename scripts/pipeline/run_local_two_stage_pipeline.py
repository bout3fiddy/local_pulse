#!/usr/bin/env python3
"""
Local Two-Stage Pipeline Test

Purpose:
    Tests the complete two-stage pipeline locally:
    Stage 1: detection_vision_worker (detection + dedupe + QR + vision + website scraping)
    Stage 2: enrichment_worker with EnrichmentWithVision (entity enrichment only)
    
Usage:
    poetry run python scripts/pipeline/run_local_two_stage_pipeline.py images/IMG_8257.jpg
"""

import asyncio
import asyncpg
import json
import logging
import os
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Optional, Dict, Any

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from dotenv import load_dotenv
load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class TwoStagePipelineTester:
    """
    Tests complete two-stage pipeline locally.
    """
    
    def __init__(self, image_path: str):
        """
        Initialize pipeline tester.
        
        @param image_path: Path to poster image
        """
        self.image_path = image_path
        self.db_pool: Optional[asyncpg.Pool] = None
        self.poster_id: Optional[str] = None
        
    async def initialize(self):
        """Initialize database connection."""
        database_url = os.getenv('DATABASE_URL_LOCAL', 'postgresql://swadhinnanda@localhost:5432/de_onderbuik_db')
        
        logger.info("=" * 80)
        logger.info("LOCAL TWO-STAGE PIPELINE TEST")
        logger.info("=" * 80)
        logger.info("")
        logger.info(f"📸 Image: {self.image_path}")
        logger.info(f"📊 Database: {database_url.split('@')[1]}")
        logger.info("")
        
        self.db_pool = await asyncpg.create_pool(
            database_url,
            min_size=1,
            max_size=5,
            command_timeout=60
        )
        
        # Test connection
        async with self.db_pool.acquire() as conn:
            version = await conn.fetchval('SELECT version()')
            logger.info(f"✅ Database connected: {version.split()[0:2]}")
        
        logger.info("")
    
    async def cleanup_existing_entries(self):
        """
        Delete ALL existing posters from database for clean test runs.
        WARNING: This deletes EVERYTHING - only use for local testing!
        """
        logger.info("🧹 Cleaning up ALL existing posters (TEST MODE)...")
        
        try:
            async with self.db_pool.acquire() as conn:
                # For local testing, delete EVERYTHING
                # This ensures clean state for each pipeline run
                result = await conn.execute("DELETE FROM posters")
                
                # Parse DELETE result to get count
                deleted_count = int(result.split()[-1]) if result else 0
                
                if deleted_count == 0:
                    logger.info("   ✅ Database was already clean")
                else:
                    logger.info(f"   ✅ Deleted {deleted_count} poster(s) for clean test")
                
                logger.info("")
                
        except Exception as e:
            logger.error(f"❌ Cleanup failed: {e}")
            raise  # Don't continue if cleanup fails
    
    async def shutdown(self):
        """Cleanup resources."""
        if self.db_pool:
            await self.db_pool.close()
    
    async def run_stage1_detection_vision(self) -> bool:
        """
        Run Stage 1: Detection + Vision + QR + Website Scraping.
        
        @return: Success status
        """
        logger.info("=" * 80)
        logger.info("STAGE 1: DETECTION + VISION + QR + WEBSITE")
        logger.info("=" * 80)
        logger.info("")
        
        start_time = time.time()
        
        try:
            from apps.ingestion.core.combined_processor import CombinedProcessor
            from dataclasses import dataclass
            
            # Create config inline
            @dataclass
            class CombinedConfig:
                database_url: str = os.getenv("DATABASE_URL", "")
                vision_model: str = os.getenv("MULTIMODAL_MODEL", "google/gemini-2.5-flash-lite-preview-09-2025")
                vision_api_key: str = os.getenv("OPENROUTER_API_KEY")
                moondream_api_key: str = os.getenv("MOONDREAM_API_KEY")
                storage_dir: str = "storage/posters"
                similarity_threshold: float = 0.90
                batch_size: int = 40
                gcs_bucket: str = os.getenv("GCS_BUCKET_NAME", "localpulse-posters")
            
            config = CombinedConfig()
            
            # Create processor
            processor = CombinedProcessor(db_pool=self.db_pool, config=config)
            
            # Process image
            logger.info("🚀 Running combined detection + vision pipeline...")
            result = await processor.process_image(self.image_path)
            
            processing_time = time.time() - start_time
            
            if not result.accepted:
                logger.error(f"❌ Poster rejected: {result.rejection_reason}")
                return False
            
            self.poster_id = result.poster_id
            
            logger.info("")
            logger.info(f"✅ Stage 1 complete ({processing_time:.2f}s)")
            logger.info(f"   Poster ID: {self.poster_id}")
            logger.info(f"   QR URL: {result.qr_url or 'None'}")
            logger.info(f"   Vision completed: {result.vision_completed}")
            logger.info("")
            
            return True
            
        except Exception as e:
            logger.error(f"❌ Stage 1 failed: {e}", exc_info=True)
            return False
    
    async def run_stage2_enrichment(self) -> bool:
        """
        Run Stage 2: Entity Enrichment using EnrichmentWithVision.
        
        @return: Success status
        """
        logger.info("=" * 80)
        logger.info("STAGE 2: ENTITY ENRICHMENT (EnrichmentWithVision)")
        logger.info("=" * 80)
        logger.info("")
        
        start_time = time.time()
        
        try:
            from apps.enrichment.enrichment.enrichment_with_vision import EnrichmentWithVision
            
            # Create enricher
            enricher = EnrichmentWithVision(self.db_pool)
            
            # Enrich poster
            logger.info(f"🚀 Enriching poster_id={self.poster_id}")
            success, enrichment_data, error = await enricher.enrich_poster(self.poster_id)
            
            if not success:
                logger.error(f"❌ Enrichment failed: {error}")
                return False
            
            # Store results
            logger.info("💾 Storing enrichment results...")
            await enricher.store_enrichment_results(self.poster_id, enrichment_data)
            
            processing_time = time.time() - start_time
            
            logger.info("")
            logger.info(f"✅ Stage 2 complete ({processing_time:.2f}s)")
            logger.info(f"   Entities enriched: {len(enrichment_data.get('entities', []))}")
            logger.info(f"   Events: {len(enrichment_data.get('events', []))}")
            logger.info(f"   Total API calls: {enrichment_data.get('total_api_calls', 0)}")
            logger.info("")
            
            return True
            
        except Exception as e:
            logger.error(f"❌ Stage 2 failed: {e}", exc_info=True)
            return False
    
    async def fetch_final_json(self) -> Optional[Dict[str, Any]]:
        """
        Fetch complete enriched data from database.
        
        @return: Enriched JSON
        """
        logger.info("=" * 80)
        logger.info("FETCHING FINAL JSON FROM DATABASE")
        logger.info("=" * 80)
        logger.info("")
        
        try:
            async with self.db_pool.acquire() as conn:
                # Fetch poster
                poster = await conn.fetchrow("""
                    SELECT 
                        poster_id, file_path, processing_date, total_processing_time,
                        vision_model, status, extracted_text, poster_text,
                        overall_theme, visual_style, target_audience, atmosphere,
                        notable_clues, enriched_at, text_hash
                    FROM posters
                    WHERE poster_id = $1
                """, self.poster_id)
                
                if not poster:
                    logger.error(f"❌ Poster not found: {self.poster_id}")
                    return None
                
                # Fetch vision analysis
                vision = await conn.fetchrow("""
                    SELECT vision_result, vision_context, website_content
                    FROM vision_analysis
                    WHERE poster_id = $1
                """, self.poster_id)
                
                # Fetch entities
                entities = await conn.fetch("""
                    SELECT 
                        name, entity_type, confidence,
                        description, search_query, social_media, 
                        google_places, spotify, enrichment_queries,
                        consolidation_flags
                    FROM entities
                    WHERE poster_id = $1
                    ORDER BY confidence DESC
                """, self.poster_id)
                
                # Fetch events
                events = await conn.fetch("""
                    SELECT title, description, schedule, location, performers, pricing
                    FROM events
                    WHERE poster_id = $1
                """, self.poster_id)
            
            # Compile JSON
            compiled = {
                "metadata": {
                    "pipeline_version": "two-stage",
                    "processing_date": poster['processing_date'].isoformat() if poster['processing_date'] else None,
                    "total_processing_time": str(poster['total_processing_time']) if poster['total_processing_time'] else None,
                    "vision_model": poster['vision_model'],
                    "status": poster['status']
                },
                "poster_text": poster['poster_text'] or "",
                "vision_analysis": {
                    "overall_theme": poster['overall_theme'],
                    "visual_style": poster['visual_style'],
                    "target_audience": poster['target_audience'],
                    "atmosphere": poster['atmosphere'],
                    "notable_clues": poster['notable_clues'] or []
                },
                "vision_context": vision['vision_context'] if vision else {},
                "website_content": vision['website_content'] if vision else "",
                "events": [],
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
                    "confidence": float(entity['confidence']) if entity['confidence'] else 0.0,
                    "description": entity['description'],
                    "search_query": entity['search_query']
                }
                
                # Add consolidation flags if present
                if entity.get('consolidation_flags'):
                    flags = entity['consolidation_flags'] if isinstance(entity['consolidation_flags'], dict) else json.loads(entity['consolidation_flags'])
                    entity_data['is_relevant'] = flags.get('is_relevant', True)
                
                # Parse JSONB fields
                if entity['social_media']:
                    entity_data['social_media'] = entity['social_media'] if isinstance(entity['social_media'], dict) else json.loads(entity['social_media'])
                
                if entity['google_places']:
                    entity_data['google_places'] = entity['google_places'] if isinstance(entity['google_places'], dict) else json.loads(entity['google_places'])
                
                if entity['spotify']:
                    entity_data['spotify'] = entity['spotify'] if isinstance(entity['spotify'], dict) else json.loads(entity['spotify'])
                
                if entity.get('enrichment_queries'):
                    entity_data['enrichment_queries'] = entity['enrichment_queries'] if isinstance(entity['enrichment_queries'], dict) else json.loads(entity['enrichment_queries'])
                
                if entity.get('consolidation_flags'):
                    entity_data['consolidation_flags'] = entity['consolidation_flags'] if isinstance(entity['consolidation_flags'], dict) else json.loads(entity['consolidation_flags'])
                
                compiled["entities"].append(entity_data)
            
            logger.info(f"✅ JSON compiled:")
            logger.info(f"   Entities: {len(compiled['entities'])}")
            logger.info(f"   Events: {len(compiled['events'])}")
            logger.info(f"   Website content: {len(compiled.get('website_content', ''))} chars")
            logger.info("")
            
            return compiled
            
        except Exception as e:
            logger.error(f"❌ Failed to fetch data: {e}", exc_info=True)
            return None
    
    def save_output(self, enriched_data: Dict[str, Any]) -> Path:
        """
        Save enriched JSON to outputs folder.
        
        @param enriched_data: Complete enrichment result
        @return: Output file path
        """
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        image_name = Path(self.image_path).stem
        output_filename = f"local_two_stage_{image_name}_{timestamp}.json"
        output_path = Path(__file__).parent.parent / "outputs" / output_filename
        
        # Ensure outputs directory exists
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        # Save JSON
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(enriched_data, f, indent=2, ensure_ascii=False)
        
        logger.info(f"💾 Saved to: {output_path}")
        logger.info("")
        
        return output_path
    
    async def run_complete_pipeline(self) -> bool:
        """
        Run complete two-stage pipeline.
        
        @return: Success status
        """
        overall_start = time.time()
        
        # Cleanup existing entries for this image
        await self.cleanup_existing_entries()
        
        # Stage 1: Detection + Vision
        success = await self.run_stage1_detection_vision()
        if not success:
            return False
        
        # Stage 2: Enrichment
        success = await self.run_stage2_enrichment()
        if not success:
            return False
        
        # Fetch final JSON
        enriched_data = await self.fetch_final_json()
        if not enriched_data:
            return False
        
        # Save output
        output_path = self.save_output(enriched_data)
        
        # Final summary
        overall_time = time.time() - overall_start
        
        logger.info("=" * 80)
        logger.info("✅ TWO-STAGE PIPELINE COMPLETE!")
        logger.info("=" * 80)
        logger.info("")
        logger.info(f"⏱️  Total time: {overall_time:.2f}s")
        logger.info(f"📄 Output: {output_path}")
        logger.info("")
        logger.info("Architecture:")
        logger.info("  ✅ Stage 1: detection_vision_worker")
        logger.info("     - Detection, dedupe, QR, vision, website scraping")
        logger.info("  ✅ Stage 2: EnrichmentWithVision")
        logger.info("     - Smart search, LLM consolidation, description enhancement")
        logger.info("")
        logger.info(f"Results:")
        logger.info(f"  📊 Entities: {len(enriched_data.get('entities', []))}")
        logger.info(f"  📅 Events: {len(enriched_data.get('events', []))}")
        logger.info(f"  🌐 Website scraped: {'Yes' if enriched_data.get('website_content') else 'No'}")
        logger.info("")
        
        # Show enriched entities
        entities = enriched_data.get('entities', [])
        if entities:
            logger.info("Enriched entities:")
            for entity in entities:
                name = entity.get('name', 'Unknown')
                entity_type = entity.get('entity_type', 'Unknown')
                is_relevant = entity.get('is_relevant', True)  # Default to True
                has_social = bool(entity.get('social_media', {}).get('instagram') or entity.get('social_media', {}).get('website'))
                has_description = bool(entity.get('description'))
                
                status = "✅" if is_relevant else "❌"
                social_icon = "🔗" if has_social else ""
                desc_icon = "📝" if has_description else ""
                
                logger.info(f"  {status} {name} ({entity_type}) {social_icon} {desc_icon}")
        
        logger.info("")
        return True


async def main():
    """Main entry point."""
    if len(sys.argv) < 2:
        logger.error("Usage: poetry run python scripts/pipeline/run_local_two_stage_pipeline.py <image_path>")
        return 1
    
    image_path = sys.argv[1]
    
    if not Path(image_path).exists():
        logger.error(f"❌ Image not found: {image_path}")
        return 1
    
    tester = TwoStagePipelineTester(image_path)
    
    try:
        await tester.initialize()
        success = await tester.run_complete_pipeline()
        return 0 if success else 1
        
    except Exception as e:
        logger.error(f"❌ Pipeline error: {e}", exc_info=True)
        return 1
        
    finally:
        await tester.shutdown()


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))

