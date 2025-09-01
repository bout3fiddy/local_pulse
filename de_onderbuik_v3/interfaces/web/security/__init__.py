"""
Web Security Module

Provides comprehensive security utilities for the web interface including:
- XSS prevention through proper HTML sanitization
- CSRF protection for forms
- Rate limiting validation
- Input validation helpers
- Security middleware
"""

from .web_sanitizer import (
    WebContentSanitizer,
    CSRFProtection,
    RateLimitValidator,
    InputValidator,
    SecurityMiddleware,
    sanitize_user_input,
    sanitize_json_response,
    escape_for_html_attribute,
    setup_template_filters
)

__all__ = [
    'WebContentSanitizer',
    'CSRFProtection', 
    'RateLimitValidator',
    'InputValidator',
    'SecurityMiddleware',
    'sanitize_user_input',
    'sanitize_json_response',
    'escape_for_html_attribute',
    'setup_template_filters'
]