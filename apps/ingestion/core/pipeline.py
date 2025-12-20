"""
SSCD Deduplication and Storage Components

Purpose:
    Provides reusable components for SSCD-based duplicate detection and poster storage.
    These components are used by CombinedProcessor for Stage 1 ingestion.

Critical Components:
    - SSCDDeduplicationChecker: Duplicate detection using cosine similarity
    - PosterStorageManager: Local/cloud storage for poster images
    - IngestionResult: Result container with acceptance/rejection details

Design Decisions:
    - SSCD ResNet50 embeddings for duplicate detection (100% F1 score)
    - Cosine similarity threshold: 0.90 (configurable)
    - pgvector support for efficient database-native similarity search
    - Local filesystem or GCS storage backends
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
from pgvector.asyncpg import register_vector

from apps.ingestion.core.storage import get_storage_backend
from apps.ingestion.extractors.sscd_extractor import SSCDExtractor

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
        
        # pgvector cosine distance for normalized vectors: <=> returns 0 (identical) to 2 (opposite)
        # For normalized vectors, similarity = 1 - distance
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
            # Register pgvector type adapter for this connection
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
                raise RuntimeError(f"Failed to register pgvector adapter - cannot query embeddings: {reg_error}") from reg_error
            
            row = await conn.fetchrow(query, embedding_list)
        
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
            
            poster_id = await conn.fetchval(
                query,
                text_hash,
                stored_path,
                datetime.now(),
                time_interval,
                "pending",  # vision_model - placeholder
                [],
                "pending_enrichment",  # Legacy status field (for backwards compatibility)
                "pending_vision",  # New vision_status field for three-stage pipeline
                embedding_list,
                "resnet50",
                datetime.now()
            )
        
        logger.info(f"💾 Stored poster with embedding: poster_id={poster_id}")
        return str(poster_id)

