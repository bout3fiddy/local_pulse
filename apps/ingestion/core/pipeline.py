"""
Poster Ingestion Pipeline - Detection, Cropping, and Deduplication

Purpose:
    Ingests poster images with two-stage filtering:
    1. Moondream poster detection + cropping (exact boundaries, no padding)
    2. SSCD duplicate detection on cropped image (100% accuracy)
    
    This pipeline ensures only unique, cleanly-cropped posters are accepted
    for enrichment. Filters out: images without posters, surrounding text artifacts,
    and duplicate submissions. Assumes all detected posters are event posters.

Critical Components:
    - PosterIngestionPipeline: Main pipeline orchestrator
    - MoondreamPosterDetector: Detect and crop posters (Step 1)
    - SSCDDeduplicationChecker: Duplicate detection (Step 2)
    - PosterStorageManager: Local image storage for cropped posters
    - IngestionResult: Rich result container with statistics

Navigation:
    - PosterIngestionPipeline.ingest(): Main entry point
    - Step 1: Poster detection and cropping (reject if no poster found)
    - Step 2: SSCD embedding extraction on cropped image
    - Step 3: Duplicate detection (reject duplicates)
    - Step 4-5: Storage of cropped image and database insertion

Design Decisions:
    - Moondream /detect API for "event poster" detection (free tier: 5000/day)
    - Cropping to exact boundaries (no padding)
    - Cropping prevents models from reading surrounding text (addresses LLM leakage)
    - SSCD ResNet50 embeddings for duplicate detection (100% F1 score)
    - Cosine similarity threshold: 0.80 (optimal from testing)
    - Total processing: ~7.5s per image (7s detection/crop + 0.3s SSCD + 0.2s storage)
    - Stores cropped images only (not originals) for enrichment
    - Local filesystem storage (no cloud dependencies for images)
"""

import hashlib
import logging
import os
import shutil
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional, Tuple

import numpy as np
from asyncpg import Pool

from apps.ingestion.core.storage import get_storage_backend
from apps.ingestion.extractors.sscd_extractor import SSCDExtractor

# Moondream detector is optional (removed in new architecture)
try:
    from apps.ingestion.extractors.moondream_detector import MoondreamPosterDetector
except ImportError:
    MoondreamPosterDetector = None  # Type: ignore

logger = logging.getLogger(__name__)


@dataclass
class IngestionResult:
    """
    Result container for poster ingestion with comprehensive metadata.
    
    @param accepted: Whether poster was accepted (unique poster) or rejected
    @param is_event_poster: Always True (assumes all detected posters are events)
    @param sscd_similarity: Cosine similarity to closest match (if duplicate)
    @param duplicate_poster_id: ID of existing poster if duplicate found
    @param stored_path: Local path where unique poster was stored
    @param processing_time: Total processing time in seconds
    @param rejection_reason: Explanation if poster was rejected
    """
    accepted: bool
    is_event_poster: Optional[bool] = None
    sscd_similarity: Optional[float] = None
    duplicate_poster_id: Optional[str] = None
    stored_path: Optional[str] = None
    processing_time: float = 0.0
    rejection_reason: Optional[str] = None


class PosterStorageManager:
    """
    Manages poster storage (Cloud Storage or local filesystem).
    """
    
    def __init__(self, storage_base_dir: str = "storage/posters"):
        """
        Initialize storage manager with automatic backend detection.
        
        @param storage_base_dir: Base directory for poster storage (or GCS path prefix)
        """
        self.storage_backend = get_storage_backend()
        self.base_path = storage_base_dir
        
        logger.info(f"📁 Poster storage initialized: {type(self.storage_backend).__name__}")
    
    def store_poster(self, image_path: str, embedding_hash: str) -> str:
        """
        Store poster image using configured backend.
        
        @param image_path: Path to source image
        @param embedding_hash: Short hash for unique identification
        @return: Path/URI to stored image
        """
        source_path = Path(image_path)
        
        if not source_path.exists():
            raise FileNotFoundError(f"Source image not found: {image_path}")
        
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        file_extension = source_path.suffix
        
        filename = f"{timestamp}_{embedding_hash}{file_extension}"
        destination_key = f"{self.base_path}/accepted/{filename}"
        
        stored_path = self.storage_backend.store_file(str(source_path), destination_key)
        logger.info(f"📥 Poster stored: {stored_path}")
        
        return stored_path
    
    def get_storage_stats(self) -> dict:
        """
        Get statistics about stored posters.
        
        @return: Dictionary with storage statistics
        """
        # Return basic stats - actual count would require GCS API call
        return {
            "storage_backend": type(self.storage_backend).__name__,
            "storage_path": self.base_path,
        }


class SSCDDeduplicationChecker:
    """
    SSCD-based duplicate detection with database similarity search.
    """
    
    def __init__(self, db_pool: Pool, similarity_threshold: float = 0.90):
        """
        Initialize SSCD deduplication checker.
        
        @param db_pool: Database connection pool
        @param similarity_threshold: Cosine similarity threshold (0.78-0.85 typical)
        """
        self.db_pool = db_pool
        self.similarity_threshold = similarity_threshold
        logger.info(f"🔍 SSCD deduplication initialized (threshold: {similarity_threshold})")
    
    async def find_similar(self, embedding: np.ndarray) -> Optional[Tuple[str, float]]:
        """
        Find similar poster in database using cosine similarity.
        
        Uses pgvector for database-native similarity search when available.
        Falls back to Python-based search for non-pgvector databases.
        
        @param embedding: Query embedding (2048-dim normalized)
        @return: Tuple of (poster_id, similarity) if similar found, None otherwise
        """
        # Try pgvector-native search first (much faster for large datasets)
        try:
            result = await self._find_similar_pgvector(embedding)
            if result:
                return result
            return None
        except Exception as e:
            # If pgvector fails (not installed or wrong column type), fall back to Python
            if "vector" in str(e).lower() or "operator" in str(e).lower():
                logger.info("pgvector not available, using Python-based similarity search")
                return await self._find_similar_python(embedding)
            raise
    
    async def _find_similar_pgvector(self, embedding: np.ndarray) -> Optional[Tuple[str, float]]:
        """
        Find similar poster using pgvector cosine distance operator.
        
        Uses <=> operator (cosine distance). Similarity = 1 - distance.
        No index needed - sequential scan is fine for moderate dataset sizes.
        
        @param embedding: Query embedding (2048-dim normalized)
        @return: Tuple of (poster_id, similarity) if similar found, None otherwise
        """
        embedding_list = embedding.tolist()
        
        # pgvector cosine distance: <=> returns distance (0 = identical, 2 = opposite)
        # Convert to similarity: similarity = 1 - (distance / 2) for normalized vectors
        # But for normalized vectors, cosine similarity = 1 - cosine_distance
        query = """
            SELECT 
                poster_id,
                1 - (sscd_embedding <=> $1::vector) as similarity
            FROM posters
            WHERE sscd_embedding IS NOT NULL
            ORDER BY sscd_embedding <=> $1::vector
            LIMIT 1
        """
        
        async with self.db_pool.acquire() as conn:
            row = await conn.fetchrow(query, str(embedding_list))
        
        if not row:
            logger.debug("No existing posters with embeddings in database")
            return None
        
        poster_id = str(row['poster_id'])
        similarity = float(row['similarity'])
        
        if similarity >= self.similarity_threshold:
            logger.info(f"🔄 Similar poster found (pgvector): poster_id={poster_id}, similarity={similarity:.3f}")
            return poster_id, similarity
        
        logger.debug(f"✅ No similar poster found (pgvector) (best: {similarity:.3f} < {self.similarity_threshold})")
        return None
    
    async def _find_similar_python(self, embedding: np.ndarray) -> Optional[Tuple[str, float]]:
        """
        Find similar poster using Python-based cosine similarity (fallback).
        
        Fetches all embeddings and computes similarity in Python.
        Used when pgvector is not available.
        
        @param embedding: Query embedding (2048-dim normalized)
        @return: Tuple of (poster_id, similarity) if similar found, None otherwise
        """
        query = """
            SELECT poster_id, sscd_embedding
            FROM posters
            WHERE sscd_embedding IS NOT NULL
        """
        
        async with self.db_pool.acquire() as conn:
            rows = await conn.fetch(query)
        
        if not rows:
            logger.debug("No existing posters with embeddings in database")
            return None
        
        # Compute cosine similarity with each existing embedding
        best_match = None
        best_similarity = 0.0
        
        for row in rows:
            poster_id = str(row['poster_id'])
            stored_embedding = np.array(row['sscd_embedding'], dtype=np.float32)
            
            # Cosine similarity (embeddings are already normalized)
            similarity = float(np.dot(embedding, stored_embedding))
            
            if similarity > best_similarity:
                best_similarity = similarity
                best_match = poster_id
        
        if best_similarity >= self.similarity_threshold:
            logger.info(f"🔄 Similar poster found (Python): poster_id={best_match}, similarity={best_similarity:.3f}")
            return best_match, best_similarity
        
        logger.debug(f"✅ No similar poster found (Python) (best: {best_similarity:.3f} < {self.similarity_threshold})")
        return None
    
    async def store_with_embedding(
        self,
        stored_path: str,
        embedding: np.ndarray,
        processing_time: float
    ) -> str:
        """
        Store poster metadata with SSCD embedding in database.
        
        @param stored_path: Path to stored image file
        @param embedding: SSCD embedding (2048-dim)
        @param processing_time: Total processing time in seconds
        @return: Created poster_id
        """
        embedding_list = embedding.tolist()
        
        # Generate hash from embedding for text_hash column
        embedding_bytes = embedding.tobytes()
        text_hash = hashlib.md5(embedding_bytes).hexdigest()
        
        query = """
            INSERT INTO posters (
                text_hash, file_path, processing_date, total_processing_time,
                vision_model, enrichment_providers, status, vision_status,
                sscd_embedding, embedding_model, embedding_extracted_at
            ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11)
            RETURNING poster_id
        """
        
        time_interval = timedelta(seconds=processing_time)
        
        async with self.db_pool.acquire() as conn:
            poster_id = await conn.fetchval(
                query,
                text_hash,
                stored_path,
                datetime.now(),
                time_interval,
                "moondream",  # Actual vision model used for detection
                [],
                "pending_enrichment",  # Legacy status field (for backwards compatibility)
                "pending_vision",  # New vision_status field for three-stage pipeline
                embedding_list,
                "resnet50",
                datetime.now()
            )
        
        logger.info(f"💾 Stored poster with embedding: poster_id={poster_id}")
        return str(poster_id)


class PosterIngestionPipeline:
    """
    Main pipeline for ingesting posters with detection + deduplication.
    
    Two-stage filtering:
    1. Moondream poster detection and cropping (~7s per image)
    2. SSCD duplicate detection (100% F1 score, ~0.3s per image)
    
    Total processing: ~7.5s per image.
    Assumes all detected posters are event posters.
    """
    
    def __init__(
        self,
        db_pool: Pool,
        storage_dir: str = "storage/posters",
        similarity_threshold: float = 0.90,
        moondream_api_key: Optional[str] = None
    ):
        """
        Initialize ingestion pipeline with detection and deduplication.
        
        @param db_pool: Database connection pool
        @param storage_dir: Base directory for poster storage
        @param similarity_threshold: SSCD similarity threshold (0.78-0.85 recommended)
        @param moondream_api_key: Moondream API key (uses MOONDREAM_API_KEY env var if None)
        """
        self.db_pool = db_pool
        self.similarity_threshold = similarity_threshold
        
        # Poster detection and cropping (Step 1)
        # Use volume mount path for poster crops
        # Note: Moondream detector removed in new architecture - this pipeline is legacy
        crops_dir = os.path.join(storage_dir, "poster_crops")
        if MoondreamPosterDetector is None:
            raise ImportError("MoondreamPosterDetector not available - use CombinedProcessor for new architecture")
        self.poster_detector = MoondreamPosterDetector(
            api_key=moondream_api_key or os.getenv('MOONDREAM_API_KEY'),
            storage_dir=crops_dir
        )
        
        # SSCD extractor (Step 2)
        self.sscd_extractor = SSCDExtractor(model_name="resnet50")
        
        # Storage and deduplication
        self.storage_manager = PosterStorageManager(storage_dir)
        self.dedup_checker = SSCDDeduplicationChecker(db_pool, similarity_threshold)
        
        # Statistics
        self.stats = {
            'total_ingested': 0,
            'accepted': 0,
            'rejected': 0,
            'rejected_no_poster': 0,
            'rejected_duplicate': 0,
            'total_processing_time': 0.0
        }
        
        logger.info("🚀 Ingestion pipeline initialized")
        logger.info("   1. Poster detection: Moondream /detect (no padding)")
        logger.info(f"   2. Duplicate detection: SSCD (threshold: {similarity_threshold})")
    
    async def ingest(self, image_path: str) -> IngestionResult:
        """
        Ingest a single poster image with detection and deduplication.
        
        Pipeline steps:
        1. Moondream poster detection and cropping (reject if no poster found)
        2. SSCD embedding extraction on cropped image
        3. Duplicate detection (reject duplicates)
        4. Storage of cropped image and database insertion
        
        Assumes all detected posters are event posters.
        
        @param image_path: Path to poster image file
        @return: IngestionResult with acceptance/rejection details
        """
        logger.info(f"📸 Ingesting poster: {image_path}")
        start_time = datetime.now()
        
        # Validate image exists
        if not Path(image_path).exists():
            logger.error(f"❌ Image not found: {image_path}")
            return IngestionResult(
                accepted=False,
                rejection_reason=f"Image file not found: {image_path}"
            )
        
        try:
            # Step 1: Detect and crop poster
            logger.info("📐 Step 1: Detecting and cropping poster...")
            crop_result = self.poster_detector.detect_and_crop(image_path)
            
            if crop_result.num_posters == 0:
                logger.info("❌ Rejected: No poster detected in image")
                
                self.stats['rejected'] += 1
                self.stats['rejected_no_poster'] += 1
                self.stats['total_ingested'] += 1
                
                return IngestionResult(
                    accepted=False,
                    is_event_poster=False,
                    processing_time=(datetime.now() - start_time).total_seconds(),
                    rejection_reason="No poster detected in image"
                )
            
            if crop_result.num_posters > 1:
                logger.warning(
                    f"⚠️  Multiple posters detected ({crop_result.num_posters}). "
                    f"Processing first poster only."
                )
            
            # Use the first (or only) cropped poster
            cropped_poster_path = crop_result.cropped_paths[0]
            logger.info(
                f"✅ Poster detected and cropped ({crop_result.processing_time:.2f}s) "
                f"→ {Path(cropped_poster_path).name}"
            )
            
            # Step 2: Extract SSCD embedding from cropped poster
            logger.info("🎨 Step 2: Extracting SSCD embedding from cropped poster...")
            embedding_result = self.sscd_extractor.extract_embedding(cropped_poster_path)
            logger.info(f"✅ Embedding extracted ({embedding_result.processing_time:.3f}s)")
            
            # Step 3: Check for similar posters in database
            logger.info("🔍 Step 3: Checking for similar posters...")
            similar_poster = await self.dedup_checker.find_similar(embedding_result.embedding)
            
            if similar_poster:
                duplicate_id, similarity = similar_poster
                logger.info(f"🔄 Duplicate detected: poster_id={duplicate_id}, similarity={similarity:.3f}")
                
                self.stats['rejected'] += 1
                self.stats['rejected_duplicate'] += 1
                self.stats['total_ingested'] += 1
                
                return IngestionResult(
                    accepted=False,
                    is_event_poster=True,
                    sscd_similarity=similarity,
                    duplicate_poster_id=duplicate_id,
                    processing_time=(datetime.now() - start_time).total_seconds(),
                    rejection_reason=f"Duplicate poster (similarity: {similarity:.1%} with poster_id={duplicate_id})"
                )
            
            # Step 4: Store cropped poster to final location
            logger.info("💾 Step 4: Storing cropped poster to accepted folder...")
            
            # Generate short hash from embedding for filename
            embedding_hash = hashlib.md5(embedding_result.embedding.tobytes()).hexdigest()[:8]
            # Store the cropped image, not the original
            stored_path = self.storage_manager.store_poster(cropped_poster_path, embedding_hash)
            
            # Step 5: Store metadata in database with embedding
            logger.info("💾 Step 5: Storing metadata and embedding in database...")
            processing_time = (datetime.now() - start_time).total_seconds()
            poster_id = await self.dedup_checker.store_with_embedding(
                stored_path,
                embedding_result.embedding,
                processing_time
            )
            
            # Update statistics
            self.stats['accepted'] += 1
            self.stats['total_ingested'] += 1
            self.stats['total_processing_time'] += processing_time
            
            logger.info(f"✅ Poster accepted: poster_id={poster_id}")
            logger.info(f"📊 Pipeline complete: {processing_time:.2f}s total")
            logger.info(f"   Original: {Path(image_path).name}")
            logger.info(f"   Cropped:  {Path(stored_path).name}")
            
            # Trigger vision worker (Stage 2) which will auto-trigger enrichment (Stage 3)
            vision_url = os.getenv('VISION_WORKER_URL', 
                                  'https://vision-worker-940133235587.europe-west1.run.app')
            
            if not vision_url:
                logger.warning(f"⚠️  VISION_WORKER_URL not configured, skipping vision trigger")
                return IngestionResult(
                    accepted=True,
                    is_event_poster=True,
                    stored_path=stored_path,
                    processing_time=processing_time
                )

            import httpx
            
            try:
                logger.info(f"🚀 Auto-triggering vision worker for poster_id={poster_id}")
                
                async with httpx.AsyncClient(timeout=10.0) as client:
                    response = await client.post(
                        f"{vision_url}/process",
                        json={"poster_id": poster_id},
                        headers={"Content-Type": "application/json"}
                    )
                    
                    if response.status_code == 200:
                        logger.info(f"✅ Vision worker auto-triggered for {poster_id}")
                    else:
                        logger.warning(f"⚠️  Vision trigger returned {response.status_code}")
                        
            except Exception as e:
                logger.warning(f"⚠️  Failed to auto-trigger vision worker: {e}")

            return IngestionResult(
                accepted=True,
                is_event_poster=True,
                stored_path=stored_path,
                processing_time=processing_time
            )
            
        except Exception as e:
            logger.error(f"❌ Ingestion failed: {str(e)}")
            return IngestionResult(
                accepted=False,
                rejection_reason=f"Processing error: {str(e)}",
                processing_time=(datetime.now() - start_time).total_seconds()
            )
    
    async def ingest_batch(self, image_paths: list[str]) -> list[IngestionResult]:
        """
        Ingest multiple poster images in batch.
        
        @param image_paths: List of paths to poster images
        @return: List of IngestionResults
        """
        logger.info(f"📦 Starting batch ingestion: {len(image_paths)} images")
        results = []
        
        for image_path in image_paths:
            result = await self.ingest(image_path)
            results.append(result)
        
        accepted = sum(1 for r in results if r.accepted)
        rejected = sum(1 for r in results if not r.accepted)
        
        logger.info(f"📊 Batch complete: {accepted} accepted, {rejected} rejected")
        
        return results
    
    def get_statistics(self) -> dict:
        """
        Get pipeline statistics.
        
        @return: Dictionary with ingestion statistics
        """
        stats = self.stats.copy()
        
        if stats['total_ingested'] > 0:
            stats['acceptance_rate'] = round(stats['accepted'] / stats['total_ingested'], 2)
            stats['rejection_rate'] = round(stats['rejected'] / stats['total_ingested'], 2)
            stats['avg_processing_time'] = round(
                stats['total_processing_time'] / stats['total_ingested'], 2
            )
        
        storage_stats = self.storage_manager.get_storage_stats()
        stats.update(storage_stats)
        
        sscd_stats = self.sscd_extractor.get_extraction_stats()
        stats['sscd'] = sscd_stats
        
        return stats
