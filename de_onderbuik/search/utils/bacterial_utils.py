"""
Bacterial utility functions for search operations.

Pure, dependency-free functions that can be "yoinked" and reused anywhere.
These functions follow the bacterial code philosophy - no external dependencies,
no side effects, just pure computation.
"""

import hashlib
import re
from typing import Dict, Any, List, Optional, Tuple


def calculate_entity_importance(entity: Dict[str, Any], priority_weight: float = 1.0) -> float:
    """
    Calculate importance score for entity to determine budget priority.
    
    Args:
        entity: Entity information
        priority_weight: Weight factor for this budget level
        
    Returns:
        Importance score (higher = more important)
    """
    score = 0.0
    
    # Entity type priority
    entity_type = entity.get('entity_type', '')
    if entity_type == 'venue':
        score += 1.0  # Venues often critical for location info
    elif entity_type == 'artist':
        score += 0.8
    
    # Position in lineup (if available)
    position = entity.get('lineup_position', 999)
    if position <= 2:  # Top 2 in lineup
        score += 1.0
    elif position <= 5:  # Top 5
        score += 0.5
    
    # Confidence in entity recognition
    confidence = entity.get('confidence', 0.5)
    score += confidence * 0.5
    
    # Apply priority weight
    score *= priority_weight
    
    return score


def extract_url_keywords(url: str) -> List[str]:
    """
    Extract meaningful keywords from a URL.
    
    Args:
        url: URL to extract keywords from
        
    Returns:
        List of extracted keywords
    """
    if not url:
        return []
    
    # Remove protocol and www
    clean_url = re.sub(r'^https?://(www\.)?', '', url.lower())
    
    # Split by common delimiters
    parts = re.split(r'[/\-_\.\?\&=]', clean_url)
    
    # Filter out common words and short strings
    stop_words = {'com', 'org', 'net', 'www', 'http', 'https', 'the', 'and', 'or', 'in', 'on', 'at'}
    keywords = []
    
    for part in parts:
        if len(part) > 2 and part not in stop_words and part.isalpha():
            keywords.append(part)
    
    return keywords[:10]  # Limit to prevent bloat


def calculate_text_similarity(text1: str, text2: str) -> float:
    """
    Calculate simple text similarity score using word overlap.
    
    Args:
        text1: First text string
        text2: Second text string
        
    Returns:
        Similarity score between 0.0 and 1.0
    """
    if not text1 or not text2:
        return 0.0
    
    # Normalize and split into words
    words1 = set(re.findall(r'\w+', text1.lower()))
    words2 = set(re.findall(r'\w+', text2.lower()))
    
    if not words1 or not words2:
        return 0.0
    
    # Calculate Jaccard similarity
    intersection = len(words1.intersection(words2))
    union = len(words1.union(words2))
    
    return intersection / union if union > 0 else 0.0


def generate_cache_key(entity_name: str, entity_type: str, level: str = '') -> str:
    """
    Generate consistent cache key for entity data.
    
    Args:
        entity_name: Name of the entity
        entity_type: Type of entity
        level: Optional cache level
        
    Returns:
        Consistent cache key string
    """
    # Normalize inputs
    normalized_name = entity_name.lower().strip()
    normalized_type = entity_type.lower().strip()
    normalized_level = level.lower().strip() if level else ''
    
    # Create composite key
    key_parts = [normalized_name, normalized_type]
    if normalized_level:
        key_parts.append(normalized_level)
    
    composite_key = '|'.join(key_parts)
    
    # Hash for consistent length and character safety
    return hashlib.md5(composite_key.encode('utf-8')).hexdigest()


def validate_entity_data(entity: Dict[str, Any]) -> Tuple[bool, List[str]]:
    """
    Validate entity data structure and return issues.
    
    Args:
        entity: Entity data to validate
        
    Returns:
        Tuple of (is_valid, list_of_issues)
    """
    issues = []
    
    # Required fields
    if not entity.get('entity_name'):
        issues.append('Missing entity_name')
    
    if not entity.get('entity_type'):
        issues.append('Missing entity_type')
    
    # Type validation
    entity_name = entity.get('entity_name')
    if entity_name and not isinstance(entity_name, str):
        issues.append('entity_name must be string')
    
    if entity_name and len(entity_name.strip()) == 0:
        issues.append('entity_name cannot be empty')
    
    # Confidence validation
    confidence = entity.get('confidence')
    if confidence is not None:
        if not isinstance(confidence, (int, float)):
            issues.append('confidence must be numeric')
        elif not 0.0 <= confidence <= 1.0:
            issues.append('confidence must be between 0.0 and 1.0')
    
    return len(issues) == 0, issues


def extract_domain_from_url(url: str) -> str:
    """
    Extract domain name from URL.
    
    Args:
        url: URL to extract domain from
        
    Returns:
        Domain name or empty string if invalid
    """
    if not url or not isinstance(url, str):
        return ''
    
    # Remove protocol
    clean_url = re.sub(r'^https?://', '', url.lower())
    
    # Extract domain (everything before first slash)
    domain = clean_url.split('/')[0]
    
    # Remove www prefix
    domain = re.sub(r'^www\.', '', domain)
    
    # Basic validation
    if '.' not in domain or len(domain) < 4:
        return ''
    
    return domain


def normalize_artist_name(name: str) -> str:
    """
    Normalize artist name for consistent matching.
    
    Args:
        name: Artist name to normalize
        
    Returns:
        Normalized artist name
    """
    if not name or not isinstance(name, str):
        return ''
    
    # Basic cleaning
    normalized = name.strip()
    
    # Remove common prefixes/suffixes
    prefixes = ['the ', 'dj ', 'mc ', 'ft. ', 'feat. ']
    for prefix in prefixes:
        if normalized.lower().startswith(prefix):
            normalized = normalized[len(prefix):]
    
    # Remove parenthetical info
    normalized = re.sub(r'\([^)]*\)', '', normalized)
    
    # Clean whitespace
    normalized = ' '.join(normalized.split())
    
    return normalized.strip()


def calculate_budget_priority_score(event_data: Dict[str, Any]) -> int:
    """
    Calculate priority score for budget allocation.
    
    Args:
        event_data: Event data to analyze
        
    Returns:
        Priority score (higher = more important)
    """
    score = 1  # Base score
    
    extracted_data = event_data.get('extractedData', [])
    event_info = extracted_data[0] if extracted_data else {}
    
    # Time urgency
    date_score = _calculate_date_urgency_score(event_info.get('date_time', ''))
    score += date_score
    
    # Artist count penalty
    artist_count = len(event_info.get('artists', []))
    if artist_count > 10:
        score -= 3
    elif artist_count > 5:
        score -= 1
    
    # Confidence penalty
    confidence = event_data.get('confidence_score', 1.0)
    if confidence < 0.7:
        score -= 3
    
    # User priority
    if event_data.get('user_priority') == 'high':
        score += 2
    
    return score


def _calculate_date_urgency_score(date_str: str) -> int:
    """Calculate urgency score based on event date."""
    if not date_str:
        return 0
    
    # This would normally parse dates, but keeping it simple for bacterial function
    # Look for keywords indicating urgency
    urgent_keywords = ['today', 'tomorrow', 'tonight', 'this week']
    future_keywords = ['next year', '2025', '2026']
    
    date_lower = date_str.lower()
    
    if any(keyword in date_lower for keyword in urgent_keywords):
        return 3  # High urgency
    elif any(keyword in date_lower for keyword in future_keywords):
        return -3  # Low urgency
    
    return 0  # Neutral


def clean_search_content(content: str, max_length: int = 500) -> str:
    """
    Clean and truncate search result content.
    
    Args:
        content: Raw content to clean
        max_length: Maximum length to truncate to
        
    Returns:
        Cleaned content string
    """
    if not content or not isinstance(content, str):
        return ''
    
    # Remove excessive whitespace
    cleaned = ' '.join(content.split())
    
    # Remove common HTML artifacts that might slip through
    cleaned = re.sub(r'&[a-zA-Z0-9#]+;', ' ', cleaned)
    
    # Truncate if too long
    if len(cleaned) > max_length:
        # Try to truncate at word boundary
        truncated = cleaned[:max_length]
        last_space = truncated.rfind(' ')
        if last_space > max_length * 0.8:  # If we can truncate near the end
            cleaned = truncated[:last_space] + '...'
        else:
            cleaned = truncated + '...'
    
    return cleaned


def extract_social_media_handles(text: str) -> Dict[str, str]:
    """
    Extract social media handles from text.
    
    Args:
        text: Text to search for social media handles
        
    Returns:
        Dictionary mapping platform to handle
    """
    if not text:
        return {}
    
    handles = {}
    
    # Instagram patterns
    instagram_patterns = [
        r'@([a-zA-Z0-9_\.]+)',  # @username
        r'instagram\.com/([a-zA-Z0-9_\.]+)',  # Full URL
    ]
    
    for pattern in instagram_patterns:
        matches = re.findall(pattern, text.lower())
        if matches:
            handles['instagram'] = matches[0]
            break
    
    # Twitter/X patterns
    twitter_patterns = [
        r'twitter\.com/([a-zA-Z0-9_]+)',
        r'x\.com/([a-zA-Z0-9_]+)',
    ]
    
    for pattern in twitter_patterns:
        matches = re.findall(pattern, text.lower())
        if matches:
            handles['twitter'] = matches[0]
            break
    
    return handles


def is_valid_email(email: str) -> bool:
    """
    Basic email validation.
    
    Args:
        email: Email address to validate
        
    Returns:
        True if email appears valid
    """
    if not email or not isinstance(email, str):
        return False
    
    # Simple regex for basic email validation
    pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
    return bool(re.match(pattern, email.strip()))


def extract_phone_numbers(text: str) -> List[str]:
    """
    Extract phone numbers from text.
    
    Args:
        text: Text to search for phone numbers
        
    Returns:
        List of found phone numbers
    """
    if not text:
        return []
    
    # Common phone number patterns
    patterns = [
        r'\+\d{1,4}\s?\d{1,4}\s?\d{3,4}\s?\d{3,4}',  # International format
        r'\(\d{3}\)\s?\d{3}-?\d{4}',  # (123) 456-7890
        r'\d{3}-\d{3}-\d{4}',  # 123-456-7890
        r'\d{10}',  # 1234567890
    ]
    
    phone_numbers = []
    for pattern in patterns:
        matches = re.findall(pattern, text)
        phone_numbers.extend(matches)
    
    # Basic deduplication and cleaning
    cleaned_numbers = []
    for number in phone_numbers:
        cleaned = re.sub(r'[^\d+]', '', number)
        if len(cleaned) >= 10 and cleaned not in cleaned_numbers:
            cleaned_numbers.append(number)  # Keep original format
    
    return cleaned_numbers[:5]  # Limit results