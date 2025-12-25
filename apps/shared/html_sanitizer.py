"""
HTML/Markdown Sanitization Utilities.

Provides server-side sanitization to prevent XSS attacks when storing
and serving user-generated content like compiled_pulse_script.

Uses bleach for HTML sanitization with a strict allowlist approach.

@summary: XSS prevention through server-side content sanitization
"""

import logging
import re
from typing import Optional

import bleach
from bleach.css_sanitizer import CSSSanitizer

logger = logging.getLogger(__name__)

# Allowed HTML tags for Pulse Script content
# This is a minimal set that supports Markdown rendering
ALLOWED_TAGS = frozenset(
    [
        # Text structure
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "p",
        "br",
        "hr",
        "div",
        "span",
        # Lists
        "ul",
        "ol",
        "li",
        # Text formatting
        "strong",
        "b",
        "em",
        "i",
        "u",
        "s",
        "strike",
        "code",
        "pre",
        "blockquote",
        # Links and images
        "a",
        "img",
        # Tables (for future use)
        "table",
        "thead",
        "tbody",
        "tr",
        "th",
        "td",
    ]
)

# Allowed attributes per tag
ALLOWED_ATTRIBUTES = {
    "*": ["class", "id", "title"],  # Common attributes for all tags
    "a": ["href", "target", "rel", "data-entity-type", "data-entity-name"],
    "img": ["src", "alt", "width", "height", "loading"],
    "div": ["data-origin", "data-field", "style"],
    "span": ["style"],
    "th": ["colspan", "rowspan"],
    "td": ["colspan", "rowspan"],
}

# Allowed CSS properties (very limited)
ALLOWED_CSS_PROPERTIES = frozenset(
    [
        "display",  # Only for hiding origin data elements
    ]
)

# Allowed URL schemes
ALLOWED_URL_SCHEMES = frozenset(["http", "https", "mailto"])

# Patterns to detect potentially malicious content
DANGEROUS_PATTERNS = [
    re.compile(r"javascript:", re.IGNORECASE),
    re.compile(r"vbscript:", re.IGNORECASE),
    re.compile(r"data:", re.IGNORECASE),
    re.compile(r"on\w+\s*=", re.IGNORECASE),  # Event handlers like onclick=
    re.compile(r"<\s*script", re.IGNORECASE),
    re.compile(r"<\s*style", re.IGNORECASE),
    re.compile(r"<\s*iframe", re.IGNORECASE),
    re.compile(r"<\s*object", re.IGNORECASE),
    re.compile(r"<\s*embed", re.IGNORECASE),
    re.compile(r"<\s*form", re.IGNORECASE),
    re.compile(r"expression\s*\(", re.IGNORECASE),  # CSS expression()
    re.compile(r"url\s*\(\s*['\"]?\s*javascript:", re.IGNORECASE),
]


def is_content_suspicious(content: str) -> bool:
    """
    Check if content contains potentially malicious patterns.

    This is a pre-check before sanitization to log suspicious content
    for security monitoring.

    @type content: str
    @param content: Content to check

    @rtype: bool
    @return: True if suspicious patterns detected
    """
    if not content:
        return False

    return any(pattern.search(content) for pattern in DANGEROUS_PATTERNS)


def sanitize_pulse_script(content: Optional[str], log_context: str = "") -> Optional[str]:
    """
    Sanitize compiled Pulse Script content to prevent XSS.

    Uses bleach with a strict allowlist to remove any HTML/JS that could
    be used for XSS attacks. The Pulse Script is Markdown that may contain
    some safe HTML for formatting.

    @type content: Optional[str]
    @param content: Raw Pulse Script content (Markdown with optional HTML)

    @type log_context: str
    @param log_context: Context string for logging (e.g., poster_id)

    @rtype: Optional[str]
    @return: Sanitized content safe for storage and rendering
    """
    if content is None:
        return None

    if not isinstance(content, str):
        logger.warning(f"Non-string content received for sanitization: {type(content)}")
        return None

    if not content.strip():
        return content

    # Check for suspicious content and log for monitoring
    if is_content_suspicious(content):
        logger.warning(
            f"Suspicious content detected during sanitization. "
            f"Context: {log_context}. Content length: {len(content)}"
        )

    # Create CSS sanitizer with limited properties
    css_sanitizer = CSSSanitizer(allowed_css_properties=list(ALLOWED_CSS_PROPERTIES))

    # Sanitize with bleach
    # Note: bleach.clean() handles the heavy lifting of XSS prevention
    sanitized = bleach.clean(
        content,
        tags=list(ALLOWED_TAGS),
        attributes=ALLOWED_ATTRIBUTES,
        protocols=list(ALLOWED_URL_SCHEMES),
        css_sanitizer=css_sanitizer,
        strip=True,  # Remove disallowed tags entirely instead of escaping
        strip_comments=True,  # Remove HTML comments
    )

    # Additional pass: ensure no dangerous patterns slipped through
    # (defense in depth)
    for pattern in DANGEROUS_PATTERNS:
        sanitized = pattern.sub("", sanitized)

    # Log if content was modified
    if sanitized != content:
        original_len = len(content)
        sanitized_len = len(sanitized)
        logger.info(
            f"Content sanitized. Context: {log_context}. "
            f"Original: {original_len} chars, Sanitized: {sanitized_len} chars"
        )

    return sanitized


def sanitize_for_attribute(value: str) -> str:
    """
    Sanitize a value for safe use in HTML attributes.

    Uses HTML entity encoding to prevent attribute injection.

    @type value: str
    @param value: Value to sanitize

    @rtype: str
    @return: Safe value for HTML attributes
    """
    if not value:
        return ""

    # Use bleach's escape function for attribute values
    return bleach.clean(value, tags=[], strip=True)
