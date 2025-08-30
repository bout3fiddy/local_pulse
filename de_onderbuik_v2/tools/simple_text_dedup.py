"""
Simple text-based deduplication for poster images.
Minimal implementation focused on your core idea: sort text and hash it.
"""

import hashlib
import re
from typing import Dict, Any


def extract_and_hash_text(extracted_text: str) -> Dict[str, Any]:
    """Your original idea: clean text, sort it, hash it.
    
    Args:
        extracted_text: Raw OCR text from image
        
    Returns:
        Dictionary with text hash and metadata
    """
    # Clean the text
    cleaned = clean_text(extracted_text)
    
    # Sort words (your core idea)
    words = sorted(cleaned.split())
    sorted_text = ' '.join(words)
    
    # Hash it
    text_hash = hashlib.md5(sorted_text.encode()).hexdigest()
    
    return {
        'text_hash': text_hash,
        'sorted_text': sorted_text,
        'word_count': len(words),
        'original_length': len(extracted_text)
    }


def clean_text(text: str) -> str:
    """Simple text cleaning for poster content."""
    # Convert to lowercase
    text = text.lower()
    
    # Remove extra whitespace
    text = re.sub(r'\s+', ' ', text.strip())
    
    # Remove special characters but keep basic punctuation
    text = re.sub(r'[^\w\s\-.,!?€$]', '', text)
    
    # Remove common noise words
    noise_words = {'presents', 'proudly', 'official', 'tickets', 'available', 'info'}
    words = [w for w in text.split() if w not in noise_words]
    
    return ' '.join(words)


def is_text_duplicate(hash1: str, hash2: str) -> bool:
    """Simple exact hash comparison."""
    return hash1 == hash2
