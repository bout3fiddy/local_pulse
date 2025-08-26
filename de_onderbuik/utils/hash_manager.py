"""
Unified hash management for image processing workflow.

This module provides a consolidated approach to storing and retrieving perceptual hashes
for both full images and poster segments, eliminating data duplication and simplifying queries.
"""

import logging
from de_onderbuik.utils.logging_config import get_logger
from datetime import datetime
from enum import Enum
from typing import Dict, Any, List, Optional, Tuple

try:
    from google.cloud import firestore
except ImportError:
    firestore = None

logger = get_logger(__name__)


class HashType(Enum):
    """Types of perceptual hashes stored in the system."""
    FULL_IMAGE = "full_image"
    POSTER_SEGMENT = "poster_segment"


class UnifiedHashManager:
    """
    Manages perceptual hashes in a single, unified collection.
    
    This replaces the separate processed_images and poster_segments collections
    with a single image_hashes collection that can store both types of hashes
    with proper relationships.
    """
    
    def __init__(self, project_id: Optional[str] = None):
        """
        Initialize the unified hash manager.
        
        Args:
            project_id: GCP project ID. If None, uses default credentials.
        """
        if firestore is None:
            raise ImportError("google-cloud-firestore is required for UnifiedHashManager")
            
        self.db = firestore.Client(project=project_id) if project_id else firestore.Client()
        self.collection = self.db.collection('image_hashes')
    
    async def check_duplicate_image(self, phash: str) -> Optional[Dict[str, Any]]:
        """
        Check if a full image hash already exists.
        
        Args:
            phash: Perceptual hash of the full image
            
        Returns:
            Dictionary with duplicate information or None if not found
        """
        try:
            from google.cloud.firestore_v1.base_query import FieldFilter
            
            query = (self.collection
                    .where(filter=FieldFilter('phash', '==', phash))
                    .where(filter=FieldFilter('hash_type', '==', HashType.FULL_IMAGE.value))
                    .limit(1))
            
            docs = query.get()
            
            if docs:
                doc = docs[0]
                doc_data = doc.to_dict()
                
                return {
                    'is_duplicate': True,
                    'original_hash_id': doc.id,
                    'raw_event_id': doc_data.get('raw_event_id'),
                    'poster_regions': doc_data.get('poster_regions', []),
                    'processed_at': doc_data.get('processed_at'),
                    'image_path': doc_data.get('image_path')
                }
            
            return None
            
        except Exception as e:
            logger.error(f"Error checking duplicate image for hash '{phash}': {e}")
            return None
    
    async def check_duplicate_segment(self, phash: str) -> Optional[Dict[str, Any]]:
        """
        Check if a poster segment hash already exists.
        
        Args:
            phash: Perceptual hash of the poster segment
            
        Returns:
            Dictionary with duplicate information or None if not found
        """
        try:
            from google.cloud.firestore_v1.base_query import FieldFilter
            
            query = (self.collection
                    .where(filter=FieldFilter('phash', '==', phash))
                    .where(filter=FieldFilter('hash_type', '==', HashType.POSTER_SEGMENT.value))
                    .limit(1))
            
            docs = query.get()
            
            if docs:
                doc = docs[0]
                doc_data = doc.to_dict()
                
                return {
                    'is_duplicate': True,
                    'original_hash_id': doc.id,
                    'analysis_result': doc_data.get('analysis_result'),
                    'parent_image_hash': doc_data.get('parent_image_hash'),
                    'processed_at': doc_data.get('processed_at')
                }
            
            return None
            
        except Exception as e:
            logger.error(f"Error checking duplicate segment for hash '{phash}': {e}")
            return None
    
    async def store_image_hash(self, phash: str, raw_event_id: str, 
                              poster_regions: List[Dict[str, Any]], 
                              image_path: str) -> str:
        """
        Store a full image perceptual hash.
        
        Args:
            phash: Perceptual hash of the image
            raw_event_id: ID of the raw event this image belongs to
            poster_regions: Detected poster regions in the image
            image_path: Path to the original image
            
        Returns:
            Document ID of the stored hash record
        """
        try:
            hash_doc = {
                'phash': phash,
                'hash_type': HashType.FULL_IMAGE.value,
                'raw_event_id': raw_event_id,
                'poster_regions': poster_regions,
                'image_path': image_path,
                'processed_at': firestore.SERVER_TIMESTAMP,
                'created_at': datetime.now()
            }
            
            doc_ref = self.collection.add(hash_doc)
            hash_id = doc_ref[1].id
            
            logger.info(f"✅ Stored image hash {phash} with ID {hash_id}")
            return hash_id
            
        except Exception as e:
            logger.error(f"Error storing image hash '{phash}': {e}")
            raise
    
    async def store_segment_hash(self, phash: str, analysis_result: Dict[str, Any],
                                parent_image_hash: str) -> str:
        """
        Store a poster segment perceptual hash.
        
        Args:
            phash: Perceptual hash of the poster segment
            analysis_result: Analysis results from the multimodal LLM
            parent_image_hash: Hash of the parent full image
            
        Returns:
            Document ID of the stored hash record
        """
        try:
            hash_doc = {
                'phash': phash,
                'hash_type': HashType.POSTER_SEGMENT.value,
                'analysis_result': analysis_result,
                'parent_image_hash': parent_image_hash,
                'processed_at': firestore.SERVER_TIMESTAMP,
                'created_at': datetime.now()
            }
            
            doc_ref = self.collection.add(hash_doc)
            hash_id = doc_ref[1].id
            
            logger.info(f"✅ Stored segment hash {phash} with ID {hash_id}")
            return hash_id
            
        except Exception as e:
            logger.error(f"Error storing segment hash '{phash}': {e}")
            raise
    
    async def get_segments_for_image(self, parent_image_hash: str) -> List[Dict[str, Any]]:
        """
        Get all poster segment hashes for a given parent image.
        
        Args:
            parent_image_hash: Hash of the parent full image
            
        Returns:
            List of segment hash documents
        """
        try:
            from google.cloud.firestore_v1.base_query import FieldFilter
            
            query = (self.collection
                    .where(filter=FieldFilter('hash_type', '==', HashType.POSTER_SEGMENT.value))
                    .where(filter=FieldFilter('parent_image_hash', '==', parent_image_hash)))
            
            docs = query.stream()
            
            segments = []
            for doc in docs:
                doc_data = doc.to_dict()
                doc_data['hash_id'] = doc.id
                segments.append(doc_data)
            
            return segments
            
        except Exception as e:
            logger.error(f"Error getting segments for image hash '{parent_image_hash}': {e}")
            return []
    
    async def cleanup_orphaned_segments(self) -> int:
        """
        Clean up poster segment hashes that no longer have a parent image.
        
        Returns:
            Number of orphaned segments cleaned up
        """
        try:
            from google.cloud.firestore_v1.base_query import FieldFilter
            
            # Get all segment hashes
            segments_query = self.collection.where(filter=FieldFilter('hash_type', '==', HashType.POSTER_SEGMENT.value))
            segments = segments_query.stream()
            
            # Get all image hashes
            images_query = self.collection.where(filter=FieldFilter('hash_type', '==', HashType.FULL_IMAGE.value))
            image_hashes = {doc.to_dict()['phash'] for doc in images_query.stream()}
            
            # Find orphaned segments
            orphaned_segments = []
            for segment_doc in segments:
                segment_data = segment_doc.to_dict()
                parent_hash = segment_data.get('parent_image_hash')
                
                if parent_hash not in image_hashes:
                    orphaned_segments.append(segment_doc.reference)
            
            # Delete orphaned segments in batches
            deleted_count = 0
            batch_size = 500
            
            for i in range(0, len(orphaned_segments), batch_size):
                batch = self.db.batch()
                batch_refs = orphaned_segments[i:i + batch_size]
                
                for ref in batch_refs:
                    batch.delete(ref)
                    deleted_count += 1
                
                batch.commit()
            
            if deleted_count > 0:
                logger.info(f"🧹 Cleaned up {deleted_count} orphaned segment hashes")
            
            return deleted_count
            
        except Exception as e:
            logger.error(f"Error during cleanup: {e}")
            return 0
    
    async def get_hash_statistics(self) -> Dict[str, Any]:
        """
        Get statistics about stored hashes.
        
        Returns:
            Dictionary with hash statistics
        """
        try:
            from google.cloud.firestore_v1.base_query import FieldFilter
            
            # Count full image hashes
            images_query = self.collection.where(filter=FieldFilter('hash_type', '==', HashType.FULL_IMAGE.value))
            image_count = len(list(images_query.stream()))
            
            # Count segment hashes
            segments_query = self.collection.where(filter=FieldFilter('hash_type', '==', HashType.POSTER_SEGMENT.value))
            segment_count = len(list(segments_query.stream()))
            
            return {
                'total_hashes': image_count + segment_count,
                'full_image_hashes': image_count,
                'poster_segment_hashes': segment_count,
                'collection_name': 'image_hashes'
            }
            
        except Exception as e:
            logger.error(f"Error getting hash statistics: {e}")
            return {
                'total_hashes': 0,
                'full_image_hashes': 0,
                'poster_segment_hashes': 0,
                'error': str(e)
            }
