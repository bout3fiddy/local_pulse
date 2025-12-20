"""
Stage 1 Ingestion Processor - Fast Lane

Purpose:
    Stage 1 of the 3-stage pipeline: SSCD deduplication, QR decode, and storage.
    No vision analysis, no LLM fallback for QR.
    
Architecture:
    1. SSCD embedding extraction (FIRST STEP)
    2. Duplicate check using cosine similarity
    3. QR code detection (QReader only, NO LLM fallback)
    4. Store poster with metadata and status='pending_pre_enrichment'
    5. Trigger pre-enrichment via Pub/Sub (or skip in LOCAL_MODE)
    
Critical Changes from Previous Version:
    - Removed vision analysis (moved to Stage 2 pre-enrichment)
    - Removed LLM QR fallback (QReader only)
    - SSCD deduplication is now the FIRST step
    - New user input fields: user_provided_url, location_hint, extra_context, ticketing_url
    - Status set to 'pending_pre_enrichment' instead of 'pending_enrichment'
"""

import hashlib
import json
import logging
import os
import tempfile
import time
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import List, Optional, Tuple, Dict, Any

import asyncpg
import numpy as np
from pgvector.asyncpg import register_vector

from apps.ingestion.core.storage import get_storage_backend
from apps.ingestion.extractors.sscd_extractor import SSCDExtractor
from apps.ingestion.extractors.qr_decoder import decode_qr_with_qreader

logger = logging.getLogger(__name__)


@dataclass
class IngestionMetadata:
    """
    Metadata provided by user during upload.
    
    @param user_provided_urls: List of user-provided website URLs
    @param location_hint: Location hint for venue resolution
    @param extra_context: Additional context about the event
    @param ticketing_url: Ticketing/purchase URL
    @param uploaded_by: Email address of the user who uploaded the poster
    """
    user_provided_urls: Optional[List[str]] = None
    location_hint: Optional[str] = None
    extra_context: Optional[str] = None
    ticketing_url: Optional[str] = None
    uploaded_by: Optional[str] = None


@dataclass
class ProcessingResult:
    """
    Result container for Stage 1 processing pipeline.
    
    @param accepted: Whether poster was accepted
    @param poster_id: UUID if created
    @param rejection_reason: Why rejected if not accepted
    @param is_duplicate: Whether duplicate detected
    @param duplicate_poster_id: ID of existing duplicate
    @param existing_event_url: URL to existing duplicate event (NEW)
    @param sscd_similarity: Similarity score if duplicate
    @param processing_time: Total processing time
    @param qr_url: Detected QR URL if present
    @param event_title: Event title (None in Stage 1, populated in Stage 2)
    @param venue_name: Venue name (None in Stage 1, populated in Stage 2)
    @param vision_completed: Whether vision analysis completed (always False in Stage 1)
    """
    accepted: bool
    poster_id: Optional[str] = None
    rejection_reason: Optional[str] = None
    is_duplicate: bool = False
    duplicate_poster_id: Optional[str] = None
    existing_event_url: Optional[str] = None
    sscd_similarity: Optional[float] = None
    processing_time: float = 0.0
    qr_url: Optional[str] = None
    event_title: Optional[str] = None  # Populated in Stage 2 pre-enrichment
    venue_name: Optional[str] = None  # Populated in Stage 2 pre-enrichment
    vision_completed: bool = False  # Stage 1 doesn't do vision, always False


class CombinedProcessor:
    """
    Stage 1 ingestion processor.
    
    Simplified pipeline: SSCD dedupe → QR decode → store.
    No vision analysis, no LLM fallback.
    """
    
    def __init__(self, db_pool: asyncpg.Pool, config):
        """
        Initialize Stage 1 processor.
        
        @param db_pool: Database connection pool
        @param config: Configuration object
        """
        self.db_pool = db_pool
        self.config = config
        
        # Initialize deduplication component
        self.sscd_extractor = SSCDExtractor(model_name="resnet50")
        self.storage_backend = get_storage_backend()
        
        # Statistics
        self.stats = {
            'total_processed': 0,
            'accepted': 0,
            'rejected_duplicate': 0,
            'qr_detected': 0
        }
        
        logger.info("🚀 Stage 1 processor initialized")
        logger.info(f"   Deduplication: SSCD ResNet50 (threshold: {config.similarity_threshold})")
        logger.info("   QR: QReader only (no LLM fallback)")
        storage_type = "Local filesystem" if os.getenv("LOCAL_MODE") == "true" else ("GCS" if os.getenv("GCS_BUCKET_NAME") else "Local filesystem")
        logger.info(f"   Storage: {storage_type}")
    
    async def process_image(
        self,
        image_path: str,
        metadata: Optional[Dict[str, Any]] = None
    ) -> ProcessingResult:
        """
        Process new poster image through Stage 1 pipeline.
        
        Pipeline:
        1. Extract SSCD embedding
        2. Check for duplicates
        3. If unique: store file, decode QR, persist to DB
        4. Trigger pre-enrichment (or skip in LOCAL_MODE)
        
        @param image_path: Path to poster image file
        @param metadata: Optional dict with user_provided_url, location_hint, etc.
        @return: ProcessingResult with pipeline status
        """
        logger.info(f"📸 Processing image: {image_path}")
        start_time = time.time()
        
        # Parse metadata
        uploaded_by_value = metadata.get('uploaded_by') if metadata else None
        ingestion_metadata = IngestionMetadata(
            user_provided_urls=metadata.get('user_provided_urls') if metadata else None,
            location_hint=metadata.get('location_hint') if metadata else None,
            extra_context=metadata.get('extra_context') if metadata else None,
            ticketing_url=metadata.get('ticketing_url') if metadata else None,
            uploaded_by=uploaded_by_value
        )
        
        # Log uploaded_by for debugging
        if uploaded_by_value:
            logger.info(f"👤 Uploaded by: {uploaded_by_value}")
        else:
            logger.warning("⚠️  No uploaded_by email provided in metadata")
        
        # Validate image exists
        if not Path(image_path).exists():
            logger.error(f"❌ Image not found: {image_path}")
            return ProcessingResult(
                accepted=False,
                rejection_reason=f"Image file not found: {image_path}",
                processing_time=time.time() - start_time
            )
        
        try:
            # Step 1: Extract SSCD embedding (FIRST STEP)
            logger.info("🎨 Step 1: Extracting SSCD embedding...")
            embedding_result = self.sscd_extractor.extract_embedding(image_path)
            logger.info(f"✅ Embedding extracted ({embedding_result.processing_time:.3f}s)")
            
            # Step 2: Check for duplicates
            logger.info("🔍 Step 2: Checking for duplicates...")
            similar_poster = await self._find_similar(embedding_result.embedding)
            
            if similar_poster:
                duplicate_id, similarity = similar_poster
                logger.info(f"🔄 Duplicate detected: poster_id={duplicate_id}, similarity={similarity:.3f}")
                
                # Get existing event URL for duplicate
                existing_url = await self._get_poster_event_url(duplicate_id)
                
                self.stats['rejected_duplicate'] += 1
                self.stats['total_processed'] += 1
                
                return ProcessingResult(
                    accepted=False,
                    is_duplicate=True,
                    duplicate_poster_id=duplicate_id,
                    existing_event_url=existing_url,
                    sscd_similarity=similarity,
                    rejection_reason=f"Duplicate poster (similarity: {similarity:.1%})",
                    processing_time=time.time() - start_time
                )
            
            # Step 3: Store poster file
            logger.info("💾 Step 3: Storing poster...")
            embedding_hash = hashlib.md5(embedding_result.embedding.tobytes()).hexdigest()[:8]
            stored_path = self._store_poster(image_path, embedding_hash)
            logger.info(f"✅ Stored: {stored_path}")
            
            # Step 4: QR code detection (QReader only, NO LLM fallback)
            logger.info("🔍 Step 4: Detecting QR codes...")
            qr_url = decode_qr_with_qreader(image_path)
            if qr_url:
                logger.info(f"✅ QR detected: {qr_url}")
                self.stats['qr_detected'] += 1
            else:
                logger.info("ℹ️  No QR code found")
            
            # Step 5: Store to database with status='pending_pre_enrichment'
            logger.info("💾 Step 5: Storing to database...")
            poster_id = await self._store_to_database(
                stored_path=stored_path,
                embedding=embedding_result.embedding,
                qr_url=qr_url,
                metadata=ingestion_metadata,
                processing_time=time.time() - start_time
            )
            logger.info(f"✅ Database stored: poster_id={poster_id}")
            
            self.stats['accepted'] += 1
            self.stats['total_processed'] += 1
            
            # Step 6: Trigger pre-enrichment via Pub/Sub (or skip in LOCAL_MODE)
            await self._trigger_enrichment_pubsub(poster_id)
            
            return ProcessingResult(
                accepted=True,
                poster_id=poster_id,
                processing_time=time.time() - start_time,
                qr_url=qr_url
            )
            
        except Exception as e:
            logger.error(f"❌ Pipeline failed: {e}", exc_info=True)
            self.stats['total_processed'] += 1
            return ProcessingResult(
                accepted=False,
                rejection_reason=f"Pipeline error: {str(e)}",
                processing_time=time.time() - start_time
            )
    
    async def _find_similar(self, embedding: np.ndarray) -> Optional[Tuple[str, float]]:
        """
        Find similar poster in database using cosine similarity.
        
        @param embedding: Query embedding (2048-dim normalized)
        @return: Tuple of (poster_id, similarity) if similar found
        """
        query = """
            SELECT poster_id, sscd_embedding
            FROM posters
            WHERE sscd_embedding IS NOT NULL
        """
        
        async with self.db_pool.acquire() as conn:
            # Register pgvector type adapter for this connection - required for vector deserialization
            try:
                # Find which schema the vector type is in (Supabase often uses 'extensions')
                vector_schema = await conn.fetchval("""
                    SELECT n.nspname
                    FROM pg_type t
                    JOIN pg_namespace n ON n.oid = t.typnamespace
                    WHERE t.typname = 'vector'
                    LIMIT 1
                """)
                
                if vector_schema:
                    await register_vector(conn, schema=vector_schema)
                else:
                    await register_vector(conn)
            except Exception as reg_error:
                logger.error(f"Failed to register pgvector adapter in _find_similar: {reg_error}", exc_info=True)
                raise RuntimeError(f"Failed to register pgvector adapter - cannot query embeddings: {reg_error}") from reg_error
            
            rows = await conn.fetch(query)
        
        if not rows:
            return None
        
        best_match = None
        best_similarity = 0.0
        
        for row in rows:
            poster_id = str(row['poster_id'])
            
            # Handle both list and string representations of embeddings
            embedding_data = row['sscd_embedding']
            if isinstance(embedding_data, str):
                # Parse JSON string to list
                embedding_data = json.loads(embedding_data)
            stored_embedding = np.array(embedding_data, dtype=np.float32)
            
            similarity = float(np.dot(embedding, stored_embedding))
            
            if similarity > best_similarity:
                best_similarity = similarity
                best_match = poster_id
        
        if best_similarity >= self.config.similarity_threshold:
            return best_match, best_similarity
        
        return None
    
    async def _get_poster_event_url(self, poster_id: str) -> Optional[str]:
        """
        Get event URL for an existing poster.
        
        @param poster_id: UUID of poster
        @return: Event URL or None
        """
        site_url = os.getenv("SITE_URL", "https://www.localpulse.nl")
        return f"{site_url}/event/{poster_id}/"
    
    def _store_poster(self, image_path: str, embedding_hash: str) -> str:
        """
        Store poster using configured backend.
        
        @param image_path: Path to poster image
        @param embedding_hash: Hash for filename
        @return: Stored path/URI
        """
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        file_extension = Path(image_path).suffix
        filename = f"{timestamp}_{embedding_hash}{file_extension}"
        # destination_key should be relative to storage_dir base (not include storage_dir prefix)
        destination_key = f"accepted/{filename}"
        
        return self.storage_backend.store_file(str(image_path), destination_key)
    
    async def _store_to_database(
        self,
        stored_path: str,
        embedding: np.ndarray,
        qr_url: Optional[str],
        metadata: IngestionMetadata,
        processing_time: float
    ) -> str:
        """
        Store poster to database with Stage 1 metadata.
        
        @param stored_path: Path to stored poster
        @param embedding: SSCD embedding
        @param qr_url: QR URL if detected
        @param metadata: User-provided metadata
        @param processing_time: Total processing time
        @return: Created poster_id
        """
        time_interval = timedelta(seconds=processing_time)
        embedding_list = embedding.tolist()
        
        async with self.db_pool.acquire() as conn:
            # Register pgvector type adapter for this connection - CRITICAL for vector inserts
            try:
                # Find which schema the vector type is in (Supabase often uses 'extensions')
                vector_schema = await conn.fetchval("""
                    SELECT n.nspname
                    FROM pg_type t
                    JOIN pg_namespace n ON n.oid = t.typnamespace
                    WHERE t.typname = 'vector'
                    LIMIT 1
                """)
                
                if vector_schema:
                    await register_vector(conn, schema=vector_schema)
                else:
                    await register_vector(conn)
            except Exception as reg_error:
                logger.error(f"Failed to register pgvector adapter: {reg_error}", exc_info=True)
                raise RuntimeError(f"Failed to register pgvector adapter - cannot insert embeddings: {reg_error}") from reg_error
            
            # Check if poster with this text_hash already exists
            embedding_bytes = embedding.tobytes()
            text_hash = hashlib.md5(embedding_bytes).hexdigest()
            existing_poster_id = await conn.fetchval(
                "SELECT poster_id FROM posters WHERE text_hash = $1",
                text_hash
            )
            
            if existing_poster_id:
                logger.warning(f"⚠️  Poster with text_hash already exists (poster_id={existing_poster_id}), updating...")
                poster_id = existing_poster_id
                
                # Update existing poster with new metadata
                logger.info(f"📝 Updating existing poster with uploaded_by={metadata.uploaded_by}")
                await conn.execute("""
                    UPDATE posters SET
                        file_path = $1,
                        user_provided_urls = $2,
                        location_hint = $3,
                        extra_context = $4,
                        ticketing_url = $5,
                        status = $6,
                        uploaded_by = COALESCE($7, uploaded_by),
                        updated_at = NOW()
                    WHERE poster_id = $8
                """, stored_path, metadata.user_provided_urls, metadata.location_hint,
                    metadata.extra_context, metadata.ticketing_url, 'pending_pre_enrichment', 
                    metadata.uploaded_by, poster_id)
                
                # Verify uploaded_by was updated correctly
                if metadata.uploaded_by:
                    stored_uploaded_by = await conn.fetchval(
                        "SELECT uploaded_by FROM posters WHERE poster_id = $1",
                        poster_id
                    )
                    if stored_uploaded_by != metadata.uploaded_by:
                        logger.error(
                            f"❌ uploaded_by mismatch after UPDATE! Expected '{metadata.uploaded_by}', "
                            f"but stored '{stored_uploaded_by}'"
                        )
                    else:
                        logger.info(f"✅ Verified uploaded_by updated correctly: {stored_uploaded_by}")
            else:
                # Insert new poster record
                logger.info(f"📝 Inserting new poster with uploaded_by={metadata.uploaded_by}")
                poster_query = """
                    INSERT INTO posters (
                        text_hash, file_path, processing_date, total_processing_time,
                        vision_model, enrichment_providers, status,
                        sscd_embedding, embedding_model, embedding_extracted_at,
                        user_provided_urls, location_hint, extra_context, ticketing_url,
                        region, website_url, uploaded_by
                    ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14, $15, $16, $17)
                    RETURNING poster_id
                """
                
                poster_id = await conn.fetchval(
                    poster_query,
                    text_hash,
                    stored_path,
                    datetime.now(),
                    time_interval,
                    "pending",  # vision_model - placeholder, will be set in Stage 2
                    [],
                    "pending_pre_enrichment",  # NEW status
                    embedding_list,  # Store as list - pgvector column type requires list/array
                    "resnet50",
                    datetime.now(),
                    metadata.user_provided_urls,
                    metadata.location_hint,
                    metadata.extra_context,
                    metadata.ticketing_url,
                    'NL',  # Default region
                    qr_url,  # Store QR URL in website_url field
                    metadata.uploaded_by  # Store uploader email
                )
                
                # Verify uploaded_by was stored correctly
                if metadata.uploaded_by:
                    stored_uploaded_by = await conn.fetchval(
                        "SELECT uploaded_by FROM posters WHERE poster_id = $1",
                        poster_id
                    )
                    if stored_uploaded_by != metadata.uploaded_by:
                        logger.error(
                            f"❌ uploaded_by mismatch! Expected '{metadata.uploaded_by}', "
                            f"but stored '{stored_uploaded_by}'"
                        )
                    else:
                        logger.info(f"✅ Verified uploaded_by stored correctly: {stored_uploaded_by}")
        
        logger.info(f"💾 Created/updated poster_id={poster_id} with status='pending_pre_enrichment'")
        return str(poster_id)
    
    async def _trigger_enrichment_pubsub(self, poster_id: str):
        """
        Trigger pre-enrichment via Cloud Pub/Sub.
        
        In LOCAL_MODE, calls pre-enrichment synchronously.
        
        @param poster_id: UUID of poster to enrich
        """
        if os.getenv("LOCAL_MODE") == "true":
            logger.info(f"🏠 LOCAL_MODE: Triggering full enrichment pipeline synchronously for poster {poster_id}")
            try:
                from apps.enrichment.pre_enrichment import PreEnrichmentProcessor
                from apps.enrichment.deep_enrichment import DeepEnrichmentProcessor
                from apps.enrichment.config import load_config
                
                # Get database pool (reuse the one from CombinedProcessor)
                enrichment_config = load_config()
                
                # Stage 2: Pre-enrichment
                pre_processor = PreEnrichmentProcessor(self.db_pool, enrichment_config)
                pre_result = await pre_processor.process(poster_id)
                
                if pre_result.success:
                    logger.info(f"✅ Pre-enrichment completed for {poster_id} ({pre_result.processing_time:.2f}s)")
                    
                    # Stage 3: Deep enrichment
                    try:
                        deep_processor = DeepEnrichmentProcessor(self.db_pool, enrichment_config)
                        deep_result = await deep_processor.process(poster_id)
                        
                        if deep_result.success:
                            logger.info(f"✅ Deep enrichment completed for {poster_id} ({deep_result.processing_time:.2f}s, {deep_result.entities_enriched} entities)")
                        else:
                            logger.warning(f"⚠️  Deep enrichment failed for {poster_id}: {deep_result.error}")
                            logger.info(f"   Poster is still enriched (Stage 2 complete)")
                    except Exception as e:
                        logger.warning(f"⚠️  Deep enrichment error for {poster_id}: {e}")
                        logger.info(f"   Poster is still enriched (Stage 2 complete)")
                else:
                    logger.warning(f"⚠️  Pre-enrichment failed for {poster_id}: {pre_result.error}")
            except Exception as e:
                logger.error(f"❌ Failed to trigger enrichment in LOCAL_MODE: {e}", exc_info=True)
                logger.info(f"   Poster {poster_id} stored with status='pending_pre_enrichment'")
                logger.info(f"   You can manually trigger enrichment later")
            return
        
        try:
            from google.cloud import pubsub_v1
            
            project_id = os.getenv('GCP_PROJECT_ID', 'localpulse-469114')
            topic_name = os.getenv('ENRICHMENT_TOPIC', 'poster-enrichment')
            
            publisher = pubsub_v1.PublisherClient()
            topic_path = publisher.topic_path(project_id, topic_name)
            
            # Publish message with poster_id as attribute
            future = publisher.publish(
                topic_path,
                b'',  # Empty data payload
                poster_id=poster_id  # Metadata attribute
            )
            
            # Wait for publish to complete (usually <10ms)
            message_id = future.result(timeout=2.0)
            
            logger.info(f"✅ Published to Pub/Sub: poster_id={poster_id}, message_id={message_id}")
            
        except Exception as e:
            logger.warning(f"⚠️  Pub/Sub trigger failed: {e}")
            logger.info(f"   Poster {poster_id} stored with status='pending_pre_enrichment'")
            logger.info(f"   Will be picked up by polling backup or manual trigger")
    
    async def _get_local_path(self, file_path: str) -> str:
        """
        Get local path to file, downloading from GCS if needed.
        
        @param file_path: Local or GCS path
        @return: Local file path
        """
        if file_path.startswith('gs://'):
            from google.cloud import storage
            
            logger.info(f"Downloading from GCS: {file_path}")
            
            bucket_name = file_path.split('/')[2]
            blob_path = '/'.join(file_path.split('/')[3:])
            
            client = storage.Client()
            bucket = client.bucket(bucket_name)
            blob = bucket.blob(blob_path)
            
            temp_file = tempfile.NamedTemporaryFile(delete=False, suffix='.jpg')
            try:
                blob.download_to_filename(temp_file.name)
                temp_file.close()
                return temp_file.name
            except Exception as e:
                # Cleanup if download fails
                if os.path.exists(temp_file.name):
                    os.unlink(temp_file.name)
                logger.error(f"❌ Failed to download from GCS to {temp_file.name}: {e}")
                raise
        else:
            return file_path
    
    def get_stats(self) -> dict:
        """Get processing statistics."""
        return self.stats.copy()
