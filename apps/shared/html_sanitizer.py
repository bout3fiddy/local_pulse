"""
HTML/Markdown Sanitization Utilities.

Provides server-side sanitization to prevent XSS attacks when storing
and serving user-generated content like compiled_pulse_script.

Uses bleach for HTML sanitization with a strict allowlist approach.

@summary: XSS prevention through server-side content sanitization
"""

import logging
import re
from dataclasses import dataclass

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


@dataclass(frozen=True)
class SanitizerPolicy:
    allowed_tags: frozenset[str]
    allowed_attributes: dict[str, list[str]]
    allowed_css_properties: frozenset[str]
    allowed_url_schemes: frozenset[str]
    dangerous_patterns: tuple[re.Pattern[str], ...]


DEFAULT_SANITIZER_POLICY = SanitizerPolicy(
    allowed_tags=ALLOWED_TAGS,
    allowed_attributes=ALLOWED_ATTRIBUTES,
    allowed_css_properties=ALLOWED_CSS_PROPERTIES,
    allowed_url_schemes=ALLOWED_URL_SCHEMES,
    dangerous_patterns=tuple(DANGEROUS_PATTERNS),
)


def _contains_dangerous_pattern(
    content: str,
    patterns: tuple[re.Pattern[str], ...],
) -> bool:
    return any(pattern.search(content) for pattern in patterns)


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

    return _contains_dangerous_pattern(content, DEFAULT_SANITIZER_POLICY.dangerous_patterns)


def _coerce_content(content: str | None) -> str | None:
    if content is None:
        return None
    if not isinstance(content, str):
        logger.warning("Non-string content received for sanitization: %s", type(content))
        return None
    if not content.strip():
        return content
    return content


def _log_suspicious_content(content: str, *, log_context: str, policy: SanitizerPolicy) -> None:
    if not _contains_dangerous_pattern(content, policy.dangerous_patterns):
        return
    logger.warning(
        "Suspicious content detected during sanitization. Context: %s. Content length: %s",
        log_context,
        len(content),
    )


def _sanitize_with_policy(content: str, policy: SanitizerPolicy) -> str:
    css_sanitizer = CSSSanitizer(allowed_css_properties=list(policy.allowed_css_properties))
    return bleach.clean(
        content,
        tags=list(policy.allowed_tags),
        attributes=policy.allowed_attributes,
        protocols=list(policy.allowed_url_schemes),
        css_sanitizer=css_sanitizer,
        strip=True,
        strip_comments=True,
    )


def _postprocess_sanitized_content(content: str, *, policy: SanitizerPolicy) -> str:
    sanitized = content
    for pattern in policy.dangerous_patterns:
        sanitized = pattern.sub("", sanitized)
    return sanitized


def _log_content_modification(original: str, sanitized: str, *, log_context: str) -> None:
    if original == sanitized:
        return
    logger.info(
        "Content sanitized. Context: %s. Original: %s chars, Sanitized: %s chars",
        log_context,
        len(original),
        len(sanitized),
    )


def sanitize_pulse_script(content: str | None, log_context: str = "") -> str | None:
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
    normalized_content = _coerce_content(content)
    if normalized_content is None:
        return None
    if not normalized_content.strip():
        return normalized_content

    policy = DEFAULT_SANITIZER_POLICY
    _log_suspicious_content(normalized_content, log_context=log_context, policy=policy)
    sanitized = _sanitize_with_policy(normalized_content, policy)
    postprocessed = _postprocess_sanitized_content(sanitized, policy=policy)
    _log_content_modification(normalized_content, postprocessed, log_context=log_context)
    return postprocessed
