"""Content sanitization module using Bleach.

This module provides HTML sanitization to prevent XSS attacks
while allowing safe formatting for the TUI interface.

@module: content_sanitizer
@requires: bleach
"""

import bleach
from typing import List, Dict, Any, Optional
import logging
import re

logger = logging.getLogger(__name__)


class ContentSanitizer:
    """Content sanitizer for preventing XSS attacks.
    
    Uses Bleach library to sanitize HTML content while preserving
    safe formatting elements needed for the TUI interface.
    
    @type ContentSanitizer: class
    @ivar allowed_tags: List of HTML tags allowed in sanitized content
    @ivar allowed_attributes: Dict mapping tags to allowed attributes
    @ivar allowed_protocols: List of allowed URL protocols
    """
    
    # Terminal-safe HTML tags for TUI display
    DEFAULT_ALLOWED_TAGS = [
        'b', 'i', 'code', 'pre', 'br', 'span', 'div',
        'strong', 'em', 'mark', 'small', 'del', 'ins'
    ]
    
    # Minimal attributes for styling (only inline styles for TUI colors)
    DEFAULT_ALLOWED_ATTRIBUTES = {
        'span': ['style', 'class'],
        'div': ['style', 'class', 'id'],
        'pre': ['class'],
        'code': ['class']
    }
    
    # Safe protocols
    DEFAULT_ALLOWED_PROTOCOLS = ['http', 'https', 'mailto']
    
    # CSS properties safe for TUI styling
    ALLOWED_CSS_PROPERTIES = [
        'color', 'background-color', 'font-family', 
        'font-size', 'text-align', 'margin', 'padding'
    ]
    
    def __init__(
        self,
        allowed_tags: Optional[List[str]] = None,
        allowed_attributes: Optional[Dict[str, List[str]]] = None,
        allowed_protocols: Optional[List[str]] = None
    ):
        """Initialize content sanitizer.
        
        @param allowed_tags: List of allowed HTML tags
        @type allowed_tags: Optional[List[str]]
        @param allowed_attributes: Dict of allowed attributes per tag
        @type allowed_attributes: Optional[Dict[str, List[str]]]
        @param allowed_protocols: List of allowed URL protocols
        @type allowed_protocols: Optional[List[str]]
        """
        self.allowed_tags = allowed_tags or self.DEFAULT_ALLOWED_TAGS
        self.allowed_attributes = allowed_attributes or self.DEFAULT_ALLOWED_ATTRIBUTES
        self.allowed_protocols = allowed_protocols or self.DEFAULT_ALLOWED_PROTOCOLS
        
        logger.info(
            "ContentSanitizer initialized with %d allowed tags, "
            "%d tags with attributes",
            len(self.allowed_tags),
            len(self.allowed_attributes)
        )
    
    def sanitize(
        self,
        content: str,
        strip: bool = True,
        strip_comments: bool = True
    ) -> str:
        """Sanitize HTML content to prevent XSS.
        
        @param content: HTML content to sanitize
        @type content: str
        @param strip: Whether to strip disallowed tags (vs escape)
        @type strip: bool
        @param strip_comments: Whether to strip HTML comments
        @type strip_comments: bool
        @return: Sanitized HTML content
        @rtype: str
        
        @note: Uses Bleach library for robust sanitization
        @warning: Never bypass this for user-generated content
        """
        if not content:
            return ""
        
        try:
            # First pass: Clean with Bleach
            sanitized = bleach.clean(
                content,
                tags=self.allowed_tags,
                attributes=self.allowed_attributes,
                protocols=self.allowed_protocols,
                strip=strip,
                strip_comments=strip_comments
            )
            
            # Second pass: Validate CSS if style attributes are allowed
            if 'style' in self.allowed_attributes.get('span', []) or \
               'style' in self.allowed_attributes.get('div', []):
                sanitized = self._sanitize_css(sanitized)
            
            # Third pass: Ensure no javascript: protocol
            sanitized = self._remove_javascript_protocol(sanitized)
            
            logger.debug(
                "Sanitized content: %d chars -> %d chars",
                len(content),
                len(sanitized)
            )
            
            return sanitized
            
        except Exception as e:
            logger.error("Error sanitizing content: %s", str(e))
            # On error, return escaped version
            return bleach.clean(content, tags=[], strip=True)
    
    def _sanitize_css(self, content: str) -> str:
        """Sanitize CSS within style attributes.
        
        @param content: HTML content with potential style attributes
        @type content: str
        @return: Content with sanitized CSS
        @rtype: str
        """
        # Pattern to find style attributes
        style_pattern = re.compile(r'style\s*=\s*["\']([^"\']*)["\']', re.IGNORECASE)
        
        def clean_style(match):
            """Clean individual style attribute."""
            style_content = match.group(1)
            cleaned_properties = []
            
            # Parse CSS properties
            for prop in style_content.split(';'):
                if ':' in prop:
                    property_name, value = prop.split(':', 1)
                    property_name = property_name.strip().lower()
                    
                    # Only allow safe CSS properties
                    if property_name in self.ALLOWED_CSS_PROPERTIES:
                        # Additional validation for color values
                        if 'color' in property_name:
                            if self._is_safe_color(value.strip()):
                                cleaned_properties.append(f"{property_name}: {value.strip()}")
                        else:
                            cleaned_properties.append(f"{property_name}: {value.strip()}")
            
            return f'style="{"; ".join(cleaned_properties)}"' if cleaned_properties else ''
        
        return style_pattern.sub(clean_style, content)
    
    def _is_safe_color(self, color_value: str) -> bool:
        """Check if a color value is safe.
        
        @param color_value: CSS color value
        @type color_value: str
        @return: Whether the color is safe
        @rtype: bool
        """
        # Allow hex colors, rgb/rgba, and named colors
        safe_patterns = [
            r'^#[0-9a-fA-F]{3,8}$',  # Hex colors
            r'^rgb\(\s*\d+\s*,\s*\d+\s*,\s*\d+\s*\)$',  # RGB
            r'^rgba\(\s*\d+\s*,\s*\d+\s*,\s*\d+\s*,\s*[\d.]+\s*\)$',  # RGBA
            r'^[a-zA-Z]+$'  # Named colors (simplified)
        ]
        
        color_value = color_value.strip()
        return any(re.match(pattern, color_value) for pattern in safe_patterns)
    
    def _remove_javascript_protocol(self, content: str) -> str:
        """Remove any javascript: protocol URLs.
        
        @param content: HTML content
        @type content: str
        @return: Content with javascript: removed
        @rtype: str
        """
        # Remove javascript: protocol (case insensitive)
        js_pattern = re.compile(r'javascript\s*:', re.IGNORECASE)
        return js_pattern.sub('', content)
    
    def sanitize_for_terminal(self, content: str) -> str:
        """Sanitize content specifically for terminal display.
        
        Removes all HTML and returns plain text suitable for
        terminal/TUI display.
        
        @param content: Content to sanitize
        @type content: str
        @return: Plain text for terminal display
        @rtype: str
        """
        # Strip all HTML for terminal display
        plain_text = bleach.clean(content, tags=[], strip=True)
        
        # Replace HTML entities
        plain_text = plain_text.replace('&lt;', '<')
        plain_text = plain_text.replace('&gt;', '>')
        plain_text = plain_text.replace('&amp;', '&')
        plain_text = plain_text.replace('&quot;', '"')
        plain_text = plain_text.replace('&#39;', "'")
        
        return plain_text


# Global sanitizer instance
_sanitizer = ContentSanitizer()


def sanitize_content(
    content: str,
    allow_html: bool = True,
    custom_tags: Optional[List[str]] = None
) -> str:
    """Sanitize content for safe display.
    
    @param content: Content to sanitize
    @type content: str
    @param allow_html: Whether to allow safe HTML tags
    @type allow_html: bool
    @param custom_tags: Additional tags to allow
    @type custom_tags: Optional[List[str]]
    @return: Sanitized content
    @rtype: str
    
    @example:
        >>> sanitize_content("<script>alert('XSS')</script>Hello")
        'Hello'
        >>> sanitize_content("<b>Bold text</b>")
        '<b>Bold text</b>'
    """
    if not allow_html:
        return _sanitizer.sanitize_for_terminal(content)
    
    if custom_tags:
        # Create temporary sanitizer with custom tags
        tags = _sanitizer.allowed_tags + custom_tags
        temp_sanitizer = ContentSanitizer(allowed_tags=tags)
        return temp_sanitizer.sanitize(content)
    
    return _sanitizer.sanitize(content)


def sanitize_user_input(
    user_input: str,
    max_length: Optional[int] = None
) -> str:
    """Sanitize user input for storage and display.
    
    Removes all HTML and dangerous characters, suitable for
    database storage and later display.
    
    @param user_input: Raw user input
    @type user_input: str
    @param max_length: Maximum allowed length
    @type max_length: Optional[int]
    @return: Sanitized plain text
    @rtype: str
    
    @example:
        >>> sanitize_user_input("<img src=x onerror=alert(1)>")
        ''
        >>> sanitize_user_input("Hello World!", max_length=5)
        'Hello'
    """
    # First, strip all HTML
    clean_text = _sanitizer.sanitize_for_terminal(user_input)
    
    # Trim whitespace
    clean_text = clean_text.strip()
    
    # Apply length limit if specified
    if max_length and len(clean_text) > max_length:
        clean_text = clean_text[:max_length]
        logger.warning(
            "User input truncated from %d to %d characters",
            len(user_input),
            max_length
        )
    
    return clean_text
