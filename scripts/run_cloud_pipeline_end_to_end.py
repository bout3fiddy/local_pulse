#!/usr/bin/env python3
"""
Cloud End-to-End Pipeline Testing

Purpose:
    Tests the complete production pipeline from local machine:
    1. Upload poster to Ingestion API (Cloud Run)
    2. Trigger Enrichment Worker (Cloud Run)
    3. Poll database until enrichment completes
    4. Fetch and display enriched JSON
    5. Save output locally
    
    This allows full cloud pipeline testing before committing changes.

Usage:
    python scripts/run_cloud_pipeline_end_to_end.py [path/to/poster.jpg]
    
    If no path provided, picks a random poster from images/ folder.

Prerequisites:
    - gcloud CLI authenticated (gcloud auth login)
    - google-cloud-secret-manager installed (pip install google-cloud-secret-manager)
    - Access to localpulse-469114 GCP project
    - Cloud SQL Proxy running (recommended for local testing):
        cloud-sql-proxy localpulse-469114:europe-west1:de-onderbuik-db --port 5433
    
Environment Variables:
    USE_CLOUD_SQL_PROXY=true - Connect via Cloud SQL Proxy instead of direct IP
    CLOUD_SQL_PROXY_PORT=5433 - Port where proxy is running (default: 5433)
"""

import asyncio
import asyncpg
import json
import os
import random
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Optional

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from dotenv import load_dotenv
load_dotenv()

import logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Import Secret Manager utilities
try:
    from google.cloud import secretmanager
    SECRET_MANAGER_AVAILABLE = True
except ImportError:
    logger.warning("google-cloud-secret-manager not installed. Install with: pip install google-cloud-secret-manager")
    SECRET_MANAGER_AVAILABLE = False


# Cloud Run service URLs
INGESTION_API_URL = "https://ingestion-api-940133235587.europe-west1.run.app"
ENRICHMENT_WORKER_URL = "https://enrichment-worker-940133235587.europe-west1.run.app"
PROJECT_ID = "localpulse-469114"


def get_secret_from_gcp(secret_name: str, project_id: str = PROJECT_ID) -> Optional[str]:
    """
    Fetch secret from Google Cloud Secret Manager.
    
    @param secret_name: Name of the secret in Secret Manager
    @type secret_name: str
    @param project_id: GCP project ID
    @type project_id: str
    @return: Secret value or None if not found
    @rtype: Optional[str]
    """
    if not SECRET_MANAGER_AVAILABLE:
        logger.error("google-cloud-secret-manager not available")
        return None
    
    try:
        client = secretmanager.SecretManagerServiceClient()
        name = f"projects/{project_id}/secrets/{secret_name}/versions/latest"
        
        response = client.access_secret_version(request={"name": name})
        secret_value = response.payload.data.decode("UTF-8")
        
        logger.debug(f"✅ Loaded secret '{secret_name}' from Secret Manager")
        return secret_value
        
    except Exception as e:
        logger.error(f"❌ Failed to load secret '{secret_name}': {e}")
        return None


def parse_database_url(database_url: str) -> dict:
    """
    Parse DATABASE_URL into connection parameters for direct TCP.
    
    @param database_url: PostgreSQL connection URL
    @type database_url: str
    @return: Connection parameters dict
    @rtype: dict
    """
    # For Cloud SQL Unix socket format, extract password and use external IP
    if '?host=/cloudsql/' in database_url:
        # Extract password from URL
        parts = database_url.split('?')[0]
        parts = parts.replace('postgresql://', '').replace('postgres://', '')
        user_pass, db_part = parts.split('@/')
        user, password = user_pass.split(':')
        database = db_part
        
        # Use external IP for direct connection from local
        return {
            'host': '104.155.57.169',
            'port': 5432,
            'user': user,
            'password': password,
            'database': database
        }
    else:
        # Standard TCP format - parse as-is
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


def get_auth_token() -> str:
    """
    Get Google Cloud authentication token for API calls.
    
    @return: Authentication token
    @rtype: str
    """
    try:
        result = subprocess.run(
            ['gcloud', 'auth', 'print-identity-token'],
            capture_output=True,
            text=True,
            check=True
        )
        return result.stdout.strip()
    except subprocess.CalledProcessError as e:
        logger.error(f"Failed to get auth token: {e}")
        raise


class CloudPipelineTester:
    """
    Tests production pipeline from local machine.
    
    Sends poster to Cloud Run services and monitors results.
    """
    
    def __init__(self):
        """Initialize pipeline tester."""
        self.db_pool: Optional[asyncpg.Pool] = None
        self.db_config = None
        
    async def initialize(self):
        """Initialize database connection."""
        logger.info("=" * 80)
        logger.info("LOCAL PULSE - CLOUD PIPELINE TESTER")
        logger.info("=" * 80)
        logger.info("")
        
        # Fetch database credentials from Secret Manager
        logger.info("🔐 Fetching database credentials from Secret Manager...")
        database_url = get_secret_from_gcp("DATABASE_URL")
        
        if not database_url:
            raise ValueError("Could not fetch DATABASE_URL from Secret Manager")
        
        self.db_config = parse_database_url(database_url)
        
        # Override to use Cloud SQL Proxy if enabled
        if os.environ.get('USE_CLOUD_SQL_PROXY', '').lower() == 'true':
            logger.info("🔌 Using Cloud SQL Proxy connection...")
            proxy_port = int(os.environ.get('CLOUD_SQL_PROXY_PORT', '5433'))
            self.db_config['host'] = 'localhost'
            self.db_config['port'] = proxy_port
        
        # Connect to database
        logger.info(f"📊 Connecting to Cloud SQL at {self.db_config['host']}:{self.db_config['port']}...")
        
        # Disable SSL when using Cloud SQL Proxy (proxy handles encryption)
        connection_kwargs = {
            **self.db_config,
            'min_size': 1,
            'max_size': 3,
            'command_timeout': 60
        }
        if os.environ.get('USE_CLOUD_SQL_PROXY', '').lower() == 'true':
            connection_kwargs['ssl'] = False
        
        self.db_pool = await asyncpg.create_pool(**connection_kwargs)
        
        # Test connection
        async with self.db_pool.acquire() as conn:
            version = await conn.fetchval('SELECT version()')
            logger.info(f"✅ Database connected: {version.split()[0:2]}")
        
        logger.info("")
        
    async def shutdown(self):
        """Cleanup resources."""
        if self.db_pool:
            await self.db_pool.close()
            logger.info("✅ Database connection closed")
    
    async def upload_poster(self, image_path: str) -> tuple[bool, Optional[str], dict]:
        """
        Upload poster to Ingestion API.
        
        @param image_path: Path to poster image
        @type image_path: str
        @return: Tuple of (success, poster_gcs_path, response_data)
        @rtype: tuple[bool, Optional[str], dict]
        """
        logger.info("=" * 80)
        logger.info("STEP 1: UPLOAD TO INGESTION API")
        logger.info("=" * 80)
        logger.info(f"📸 Image: {image_path}")
        logger.info(f"🌐 Endpoint: {INGESTION_API_URL}/api/v1/ingest")
        logger.info("")
        
        start_time = time.time()
        
        try:
            # Use curl to upload (simpler than requests for multipart)
            cmd = [
                'curl', '-X', 'POST',
                f'{INGESTION_API_URL}/api/v1/ingest',
                '-F', f'file=@{image_path}',
                '-H', 'Content-Type: multipart/form-data',
                '-s'  # Silent mode
            ]
            
            result = subprocess.run(cmd, capture_output=True, text=True, check=True)
            response_data = json.loads(result.stdout)
            
            processing_time = time.time() - start_time
            
            logger.info(f"⏱️  Upload processing time: {processing_time:.2f}s")
            logger.info("")
            
            if not response_data.get('accepted'):
                logger.error(f"❌ Ingestion rejected: {response_data.get('rejection_reason')}")
                return False, None, response_data
            
            poster_gcs_path = response_data.get('poster_id')  # Actually returns GCS path
            
            logger.info(f"✅ Poster accepted!")
            logger.info(f"   GCS Path: {poster_gcs_path}")
            logger.info(f"   Is event poster: {response_data.get('is_event_poster')}")
            logger.info(f"   Processing time: {response_data.get('processing_time'):.2f}s")
            logger.info("")
            
            return True, poster_gcs_path, response_data
            
        except subprocess.CalledProcessError as e:
            logger.error(f"❌ Upload failed: {e.stderr}")
            return False, None, {}
        except json.JSONDecodeError as e:
            logger.error(f"❌ Failed to parse response: {e}")
            return False, None, {}
        except Exception as e:
            logger.error(f"❌ Upload error: {e}")
            return False, None, {}
    
    async def find_poster_in_db(self, gcs_path: str, max_attempts: int = 5) -> Optional[dict]:
        """
        Find poster record in database by GCS path.
        
        @param gcs_path: GCS path where poster was stored
        @type gcs_path: str
        @param max_attempts: Maximum polling attempts
        @type max_attempts: int
        @return: Poster record or None
        @rtype: Optional[dict]
        """
        logger.info(f"🔍 Looking for poster in database: {gcs_path}")
        
        query = """
            SELECT poster_id, file_path, status, processing_date
            FROM posters
            WHERE file_path = $1
            ORDER BY processing_date DESC
            LIMIT 1
        """
        
        for attempt in range(max_attempts):
            async with self.db_pool.acquire() as conn:
                row = await conn.fetchrow(query, gcs_path)
                if row:
                    logger.info(f"✅ Found poster: {row['poster_id']}")
                    return dict(row)
            
            if attempt < max_attempts - 1:
                logger.info(f"   Attempt {attempt + 1}/{max_attempts}: Not found yet, waiting...")
                await asyncio.sleep(2)
        
        return None
    
    async def trigger_enrichment(self) -> bool:
        """
        Trigger enrichment worker to process pending posters.
        
        @return: Success status
        @rtype: bool
        """
        logger.info("=" * 80)
        logger.info("STEP 2: TRIGGER ENRICHMENT WORKER")
        logger.info("=" * 80)
        logger.info(f"🌐 Endpoint: {ENRICHMENT_WORKER_URL}/process")
        logger.info("")
        
        try:
            # Get auth token
            token = get_auth_token()
            
            # First, update statuses to ensure poster is pending_enrichment
            logger.info("🔄 Updating poster statuses...")
            cmd = [
                'curl', '-X', 'POST',
                f'{ENRICHMENT_WORKER_URL}/admin/update-statuses',
                '-H', f'Authorization: Bearer {token}',
                '-s'
            ]
            
            result = subprocess.run(cmd, capture_output=True, text=True, check=True)
            status_response = json.loads(result.stdout)
            logger.info(f"   Updated: {status_response.get('updated')} posters")
            logger.info(f"   Total pending: {status_response.get('total_pending')}")
            logger.info("")
            
            # Trigger processing
            logger.info("🚀 Triggering enrichment...")
            cmd = [
                'curl', '-X', 'POST',
                f'{ENRICHMENT_WORKER_URL}/process',
                '-H', f'Authorization: Bearer {token}',
                '-H', 'Content-Type: application/json',
                '-s'
            ]
            
            result = subprocess.run(cmd, capture_output=True, text=True, check=True)
            response = json.loads(result.stdout)
            
            logger.info(f"✅ Enrichment triggered!")
            logger.info(f"   Status: {response.get('status')}")
            logger.info(f"   Processed: {response.get('processed')}")
            logger.info(f"   Stats: {response.get('stats')}")
            logger.info("")
            
            return response.get('status') == 'success'
            
        except Exception as e:
            logger.error(f"❌ Failed to trigger enrichment: {e}")
            return False
    
    async def wait_for_enrichment(self, poster_id: str, timeout: int = 120) -> bool:
        """
        Poll database until poster is enriched or timeout.
        
        @param poster_id: Poster UUID
        @type poster_id: str
        @param timeout: Timeout in seconds
        @type timeout: int
        @return: Success status
        @rtype: bool
        """
        logger.info("⏳ Waiting for enrichment to complete...")
        logger.info(f"   Timeout: {timeout}s")
        logger.info("")
        
        query = """
            SELECT poster_id, status, enriched_at
            FROM posters
            WHERE poster_id = $1
        """
        
        start_time = time.time()
        
        while time.time() - start_time < timeout:
            async with self.db_pool.acquire() as conn:
                row = await conn.fetchrow(query, poster_id)
                
                if row:
                    status = row['status']
                    
                    if status == 'enriched':
                        logger.info(f"✅ Enrichment complete!")
                        logger.info(f"   Enriched at: {row['enriched_at']}")
                        logger.info("")
                        return True
                    elif status == 'failed':
                        logger.error(f"❌ Enrichment failed")
                        return False
                    else:
                        elapsed = int(time.time() - start_time)
                        logger.info(f"   Status: {status} (elapsed: {elapsed}s)")
            
            await asyncio.sleep(5)
        
        logger.error(f"❌ Timeout waiting for enrichment")
        return False
    
    async def fetch_enriched_json(self, poster_id: str) -> Optional[dict]:
        """
        Fetch enriched poster data from database.
        
        @param poster_id: Poster UUID
        @type poster_id: str
        @return: Enriched data or None
        @rtype: Optional[dict]
        """
        logger.info("=" * 80)
        logger.info("STEP 3: FETCH ENRICHED DATA")
        logger.info("=" * 80)
        logger.info(f"📦 Compiling data for poster: {poster_id}")
        logger.info("")
        
        try:
            async with self.db_pool.acquire() as conn:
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
                    logger.error(f"❌ Poster not found: {poster_id}")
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
                    entity_data['social_media'] = entity['social_media'] if isinstance(entity['social_media'], dict) else json.loads(entity['social_media'])
                else:
                    entity_data['social_media'] = {}
                
                # Add provider-specific data if present
                if entity['google_places']:
                    entity_data['google_places'] = entity['google_places'] if isinstance(entity['google_places'], dict) else json.loads(entity['google_places'])
                
                if entity['spotify']:
                    entity_data['spotify'] = entity['spotify'] if isinstance(entity['spotify'], dict) else json.loads(entity['spotify'])
                
                # Add google_cse enrichment_data
                if entity['google_cse']:
                    entity_data['enrichment_data'] = entity['google_cse'] if isinstance(entity['google_cse'], dict) else json.loads(entity['google_cse'])
                
                compiled["entities"].append(entity_data)
            
            logger.info(f"✅ Data compiled successfully!")
            logger.info(f"   Entities: {len(compiled['entities'])}")
            logger.info(f"   Events: {len(compiled['events'])}")
            logger.info("")
            
            return compiled
            
        except Exception as e:
            logger.error(f"❌ Failed to fetch enriched data: {e}", exc_info=True)
            return None
    
    async def save_output(self, enriched_data: dict, image_path: str) -> Path:
        """
        Save enriched JSON to outputs folder.
        
        @param enriched_data: Complete enrichment result
        @type enriched_data: dict
        @param image_path: Original image path
        @type image_path: str
        @return: Output file path
        @rtype: Path
        """
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        image_name = Path(image_path).stem
        output_filename = f"cloud_pipeline_{image_name}_{timestamp}.json"
        output_path = Path(__file__).parent.parent / "outputs" / output_filename
        
        # Ensure outputs directory exists
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        # Save JSON
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(enriched_data, f, indent=2, ensure_ascii=False)
        
        logger.info(f"💾 Saved to: {output_path}")
        logger.info("")
        
        return output_path
    
    async def run_complete_test(self, image_path: str) -> bool:
        """
        Run complete cloud pipeline test.
        
        @param image_path: Path to poster image
        @type image_path: str
        @return: Success status
        @rtype: bool
        """
        overall_start = time.time()
        
        # Step 1: Upload to Ingestion API
        success, gcs_path, ingestion_result = await self.upload_poster(image_path)
        
        if not success:
            logger.error("❌ Pipeline failed at ingestion stage")
            return False
        
        # Wait a moment for DB commit
        await asyncio.sleep(2)
        
        # Find poster in database
        poster_record = await self.find_poster_in_db(gcs_path)
        
        if not poster_record:
            logger.error(f"❌ Could not find poster in database: {gcs_path}")
            return False
        
        poster_id = poster_record['poster_id']
        logger.info(f"📋 Poster ID: {poster_id}")
        logger.info("")
        
        # Step 2: Trigger enrichment
        success = await self.trigger_enrichment()
        
        if not success:
            logger.error("❌ Failed to trigger enrichment")
            return False
        
        # Wait for enrichment to complete
        success = await self.wait_for_enrichment(poster_id, timeout=180)
        
        if not success:
            logger.error("❌ Enrichment did not complete")
            return False
        
        # Step 3: Fetch enriched data
        enriched_data = await self.fetch_enriched_json(poster_id)
        
        if not enriched_data:
            logger.error("❌ Failed to fetch enriched data")
            return False
        
        # Save output
        output_path = await self.save_output(enriched_data, image_path)
        
        # Final summary
        overall_time = time.time() - overall_start
        
        logger.info("=" * 80)
        logger.info("✅ CLOUD PIPELINE TEST COMPLETE!")
        logger.info("=" * 80)
        logger.info("")
        logger.info(f"⏱️  Total time: {overall_time:.2f}s")
        logger.info(f"📄 Output: {output_path}")
        logger.info("")
        logger.info("Summary:")
        logger.info(f"  ✅ Poster uploaded to Cloud Storage")
        logger.info(f"  ✅ Enrichment completed successfully")
        logger.info(f"  ✅ Entities enriched: {len(enriched_data.get('entities', []))}")
        logger.info(f"  ✅ Events extracted: {len(enriched_data.get('events', []))}")
        logger.info("")
        
        # Show sample entities
        entities = enriched_data.get('entities', [])
        if entities:
            logger.info("Top enriched entities:")
            for i, entity in enumerate(entities[:5], 1):
                name = entity.get('name', 'Unknown')
                entity_type = entity.get('entity_type', 'Unknown')
                has_spotify = bool(entity.get('spotify', {}).get('url'))
                has_description = bool(entity.get('description'))
                
                status = "🎵" if has_spotify else ("📝" if has_description else "⚪")
                logger.info(f"  {status} {i}. {name} ({entity_type})")
        
        logger.info("")
        logger.info("🎉 Cloud pipeline verified successfully!")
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
    
    # Create tester
    tester = CloudPipelineTester()
    
    try:
        # Initialize
        await tester.initialize()
        
        # Run complete test
        success = await tester.run_complete_test(image_path)
        
        return 0 if success else 1
        
    except Exception as e:
        logger.error(f"❌ Pipeline error: {e}", exc_info=True)
        return 1
        
    finally:
        # Cleanup
        await tester.shutdown()


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))

