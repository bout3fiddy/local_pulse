"""
Segmented Poster Hash Database Module

This module implements optimized storage and retrieval of perceptual hashes for
individual segmented poster images, with support for similarity search, metadata
tracking, and analytics for poster processing pipeline optimization.

@author: AI Assistant  
@version: 1.0.0
@since: 2024-12
"""

import sqlite3
import asyncio
import aiosqlite
from typing import List, Dict, Any, Optional, Tuple, Union
from datetime import datetime, timedelta
from dataclasses import dataclass, asdict
from functools import wraps
import json
import logging
import time
import os

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class PosterHashRecord:
    """
    Immutable record for a stored poster hash with metadata.
    
    @ivar perceptual_hash: Perceptual hash string
    @ivar source_image_hash: Hash of original source image
    @ivar detection_confidence: AI detection confidence score
    @ivar poster_index: Index of poster within source image
    @ivar quality_score: Overall quality score of poster
    @ivar bbox_coordinates: Bounding box coordinates as JSON
    @ivar poster_dimensions: Poster width and height
    @ivar text_density_score: Text density validation score
    @ivar enhancement_applied: Whether image enhancement was applied
    @ivar processing_metadata: Additional processing information
    @ivar created_at: Timestamp of record creation
    """
    perceptual_hash: str
    source_image_hash: Optional[str]
    detection_confidence: float
    poster_index: int
    quality_score: float
    bbox_coordinates: str  # JSON string
    poster_dimensions: str  # JSON string
    text_density_score: float
    enhancement_applied: bool
    processing_metadata: str  # JSON string
    created_at: datetime


@dataclass(frozen=True)
class SimilarPosterMatch:
    """
    Immutable record for a similar poster match result.
    
    @ivar hash: Matching perceptual hash
    @ivar distance: Hamming distance from query hash
    @ivar source_image_hash: Source image hash of match
    @ivar detection_confidence: Detection confidence of match
    @ivar quality_score: Quality score of match
    @ivar created_at: When the match was originally stored
    @ivar poster_index: Poster index within source image
    """
    hash: str
    distance: int
    source_image_hash: Optional[str]
    detection_confidence: float
    quality_score: float
    created_at: datetime
    poster_index: int


def async_retry(max_attempts: int = 3, delay: float = 1.0):
    """
    Decorator for async database operations with retry logic.
    
    @param max_attempts: Maximum number of retry attempts
    @param delay: Delay between retries in seconds
    @return: Decorated function with retry logic
    """
    def decorator(func):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            last_exception = None
            
            for attempt in range(max_attempts):
                try:
                    return await func(*args, **kwargs)
                except Exception as e:
                    last_exception = e
                    logger.warning(f"Attempt {attempt + 1} failed for {func.__name__}: {e}")
                    
                    if attempt < max_attempts - 1:
                        await asyncio.sleep(delay * (attempt + 1))  # Exponential backoff
                    
            logger.error(f"All {max_attempts} attempts failed for {func.__name__}")
            raise last_exception
        
        return wrapper
    return decorator


class SegmentedHashDatabase:
    """
    Optimized database for storing and querying segmented poster perceptual hashes.
    
    This database extends the basic hash storage concept to handle individual poster
    segments with rich metadata, optimized similarity queries, and analytics support.
    
    Features:
    - Async SQLite operations for better performance
    - Optimized similarity search with configurable tolerance
    - Rich metadata storage for poster analytics
    - Relationship tracking between posters and source images
    - Cleanup and maintenance utilities
    - Connection pooling and retry logic
    
    @ivar db_path: Path to SQLite database file
    @ivar _connection_pool: Pool of database connections
    @ivar _stats: Runtime database statistics
    """
    
    def __init__(self, db_path: str = "data/segmented_poster_hashes.db"):
        """
        Initialize segmented poster hash database.
        
        @param db_path: Path to SQLite database file
        """
        self.db_path = os.path.abspath(db_path)
        self._stats = {
            "total_posters_stored": 0,
            "similarity_queries": 0,
            "average_query_time_ms": 0.0,
            "database_size_bytes": 0
        }
        
        logger.info(f"SegmentedHashDatabase initialized: {self.db_path}")
    
    async def initialize_database(self) -> None:
        """
        Initialize database schema with optimized indexes.
        
        @raise sqlite3.Error: If database initialization fails
        """
        try:
            async with aiosqlite.connect(self.db_path) as db:
                # Enable WAL mode for better concurrent access
                await db.execute("PRAGMA journal_mode=WAL")
                await db.execute("PRAGMA synchronous=NORMAL")
                await db.execute("PRAGMA cache_size=10000")
                await db.execute("PRAGMA temp_store=memory")
                
                # Create segmented poster hashes table
                await db.execute("""
                    CREATE TABLE IF NOT EXISTS segmented_poster_hashes (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        perceptual_hash TEXT NOT NULL,
                        source_image_hash TEXT,
                        detection_confidence REAL NOT NULL DEFAULT 0.0,
                        poster_index INTEGER NOT NULL DEFAULT 0,
                        quality_score REAL NOT NULL DEFAULT 0.0,
                        bbox_coordinates TEXT, -- JSON
                        poster_dimensions TEXT, -- JSON  
                        text_density_score REAL DEFAULT 0.0,
                        enhancement_applied BOOLEAN DEFAULT FALSE,
                        processing_metadata TEXT, -- JSON
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    )
                """)
                
                # Create optimized indexes
                await db.execute("""
                    CREATE INDEX IF NOT EXISTS idx_segmented_phash 
                    ON segmented_poster_hashes(perceptual_hash)
                """)
                
                await db.execute("""
                    CREATE INDEX IF NOT EXISTS idx_source_hash 
                    ON segmented_poster_hashes(source_image_hash)
                """)
                
                await db.execute("""
                    CREATE INDEX IF NOT EXISTS idx_quality_score 
                    ON segmented_poster_hashes(quality_score DESC)
                """)
                
                await db.execute("""
                    CREATE INDEX IF NOT EXISTS idx_created_at 
                    ON segmented_poster_hashes(created_at DESC)
                """)
                
                await db.execute("""
                    CREATE INDEX IF NOT EXISTS idx_detection_confidence 
                    ON segmented_poster_hashes(detection_confidence DESC)  
                """)
                
                await db.commit()
                
            await self._update_database_stats()
            logger.info("Segmented poster hash database schema initialized")
            
        except Exception as e:
            logger.error(f"Failed to initialize segmented hash database: {e}")
            raise
    
    @async_retry(max_attempts=3, delay=0.5)
    async def store_segmented_poster_hash(self,
                                        poster_hash: str,
                                        source_image_hash: Optional[str],
                                        detection_metadata: Dict[str, Any]) -> bool:
        """
        Store perceptual hash of segmented poster with comprehensive metadata.
        
        @param poster_hash: Perceptual hash of the poster segment
        @param source_image_hash: Hash of original source image
        @param detection_metadata: Comprehensive metadata about detection and processing
        @return: True if stored successfully, False if already exists
        
        @raise ValueError: If required metadata is missing
        @raise sqlite3.Error: If database operation fails
        """
        if not poster_hash:
            raise ValueError("poster_hash cannot be empty")
        
        try:
            # Extract and validate metadata
            detection_confidence = detection_metadata.get("detection_confidence", 0.0)
            poster_index = detection_metadata.get("poster_index", 0)
            quality_score = detection_metadata.get("quality_score", 0.0)
            
            # Prepare JSON fields
            bbox_coords = json.dumps(detection_metadata.get("bbox_coordinates", {}))
            poster_dims = json.dumps({
                "width": detection_metadata.get("width", 0),
                "height": detection_metadata.get("height", 0)
            })
            text_density = detection_metadata.get("text_density_score", 0.0)
            enhancement_applied = detection_metadata.get("enhancement_applied", False)
            
            # Filter processing metadata to avoid storing too much data
            processing_meta = {
                "validation_timestamp": detection_metadata.get("validation_timestamp"),
                "blur_score": detection_metadata.get("blur_score"),
                "contrast": detection_metadata.get("contrast"),
                "aspect_ratio": detection_metadata.get("aspect_ratio")
            }
            processing_meta_json = json.dumps(processing_meta)
            
            async with aiosqlite.connect(self.db_path) as db:
                cursor = await db.execute("""
                    INSERT OR IGNORE INTO segmented_poster_hashes (
                        perceptual_hash, source_image_hash, detection_confidence,
                        poster_index, quality_score, bbox_coordinates,
                        poster_dimensions, text_density_score, enhancement_applied,
                        processing_metadata, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    poster_hash, source_image_hash, detection_confidence,
                    poster_index, quality_score, bbox_coords,
                    poster_dims, text_density, enhancement_applied,
                    processing_meta_json, datetime.now()
                ))
                
                await db.commit()
                
                if cursor.rowcount > 0:
                    self._stats["total_posters_stored"] += 1
                    logger.debug(f"Stored segmented poster hash: {poster_hash[:12]}...")
                    return True
                else:
                    logger.debug(f"Segmented poster hash already exists: {poster_hash[:12]}...")
                    return False
                    
        except Exception as e:
            logger.error(f"Failed to store segmented poster hash: {e}")
            raise
    
    @async_retry(max_attempts=3, delay=0.5)
    async def find_similar_poster_segments(self,
                                         poster_hash: str,
                                         max_distance: int = 3,
                                         limit: int = 50) -> List[SimilarPosterMatch]:
        """
        Find similar poster segments using optimized Hamming distance search.
        
        @param poster_hash: Query perceptual hash
        @param max_distance: Maximum Hamming distance for matches  
        @param limit: Maximum number of results to return
        @return: List of similar poster matches sorted by distance
        
        @raise ValueError: If poster_hash is invalid
        """
        start_time = time.perf_counter()
        
        if not poster_hash or len(poster_hash) == 0:
            raise ValueError("poster_hash cannot be empty")
        
        try:
            similar_matches = []
            
            async with aiosqlite.connect(self.db_path) as db:
                # Query all hashes for comparison (could be optimized with trigram indexes)
                async with db.execute("""
                    SELECT perceptual_hash, source_image_hash, detection_confidence,
                           quality_score, created_at, poster_index
                    FROM segmented_poster_hashes
                    ORDER BY quality_score DESC
                    LIMIT ?
                """, (limit * 10,)) as cursor:  # Get more records for better filtering
                    
                    async for row in cursor:
                        stored_hash, source_hash, confidence, quality, created_str, p_index = row
                        
                        # Calculate Hamming distance
                        distance = self._hamming_distance(poster_hash, stored_hash)
                        
                        if distance <= max_distance:
                            created_at = datetime.fromisoformat(created_str.replace('Z', '+00:00')) \
                                if 'T' in created_str else datetime.fromisoformat(created_str)
                            
                            similar_matches.append(SimilarPosterMatch(
                                hash=stored_hash,
                                distance=distance,
                                source_image_hash=source_hash,
                                detection_confidence=confidence,
                                quality_score=quality,
                                created_at=created_at,
                                poster_index=p_index
                            ))
            
            # Sort by distance (closest first), then by quality
            similar_matches.sort(key=lambda x: (x.distance, -x.quality_score))
            result = similar_matches[:limit]
            
            # Update statistics
            query_time_ms = (time.perf_counter() - start_time) * 1000
            self._stats["similarity_queries"] += 1
            self._update_average_query_time(query_time_ms)
            
            logger.debug(f"Found {len(result)} similar posters in {query_time_ms:.2f}ms")
            
            return result
            
        except Exception as e:
            logger.error(f"Failed to find similar poster segments: {e}")
            raise
    
    @async_retry(max_attempts=2, delay=0.5)
    async def get_poster_analytics(self) -> Dict[str, Any]:
        """
        Get comprehensive analytics about stored poster segments.
        
        @return: Dictionary with analytics data
        """
        try:
            analytics = {}
            
            async with aiosqlite.connect(self.db_path) as db:
                # Basic counts and statistics
                async with db.execute("""
                    SELECT 
                        COUNT(*) as total_posters,
                        AVG(quality_score) as avg_quality,
                        AVG(detection_confidence) as avg_confidence,
                        AVG(text_density_score) as avg_text_density,
                        COUNT(DISTINCT source_image_hash) as unique_sources,
                        SUM(CASE WHEN enhancement_applied THEN 1 ELSE 0 END) as enhanced_count
                    FROM segmented_poster_hashes
                """) as cursor:
                    row = await cursor.fetchone()
                    if row:
                        analytics.update({
                            "total_posters": row[0],
                            "average_quality_score": round(row[1] or 0.0, 3),
                            "average_detection_confidence": round(row[2] or 0.0, 3), 
                            "average_text_density": round(row[3] or 0.0, 3),
                            "unique_source_images": row[4],
                            "enhanced_posters_count": row[5]
                        })
                
                # Quality distribution
                async with db.execute("""
                    SELECT 
                        SUM(CASE WHEN quality_score >= 0.8 THEN 1 ELSE 0 END) as high_quality,
                        SUM(CASE WHEN quality_score >= 0.6 AND quality_score < 0.8 THEN 1 ELSE 0 END) as medium_quality,
                        SUM(CASE WHEN quality_score < 0.6 THEN 1 ELSE 0 END) as low_quality
                    FROM segmented_poster_hashes
                """) as cursor:
                    row = await cursor.fetchone()
                    if row:
                        analytics["quality_distribution"] = {
                            "high_quality": row[0] or 0,
                            "medium_quality": row[1] or 0,
                            "low_quality": row[2] or 0
                        }
                
                # Recent activity (last 7 days)
                week_ago = datetime.now() - timedelta(days=7)
                async with db.execute("""
                    SELECT COUNT(*) FROM segmented_poster_hashes 
                    WHERE created_at >= ?
                """, (week_ago,)) as cursor:
                    row = await cursor.fetchone()
                    analytics["recent_additions_7d"] = row[0] if row else 0
            
            # Add runtime statistics
            analytics.update({
                "runtime_stats": self._stats.copy(),
                "database_path": self.db_path,
                "last_updated": datetime.now().isoformat()
            })
            
            return analytics
            
        except Exception as e:
            logger.error(f"Failed to get poster analytics: {e}")
            return {"error": str(e)}
    
    @async_retry(max_attempts=2, delay=0.5) 
    async def cleanup_old_entries(self, days_old: int = 30) -> int:
        """
        Remove old poster hash entries to manage database size.
        
        @param days_old: Remove entries older than this many days
        @return: Number of entries removed
        """
        try:
            cutoff_date = datetime.now() - timedelta(days=days_old)
            
            async with aiosqlite.connect(self.db_path) as db:
                cursor = await db.execute("""
                    DELETE FROM segmented_poster_hashes 
                    WHERE created_at < ?
                """, (cutoff_date,))
                
                await db.commit()
                removed_count = cursor.rowcount
                
            if removed_count > 0:
                await self._update_database_stats()
                logger.info(f"Cleaned up {removed_count} old poster hash entries")
            
            return removed_count
            
        except Exception as e:
            logger.error(f"Failed to cleanup old entries: {e}")
            return 0
    
    async def get_database_stats(self) -> Dict[str, Any]:
        """
        Get current database statistics and health information.
        
        @return: Dictionary with database statistics
        """
        try:
            await self._update_database_stats()
            
            stats = self._stats.copy()
            
            # Add database file info
            if os.path.exists(self.db_path):
                stats["database_exists"] = True
                stats["database_size_mb"] = round(stats["database_size_bytes"] / (1024 * 1024), 2)
            else:
                stats["database_exists"] = False
                stats["database_size_mb"] = 0.0
            
            return stats
            
        except Exception as e:
            logger.error(f"Failed to get database stats: {e}")
            return {"error": str(e)}
    
    def _hamming_distance(self, hash1: str, hash2: str) -> int:
        """
        Calculate Hamming distance between two perceptual hashes.
        
        @param hash1: First hash string
        @param hash2: Second hash string
        @return: Hamming distance (number of differing bits)
        """
        if len(hash1) != len(hash2):
            return max(len(hash1), len(hash2))  # Maximum possible distance
        
        return sum(c1 != c2 for c1, c2 in zip(hash1, hash2))
    
    def _update_average_query_time(self, query_time_ms: float) -> None:
        """
        Update running average query time with exponential smoothing.
        
        @param query_time_ms: Latest query time in milliseconds
        """
        alpha = 0.1  # Smoothing factor
        current_avg = self._stats["average_query_time_ms"]
        
        if current_avg == 0.0:
            self._stats["average_query_time_ms"] = query_time_ms
        else:
            self._stats["average_query_time_ms"] = (1 - alpha) * current_avg + alpha * query_time_ms
    
    async def _update_database_stats(self) -> None:
        """
        Update internal database statistics.
        """
        try:
            if os.path.exists(self.db_path):
                self._stats["database_size_bytes"] = os.path.getsize(self.db_path)
            else:
                self._stats["database_size_bytes"] = 0
                
        except Exception as e:
            logger.warning(f"Failed to update database stats: {e}")


class InMemorySegmentedHashDatabase:
    """
    In-memory implementation for testing and development.
    
    Provides the same interface as SegmentedHashDatabase but stores
    data in memory for faster testing and development cycles.
    """
    
    def __init__(self):
        """Initialize in-memory segmented poster hash storage."""
        self._poster_hashes: Dict[str, PosterHashRecord] = {}
        self._stats = {
            "total_posters_stored": 0,
            "similarity_queries": 0,  
            "average_query_time_ms": 0.0,
            "database_size_bytes": 0
        }
        
        logger.info("InMemorySegmentedHashDatabase initialized")
    
    async def initialize_database(self) -> None:
        """Initialize in-memory storage (no-op)."""
        logger.debug("In-memory database initialized")
    
    async def store_segmented_poster_hash(self,
                                        poster_hash: str,
                                        source_image_hash: Optional[str],
                                        detection_metadata: Dict[str, Any]) -> bool:
        """Store poster hash in memory."""
        if poster_hash in self._poster_hashes:
            return False
        
        record = PosterHashRecord(
            perceptual_hash=poster_hash,
            source_image_hash=source_image_hash,
            detection_confidence=detection_metadata.get("detection_confidence", 0.0),
            poster_index=detection_metadata.get("poster_index", 0),
            quality_score=detection_metadata.get("quality_score", 0.0),
            bbox_coordinates=json.dumps(detection_metadata.get("bbox_coordinates", {})),
            poster_dimensions=json.dumps({
                "width": detection_metadata.get("width", 0),
                "height": detection_metadata.get("height", 0)
            }),
            text_density_score=detection_metadata.get("text_density_score", 0.0),
            enhancement_applied=detection_metadata.get("enhancement_applied", False),
            processing_metadata=json.dumps(detection_metadata.get("processing_metadata", {})),
            created_at=datetime.now()
        )
        
        self._poster_hashes[poster_hash] = record
        self._stats["total_posters_stored"] += 1
        
        return True
    
    async def find_similar_poster_segments(self,
                                         poster_hash: str,
                                         max_distance: int = 3,
                                         limit: int = 50) -> List[SimilarPosterMatch]:
        """Find similar poster segments in memory."""
        start_time = time.perf_counter()
        similar_matches = []
        
        for stored_hash, record in self._poster_hashes.items():
            distance = self._hamming_distance(poster_hash, stored_hash)
            
            if distance <= max_distance:
                similar_matches.append(SimilarPosterMatch(
                    hash=stored_hash,
                    distance=distance,
                    source_image_hash=record.source_image_hash,
                    detection_confidence=record.detection_confidence,
                    quality_score=record.quality_score,
                    created_at=record.created_at,
                    poster_index=record.poster_index
                ))
        
        # Sort and limit results
        similar_matches.sort(key=lambda x: (x.distance, -x.quality_score))
        result = similar_matches[:limit]
        
        # Update stats
        query_time_ms = (time.perf_counter() - start_time) * 1000
        self._stats["similarity_queries"] += 1
        self._update_average_query_time(query_time_ms)
        
        return result
    
    async def get_poster_analytics(self) -> Dict[str, Any]:
        """Get analytics for in-memory data."""
        if not self._poster_hashes:
            return {"total_posters": 0}
        
        records = list(self._poster_hashes.values())
        
        return {
            "total_posters": len(records),
            "average_quality_score": sum(r.quality_score for r in records) / len(records),
            "average_detection_confidence": sum(r.detection_confidence for r in records) / len(records),
            "unique_source_images": len(set(r.source_image_hash for r in records if r.source_image_hash)),
            "enhanced_posters_count": sum(1 for r in records if r.enhancement_applied),
            "runtime_stats": self._stats.copy()
        }
    
    async def cleanup_old_entries(self, days_old: int = 30) -> int:
        """Remove old entries from memory."""
        cutoff_date = datetime.now() - timedelta(days=days_old)
        
        old_hashes = [
            h for h, record in self._poster_hashes.items()
            if record.created_at < cutoff_date
        ]
        
        for hash_to_remove in old_hashes:
            del self._poster_hashes[hash_to_remove]
        
        return len(old_hashes)
    
    async def get_database_stats(self) -> Dict[str, Any]:
        """Get in-memory database statistics."""
        return {
            **self._stats,
            "database_exists": True,
            "database_size_mb": 0.0,  # In-memory has no disk size
            "storage_type": "in_memory"
        }
    
    def _hamming_distance(self, hash1: str, hash2: str) -> int:
        """Calculate Hamming distance between hashes."""
        if len(hash1) != len(hash2):
            return max(len(hash1), len(hash2))
        return sum(c1 != c2 for c1, c2 in zip(hash1, hash2))
    
    def _update_average_query_time(self, query_time_ms: float) -> None:
        """Update average query time."""
        alpha = 0.1
        current_avg = self._stats["average_query_time_ms"]
        
        if current_avg == 0.0:
            self._stats["average_query_time_ms"] = query_time_ms
        else:
            self._stats["average_query_time_ms"] = (1 - alpha) * current_avg + alpha * query_time_ms
