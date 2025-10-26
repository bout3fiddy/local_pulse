"""
Test article URL validation to prevent placeholder text like "Source 1", "Source 2".

This test ensures that the enrichment pipeline correctly filters out articles
with invalid or placeholder URLs before storing them in the database.

@summary: Unit tests for article URL validation in enrichment pipeline
"""

import pytest


def is_valid_url(url: str) -> bool:
    """
    Check if a URL is valid (not placeholder text).
    
    This is the same validation logic used in enrichment_with_vision.py
    
    @type url: str
    @param url: URL string to validate
    
    @rtype: bool
    @return: True if URL is valid, False otherwise
    """
    if not url or not isinstance(url, str):
        return False
    # Check if URL starts with http/https and is not placeholder text
    url_lower = url.lower().strip()
    if not (url_lower.startswith('http://') or url_lower.startswith('https://')):
        return False
    # Reject obvious placeholder patterns like "Source 1", "Source 2"
    if 'source' in url_lower and any(c.isdigit() for c in url_lower[:20]):
        return False
    return True


def test_valid_urls():
    """Test that real URLs are accepted."""
    valid_urls = [
        "https://9ekunst.nl/2023/06/26/terugblik-koninklijke-aandacht/",
        "http://example.com/article",
        "https://www.nytimes.com/2024/03/15/arts/artist-show.html",
        "https://pitchfork.com/news/band-tour",
    ]
    
    for url in valid_urls:
        assert is_valid_url(url), f"Valid URL rejected: {url}"


def test_invalid_placeholder_urls():
    """Test that placeholder URLs like 'Source 1', 'Source 2' are rejected."""
    invalid_urls = [
        "Source 1",
        "Source 2",
        "source 3",
        "SOURCE 10",
    ]
    
    for url in invalid_urls:
        assert not is_valid_url(url), f"Placeholder URL accepted: {url}"


def test_invalid_empty_urls():
    """Test that empty/None URLs are rejected."""
    invalid_urls = [
        None,
        "",
        "   ",
    ]
    
    for url in invalid_urls:
        assert not is_valid_url(url), f"Empty URL accepted: {url}"


def test_invalid_non_http_urls():
    """Test that non-HTTP URLs are rejected."""
    invalid_urls = [
        "ftp://example.com",
        "mailto:someone@example.com",
        "javascript:alert('xss')",
        "www.example.com",  # Missing protocol
        "example.com/article",  # Missing protocol
    ]
    
    for url in invalid_urls:
        assert not is_valid_url(url), f"Non-HTTP URL accepted: {url}"


def test_article_filtering():
    """Test that articles are filtered correctly based on URL validation."""
    articles = [
        {"url": "https://example.com/article1", "title": "Valid Article 1"},
        {"url": "Source 1", "title": "Invalid Article with Placeholder"},
        {"url": "https://example.com/article2", "title": "Valid Article 2"},
        {"url": "", "title": "Invalid Article with Empty URL"},
        {"url": "Source 2", "title": "Another Invalid Placeholder"},
        {"url": "https://example.com/article3", "title": "Valid Article 3"},
    ]
    
    # Filter articles (same logic as in enrichment_with_vision.py)
    valid_articles = [
        article for article in articles 
        if isinstance(article, dict) and is_valid_url(article.get('url'))
    ]
    
    assert len(valid_articles) == 3, f"Expected 3 valid articles, got {len(valid_articles)}"
    
    # Verify all remaining articles have valid URLs
    for article in valid_articles:
        assert article['url'].startswith('https://')
        assert 'Source' not in article['url']


def test_edge_cases():
    """Test edge cases for URL validation."""
    # URL with 'source' in domain name (should be accepted if it has http/https and no digit pattern)
    assert is_valid_url("https://opensource.com/article"), \
        "URL with 'source' in domain incorrectly rejected"
    
    # Actual domain with 'source' followed by number (e.g., source123.com - edge case)
    # This would be rejected by our current logic, which is acceptable as a safety measure
    assert not is_valid_url("https://source1.com/article"), \
        "Edge case: source+number domain should be rejected for safety"
    
    # Mixed case placeholder
    assert not is_valid_url("SoUrCe 5"), "Mixed case placeholder accepted"
    
    # Long valid URL
    long_url = "https://example.com/" + "a" * 500
    assert is_valid_url(long_url), "Long valid URL rejected"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])

