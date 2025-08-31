"""
Pure functions for perceptual hashing operations.
"""

import imagehash
from PIL import Image
import io
from typing import Optional, Dict, Any
from google.cloud import firestore

from utils.cost_tracker import CostTracker


def generate_perceptual_hash(image: Image.Image) -> str:
    """Pure function for hash generation."""
    # Use imagehash library for perceptual hashing
    phash = imagehash.phash(image)
    return str(phash)


def calculate_perceptual_hash_from_bytes(image_bytes: bytes) -> str:
    """Calculate perceptual hash from image bytes."""
    image = Image.open(io.BytesIO(image_bytes))
    return generate_perceptual_hash(image)


async def check_duplicate_image(
    phash: str,
    db_client: firestore.AsyncClient,
    cost_tracker: CostTracker,
    request_id: str,
    threshold: int = 5
) -> Optional[dict]:
    """Check for similar images in database.

    Returns:
        {"is_duplicate": bool, "original_id": str, "similarity": float}
    """
    # Query hash collection for similar hashes
    # For now, we'll do exact match - in production, you'd want to implement
    # hamming distance comparison for near-duplicates
    
    existing_query = db_client.collection('raw_events').where('perceptual_hash', '==', phash).limit(1)
    existing_docs = await existing_query.get()
    
    # Track Firestore read cost
    cost_tracker.track_firestore_operation(
        operation="read",
        document_count=1,
        is_write=False,
        collection="raw_events",
        request_id=request_id,
        metadata={"operation": "duplicate_check", "hash": phash}
    )
    
    if existing_docs:
        doc = existing_docs[0]
        doc_data = doc.to_dict()
        
        # Convert Firestore timestamps to ISO strings to avoid JSON serialization issues
        if 'created_at' in doc_data and doc_data['created_at']:
            try:
                doc_data['created_at'] = doc_data['created_at'].isoformat()
            except (AttributeError, TypeError):
                pass  # Keep original value if conversion fails
        
        # Handle any other datetime fields that might exist
        for key, value in doc_data.items():
            if hasattr(value, 'isoformat'):  # Check if it's a datetime-like object
                try:
                    doc_data[key] = value.isoformat()
                except (AttributeError, TypeError):
                    pass  # Keep original value if conversion fails
        
        return {
            "is_duplicate": True,
            "original_id": doc.id,
            "similarity": 1.0,  # Exact match
            "original_hash": doc_data.get('perceptual_hash'),
            "cached_data": doc_data  # Return the full cached event data
        }
    
    return {
        "is_duplicate": False,
        "original_id": None,
        "similarity": 0.0
    }


def calculate_similarity(phash1: str, phash2: str) -> int:
    """Pure hamming distance calculation."""
    # Handle empty hashes
    if not phash1 or not phash2:
        return 0 if phash1 == phash2 else 999
    
    # Convert hex strings to imagehash objects for comparison
    try:
        hash1 = imagehash.hex_to_hash(phash1)
        hash2 = imagehash.hex_to_hash(phash2)
        return hash1 - hash2  # Returns hamming distance
    except Exception:
        return 999  # Maximum distance if conversion fails


def are_images_similar(phash1: str, phash2: str, threshold: int = 5) -> bool:
    """Check if two perceptual hashes represent similar images."""
    distance = calculate_similarity(phash1, phash2)
    return distance <= threshold


def normalize_entity_name(name: str, entity_type: str = None) -> str:
    """Create canonical name for entity deduplication."""
    # Lowercase, remove special chars, sort words
    cleaned = name.lower().strip()
    
    # Handle special characters like ë -> e
    cleaned = cleaned.replace('ë', 'e').replace('ï', 'i').replace('ö', 'o').replace('ü', 'u')
    cleaned = cleaned.replace('á', 'a').replace('é', 'e').replace('í', 'i').replace('ó', 'o').replace('ú', 'u')
    
    # Remove non-alphanumeric characters except spaces
    cleaned = ''.join(c for c in cleaned if c.isalnum() or c.isspace())
    words = sorted(cleaned.split())
    canonical = ' '.join(words)

    # Add type suffix for uniqueness
    if entity_type:
        canonical = f"{canonical}_{entity_type.lower()}"

    return canonical


def validate_image_format(image_bytes: bytes) -> dict:
    """Validate image format and extract metadata.

    Returns:
        {"valid": bool, "format": str, "dimensions": tuple, "error": str}
    """
    try:
        img = Image.open(io.BytesIO(image_bytes))
        return {
            'valid': True,
            'format': img.format,
            'dimensions': img.size,
            'mode': img.mode,
            'size_bytes': len(image_bytes)
        }
    except Exception as e:
        return {
            'valid': False, 
            'error': str(e),
            'format': None,
            'dimensions': None,
            'mode': None,
            'size_bytes': len(image_bytes)
        }


async def check_hybrid_duplicates(
    perceptual_hash: str,
    text_data: Dict[str, Any],
    db_client: firestore.AsyncClient,
    cost_tracker: CostTracker,
    request_id: str,
    phash_threshold: int = 5,
    text_similarity_threshold: float = 0.8
) -> Dict[str, Any]:
    """Check for duplicates using both perceptual hash and text analysis.
    
    Args:
        perceptual_hash: Perceptual hash of the image
        text_data: Normalized text data from OCR
        db_client: Firestore client
        cost_tracker: Cost tracking instance
        request_id: Request ID for tracking
        phash_threshold: Hamming distance threshold for perceptual hash
        text_similarity_threshold: Similarity threshold for text matching
        
    Returns:
        Dictionary with duplicate detection results
    """
    # Step 1: Quick perceptual hash check (exact match first)
    phash_result = await check_duplicate_image(
        phash=perceptual_hash,
        db_client=db_client,
        cost_tracker=cost_tracker,
        request_id=request_id,
        threshold=phash_threshold
    )
    
    if phash_result and phash_result.get('is_duplicate'):
        return {
            'is_duplicate': True,
            'original_id': phash_result['original_id'],
            'duplicate_type': 'perceptual',
            'similarity_scores': {
                'perceptual': phash_result.get('similarity', 1.0),
                'text': None
            },
            'match_confidence': 0.95  # High confidence for perceptual match
        }
    
    # Step 2: Simple text hash check (your original idea)
    try:
        current_text_hash = text_data.get('text_hash')
        if not current_text_hash:
            # No text extracted, skip text check
            pass
        else:
            # Query for exact text hash match
            text_query = db_client.collection('raw_events')\
                .where('text_hash', '==', current_text_hash)\
                .limit(1)
            
            text_docs = await text_query.get()
            
            # Track Firestore read cost
            cost_tracker.track_firestore_operation(
                operation="read",
                document_count=1,
                is_write=False,
                collection="raw_events",
                request_id=request_id,
                metadata={"operation": "text_hash_check"}
            )
            
            if text_docs:
                # Found text duplicate
                text_doc = text_docs[0]
                return {
                    'is_duplicate': True,
                    'original_id': text_doc.id,
                    'duplicate_type': 'text',
                    'similarity_scores': {
                        'perceptual': phash_result.get('similarity', 0.0) if phash_result else 0.0,
                        'text': 1.0  # Exact hash match
                    },
                    'match_confidence': 1.0
                }
    
    except Exception as e:
        # Log error but don't fail the entire process
        logger.warning(f"Text duplicate check failed: {str(e)}")
    
    # Step 3: No duplicates found
    return {
        'is_duplicate': False,
        'original_id': None,
        'duplicate_type': None,
        'similarity_scores': {
            'perceptual': phash_result.get('similarity', 0.0) if phash_result else 0.0,
            'text': None
        },
        'match_confidence': 0.0
    }
