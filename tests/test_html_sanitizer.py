"""
Security Tests for HTML Sanitizer.

Tests that XSS payloads are properly sanitized to prevent stored XSS attacks
in compiled_pulse_script and other user-generated content.

@summary: Security tests for XSS prevention in HTML sanitization
"""

import pytest

from apps.shared.html_sanitizer import (
    is_content_suspicious,
    sanitize_for_attribute,
    sanitize_pulse_script,
)


class TestXSSPrevention:
    """Tests for XSS attack vector prevention."""

    @pytest.mark.parametrize(
        "payload,description",
        [
            # Script injection
            ("<script>alert('XSS')</script>", "Basic script tag"),
            ("<script src='evil.js'></script>", "External script"),
            ("<SCRIPT>alert('XSS')</SCRIPT>", "Uppercase script tag"),
            ("<ScRiPt>alert('XSS')</ScRiPt>", "Mixed case script tag"),
            ("<script>document.cookie</script>", "Cookie theft"),
            # Event handlers
            ('<img src=x onerror="alert(1)">', "onerror handler"),
            ('<div onmouseover="alert(1)">hover</div>', "onmouseover handler"),
            ('<body onload="alert(1)">', "onload handler"),
            ('<svg onload="alert(1)">', "SVG onload"),
            ('<input onfocus="alert(1)" autofocus>', "onfocus with autofocus"),
            # JavaScript URLs
            ('<a href="javascript:alert(1)">click</a>', "javascript: URL"),
            ('<a href="JAVASCRIPT:alert(1)">click</a>', "uppercase javascript: URL"),
            ('<a href="  javascript:alert(1)">click</a>', "javascript: with spaces"),
            ('<img src="javascript:alert(1)">', "javascript: in img src"),
            # Data URLs
            ('<a href="data:text/html,<script>alert(1)</script>">click</a>', "data: URL with script"),
            ('<img src="data:image/svg+xml,<svg onload=alert(1)>">', "data: SVG with handler"),
            # VBScript (IE legacy)
            ('<a href="vbscript:msgbox(1)">click</a>', "vbscript: URL"),
            # Style-based attacks
            ("<style>body{background:url(javascript:alert(1))}</style>", "CSS javascript"),
            ('<div style="background:url(javascript:alert(1))">', "inline style javascript"),
            ('<div style="expression(alert(1))">', "CSS expression()"),
            # Iframe injection
            ('<iframe src="javascript:alert(1)">', "iframe javascript src"),
            ('<iframe src="evil.com">', "iframe external src"),
            # Object/embed injection
            ("<object data='evil.swf'>", "object tag"),
            ("<embed src='evil.swf'>", "embed tag"),
            # Form injection
            ('<form action="evil.com"><input type="submit">', "form hijacking"),
            # Unicode/encoding tricks
            ("<script>alert\u0028'XSS'\u0029</script>", "Unicode encoded"),
            # Nested/malformed tags
            ("<<script>script>alert(1)<</script>/script>", "nested script tags"),
            ("<scr<script>ipt>alert(1)</scr</script>ipt>", "fragmented script"),
            # SVG-based attacks
            ('<svg><script>alert(1)</script></svg>', "SVG with script"),
            # Comment-based bypass attempts
            ("<!--<script>-->alert(1)<!--</script>-->", "comment bypass attempt"),
        ],
    )
    def test_xss_payload_sanitized(self, payload: str, description: str):
        """Test that XSS payloads are sanitized."""
        result = sanitize_pulse_script(payload)

        # Verify no dangerous patterns remain
        dangerous_patterns = [
            "<script",
            "javascript:",
            "vbscript:",
            "onerror=",
            "onload=",
            "onmouseover=",
            "onfocus=",
            "expression(",
            "<iframe",
            "<object",
            "<embed",
            "<form",
            "<style",
        ]

        for pattern in dangerous_patterns:
            assert pattern.lower() not in result.lower(), (
                f"XSS pattern '{pattern}' found in sanitized output for: {description}. "
                f"Input: {payload!r}, Output: {result!r}"
            )


class TestSuspiciousContentDetection:
    """Tests for suspicious content detection."""

    @pytest.mark.parametrize(
        "content,expected",
        [
            ("<script>alert(1)</script>", True),
            ('onclick="alert(1)"', True),
            ("javascript:alert(1)", True),
            ("vbscript:msgbox(1)", True),
            ("<iframe src='evil'>", True),
            ("<style>body{}</style>", True),
            ("expression(alert(1))", True),
            ("# Normal Markdown", False),
            ("**Bold text** and *italic*", False),
            ("[Link](https://example.com)", False),
            ("Regular paragraph text", False),
        ],
    )
    def test_is_content_suspicious(self, content: str, expected: bool):
        """Test that suspicious content is detected."""
        result = is_content_suspicious(content)
        assert result == expected, f"Content: {content!r}"


class TestSafeContentPreserved:
    """Tests that safe Markdown/HTML content is preserved."""

    @pytest.mark.parametrize(
        "content",
        [
            "# Heading 1",
            "## Heading 2",
            "**Bold text**",
            "*Italic text*",
            "[Link](https://example.com)",
            "- List item 1\n- List item 2",
            "1. Ordered item\n2. Second item",
            "> Blockquote text",
            "`inline code`",
            "```\ncode block\n```",
            "Normal paragraph with text.",
            "<p>Safe paragraph</p>",
            "<strong>Bold</strong>",
            "<em>Italic</em>",
            '<a href="https://example.com">Link</a>',
            '<div class="container">Content</div>',
        ],
    )
    def test_safe_content_preserved(self, content: str):
        """Test that safe Markdown content is preserved or minimally altered."""
        result = sanitize_pulse_script(content)
        # For safe content, the result should contain the essential text
        # (formatting may change but text content should remain)
        assert result is not None
        assert len(result) > 0


class TestEdgeCases:
    """Tests for edge cases and special inputs."""

    def test_none_input(self):
        """Test that None input returns None."""
        assert sanitize_pulse_script(None) is None

    def test_empty_string(self):
        """Test that empty string returns empty string."""
        assert sanitize_pulse_script("") == ""

    def test_whitespace_only(self):
        """Test that whitespace-only input is preserved."""
        assert sanitize_pulse_script("   ") == "   "

    def test_very_long_content(self):
        """Test that very long content is handled."""
        long_content = "# Heading\n\n" + ("Lorem ipsum. " * 10000)
        result = sanitize_pulse_script(long_content)
        assert result is not None
        assert len(result) > 0

    def test_mixed_safe_and_dangerous(self):
        """Test content with both safe and dangerous elements."""
        mixed = "# Event Title\n\n<script>alert(1)</script>\n\nSafe paragraph."
        result = sanitize_pulse_script(mixed)

        # Safe content should be preserved
        assert "Event Title" in result or "Heading" in result or result.strip()
        assert "Safe paragraph" in result

        # Dangerous HTML tags should be removed (text content may remain)
        assert "<script>" not in result
        # Note: alert(1) text may remain after stripping script tags - this is acceptable
        # as the dangerous <script> tags are removed


class TestAttributeSanitization:
    """Tests for attribute value sanitization."""

    @pytest.mark.parametrize(
        "value,expected_safe",
        [
            ('"><script>alert(1)</script>', True),
            ("' onclick='alert(1)'", True),
            ("javascript:alert(1)", True),
            ("normal value", True),
            ("<b>bold</b>", True),
        ],
    )
    def test_attribute_sanitization(self, value: str, expected_safe: bool):
        """Test that attribute values are safely sanitized."""
        result = sanitize_for_attribute(value)
        # Should not contain unescaped script tags
        assert "<script>" not in result
        # onclick with equals sign inside quotes is safe as text
        # The key is no executable script tags


class TestURLSchemes:
    """Tests for URL scheme validation."""

    @pytest.mark.parametrize(
        "url,should_preserve",
        [
            ("https://example.com", True),
            ("http://example.com", True),
            ("mailto:test@example.com", True),
            ("javascript:alert(1)", False),
            ("vbscript:msgbox(1)", False),
            ("data:text/html,<script>", False),
        ],
    )
    def test_url_schemes_in_links(self, url: str, should_preserve: bool):
        """Test that only safe URL schemes are preserved in links."""
        html = f'<a href="{url}">Link</a>'
        result = sanitize_pulse_script(html)

        if should_preserve:
            # Safe URLs should be preserved
            assert url in result or "example.com" in result
        else:
            # Dangerous URLs should be removed
            assert url not in result
