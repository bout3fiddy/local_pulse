"""
Web Content Sanitization - Proper XSS Prevention for Web Context

This module provides web-appropriate content sanitization, replacing the 
inappropriate terminal sanitization that was being used in web contexts.
"""

from typing import Dict, List, Any, Optional, Union
import re
import json
import time
import bleach
from markupsafe import Markup, escape
import logging

logger = logging.getLogger(__name__)


class WebContentSanitizer:
    """
    Proper XSS prevention for web content.
    
    Uses bleach library for robust HTML sanitization with configurable
    allowlists for tags, attributes, and protocols.
    """
    
    # Allowed HTML tags for rich content
    ALLOWED_TAGS = [
        'p', 'br', 'span', 'div',
        'strong', 'em', 'b', 'i',
        'code', 'pre', 'kbd',
        'ul', 'ol', 'li',
        'blockquote',
        'h1', 'h2', 'h3', 'h4', 'h5', 'h6',
        'a', 'img'
    ]
    
    # Allowed attributes per tag
    ALLOWED_ATTRIBUTES = {
        'a': ['href', 'title', 'target', 'rel'],
        'img': ['src', 'alt', 'width', 'height', 'title'],
        'code': ['class'],
        'pre': ['class'],
        'span': ['class', 'id'],
        'div': ['class', 'id'],
        'blockquote': ['cite'],
        '*': ['class']  # Allow class on all elements
    }
    
    # Allowed URL protocols
    ALLOWED_PROTOCOLS = ['http', 'https', 'mailto']
    
    # CSS classes that are safe to use
    SAFE_CSS_CLASSES = [
        'text-primary', 'text-secondary', 'text-error', 'text-warning',
        'text-success', 'text-info', 'text-dim', 'text-muted',
        'terminal-window', 'terminal-header', 'chat-message',
        'log-entry', 'code-block', 'highlight'
    ]
    
    @classmethod
    def sanitize_user_content(cls, content: str) -> str:
        """
        Sanitize user-generated content for safe display in web context.
        
        Args:
            content: Raw user input that may contain HTML/JavaScript
            
        Returns:
            Cleaned HTML safe for display
        """
        if not content:
            return ""
        
        # Clean with bleach
        cleaned = bleach.clean(
            content,
            tags=cls.ALLOWED_TAGS,
            attributes=cls.ALLOWED_ATTRIBUTES,
            protocols=cls.ALLOWED_PROTOCOLS,
            strip=True
        )
        
        # Additional security cleaning
        cleaned = cls._remove_javascript_urls(cleaned)
        cleaned = cls._remove_data_urls(cleaned)
        cleaned = cls._validate_css_classes(cleaned)
        
        logger.debug(f"Sanitized content: {len(content)} -> {len(cleaned)} chars")
        
        return cleaned
    
    @classmethod
    def sanitize_for_attribute(cls, value: str) -> str:
        """
        Escape content for use in HTML attributes.
        
        Args:
            value: String to be used as attribute value
            
        Returns:
            Escaped string safe for HTML attributes
        """
        return escape(value)
    
    @classmethod
    def sanitize_json_response(cls, data: Union[Dict, List, str]) -> Union[Dict, List, str]:
        """
        Recursively sanitize JSON responses that may contain user content.
        
        Args:
            data: JSON data structure to sanitize
            
        Returns:
            Sanitized data structure
        """
        def clean_value(value):
            if isinstance(value, str):
                return cls.sanitize_user_content(value)
            elif isinstance(value, dict):
                return {k: clean_value(v) for k, v in value.items()}
            elif isinstance(value, list):
                return [clean_value(item) for item in value]
            return value
        
        return clean_value(data)
    
    @classmethod
    def sanitize_markdown(cls, content: str) -> Markup:
        """
        Safely render markdown content.
        
        Args:
            content: Markdown text
            
        Returns:
            Safe HTML markup
        """
        try:
            import markdown
            
            # Convert markdown to HTML
            html = markdown.markdown(
                content,
                extensions=['fenced_code', 'tables', 'nl2br'],
                extension_configs={
                    'fenced_code': {
                        'use_pygments': False  # Avoid code execution
                    }
                }
            )
            
            # Sanitize the resulting HTML
            sanitized = cls.sanitize_user_content(html)
            
            return Markup(sanitized)
            
        except ImportError:
            logger.warning("Markdown library not available, treating as plain text")
            return Markup(cls.sanitize_user_content(content))
    
    @staticmethod
    def _remove_javascript_urls(content: str) -> str:
        """Remove javascript: protocol URLs."""
        return re.sub(r'javascript:', '', content, flags=re.IGNORECASE)
    
    @staticmethod
    def _remove_data_urls(content: str) -> str:
        """Remove data: URLs except safe image formats."""
        # Keep data:image URLs for common formats
        safe_data_pattern = r'data:image/(png|jpg|jpeg|gif|webp|svg\+xml);base64,[A-Za-z0-9+/=]+'
        
        # Remove all other data URLs
        content = re.sub(r'data:(?!image/(png|jpg|jpeg|gif|webp|svg\+xml))[^;]+;[^"\'\s]*', '', content)
        
        return content
    
    @classmethod
    def _validate_css_classes(cls, content: str) -> str:
        """Validate CSS classes against safe list."""
        def replace_class(match):
            classes = match.group(1).split()
            safe_classes = [c for c in classes if c in cls.SAFE_CSS_CLASSES]
            if safe_classes:
                return f'class="{" ".join(safe_classes)}"'
            else:
                return ''
        
        return re.sub(r'class="([^"]*)"', replace_class, content)


class CSRFProtection:
    """
    CSRF token generation and validation for web forms.
    """
    
    @staticmethod
    def generate_token() -> str:
        """Generate a new CSRF token."""
        import secrets
        return secrets.token_urlsafe(32)
    
    @staticmethod
    def validate_token(token: str, session_token: str) -> bool:
        """
        Validate CSRF token against session.
        
        Args:
            token: Token from request
            session_token: Token stored in session
            
        Returns:
            True if tokens match
        """
        if not token or not session_token:
            return False
            
        # Use constant-time comparison to prevent timing attacks
        import hmac
        return hmac.compare_digest(token, session_token)


class RateLimitValidator:
    """
    Client-side rate limiting validation.
    """
    
    def __init__(self):
        self.request_times = []
        self.max_requests_per_minute = 60
        self.max_requests_per_hour = 1000
    
    def can_make_request(self) -> bool:
        """
        Check if request is within rate limits.
        
        Returns:
            True if request is allowed
        """
        now = time.time()
        
        # Clean old requests
        minute_ago = now - 60
        hour_ago = now - 3600
        
        self.request_times = [t for t in self.request_times if t > hour_ago]
        
        # Check limits
        recent_requests = [t for t in self.request_times if t > minute_ago]
        
        if len(recent_requests) >= self.max_requests_per_minute:
            return False
            
        if len(self.request_times) >= self.max_requests_per_hour:
            return False
        
        return True
    
    def record_request(self):
        """Record a new request timestamp."""
        self.request_times.append(time.time())


class InputValidator:
    """
    Client-side input validation helpers.
    """
    
    @staticmethod
    def validate_file_upload(file_data: Dict) -> Dict[str, Any]:
        """
        Validate file upload data.
        
        Args:
            file_data: File information dict
            
        Returns:
            Validation result with errors if any
        """
        errors = []
        
        # Check file size (10MB limit)
        max_size = 10 * 1024 * 1024
        if file_data.get('size', 0) > max_size:
            errors.append(f"File too large. Maximum size is {max_size // (1024*1024)}MB")
        
        # Check file type
        allowed_types = ['image/jpeg', 'image/png', 'image/gif', 'image/webp']
        if file_data.get('type') not in allowed_types:
            errors.append("Invalid file type. Only JPEG, PNG, GIF, and WebP are allowed")
        
        # Check filename
        filename = file_data.get('name', '')
        if not filename or len(filename) > 255:
            errors.append("Invalid filename")
        
        # Check for suspicious filenames
        suspicious_patterns = [r'\.php$', r'\.js$', r'\.html?$', r'\.exe$']
        if any(re.search(pattern, filename, re.IGNORECASE) for pattern in suspicious_patterns):
            errors.append("Suspicious file type detected")
        
        return {
            'valid': len(errors) == 0,
            'errors': errors,
            'file_data': file_data
        }
    
    @staticmethod
    def validate_chat_message(message: str) -> Dict[str, Any]:
        """
        Validate chat message input.
        
        Args:
            message: Chat message text
            
        Returns:
            Validation result
        """
        errors = []
        
        # Check length
        if not message or not message.strip():
            errors.append("Message cannot be empty")
        elif len(message) > 2000:
            errors.append("Message too long. Maximum 2000 characters")
        
        # Check for suspicious patterns
        suspicious_patterns = [
            r'<script[^>]*>',
            r'javascript:',
            r'on\w+\s*=',
            r'data:(?!image)',
            r'vbscript:'
        ]
        
        for pattern in suspicious_patterns:
            if re.search(pattern, message, re.IGNORECASE):
                errors.append("Message contains potentially unsafe content")
                break
        
        return {
            'valid': len(errors) == 0,
            'errors': errors,
            'message': message.strip() if message else ''
        }


# Template filters for Jinja2
def setup_template_filters(templates):
    """
    Set up custom template filters for safe content rendering.
    
    Args:
        templates: Jinja2Templates instance
    """
    
    def safe_content(text):
        """Render user content safely."""
        if not text:
            return ""
        return Markup(WebContentSanitizer.sanitize_user_content(text))
    
    def safe_markdown(text):
        """Render markdown safely."""
        if not text:
            return ""
        return WebContentSanitizer.sanitize_markdown(text)
    
    def safe_attr(value):
        """Escape for HTML attributes."""
        return WebContentSanitizer.sanitize_for_attribute(str(value))
    
    def truncate_safe(text, length=100):
        """Safely truncate text without breaking HTML."""
        if not text or len(text) <= length:
            return text
        
        # Truncate and add ellipsis
        truncated = text[:length].rsplit(' ', 1)[0]
        return f"{truncated}..."
    
    # Add filters to the environment
    templates.env.filters['safe_content'] = safe_content
    templates.env.filters['safe_markdown'] = safe_markdown
    templates.env.filters['safe_attr'] = safe_attr
    templates.env.filters['truncate_safe'] = truncate_safe
    
    # Ensure autoescape is enabled
    templates.env.autoescape = True
    
    logger.info("Template security filters configured")


# Middleware for request sanitization
class SecurityMiddleware:
    """
    FastAPI middleware for request sanitization and security headers.
    """
    
    def __init__(self):
        self.csrf_protection = CSRFProtection()
        self.rate_limiter = RateLimitValidator()
    
    async def __call__(self, request, call_next):
        """Process request with security checks."""
        
        # Add security headers to response
        response = await call_next(request)
        
        # Security headers
        response.headers.update({
            'X-Content-Type-Options': 'nosniff',
            'X-Frame-Options': 'DENY',
            'X-XSS-Protection': '1; mode=block',
            'Referrer-Policy': 'strict-origin-when-cross-origin',
            'Content-Security-Policy': self._get_csp_header(),
        })
        
        return response
    
    def _get_csp_header(self) -> str:
        """Generate Content Security Policy header."""
        return (
            "default-src 'self'; "
            "script-src 'self' 'unsafe-inline'; "  # HTMX requires inline scripts
            "style-src 'self' 'unsafe-inline'; "   # CSS variables require inline styles
            "img-src 'self' data: https:; "
            "font-src 'self'; "
            "connect-src 'self'; "
            "frame-ancestors 'none'; "
            "base-uri 'self'"
        )


# Export main sanitizer instance
sanitizer = WebContentSanitizer()

# Convenience functions
def sanitize_user_input(content: str) -> str:
    """Sanitize user input for web display."""
    return sanitizer.sanitize_user_content(content)

def sanitize_json_response(data: Union[Dict, List, str]) -> Union[Dict, List, str]:
    """Sanitize JSON response data."""
    return sanitizer.sanitize_json_response(data)

def escape_for_html_attribute(value: str) -> str:
    """Escape value for HTML attribute."""
    return sanitizer.sanitize_for_attribute(value)
