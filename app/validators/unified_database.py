"""
Unified Event Poster Database - Smart Processing Pipeline

This module implements a comprehensive database system that tracks the entire
event poster processing pipeline from initial image validation through final
event extraction. It provides intelligent cost optimization by avoiding
redundant processing through smart caching and similarity detection.

Key Features:
- Unified schema tracking complete pipeline state
- Smart cost optimization through duplicate/similarity detection  
- Comprehensive confidence tracking for LLM results
- Relationship mapping between similar images and poster segments
- Detailed logging and analytics for pipeline optimization
- Support for progressive processing with stage-by-stage validation

@author: AI Assistant
@version: 1.0.0
@since: 2024-12
"""

import sqlite3
import asyncio
import aiosqlite
import hashlib
import json
import logging
import os
import time
from datetime import datetime, timedelta
from dataclasses import dataclass, asdict
from typing import Dict, Any, List, Optional, Tuple, Union
from functools import wraps
import cv2
import numpy as np
from PIL import Image
import imagehash

# Configure comprehensive logging [[memory:6426632]]
logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ProcessedImageRecord:
    """
    Immutable record for a processed image with complete pipeline state.
    
    @ivar id: Database primary key
    @ivar sha256_hash: SHA256 hash for exact duplicate detection
    @ivar phash: Perceptual hash for similarity detection (only if rectangles detected)
    @ivar file_path: Original file path
    @ivar file_size: File size in bytes
    @ivar has_rectangles: Whether classical CV detected rectangular shapes
    @ivar rectangle_count: Number of rectangles detected
    @ivar rectangle_confidence: Confidence in rectangle detection (0-1)
    @ivar posters_detected: Whether AI object detection found posters
    @ivar poster_count: Number of poster segments detected
    @ivar llm_attempted: Whether LLM analysis has been attempted
    @ivar llm_events_found: Whether LLM successfully extracted event data
    @ivar processing_complete: Whether all processing stages are complete
    @ivar created_at: Record creation timestamp
    @ivar updated_at: Last update timestamp
    """
    id: Optional[int]
    sha256_hash: str
    phash: Optional[str]
    file_path: Optional[str]
    file_size: Optional[int]
    has_rectangles: bool
    rectangle_count: int
    rectangle_confidence: float
    posters_detected: bool
    poster_count: int
    llm_attempted: bool
    llm_events_found: bool
    processing_complete: bool
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True)
class PosterSegmentRecord:
    """
    Immutable record for an individual poster segment.
    
    @ivar id: Database primary key
    @ivar parent_image_id: Reference to parent processed image
    @ivar sha256_hash: Hash of the segment image itself
    @ivar phash: Perceptual hash for similarity detection
    @ivar segment_index: Index within parent image (0, 1, 2...)
    @ivar bbox_coordinates: JSON string of bounding box coordinates
    @ivar confidence: AI detection confidence (0-1)
    @ivar quality_score: Overall quality score (0-1)
    @ivar llm_attempted: Whether LLM analysis has been attempted
    @ivar llm_confidence: LLM confidence that event data exists (0-1)
    @ivar has_event_data: Whether event data was successfully extracted
    @ivar created_at: Record creation timestamp
    """
    id: Optional[int]
    parent_image_id: int
    sha256_hash: str
    phash: str
    segment_index: int
    bbox_coordinates: str  # JSON
    confidence: float
    quality_score: float
    llm_attempted: bool
    llm_confidence: float
    has_event_data: bool
    created_at: datetime


@dataclass(frozen=True)
class ExtractedEventRecord:
    """
    Immutable record for extracted event data.
    
    @ivar id: Database primary key
    @ivar poster_segment_id: Reference to poster segment
    @ivar event_title: Extracted event title
    @ivar event_date: Extracted event date
    @ivar event_location: Extracted event location
    @ivar event_description: Extracted event description
    @ivar sponsors: JSON array of sponsors
    @ivar contact_info: JSON object with contact information
    @ivar llm_confidence: Overall confidence in extraction (0-1)
    @ivar field_confidences: JSON object with per-field confidence scores
    @ivar extraction_model: Model used for extraction
    @ivar extraction_timestamp: When extraction was performed
    @ivar created_at: Record creation timestamp
    """
    id: Optional[int]
    poster_segment_id: int
    event_title: Optional[str]
    event_date: Optional[str]
    event_location: Optional[str]
    event_description: Optional[str]
    sponsors: str  # JSON array
    contact_info: str  # JSON object
    llm_confidence: float
    field_confidences: str  # JSON object
    extraction_model: str
    extraction_timestamp: datetime
    created_at: datetime


@dataclass(frozen=True)
class ImageSimilarityRecord:
    """
    Immutable record for image similarity relationships.
    
    @ivar id: Database primary key
    @ivar image1_id: First image ID
    @ivar image2_id: Second image ID
    @ivar similarity_type: Type of similarity (sha256_exact, phash_similar, poster_similar)
    @ivar hamming_distance: Hamming distance for phash comparisons
    @ivar confidence: Confidence in similarity relationship (0-1)
    """
    id: Optional[int]
    image1_id: int
    image2_id: int
    similarity_type: str
    hamming_distance: Optional[int]
    confidence: float


def async_retry(max_attempts: int = 3, delay: float = 1.0):
    """
    Decorator for async database operations with retry logic and comprehensive logging.
    
    @param max_attempts: Maximum number of retry attempts
    @param delay: Base delay between retries in seconds (exponential backoff applied)
    @return: Decorated function with retry logic
    """
    def decorator(func):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            last_exception = None
            func_name = func.__name__
            
            for attempt in range(max_attempts):
                start_time = time.perf_counter()
                try:
                    logger.debug(f"Attempting {func_name} (attempt {attempt + 1}/{max_attempts})")
                    result = await func(*args, **kwargs)
                    elapsed_ms = (time.perf_counter() - start_time) * 1000
                    logger.debug(f"Successfully completed {func_name} in {elapsed_ms:.2f}ms")
                    return result
                except Exception as e:
                    last_exception = e
                    elapsed_ms = (time.perf_counter() - start_time) * 1000
                    logger.warning(f"Attempt {attempt + 1} failed for {func_name} after {elapsed_ms:.2f}ms: {e}")
                    
                    if attempt < max_attempts - 1:
                        backoff_delay = delay * (2 ** attempt)  # Exponential backoff
                        logger.debug(f"Retrying {func_name} in {backoff_delay:.1f}s")
                        await asyncio.sleep(backoff_delay)
                    
            logger.error(f"All {max_attempts} attempts failed for {func_name}: {last_exception}")
            raise last_exception
        
        return wrapper
    return decorator


class UnifiedEventDatabase:
    """
    Unified database for comprehensive event poster processing pipeline.
    
    This database provides intelligent processing pipeline management with:
    - Smart duplicate detection using SHA256 and perceptual hashes
    - Progressive pipeline stages with state tracking
    - Cost optimization through similarity detection and caching
    - Comprehensive confidence tracking for AI/LLM results
    - Detailed logging and analytics for system optimization
    - Relationship mapping between similar images and segments
    
    Database Schema:
    - processed_images: Core image processing state and metadata
    - poster_segments: Individual detected poster segments
    - extracted_events: Event data extracted by LLM
    - image_similarities: Relationships between similar images
    
    @ivar db_path: Path to SQLite database file
    @ivar _stats: Runtime database statistics for monitoring
    """
    
    def __init__(self, db_path: str = "data/unified_event_database.db"):
        """
        Initialize unified event database.
        
        @param db_path: Path to SQLite database file
        @raise ValueError: If db_path is invalid
        """
        if not db_path:
            raise ValueError("Database path cannot be empty")
        
        self.db_path = os.path.abspath(db_path)
        
        # Ensure data directory exists
        data_dir = os.path.dirname(self.db_path)
        if not os.path.exists(data_dir):
            os.makedirs(data_dir, exist_ok=True)
            logger.info(f"Created database directory: {data_dir}")
        
        # Initialize runtime statistics for monitoring
        self._stats = {
            "total_images_processed": 0,
            "total_segments_stored": 0,
            "total_events_extracted": 0,
            "duplicate_images_avoided": 0,
            "similar_segments_reused": 0,
            "llm_calls_saved": 0,
            "average_query_time_ms": 0.0,
            "database_size_bytes": 0,
            "last_stats_update": datetime.now()
        }
        
        logger.info(f"UnifiedEventDatabase initialized: {self.db_path}")
        logger.debug(f"Runtime statistics initialized: {self._stats}")
    
    async def initialize_database(self) -> None:
        """
        Initialize database schema with optimized indexes and WAL mode.
        
        This creates all required tables with proper indexes for optimal performance.
        WAL mode is enabled for better concurrent access performance.
        
        @raise sqlite3.Error: If database initialization fails
        """
        start_time = time.perf_counter()
        logger.info("Initializing unified event database schema...")
        
        try:
            async with aiosqlite.connect(self.db_path) as db:
                # Enable WAL mode and optimizations
                await db.execute("PRAGMA journal_mode=WAL")
                await db.execute("PRAGMA synchronous=NORMAL")  
                await db.execute("PRAGMA cache_size=20000")  # 20MB cache
                await db.execute("PRAGMA temp_store=memory")
                await db.execute("PRAGMA foreign_keys=ON")
                
                logger.debug("Database optimizations applied (WAL mode, cache, foreign keys)")
                
                # Create core processed images table
                await db.execute("""
                    CREATE TABLE IF NOT EXISTS processed_images (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        sha256_hash TEXT UNIQUE NOT NULL,
                        phash TEXT,
                        file_path TEXT,
                        file_size INTEGER,
                        
                        -- Pipeline stage results
                        has_rectangles BOOLEAN NOT NULL DEFAULT FALSE,
                        rectangle_count INTEGER NOT NULL DEFAULT 0,
                        rectangle_confidence REAL NOT NULL DEFAULT 0.0,
                        
                        -- Object detection results
                        posters_detected BOOLEAN NOT NULL DEFAULT FALSE,
                        poster_count INTEGER NOT NULL DEFAULT 0,
                        
                        -- LLM processing status
                        llm_attempted BOOLEAN NOT NULL DEFAULT FALSE,
                        llm_events_found BOOLEAN NOT NULL DEFAULT FALSE,
                        processing_complete BOOLEAN NOT NULL DEFAULT FALSE,
                        
                        -- Metadata
                        created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                        updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
                    )
                """)
                
                # Create poster segments table
                await db.execute("""
                    CREATE TABLE IF NOT EXISTS poster_segments (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        parent_image_id INTEGER NOT NULL,
                        sha256_hash TEXT NOT NULL,
                        phash TEXT NOT NULL,
                        
                        -- Segment metadata
                        segment_index INTEGER NOT NULL,
                        bbox_coordinates TEXT NOT NULL,
                        confidence REAL NOT NULL DEFAULT 0.0,
                        quality_score REAL NOT NULL DEFAULT 0.0,
                        
                        -- LLM processing status
                        llm_attempted BOOLEAN NOT NULL DEFAULT FALSE,
                        llm_confidence REAL NOT NULL DEFAULT 0.0,
                        has_event_data BOOLEAN NOT NULL DEFAULT FALSE,
                        
                        created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                        
                        FOREIGN KEY(parent_image_id) REFERENCES processed_images(id) ON DELETE CASCADE
                    )
                """)
                
                # Create extracted events table
                await db.execute("""
                    CREATE TABLE IF NOT EXISTS extracted_events (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        poster_segment_id INTEGER NOT NULL,
                        
                        -- Event data fields
                        event_title TEXT,
                        event_date TEXT,
                        event_location TEXT,
                        event_description TEXT,
                        sponsors TEXT NOT NULL DEFAULT '[]',
                        contact_info TEXT NOT NULL DEFAULT '{}',
                        
                        -- LLM metadata
                        llm_confidence REAL NOT NULL DEFAULT 0.0,
                        field_confidences TEXT NOT NULL DEFAULT '{}',
                        extraction_model TEXT NOT NULL,
                        extraction_timestamp TIMESTAMP NOT NULL,
                        
                        created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                        
                        FOREIGN KEY(poster_segment_id) REFERENCES poster_segments(id) ON DELETE CASCADE
                    )
                """)
                
                # Create image similarities table
                await db.execute("""
                    CREATE TABLE IF NOT EXISTS image_similarities (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        image1_id INTEGER NOT NULL,
                        image2_id INTEGER NOT NULL,
                        similarity_type TEXT NOT NULL,
                        hamming_distance INTEGER,
                        confidence REAL NOT NULL DEFAULT 0.0,
                        
                        created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                        
                        FOREIGN KEY(image1_id) REFERENCES processed_images(id) ON DELETE CASCADE,
                        FOREIGN KEY(image2_id) REFERENCES processed_images(id) ON DELETE CASCADE,
                        
                        -- Ensure no duplicate similarity records
                        UNIQUE(image1_id, image2_id, similarity_type)
                    )
                """)
                
                # Create optimized indexes
                indexes = [
                    # Core lookup indexes
                    ("idx_processed_images_sha256", "processed_images", ["sha256_hash"]),
                    ("idx_processed_images_phash", "processed_images", ["phash"]),
                    ("idx_processed_images_processing", "processed_images", ["processing_complete", "has_rectangles"]),
                    
                    # Poster segments indexes
                    ("idx_poster_segments_parent", "poster_segments", ["parent_image_id"]),
                    ("idx_poster_segments_phash", "poster_segments", ["phash"]),
                    ("idx_poster_segments_llm", "poster_segments", ["llm_attempted", "has_event_data"]),
                    
                    # Events indexes
                    ("idx_extracted_events_segment", "extracted_events", ["poster_segment_id"]),
                    ("idx_extracted_events_confidence", "extracted_events", ["llm_confidence DESC"]),
                    
                    # Similarities indexes
                    ("idx_similarities_image1", "image_similarities", ["image1_id"]),
                    ("idx_similarities_image2", "image_similarities", ["image2_id"]),
                    ("idx_similarities_type", "image_similarities", ["similarity_type"])
                ]
                
                for index_name, table_name, columns in indexes:
                    column_spec = ", ".join(columns)
                    await db.execute(f"""
                        CREATE INDEX IF NOT EXISTS {index_name} 
                        ON {table_name}({column_spec})
                    """)
                
                await db.commit()
                
                elapsed_ms = (time.perf_counter() - start_time) * 1000
                logger.info(f"Database schema initialized successfully in {elapsed_ms:.2f}ms")
                logger.debug(f"Created {len(indexes)} optimized indexes for query performance")
                
                await self._update_database_stats()
                
        except Exception as e:
            logger.error(f"Failed to initialize database schema: {e}")
            raise
    
    @async_retry(max_attempts=3, delay=0.5)
    async def store_processed_image(self, 
                                  sha256_hash: str, 
                                  file_path: Optional[str] = None,
                                  file_size: Optional[int] = None,
                                  phash: Optional[str] = None,
                                  has_rectangles: bool = False,
                                  rectangle_count: int = 0,
                                  rectangle_confidence: float = 0.0) -> int:
        """
        Store initial processed image record with rectangle detection results.
        
        @param sha256_hash: SHA256 hash of the image file
        @param file_path: Optional original file path
        @param file_size: Optional file size in bytes
        @param phash: Optional perceptual hash (only if rectangles detected)
        @param has_rectangles: Whether classical CV detected rectangular shapes
        @param rectangle_count: Number of rectangles detected
        @param rectangle_confidence: Confidence in rectangle detection (0-1)
        @return: Database ID of stored record
        
        @raise ValueError: If required parameters are invalid
        @raise sqlite3.Error: If database operation fails
        """
        if not sha256_hash:
            raise ValueError("SHA256 hash cannot be empty")
        
        if rectangle_confidence < 0.0 or rectangle_confidence > 1.0:
            raise ValueError("Rectangle confidence must be between 0.0 and 1.0")
        
        start_time = time.perf_counter()
        logger.debug(f"Storing processed image: sha256={sha256_hash[:16]}..., rectangles={has_rectangles}")
        
        try:
            async with aiosqlite.connect(self.db_path) as db:
                cursor = await db.execute("""
                    INSERT OR REPLACE INTO processed_images (
                        sha256_hash, file_path, file_size, phash,
                        has_rectangles, rectangle_count, rectangle_confidence,
                        created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    sha256_hash, file_path, file_size, phash,
                    has_rectangles, rectangle_count, rectangle_confidence,
                    datetime.now(), datetime.now()
                ))
                
                await db.commit()
                image_id = cursor.lastrowid
                
                elapsed_ms = (time.perf_counter() - start_time) * 1000
                logger.info(f"Stored processed image (ID: {image_id}) in {elapsed_ms:.2f}ms")
                logger.debug(f"Image details: rectangles={rectangle_count}, confidence={rectangle_confidence:.3f}")
                
                self._stats["total_images_processed"] += 1
                return image_id
                
        except Exception as e:
            logger.error(f"Failed to store processed image {sha256_hash[:16]}...: {e}")
            raise
    
    @async_retry(max_attempts=3, delay=0.5)
    async def get_processed_image_by_sha256(self, sha256_hash: str) -> Optional[ProcessedImageRecord]:
        """
        Retrieve processed image record by SHA256 hash.
        
        @param sha256_hash: SHA256 hash to search for
        @return: ProcessedImageRecord if found, None otherwise
        
        @raise ValueError: If sha256_hash is empty
        """
        if not sha256_hash:
            raise ValueError("SHA256 hash cannot be empty")
        
        start_time = time.perf_counter()
        logger.debug(f"Looking up image by SHA256: {sha256_hash[:16]}...")
        
        try:
            async with aiosqlite.connect(self.db_path) as db:
                async with db.execute("""
                    SELECT id, sha256_hash, phash, file_path, file_size,
                           has_rectangles, rectangle_count, rectangle_confidence,
                           posters_detected, poster_count, llm_attempted, 
                           llm_events_found, processing_complete,
                           created_at, updated_at
                    FROM processed_images 
                    WHERE sha256_hash = ?
                """, (sha256_hash,)) as cursor:
                    row = await cursor.fetchone()
                    
                    elapsed_ms = (time.perf_counter() - start_time) * 1000
                    
                    if row:
                        record = ProcessedImageRecord(
                            id=row[0], sha256_hash=row[1], phash=row[2],
                            file_path=row[3], file_size=row[4], has_rectangles=bool(row[5]),
                            rectangle_count=row[6], rectangle_confidence=row[7],
                            posters_detected=bool(row[8]), poster_count=row[9],
                            llm_attempted=bool(row[10]), llm_events_found=bool(row[11]),
                            processing_complete=bool(row[12]),
                            created_at=datetime.fromisoformat(row[13].replace('Z', '+00:00')) if 'T' in row[13] else datetime.fromisoformat(row[13]),
                            updated_at=datetime.fromisoformat(row[14].replace('Z', '+00:00')) if 'T' in row[14] else datetime.fromisoformat(row[14])
                        )
                        logger.debug(f"Found image record (ID: {record.id}) in {elapsed_ms:.2f}ms")
                        return record
                    else:
                        logger.debug(f"No image found for SHA256 {sha256_hash[:16]}... in {elapsed_ms:.2f}ms")
                        return None
                        
        except Exception as e:
            logger.error(f"Failed to lookup image by SHA256 {sha256_hash[:16]}...: {e}")
            raise
    
    @async_retry(max_attempts=3, delay=0.5)
    async def find_similar_images_by_phash(self, 
                                         phash: str, 
                                         max_distance: int = 5,
                                         limit: int = 10) -> List[ProcessedImageRecord]:
        """
        Find similar images using perceptual hash comparison.
        
        @param phash: Perceptual hash to compare against
        @param max_distance: Maximum Hamming distance for similarity
        @param limit: Maximum number of results to return
        @return: List of similar image records sorted by distance
        
        @raise ValueError: If phash is empty
        """
        if not phash:
            raise ValueError("Perceptual hash cannot be empty")
        
        start_time = time.perf_counter()
        logger.debug(f"Finding similar images for pHash: {phash} (max_distance={max_distance})")
        
        try:
            similar_images = []
            
            async with aiosqlite.connect(self.db_path) as db:
                async with db.execute("""
                    SELECT id, sha256_hash, phash, file_path, file_size,
                           has_rectangles, rectangle_count, rectangle_confidence,
                           posters_detected, poster_count, llm_attempted,
                           llm_events_found, processing_complete,
                           created_at, updated_at
                    FROM processed_images 
                    WHERE phash IS NOT NULL
                    ORDER BY processing_complete DESC, llm_events_found DESC
                """) as cursor:
                    
                    async for row in cursor:
                        stored_phash = row[2]
                        if not stored_phash:
                            continue
                            
                        distance = self._hamming_distance(phash, stored_phash)
                        
                        if distance <= max_distance:
                            record = ProcessedImageRecord(
                                id=row[0], sha256_hash=row[1], phash=row[2],
                                file_path=row[3], file_size=row[4], has_rectangles=bool(row[5]),
                                rectangle_count=row[6], rectangle_confidence=row[7],
                                posters_detected=bool(row[8]), poster_count=row[9],
                                llm_attempted=bool(row[10]), llm_events_found=bool(row[11]),
                                processing_complete=bool(row[12]),
                                created_at=datetime.fromisoformat(row[13].replace('Z', '+00:00')) if 'T' in row[13] else datetime.fromisoformat(row[13]),
                                updated_at=datetime.fromisoformat(row[14].replace('Z', '+00:00')) if 'T' in row[14] else datetime.fromisoformat(row[14])
                            )
                            similar_images.append((record, distance))
                            
                            if len(similar_images) >= limit:
                                break
            
            # Sort by distance (closest first), then by processing completeness
            similar_images.sort(key=lambda x: (x[1], not x[0].processing_complete, not x[0].llm_events_found))
            results = [record for record, _ in similar_images[:limit]]
            
            elapsed_ms = (time.perf_counter() - start_time) * 1000
            logger.info(f"Found {len(results)} similar images in {elapsed_ms:.2f}ms")
            
            if results:
                distances = [distance for _, distance in similar_images[:len(results)]]
                logger.debug(f"Similarity distances: {distances}")
            
            return results
            
        except Exception as e:
            logger.error(f"Failed to find similar images for pHash {phash}: {e}")
            raise
    
    @async_retry(max_attempts=3, delay=0.5)
    async def update_image_processing_stage(self, 
                                          image_id: int,
                                          posters_detected: Optional[bool] = None,
                                          poster_count: Optional[int] = None,
                                          llm_attempted: Optional[bool] = None,
                                          llm_events_found: Optional[bool] = None,
                                          processing_complete: Optional[bool] = None) -> None:
        """
        Update processing stage status for an image.
        
        @param image_id: Database ID of the image
        @param posters_detected: Whether posters were detected
        @param poster_count: Number of posters detected
        @param llm_attempted: Whether LLM analysis was attempted
        @param llm_events_found: Whether LLM found event data
        @param processing_complete: Whether processing is complete
        
        @raise ValueError: If image_id is invalid
        """
        if not image_id or image_id <= 0:
            raise ValueError("Image ID must be positive")
        
        start_time = time.perf_counter()
        logger.debug(f"Updating processing stage for image ID {image_id}")
        
        # Build dynamic update query
        updates = []
        params = []
        
        if posters_detected is not None:
            updates.append("posters_detected = ?")
            params.append(posters_detected)
            
        if poster_count is not None:
            updates.append("poster_count = ?")
            params.append(poster_count)
            
        if llm_attempted is not None:
            updates.append("llm_attempted = ?")
            params.append(llm_attempted)
            
        if llm_events_found is not None:
            updates.append("llm_events_found = ?")
            params.append(llm_events_found)
            
        if processing_complete is not None:
            updates.append("processing_complete = ?")
            params.append(processing_complete)
        
        if not updates:
            logger.debug("No updates specified for image processing stage")
            return
        
        updates.append("updated_at = ?")
        params.append(datetime.now())
        params.append(image_id)  # For WHERE clause
        
        try:
            async with aiosqlite.connect(self.db_path) as db:
                await db.execute(f"""
                    UPDATE processed_images 
                    SET {", ".join(updates)}
                    WHERE id = ?
                """, params)
                
                await db.commit()
                
                elapsed_ms = (time.perf_counter() - start_time) * 1000
                logger.info(f"Updated processing stage for image ID {image_id} in {elapsed_ms:.2f}ms")
                logger.debug(f"Updates applied: {dict(zip([u.split(' = ')[0] for u in updates[:-1]], params[:-2]))}")
                
        except Exception as e:
            logger.error(f"Failed to update processing stage for image ID {image_id}: {e}")
            raise
    
    @async_retry(max_attempts=3, delay=0.5)
    async def store_poster_segments(self, 
                                  parent_image_id: int,
                                  segments_data: List[Dict[str, Any]]) -> List[int]:
        """
        Store multiple poster segments for a parent image.
        
        @param parent_image_id: Database ID of parent image
        @param segments_data: List of segment data dictionaries
        @return: List of database IDs for stored segments
        
        @raise ValueError: If parent_image_id is invalid or segments_data is empty
        """
        if not parent_image_id or parent_image_id <= 0:
            raise ValueError("Parent image ID must be positive")
        
        if not segments_data:
            raise ValueError("Segments data cannot be empty")
        
        start_time = time.perf_counter()
        logger.info(f"Storing {len(segments_data)} poster segments for image ID {parent_image_id}")
        
        segment_ids = []
        
        try:
            async with aiosqlite.connect(self.db_path) as db:
                for i, segment in enumerate(segments_data):
                    # Extract required data
                    sha256_hash = segment.get('sha256_hash')
                    phash = segment.get('phash')
                    bbox_coordinates = json.dumps(segment.get('bbox_coordinates', {}))
                    confidence = segment.get('confidence', 0.0)
                    quality_score = segment.get('quality_score', 0.0)
                    
                    if not sha256_hash or not phash:
                        logger.warning(f"Segment {i} missing required hashes, skipping")
                        continue
                    
                    cursor = await db.execute("""
                        INSERT INTO poster_segments (
                            parent_image_id, sha256_hash, phash, segment_index,
                            bbox_coordinates, confidence, quality_score, created_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """, (
                        parent_image_id, sha256_hash, phash, i,
                        bbox_coordinates, confidence, quality_score, datetime.now()
                    ))
                    
                    segment_ids.append(cursor.lastrowid)
                    logger.debug(f"Stored segment {i} (ID: {cursor.lastrowid}, confidence: {confidence:.3f})")
                
                await db.commit()
                
                elapsed_ms = (time.perf_counter() - start_time) * 1000
                logger.info(f"Stored {len(segment_ids)} poster segments in {elapsed_ms:.2f}ms")
                
                self._stats["total_segments_stored"] += len(segment_ids)
                return segment_ids
                
        except Exception as e:
            logger.error(f"Failed to store poster segments for image ID {parent_image_id}: {e}")
            raise
    
    @async_retry(max_attempts=3, delay=0.5)
    async def get_poster_segments(self, parent_image_id: int) -> List[PosterSegmentRecord]:
        """
        Retrieve all poster segments for a parent image.
        
        @param parent_image_id: Database ID of parent image
        @return: List of poster segment records
        
        @raise ValueError: If parent_image_id is invalid
        """
        if not parent_image_id or parent_image_id <= 0:
            raise ValueError("Parent image ID must be positive")
        
        start_time = time.perf_counter()
        logger.debug(f"Retrieving poster segments for image ID {parent_image_id}")
        
        try:
            segments = []
            
            async with aiosqlite.connect(self.db_path) as db:
                async with db.execute("""
                    SELECT id, parent_image_id, sha256_hash, phash, segment_index,
                           bbox_coordinates, confidence, quality_score,
                           llm_attempted, llm_confidence, has_event_data, created_at
                    FROM poster_segments 
                    WHERE parent_image_id = ?
                    ORDER BY segment_index
                """, (parent_image_id,)) as cursor:
                    
                    async for row in cursor:
                        segment = PosterSegmentRecord(
                            id=row[0], parent_image_id=row[1], sha256_hash=row[2],
                            phash=row[3], segment_index=row[4], bbox_coordinates=row[5],
                            confidence=row[6], quality_score=row[7], llm_attempted=bool(row[8]),
                            llm_confidence=row[9], has_event_data=bool(row[10]),
                            created_at=datetime.fromisoformat(row[11].replace('Z', '+00:00')) if 'T' in row[11] else datetime.fromisoformat(row[11])
                        )
                        segments.append(segment)
            
            elapsed_ms = (time.perf_counter() - start_time) * 1000
            logger.debug(f"Retrieved {len(segments)} segments in {elapsed_ms:.2f}ms")
            
            return segments
            
        except Exception as e:
            logger.error(f"Failed to retrieve segments for image ID {parent_image_id}: {e}")
            raise
    
    @async_retry(max_attempts=3, delay=0.5)
    async def find_similar_poster_segments(self, 
                                         phash: str,
                                         max_distance: int = 3,
                                         limit: int = 20) -> List[Tuple[PosterSegmentRecord, int]]:
        """
        Find similar poster segments using perceptual hash comparison.
        
        @param phash: Perceptual hash to compare against
        @param max_distance: Maximum Hamming distance for similarity
        @param limit: Maximum number of results to return
        @return: List of tuples (segment_record, hamming_distance) sorted by distance
        
        @raise ValueError: If phash is empty
        """
        if not phash:
            raise ValueError("Perceptual hash cannot be empty")
        
        start_time = time.perf_counter()
        logger.debug(f"Finding similar poster segments for pHash: {phash} (max_distance={max_distance})")
        
        try:
            similar_segments = []
            
            async with aiosqlite.connect(self.db_path) as db:
                async with db.execute("""
                    SELECT id, parent_image_id, sha256_hash, phash, segment_index,
                           bbox_coordinates, confidence, quality_score,
                           llm_attempted, llm_confidence, has_event_data, created_at
                    FROM poster_segments 
                    WHERE has_event_data = TRUE
                    ORDER BY llm_confidence DESC, quality_score DESC
                """) as cursor:
                    
                    async for row in cursor:
                        stored_phash = row[3]
                        distance = self._hamming_distance(phash, stored_phash)
                        
                        if distance <= max_distance:
                            segment = PosterSegmentRecord(
                                id=row[0], parent_image_id=row[1], sha256_hash=row[2],
                                phash=row[3], segment_index=row[4], bbox_coordinates=row[5],
                                confidence=row[6], quality_score=row[7], llm_attempted=bool(row[8]),
                                llm_confidence=row[9], has_event_data=bool(row[10]),
                                created_at=datetime.fromisoformat(row[11].replace('Z', '+00:00')) if 'T' in row[11] else datetime.fromisoformat(row[11])
                            )
                            similar_segments.append((segment, distance))
                            
                            if len(similar_segments) >= limit:
                                break
            
            # Sort by distance, then by LLM confidence
            similar_segments.sort(key=lambda x: (x[1], -x[0].llm_confidence))
            results = similar_segments[:limit]
            
            elapsed_ms = (time.perf_counter() - start_time) * 1000
            logger.info(f"Found {len(results)} similar segments in {elapsed_ms:.2f}ms")
            
            if results:
                distances = [distance for _, distance in results]
                confidences = [seg.llm_confidence for seg, _ in results]
                logger.debug(f"Similarity distances: {distances}, LLM confidences: {confidences}")
            
            return results
            
        except Exception as e:
            logger.error(f"Failed to find similar segments for pHash {phash}: {e}")
            raise
    
    @async_retry(max_attempts=3, delay=0.5)
    async def store_extracted_events(self, 
                                   poster_segment_id: int,
                                   event_data: Dict[str, Any],
                                   llm_confidence: float,
                                   extraction_model: str) -> int:
        """
        Store extracted event data for a poster segment.
        
        @param poster_segment_id: Database ID of poster segment
        @param event_data: Extracted event data dictionary
        @param llm_confidence: Overall confidence in extraction (0-1)
        @param extraction_model: Model used for extraction
        @return: Database ID of stored event record
        
        @raise ValueError: If parameters are invalid
        """
        if not poster_segment_id or poster_segment_id <= 0:
            raise ValueError("Poster segment ID must be positive")
        
        if llm_confidence < 0.0 or llm_confidence > 1.0:
            raise ValueError("LLM confidence must be between 0.0 and 1.0")
        
        if not extraction_model:
            raise ValueError("Extraction model cannot be empty")
        
        start_time = time.perf_counter()
        logger.debug(f"Storing extracted events for segment ID {poster_segment_id} (confidence: {llm_confidence:.3f})")
        
        try:
            # Extract event fields
            event_title = event_data.get('event_title')
            event_date = event_data.get('event_date') 
            event_location = event_data.get('event_location')
            event_description = event_data.get('event_description')
            sponsors = json.dumps(event_data.get('sponsors', []))
            contact_info = json.dumps(event_data.get('contact_info', {}))
            field_confidences = json.dumps(event_data.get('field_confidences', {}))
            
            async with aiosqlite.connect(self.db_path) as db:
                cursor = await db.execute("""
                    INSERT INTO extracted_events (
                        poster_segment_id, event_title, event_date, event_location,
                        event_description, sponsors, contact_info, llm_confidence,
                        field_confidences, extraction_model, extraction_timestamp, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    poster_segment_id, event_title, event_date, event_location,
                    event_description, sponsors, contact_info, llm_confidence,
                    field_confidences, extraction_model, datetime.now(), datetime.now()
                ))
                
                # Update poster segment status
                await db.execute("""
                    UPDATE poster_segments 
                    SET llm_attempted = TRUE, llm_confidence = ?, has_event_data = TRUE
                    WHERE id = ?
                """, (llm_confidence, poster_segment_id))
                
                await db.commit()
                event_id = cursor.lastrowid
                
                elapsed_ms = (time.perf_counter() - start_time) * 1000
                logger.info(f"Stored extracted events (ID: {event_id}) in {elapsed_ms:.2f}ms")
                logger.debug(f"Event data: title='{event_title}', date='{event_date}', location='{event_location}'")
                
                self._stats["total_events_extracted"] += 1
                return event_id
                
        except Exception as e:
            logger.error(f"Failed to store extracted events for segment ID {poster_segment_id}: {e}")
            raise
    
    @async_retry(max_attempts=3, delay=0.5)
    async def get_extracted_events_for_segment(self, poster_segment_id: int) -> List[ExtractedEventRecord]:
        """
        Retrieve extracted events for a poster segment.
        
        @param poster_segment_id: Database ID of poster segment
        @return: List of extracted event records
        
        @raise ValueError: If poster_segment_id is invalid
        """
        if not poster_segment_id or poster_segment_id <= 0:
            raise ValueError("Poster segment ID must be positive")
        
        start_time = time.perf_counter()
        logger.debug(f"Retrieving extracted events for segment ID {poster_segment_id}")
        
        try:
            events = []
            
            async with aiosqlite.connect(self.db_path) as db:
                async with db.execute("""
                    SELECT id, poster_segment_id, event_title, event_date, event_location,
                           event_description, sponsors, contact_info, llm_confidence,
                           field_confidences, extraction_model, extraction_timestamp, created_at
                    FROM extracted_events 
                    WHERE poster_segment_id = ?
                    ORDER BY llm_confidence DESC, created_at DESC
                """, (poster_segment_id,)) as cursor:
                    
                    async for row in cursor:
                        event = ExtractedEventRecord(
                            id=row[0], poster_segment_id=row[1], event_title=row[2],
                            event_date=row[3], event_location=row[4], event_description=row[5],
                            sponsors=row[6], contact_info=row[7], llm_confidence=row[8],
                            field_confidences=row[9], extraction_model=row[10],
                            extraction_timestamp=datetime.fromisoformat(row[11].replace('Z', '+00:00')) if 'T' in row[11] else datetime.fromisoformat(row[11]),
                            created_at=datetime.fromisoformat(row[12].replace('Z', '+00:00')) if 'T' in row[12] else datetime.fromisoformat(row[12])
                        )
                        events.append(event)
            
            elapsed_ms = (time.perf_counter() - start_time) * 1000
            logger.debug(f"Retrieved {len(events)} events in {elapsed_ms:.2f}ms")
            
            return events
            
        except Exception as e:
            logger.error(f"Failed to retrieve events for segment ID {poster_segment_id}: {e}")
            raise
    
    @async_retry(max_attempts=3, delay=0.5)
    async def store_image_similarity(self, 
                                   image1_id: int,
                                   image2_id: int,
                                   similarity_type: str,
                                   hamming_distance: Optional[int] = None,
                                   confidence: float = 1.0) -> int:
        """
        Store similarity relationship between two images.
        
        @param image1_id: First image ID
        @param image2_id: Second image ID  
        @param similarity_type: Type of similarity (sha256_exact, phash_similar, poster_similar)
        @param hamming_distance: Hamming distance for phash comparisons
        @param confidence: Confidence in similarity relationship (0-1)
        @return: Database ID of similarity record
        
        @raise ValueError: If parameters are invalid
        """
        valid_types = ['sha256_exact', 'phash_similar', 'poster_similar']
        if similarity_type not in valid_types:
            raise ValueError(f"Similarity type must be one of: {valid_types}")
        
        if confidence < 0.0 or confidence > 1.0:
            raise ValueError("Confidence must be between 0.0 and 1.0")
        
        start_time = time.perf_counter()
        logger.debug(f"Storing similarity: {image1_id} -> {image2_id} ({similarity_type})")
        
        try:
            async with aiosqlite.connect(self.db_path) as db:
                cursor = await db.execute("""
                    INSERT OR REPLACE INTO image_similarities (
                        image1_id, image2_id, similarity_type, hamming_distance, confidence, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?)
                """, (image1_id, image2_id, similarity_type, hamming_distance, confidence, datetime.now()))
                
                await db.commit()
                similarity_id = cursor.lastrowid
                
                elapsed_ms = (time.perf_counter() - start_time) * 1000
                logger.debug(f"Stored similarity (ID: {similarity_id}) in {elapsed_ms:.2f}ms")
                
                return similarity_id
                
        except Exception as e:
            logger.error(f"Failed to store similarity {image1_id} -> {image2_id}: {e}")
            raise
    
    def _hamming_distance(self, hash1: str, hash2: str) -> int:
        """
        Calculate Hamming distance between two hash strings.
        
        @param hash1: First hash string
        @param hash2: Second hash string
        @return: Hamming distance (number of differing characters)
        """
        if len(hash1) != len(hash2):
            return max(len(hash1), len(hash2))  # Maximum possible distance
        
        return sum(c1 != c2 for c1, c2 in zip(hash1, hash2))
    
    async def _update_database_stats(self) -> None:
        """
        Update internal database statistics.
        """
        try:
            if os.path.exists(self.db_path):
                self._stats["database_size_bytes"] = os.path.getsize(self.db_path)
                self._stats["last_stats_update"] = datetime.now()
                
                logger.debug(f"Updated database stats: {self._stats['database_size_bytes']} bytes")
            else:
                self._stats["database_size_bytes"] = 0
                
        except Exception as e:
            logger.warning(f"Failed to update database stats: {e}")
    
    async def get_database_analytics(self) -> Dict[str, Any]:
        """
        Get comprehensive database analytics and health information.
        
        @return: Dictionary with detailed analytics data
        """
        start_time = time.perf_counter()
        logger.debug("Generating database analytics...")
        
        try:
            analytics = {
                "runtime_stats": self._stats.copy(),
                "database_path": self.db_path,
                "generated_at": datetime.now().isoformat()
            }
            
            async with aiosqlite.connect(self.db_path) as db:
                # Basic counts
                counts_query = await db.execute("""
                    SELECT 
                        (SELECT COUNT(*) FROM processed_images) as total_images,
                        (SELECT COUNT(*) FROM poster_segments) as total_segments,
                        (SELECT COUNT(*) FROM extracted_events) as total_events,
                        (SELECT COUNT(*) FROM image_similarities) as total_similarities
                """)
                counts = await counts_query.fetchone()
                
                analytics["counts"] = {
                    "total_images": counts[0],
                    "total_segments": counts[1], 
                    "total_events": counts[2],
                    "total_similarities": counts[3]
                }
                
                # Processing stage distribution
                stages_query = await db.execute("""
                    SELECT 
                        SUM(CASE WHEN has_rectangles THEN 1 ELSE 0 END) as has_rectangles,
                        SUM(CASE WHEN posters_detected THEN 1 ELSE 0 END) as posters_detected,
                        SUM(CASE WHEN llm_attempted THEN 1 ELSE 0 END) as llm_attempted,
                        SUM(CASE WHEN llm_events_found THEN 1 ELSE 0 END) as events_found,
                        SUM(CASE WHEN processing_complete THEN 1 ELSE 0 END) as processing_complete
                    FROM processed_images
                """)
                stages = await stages_query.fetchone()
                
                analytics["processing_stages"] = {
                    "has_rectangles": stages[0] or 0,
                    "posters_detected": stages[1] or 0,
                    "llm_attempted": stages[2] or 0,
                    "events_found": stages[3] or 0,
                    "processing_complete": stages[4] or 0
                }
                
                # Confidence distribution
                confidence_query = await db.execute("""
                    SELECT 
                        AVG(llm_confidence) as avg_confidence,
                        MIN(llm_confidence) as min_confidence,
                        MAX(llm_confidence) as max_confidence,
                        SUM(CASE WHEN llm_confidence >= 0.8 THEN 1 ELSE 0 END) as high_confidence,
                        SUM(CASE WHEN llm_confidence >= 0.5 AND llm_confidence < 0.8 THEN 1 ELSE 0 END) as medium_confidence,
                        SUM(CASE WHEN llm_confidence < 0.5 THEN 1 ELSE 0 END) as low_confidence
                    FROM extracted_events
                """)
                confidence = await confidence_query.fetchone()
                
                if confidence[0] is not None:
                    analytics["confidence_distribution"] = {
                        "average": round(confidence[0], 3),
                        "min": round(confidence[1], 3),
                        "max": round(confidence[2], 3),
                        "high_confidence": confidence[3] or 0,
                        "medium_confidence": confidence[4] or 0,
                        "low_confidence": confidence[5] or 0
                    }
                
                await self._update_database_stats()
            
            elapsed_ms = (time.perf_counter() - start_time) * 1000
            logger.info(f"Generated database analytics in {elapsed_ms:.2f}ms")
            
            return analytics
            
        except Exception as e:
            logger.error(f"Failed to generate database analytics: {e}")
            return {"error": str(e), "generated_at": datetime.now().isoformat()}
    
    async def cleanup_old_records(self, days_old: int = 30) -> Dict[str, int]:
        """
        Clean up old database records to manage storage space.
        
        @param days_old: Remove records older than this many days
        @return: Dictionary with cleanup statistics
        """
        start_time = time.perf_counter()
        cutoff_date = datetime.now() - timedelta(days=days_old)
        
        logger.info(f"Starting database cleanup for records older than {days_old} days")
        
        try:
            cleanup_stats = {
                "images_removed": 0,
                "segments_removed": 0,
                "events_removed": 0,
                "similarities_removed": 0
            }
            
            async with aiosqlite.connect(self.db_path) as db:
                # Remove old images (cascades to segments and events due to foreign keys)
                cursor = await db.execute("""
                    DELETE FROM processed_images 
                    WHERE created_at < ? AND processing_complete = FALSE
                """, (cutoff_date,))
                cleanup_stats["images_removed"] = cursor.rowcount
                
                # Remove old similarities
                cursor = await db.execute("""
                    DELETE FROM image_similarities 
                    WHERE created_at < ?
                """, (cutoff_date,))
                cleanup_stats["similarities_removed"] = cursor.rowcount
                
                await db.commit()
            
            await self._update_database_stats()
            
            elapsed_ms = (time.perf_counter() - start_time) * 1000
            total_removed = sum(cleanup_stats.values())
            
            logger.info(f"Database cleanup completed in {elapsed_ms:.2f}ms, removed {total_removed} records")
            logger.debug(f"Cleanup details: {cleanup_stats}")
            
            return cleanup_stats
            
        except Exception as e:
            logger.error(f"Failed to cleanup old database records: {e}")
            return {"error": str(e)}


class ImageHashCalculator:
    """
    Utility class for calculating SHA256 and perceptual hashes of images.
    
    This class provides comprehensive hash calculation with detailed logging
    for debugging and monitoring purposes.
    """
    
    @staticmethod
    def calculate_sha256(image_path: str) -> str:
        """
        Calculate SHA256 hash of an image file.
        
        @param image_path: Path to image file
        @return: SHA256 hash as hex string
        
        @raise FileNotFoundError: If image file doesn't exist
        @raise IOError: If file cannot be read
        """
        if not os.path.exists(image_path):
            raise FileNotFoundError(f"Image file not found: {image_path}")
        
        start_time = time.perf_counter()
        logger.debug(f"Calculating SHA256 for: {os.path.basename(image_path)}")
        
        try:
            sha256_hash = hashlib.sha256()
            
            with open(image_path, 'rb') as f:
                # Read in chunks for memory efficiency
                for chunk in iter(lambda: f.read(8192), b""):
                    sha256_hash.update(chunk)
            
            hex_digest = sha256_hash.hexdigest()
            elapsed_ms = (time.perf_counter() - start_time) * 1000
            
            logger.debug(f"SHA256 calculated in {elapsed_ms:.2f}ms: {hex_digest[:16]}...")
            return hex_digest
            
        except Exception as e:
            logger.error(f"Failed to calculate SHA256 for {image_path}: {e}")
            raise
    
    @staticmethod
    def calculate_phash(image_path: str, hash_size: int = 8) -> str:
        """
        Calculate perceptual hash of an image.
        
        @param image_path: Path to image file
        @param hash_size: Size of hash matrix (default 8x8 = 64 bits)
        @return: Perceptual hash as hex string
        
        @raise FileNotFoundError: If image file doesn't exist
        @raise IOError: If image cannot be processed
        """
        if not os.path.exists(image_path):
            raise FileNotFoundError(f"Image file not found: {image_path}")
        
        start_time = time.perf_counter()
        logger.debug(f"Calculating pHash for: {os.path.basename(image_path)}")
        
        try:
            with Image.open(image_path) as img:
                phash = imagehash.phash(img, hash_size=hash_size)
                phash_str = str(phash)
                
                elapsed_ms = (time.perf_counter() - start_time) * 1000
                logger.debug(f"pHash calculated in {elapsed_ms:.2f}ms: {phash_str}")
                
                return phash_str
                
        except Exception as e:
            logger.error(f"Failed to calculate pHash for {image_path}: {e}")
            raise
    
    @staticmethod
    def calculate_phash_from_array(image_array: np.ndarray, hash_size: int = 8) -> str:
        """
        Calculate perceptual hash from a numpy image array.
        
        @param image_array: Image as numpy array
        @param hash_size: Size of hash matrix (default 8x8 = 64 bits)
        @return: Perceptual hash as hex string
        
        @raise ValueError: If image_array is invalid
        """
        if image_array is None or image_array.size == 0:
            raise ValueError("Image array cannot be empty")
        
        start_time = time.perf_counter()
        logger.debug(f"Calculating pHash for image array shape: {image_array.shape}")
        
        try:
            # Convert numpy array to PIL Image
            if len(image_array.shape) == 3:
                # Color image - convert BGR to RGB if needed
                if image_array.shape[2] == 3:
                    image_array = cv2.cvtColor(image_array, cv2.COLOR_BGR2RGB)
                pil_image = Image.fromarray(image_array)
            else:
                # Grayscale image
                pil_image = Image.fromarray(image_array, mode='L')
            
            phash = imagehash.phash(pil_image, hash_size=hash_size)
            phash_str = str(phash)
            
            elapsed_ms = (time.perf_counter() - start_time) * 1000
            logger.debug(f"pHash calculated in {elapsed_ms:.2f}ms: {phash_str}")
            
            return phash_str
            
        except Exception as e:
            logger.error(f"Failed to calculate pHash for image array: {e}")
            raise
