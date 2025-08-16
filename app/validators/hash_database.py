"""
Hash Database Interface

Simple interface for storing and checking image hashes for duplicate detection.
This can be implemented with different backends (SQLite, Redis, etc.).
"""

import sqlite3
import os
from typing import List, Dict, Any, Optional
import logging
from datetime import datetime

logger = logging.getLogger(__name__)


class HashDatabase:
    """
    Simple SQLite-based hash database for duplicate detection.
    
    Stores SHA-256 hashes and perceptual hashes with metadata.
    """
    
    def __init__(self, db_path: str = "data/image_hashes.db"):
        """
        Initialize hash database.
        
        Args:
            db_path: Path to SQLite database file
        """
        self.db_path = db_path
        self._init_database()
    
    def _init_database(self):
        """Initialize database tables if they don't exist."""
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                
                # Create hashes table
                cursor.execute('''
                    CREATE TABLE IF NOT EXISTS image_hashes (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        sha256_hash TEXT UNIQUE NOT NULL,
                        perceptual_hash TEXT NOT NULL,
                        file_path TEXT,
                        file_size INTEGER,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    )
                ''')
                
                # Create indexes for optimized queries
                cursor.execute('''
                    CREATE INDEX IF NOT EXISTS idx_sha256_hash 
                    ON image_hashes(sha256_hash)
                ''')
                
                cursor.execute('''
                    CREATE INDEX IF NOT EXISTS idx_perceptual_hash 
                    ON image_hashes(perceptual_hash)
                ''')
                
                conn.commit()
                logger.info(f"Hash database initialized at {self.db_path}")
                
        except Exception as e:
            logger.error(f"Failed to initialize hash database: {e}")
            raise
    
    def store_hashes(self, sha256_hash: str, perceptual_hash: str, 
                    file_path: Optional[str] = None, file_size: Optional[int] = None) -> bool:
        """
        Store image hashes in database.
        
        Args:
            sha256_hash: SHA-256 hash of the image file
            perceptual_hash: Perceptual hash of the image
            file_path: Optional original file path
            file_size: Optional file size in bytes
            
        Returns:
            True if stored successfully, False otherwise
        """
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                
                cursor.execute('''
                    INSERT OR IGNORE INTO image_hashes 
                    (sha256_hash, perceptual_hash, file_path, file_size)
                    VALUES (?, ?, ?, ?)
                ''', (sha256_hash, perceptual_hash, file_path, file_size))
                
                conn.commit()
                
                if cursor.rowcount > 0:
                    logger.debug(f"Stored hashes: SHA-256={sha256_hash[:16]}..., pHash={perceptual_hash}")
                    return True
                else:
                    logger.debug(f"Hashes already exist: SHA-256={sha256_hash[:16]}...")
                    return False
                    
        except Exception as e:
            logger.error(f"Failed to store hashes: {e}")
            return False
    
    def check_sha256_exists(self, sha256_hash: str) -> bool:
        """
        Check if SHA-256 hash exists in database.
        
        Args:
            sha256_hash: SHA-256 hash to check
            
        Returns:
            True if hash exists, False otherwise
        """
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                
                cursor.execute(
                    'SELECT COUNT(*) FROM image_hashes WHERE sha256_hash = ?',
                    (sha256_hash,)
                )
                
                count = cursor.fetchone()[0]
                return count > 0
                
        except Exception as e:
            logger.error(f"Failed to check SHA-256 hash: {e}")
            return False
    
    def find_similar_phash(self, perceptual_hash: str, max_distance: int = 5) -> List[Dict[str, Any]]:
        """
        Find perceptual hashes within specified Hamming distance.
        
        Args:
            perceptual_hash: Perceptual hash to compare
            max_distance: Maximum Hamming distance
            
        Returns:
            List of similar hashes with distances
        """
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                
                # Get all perceptual hashes
                cursor.execute('SELECT perceptual_hash, file_path, created_at FROM image_hashes')
                rows = cursor.fetchall()
                
                similar_hashes = []
                
                for stored_hash, file_path, created_at in rows:
                    # Calculate Hamming distance
                    distance = self._hamming_distance(perceptual_hash, stored_hash)
                    
                    if distance <= max_distance:
                        similar_hashes.append({
                            'hash': stored_hash,
                            'distance': distance,
                            'file_path': file_path,
                            'created_at': created_at
                        })
                
                # Sort by distance
                similar_hashes.sort(key=lambda x: x['distance'])
                
                return similar_hashes
                
        except Exception as e:
            logger.error(f"Failed to find similar hashes: {e}")
            return []
    
    def _hamming_distance(self, hash1: str, hash2: str) -> int:
        """
        Calculate Hamming distance between two hash strings.
        
        Args:
            hash1: First hash string
            hash2: Second hash string
            
        Returns:
            Hamming distance
        """
        if len(hash1) != len(hash2):
            return max(len(hash1), len(hash2))
        
        return sum(c1 != c2 for c1, c2 in zip(hash1, hash2))
    
    def get_stats(self) -> Dict[str, Any]:
        """
        Get database statistics.
        
        Returns:
            Dictionary with database statistics
        """
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                
                cursor.execute('SELECT COUNT(*) FROM image_hashes')
                total_hashes = cursor.fetchone()[0]
                
                cursor.execute('SELECT MIN(created_at), MAX(created_at) FROM image_hashes')
                min_date, max_date = cursor.fetchone()
                
                return {
                    "total_hashes": total_hashes,
                    "earliest_entry": min_date,
                    "latest_entry": max_date,
                    "database_size_bytes": os.path.getsize(self.db_path) if os.path.exists(self.db_path) else 0
                }
                
        except Exception as e:
            logger.error(f"Failed to get database stats: {e}")
            return {"error": str(e)}
    
    def cleanup_old_entries(self, days_old: int = 30) -> int:
        """
        Clean up hash entries older than specified days.
        
        Args:
            days_old: Remove entries older than this many days
            
        Returns:
            Number of entries removed
        """
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                
                cursor.execute('''
                    DELETE FROM image_hashes 
                    WHERE created_at < datetime('now', '-{} days')
                '''.format(days_old))
                
                removed_count = cursor.rowcount
                conn.commit()
                
                logger.info(f"Cleaned up {removed_count} hash entries older than {days_old} days")
                return removed_count
                
        except Exception as e:
            logger.error(f"Failed to cleanup old entries: {e}")
            return 0


class InMemoryHashDatabase:
    """
    Simple in-memory hash database for testing purposes.
    """
    
    def __init__(self):
        """Initialize in-memory database."""
        self.sha256_hashes = set()
        self.perceptual_hashes = {}  # hash -> metadata
        logger.info("In-memory hash database initialized")
    
    def store_hashes(self, sha256_hash: str, perceptual_hash: str, 
                    file_path: Optional[str] = None, file_size: Optional[int] = None) -> bool:
        """Store hashes in memory."""
        self.sha256_hashes.add(sha256_hash)
        self.perceptual_hashes[perceptual_hash] = {
            'file_path': file_path,
            'file_size': file_size,
            'created_at': datetime.now().isoformat()
        }
        return True
    
    def check_sha256_exists(self, sha256_hash: str) -> bool:
        """Check if SHA-256 hash exists."""
        return sha256_hash in self.sha256_hashes
    
    def find_similar_phash(self, perceptual_hash: str, max_distance: int = 5) -> List[Dict[str, Any]]:
        """Find similar perceptual hashes."""
        similar_hashes = []
        
        for stored_hash, metadata in self.perceptual_hashes.items():
            distance = self._hamming_distance(perceptual_hash, stored_hash)
            
            if distance <= max_distance:
                similar_hashes.append({
                    'hash': stored_hash,
                    'distance': distance,
                    'file_path': metadata.get('file_path'),
                    'created_at': metadata.get('created_at')
                })
        
        similar_hashes.sort(key=lambda x: x['distance'])
        return similar_hashes
    
    def _hamming_distance(self, hash1: str, hash2: str) -> int:
        """Calculate Hamming distance."""
        if len(hash1) != len(hash2):
            return max(len(hash1), len(hash2))
        return sum(c1 != c2 for c1, c2 in zip(hash1, hash2))
    
    def get_stats(self) -> Dict[str, Any]:
        """Get database statistics."""
        return {
            "total_hashes": len(self.perceptual_hashes),
            "sha256_count": len(self.sha256_hashes),
            "type": "in_memory"
        }
