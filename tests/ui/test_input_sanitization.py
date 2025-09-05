"""Security tests for web interface.

Tests content sanitization, XSS prevention, and input validation.
"""

import pytest
from de_onderbuik_v3.interfaces.web.security import (
    ContentSanitizer,
    sanitize_content,
    sanitize_user_input
)


def test_content_sanitizer_removes_script_tags():
    """Test that script tags are removed."""
    sanitizer = ContentSanitizer()
    
    # Test script tag removal
    malicious = "<script>alert('XSS')</script>Hello"
    result = sanitizer.sanitize(malicious)
    assert "<script>" not in result
    assert "alert" not in result
    assert "Hello" in result


def test_content_sanitizer_allows_safe_tags():
    """Test that safe HTML tags are preserved."""
    sanitizer = ContentSanitizer()
    
    # Test safe tags
    safe_html = "<b>Bold</b> <i>Italic</i> <code>Code</code>"
    result = sanitizer.sanitize(safe_html)
    assert "<b>Bold</b>" in result
    assert "<i>Italic</i>" in result
    assert "<code>Code</code>" in result


def test_content_sanitizer_removes_event_handlers():
    """Test that event handlers are removed."""
    sanitizer = ContentSanitizer()
    
    # Test event handler removal
    malicious = '<div onclick="alert(1)">Click me</div>'
    result = sanitizer.sanitize(malicious)
    assert "onclick" not in result
    assert "alert" not in result
    assert "Click me" in result


def test_content_sanitizer_removes_javascript_protocol():
    """Test that javascript: protocol is removed."""
    sanitizer = ContentSanitizer()
    
    # Test javascript: protocol removal
    malicious = '<a href="javascript:alert(1)">Link</a>'
    result = sanitizer.sanitize(malicious)
    assert "javascript:" not in result.lower()
    assert "alert" not in result


def test_content_sanitizer_sanitizes_css():
    """Test that CSS is sanitized."""
    sanitizer = ContentSanitizer()
    
    # Test CSS sanitization
    malicious = '<div style="background: url(javascript:alert(1))">Text</div>'
    result = sanitizer.sanitize(malicious)
    assert "javascript:" not in result.lower()
    assert "alert" not in result
    
    # Test safe CSS is preserved
    safe_css = '<div style="color: #00ff00;">Green text</div>'
    result = sanitizer.sanitize(safe_css)
    assert "color" in result
    assert "#00ff00" in result


def test_sanitize_for_terminal():
    """Test terminal sanitization removes all HTML."""
    sanitizer = ContentSanitizer()
    
    html_content = "<b>Bold</b> <script>alert(1)</script> Plain text"
    result = sanitizer.sanitize_for_terminal(html_content)
    
    assert "<" not in result
    assert ">" not in result
    assert "Bold" in result
    assert "Plain text" in result
    assert "script" not in result
    assert "alert" not in result


def test_sanitize_content_function():
    """Test the global sanitize_content function."""
    # Test with HTML allowed
    html_content = "<b>Bold</b> <script>Bad</script>"
    result = sanitize_content(html_content, allow_html=True)
    assert "<b>Bold</b>" in result
    assert "<script>" not in result
    
    # Test without HTML
    result = sanitize_content(html_content, allow_html=False)
    assert "<" not in result
    assert "Bold" in result


def test_sanitize_user_input():
    """Test user input sanitization."""
    # Test HTML removal
    user_input = "<img src=x onerror=alert(1)>Hello"
    result = sanitize_user_input(user_input)
    assert "<" not in result
    assert ">" not in result
    assert "Hello" in result
    
    # Test length limiting
    long_input = "A" * 100
    result = sanitize_user_input(long_input, max_length=50)
    assert len(result) == 50
    
    # Test whitespace trimming
    spaced_input = "  Hello World  "
    result = sanitize_user_input(spaced_input)
    assert result == "Hello World"


def test_xss_prevention_comprehensive():
    """Comprehensive XSS prevention tests."""
    sanitizer = ContentSanitizer()
    
    xss_payloads = [
        "<img src=x onerror=alert(1)>",
        "<svg onload=alert(1)>",
        "<iframe src=javascript:alert(1)>",
        "<body onload=alert(1)>",
        "<input onfocus=alert(1) autofocus>",
        "<select onfocus=alert(1) autofocus>",
        "<textarea onfocus=alert(1) autofocus>",
        "<marquee onstart=alert(1)>",
        "<details open ontoggle=alert(1)>",
        "<<SCRIPT>alert(1);//<</SCRIPT>",
        "<script src=data:,alert(1)>",
        "<object data=javascript:alert(1)>",
        "<embed src=javascript:alert(1)>",
        "<a href='javascript:alert(1)'>Click</a>",
        "<math><mtext></mtext></math>",
        "<form action=javascript:alert(1)><input type=submit>",
    ]
    
    for payload in xss_payloads:
        result = sanitizer.sanitize(payload)
        # Check that dangerous content is removed
        assert "alert" not in result.lower()
        assert "javascript:" not in result.lower()
        assert "<script" not in result.lower()
        assert "onerror" not in result.lower()
        assert "onload" not in result.lower()
        assert "onfocus" not in result.lower()


def test_html_entity_handling():
    """Test HTML entity handling."""
    sanitizer = ContentSanitizer()
    
    # Test entity preservation in HTML mode
    content = "5 &lt; 10 &amp; 10 &gt; 5"
    result = sanitizer.sanitize(content)
    # Entities should be preserved or properly converted
    
    # Test entity conversion in terminal mode
    result = sanitizer.sanitize_for_terminal(content)
    assert "<" in result
    assert ">" in result
    assert "&" in result


def test_safe_color_validation():
    """Test CSS color validation."""
    sanitizer = ContentSanitizer()
    
    # Test valid colors
    valid_colors = [
        "#00ff00",
        "#fff",
        "rgb(255, 0, 0)",
        "rgba(0, 255, 0, 0.5)",
        "green"
    ]
    
    for color in valid_colors:
        assert sanitizer._is_safe_color(color)
    
    # Test invalid colors (these should be rejected)
    invalid_colors = [
        "url(javascript:alert(1))",
        "expression(alert(1))",
    ]
    
    for color in invalid_colors:
        assert not sanitizer._is_safe_color(color)
