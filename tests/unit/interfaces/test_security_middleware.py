"""
Tests for Security Middleware - XSS, CSRF, and CSP Protection

Purpose:
    Comprehensive tests for web security middleware including
    CSRF protection, XSS sanitization, and security headers.

Test Coverage:
    - CSRF token generation and validation
    - Security header injection
    - Rate limiting functionality
    - XSS protection utilities
    - Content Security Policy generation
    - Error handling and edge cases

Navigation Guide:
    1. test_csrf_* for CSRF protection tests
    2. test_security_headers_* for header tests
    3. test_rate_limiting_* for rate limit tests
    4. test_xss_* for XSS protection tests
"""

import pytest
import asyncio
import time
from unittest.mock import Mock, AsyncMock, patch
from fastapi import Request, Response, HTTPException
from fastapi.responses import JSONResponse

from de_onderbuik_v4.interfaces.web.middleware.security import (
    SecurityMiddleware,
    XSSProtection,
    CSRFProtection
)


class TestSecurityMiddleware:
    """Test suite for SecurityMiddleware class."""

    @pytest.fixture
    def mock_app(self):
        """Create mock FastAPI application."""
        return Mock()

    @pytest.fixture
    def security_middleware(self, mock_app):
        """Create SecurityMiddleware instance with test configuration."""
        return SecurityMiddleware(
            mock_app,
            csrf_exempt_paths={"/api/v1/sse/", "/health"},
            rate_limit_requests=5,
            rate_limit_window=60,
            enable_rate_limiting=True
        )

    @pytest.fixture
    def mock_request(self):
        """Create mock request object."""
        request = Mock(spec=Request)
        request.method = "POST"
        request.url = Mock()
        request.url.path = "/api/v1/test"
        request.url.scheme = "https"
        request.headers = {}
        request.client = Mock()
        request.client.host = "192.168.1.1"
        request.state = Mock()
        return request

    @pytest.fixture
    def mock_response(self):
        """Create mock response object."""
        response = Mock(spec=Response)
        response.headers = {}
        response.status_code = 200
        return response

    def test_initialization(self, mock_app):
        """Test middleware initialization with custom settings."""
        middleware = SecurityMiddleware(
            mock_app,
            csrf_exempt_paths={"/custom"},
            rate_limit_requests=100,
            rate_limit_window=300,
            enable_rate_limiting=False
        )
        
        assert middleware.csrf_exempt_paths == {"/custom"}
        assert middleware.rate_limit_requests == 100
        assert middleware.rate_limit_window == 300
        assert middleware.enable_rate_limiting is False

    def test_get_client_ip_direct(self, security_middleware, mock_request):
        """Test client IP extraction from direct connection."""
        mock_request.client.host = "10.0.0.1"
        
        ip = security_middleware.get_client_ip(mock_request)
        assert ip == "10.0.0.1"

    def test_get_client_ip_forwarded_for(self, security_middleware, mock_request):
        """Test client IP extraction from X-Forwarded-For header."""
        mock_request.headers = {"X-Forwarded-For": "203.0.113.1, 192.168.1.1"}
        
        ip = security_middleware.get_client_ip(mock_request)
        assert ip == "203.0.113.1"

    def test_get_client_ip_real_ip(self, security_middleware, mock_request):
        """Test client IP extraction from X-Real-IP header."""
        mock_request.headers = {"X-Real-IP": "203.0.113.2"}
        
        ip = security_middleware.get_client_ip(mock_request)
        assert ip == "203.0.113.2"

    def test_get_client_ip_no_client(self, security_middleware, mock_request):
        """Test client IP extraction when no client info available."""
        mock_request.client = None
        
        ip = security_middleware.get_client_ip(mock_request)
        assert ip == "unknown"

    def test_rate_limiting_within_limit(self, security_middleware):
        """Test rate limiting when within allowed requests."""
        client_ip = "192.168.1.1"
        
        # Make requests within limit
        for _ in range(4):
            assert not security_middleware.is_rate_limited(client_ip)

    def test_rate_limiting_exceeds_limit(self, security_middleware):
        """Test rate limiting when exceeding allowed requests."""
        client_ip = "192.168.1.2"
        
        # Make requests up to limit
        for _ in range(5):
            security_middleware.is_rate_limited(client_ip)
        
        # Next request should be rate limited
        assert security_middleware.is_rate_limited(client_ip)

    def test_rate_limiting_window_reset(self, security_middleware):
        """Test rate limiting window reset after time passes."""
        client_ip = "192.168.1.3"
        
        # Fill up the rate limit
        for _ in range(5):
            security_middleware.is_rate_limited(client_ip)
        
        # Should be rate limited
        assert security_middleware.is_rate_limited(client_ip)
        
        # Mock time passage beyond window
        with patch('time.time') as mock_time:
            mock_time.return_value = time.time() + 61  # Beyond 60s window
            assert not security_middleware.is_rate_limited(client_ip)

    def test_generate_security_tokens(self, security_middleware, mock_request):
        """Test CSRF token and CSP nonce generation."""
        security_middleware.generate_security_tokens(mock_request)
        
        assert hasattr(mock_request.state, "csrf_token")
        assert hasattr(mock_request.state, "csp_nonce")
        assert len(mock_request.state.csrf_token) > 20
        assert len(mock_request.state.csp_nonce) > 10

    def test_requires_csrf_validation_post(self, security_middleware, mock_request):
        """Test CSRF validation requirement for POST requests."""
        mock_request.method = "POST"
        mock_request.url.path = "/api/v1/test"
        
        assert security_middleware.requires_csrf_validation(mock_request)

    def test_requires_csrf_validation_get(self, security_middleware, mock_request):
        """Test CSRF validation not required for GET requests."""
        mock_request.method = "GET"
        
        assert not security_middleware.requires_csrf_validation(mock_request)

    def test_requires_csrf_validation_exempt_path(self, security_middleware, mock_request):
        """Test CSRF validation not required for exempt paths."""
        mock_request.method = "POST"
        mock_request.url.path = "/api/v1/sse/chat"
        
        assert not security_middleware.requires_csrf_validation(mock_request)

    async def test_validate_csrf_token_valid(self, security_middleware, mock_request):
        """Test CSRF token validation with valid token."""
        token = "test_csrf_token_123"
        mock_request.state.csrf_token = token
        mock_request.headers = {"X-CSRF-Token": token}
        
        is_valid = await security_middleware.validate_csrf_token(mock_request)
        assert is_valid

    async def test_validate_csrf_token_invalid(self, security_middleware, mock_request):
        """Test CSRF token validation with invalid token."""
        mock_request.state.csrf_token = "correct_token"
        mock_request.headers = {"X-CSRF-Token": "wrong_token"}
        
        is_valid = await security_middleware.validate_csrf_token(mock_request)
        assert not is_valid

    async def test_validate_csrf_token_missing_header(self, security_middleware, mock_request):
        """Test CSRF token validation with missing header."""
        mock_request.state.csrf_token = "test_token"
        mock_request.headers = {}
        
        is_valid = await security_middleware.validate_csrf_token(mock_request)
        assert not is_valid

    def test_add_security_headers_https(self, security_middleware, mock_request, mock_response):
        """Test security headers for HTTPS requests."""
        mock_request.url.scheme = "https"
        mock_request.state.csp_nonce = "test_nonce_123"
        
        security_middleware.add_security_headers(mock_request, mock_response)
        
        headers = mock_response.headers
        assert "Content-Security-Policy" in headers
        assert "X-Content-Type-Options" in headers
        assert "X-Frame-Options" in headers
        assert "X-XSS-Protection" in headers
        assert "Strict-Transport-Security" in headers
        assert "test_nonce_123" in headers["Content-Security-Policy"]

    def test_add_security_headers_http(self, security_middleware, mock_request, mock_response):
        """Test security headers for HTTP requests (no HSTS)."""
        mock_request.url.scheme = "http"
        mock_request.state.csp_nonce = "test_nonce_456"
        
        security_middleware.add_security_headers(mock_request, mock_response)
        
        headers = mock_response.headers
        assert "Content-Security-Policy" in headers
        assert "Strict-Transport-Security" not in headers

    def test_add_security_headers_api_endpoint(self, security_middleware, mock_request, mock_response):
        """Test cache control headers for API endpoints."""
        mock_request.url.path = "/api/v1/test"
        mock_request.state.csp_nonce = "test_nonce"
        
        security_middleware.add_security_headers(mock_request, mock_response)
        
        headers = mock_response.headers
        assert headers["Cache-Control"] == "no-cache, no-store, must-revalidate"
        assert headers["Pragma"] == "no-cache"
        assert headers["Expires"] == "0"

    @pytest.mark.asyncio
    async def test_dispatch_normal_flow(self, security_middleware, mock_request):
        """Test normal request processing flow."""
        mock_request.method = "GET"
        mock_request.url.path = "/test"
        
        async def mock_call_next(request):
            response = Mock(spec=Response)
            response.headers = {}
            response.status_code = 200
            return response
        
        with patch.object(security_middleware, 'is_rate_limited', return_value=False):
            response = await security_middleware.dispatch(mock_request, mock_call_next)
            assert response.status_code == 200

    @pytest.mark.asyncio
    async def test_dispatch_rate_limited(self, security_middleware, mock_request):
        """Test request processing when rate limited."""
        with patch.object(security_middleware, 'is_rate_limited', return_value=True):
            response = await security_middleware.dispatch(mock_request, lambda x: None)
            assert isinstance(response, JSONResponse)
            assert response.status_code == 429

    @pytest.mark.asyncio
    async def test_dispatch_csrf_validation_failed(self, security_middleware, mock_request):
        """Test request processing when CSRF validation fails."""
        mock_request.method = "POST"
        mock_request.url.path = "/api/v1/test"
        
        with patch.object(security_middleware, 'is_rate_limited', return_value=False), \
             patch.object(security_middleware, 'validate_csrf_token', return_value=False):
            response = await security_middleware.dispatch(mock_request, lambda x: None)
            assert isinstance(response, JSONResponse)
            assert response.status_code == 403

    def test_nonce_cache_cleanup(self, security_middleware):
        """Test CSP nonce cache cleanup functionality."""
        # Add some nonces to cache
        security_middleware.nonce_cache = {
            "old_nonce": time.time() - 400,  # Expired
            "new_nonce": time.time() - 100   # Not expired
        }
        
        security_middleware.cleanup_nonce_cache()
        
        assert "old_nonce" not in security_middleware.nonce_cache
        assert "new_nonce" in security_middleware.nonce_cache


class TestXSSProtection:
    """Test suite for XSSProtection utility class."""

    def test_sanitize_html_basic(self):
        """Test basic HTML sanitization."""
        input_text = '<script>alert("xss")</script>Hello'
        result = XSSProtection.sanitize_html(input_text)
        assert '<script>' not in result
        assert 'Hello' in result

    def test_sanitize_html_empty(self):
        """Test HTML sanitization with empty input."""
        result = XSSProtection.sanitize_html("")
        assert result == ""

    def test_sanitize_html_none(self):
        """Test HTML sanitization with None input."""
        result = XSSProtection.sanitize_html(None)
        assert result == ""

    def test_sanitize_html_javascript_protocol(self):
        """Test removal of javascript: protocol."""
        input_text = 'javascript:alert("xss")'
        result = XSSProtection.sanitize_html(input_text)
        assert 'javascript:' not in result.lower()

    def test_sanitize_html_event_handlers(self):
        """Test removal of event handlers."""
        input_text = '<div onclick="alert(1)">Test</div>'
        result = XSSProtection.sanitize_html(input_text)
        assert 'onclick=' not in result.lower()

    def test_sanitize_url_safe_http(self):
        """Test URL sanitization with safe HTTP URL."""
        url = "https://example.com/path"
        result = XSSProtection.sanitize_url(url)
        assert result == url

    def test_sanitize_url_safe_relative(self):
        """Test URL sanitization with safe relative URL."""
        url = "/relative/path"
        result = XSSProtection.sanitize_url(url)
        assert result == url

    def test_sanitize_url_javascript(self):
        """Test URL sanitization removes javascript: protocol."""
        url = "javascript:alert('xss')"
        result = XSSProtection.sanitize_url(url)
        assert result == ""

    def test_sanitize_url_data_html(self):
        """Test URL sanitization removes data:text/html."""
        url = "data:text/html,<script>alert(1)</script>"
        result = XSSProtection.sanitize_url(url)
        assert result == ""

    def test_sanitize_url_empty(self):
        """Test URL sanitization with empty input."""
        result = XSSProtection.sanitize_url("")
        assert result == ""

    def test_sanitize_url_mailto(self):
        """Test URL sanitization allows mailto: protocol."""
        url = "mailto:test@example.com"
        result = XSSProtection.sanitize_url(url)
        assert result == url


class TestCSRFProtection:
    """Test suite for CSRFProtection utility class."""

    def test_generate_token(self):
        """Test CSRF token generation."""
        token = CSRFProtection.generate_token()
        assert len(token) > 20
        assert isinstance(token, str)

    def test_generate_token_uniqueness(self):
        """Test CSRF token uniqueness."""
        token1 = CSRFProtection.generate_token()
        token2 = CSRFProtection.generate_token()
        assert token1 != token2

    def test_validate_token_valid(self):
        """Test CSRF token validation with matching tokens."""
        token = "test_token_123"
        assert CSRFProtection.validate_token(token, token)

    def test_validate_token_invalid(self):
        """Test CSRF token validation with mismatched tokens."""
        token1 = "test_token_123"
        token2 = "test_token_456"
        assert not CSRFProtection.validate_token(token1, token2)

    def test_validate_token_empty(self):
        """Test CSRF token validation with empty tokens."""
        assert not CSRFProtection.validate_token("", "")
        assert not CSRFProtection.validate_token("token", "")
        assert not CSRFProtection.validate_token("", "token")

    def test_get_token_from_request_header(self):
        """Test CSRF token extraction from request headers."""
        mock_request = Mock()
        mock_request.headers = {"X-CSRF-Token": "header_token_123"}
        
        token = CSRFProtection.get_token_from_request(mock_request)
        assert token == "header_token_123"

    def test_get_token_from_request_no_header(self):
        """Test CSRF token extraction when no header present."""
        mock_request = Mock()
        mock_request.headers = {}
        
        token = CSRFProtection.get_token_from_request(mock_request)
        assert token is None


# Performance and edge case tests
class TestSecurityMiddlewarePerformance:
    """Performance and edge case tests for SecurityMiddleware."""

    @pytest.fixture
    def security_middleware(self):
        """Create SecurityMiddleware for performance testing."""
        return SecurityMiddleware(
            Mock(),
            rate_limit_requests=1000,
            rate_limit_window=60
        )

    def test_rate_limiting_performance(self, security_middleware):
        """Test rate limiting performance with many requests."""
        client_ip = "perf_test_ip"
        
        start_time = time.time()
        for _ in range(100):
            security_middleware.is_rate_limited(client_ip)
        end_time = time.time()
        
        # Should complete in under 1 second
        assert (end_time - start_time) < 1.0

    def test_nonce_cache_memory_usage(self, security_middleware):
        """Test nonce cache doesn't grow unbounded."""
        # Add many nonces
        for i in range(1000):
            security_middleware.nonce_cache[f"nonce_{i}"] = time.time()
        
        # Cleanup should reduce size
        security_middleware.cleanup_nonce_cache()
        
        # Cache should still have recent nonces but not all
        assert len(security_middleware.nonce_cache) <= 1000

    def test_concurrent_rate_limiting(self, security_middleware):
        """Test rate limiting with concurrent requests."""
        import threading
        
        results = []
        client_ip = "concurrent_test_ip"
        
        def make_request():
            result = security_middleware.is_rate_limited(client_ip)
            results.append(result)
        
        # Create multiple threads
        threads = []
        for _ in range(10):
            thread = threading.Thread(target=make_request)
            threads.append(thread)
            thread.start()
        
        # Wait for all threads
        for thread in threads:
            thread.join()
        
        # Should have some rate limiting
        assert len(results) == 10
        assert any(results)  # At least some should be rate limited


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
