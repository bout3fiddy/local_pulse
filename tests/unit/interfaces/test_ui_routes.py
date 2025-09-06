"""
Tests for UI Routes - Frontend Template Rendering

Purpose:
    Comprehensive tests for UI routes including template rendering,
    security context generation, and error handling.

Test Coverage:
    - Template rendering for different pages
    - Security context generation (CSRF tokens, CSP nonces)
    - Error page handling (404, 500)
    - Template filters and globals
    - Static file serving configuration

Navigation Guide:
    1. test_render_* for page rendering tests
    2. test_security_* for security context tests
    3. test_error_* for error handling tests
    4. test_template_* for template utility tests
"""

import pytest
from unittest.mock import Mock, patch, MagicMock
from pathlib import Path
from fastapi import Request, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from de_onderbuik_v4.interfaces.web.routes.ui import (
    generate_csrf_token,
    get_security_context,
    get_base_context,
    setup_template_filters,
    router
)


class TestUIRoutes:
    """Test suite for UI route handlers."""

    @pytest.fixture
    def mock_request(self):
        """Create mock request object."""
        request = Mock(spec=Request)
        request.url = Mock()
        request.url.path = "/"
        request.url.scheme = "https"
        request.headers = {"user-agent": "test-browser/1.0"}
        request.client = Mock()
        request.client.host = "192.168.1.1"
        request.state = Mock()
        return request

    @pytest.fixture
    def mock_templates(self):
        """Create mock Jinja2Templates."""
        templates = Mock(spec=Jinja2Templates)
        templates.TemplateResponse = Mock(return_value=Mock(spec=HTMLResponse))
        return templates

    def test_generate_csrf_token(self):
        """Test CSRF token generation."""
        token = generate_csrf_token()
        assert isinstance(token, str)
        assert len(token) > 20
        
        # Test uniqueness
        token2 = generate_csrf_token()
        assert token != token2

    def test_get_security_context_new_tokens(self, mock_request):
        """Test security context generation with new tokens."""
        # Mock request state without existing tokens
        mock_request.state = Mock()
        del mock_request.state.csrf_token  # Ensure no existing token
        del mock_request.state.csp_nonce   # Ensure no existing nonce
        
        context = get_security_context(mock_request)
        
        assert "csrf_token" in context
        assert "csp_nonce" in context
        assert "request" in context
        assert len(context["csrf_token"]) > 20
        assert len(context["csp_nonce"]) > 10
        assert context["request"] == mock_request

    def test_get_security_context_existing_tokens(self, mock_request):
        """Test security context with existing tokens."""
        # Set existing tokens
        mock_request.state.csrf_token = "existing_csrf_token"
        mock_request.state.csp_nonce = "existing_nonce"
        
        context = get_security_context(mock_request)
        
        assert context["csrf_token"] == "existing_csrf_token"
        assert context["csp_nonce"] == "existing_nonce"

    def test_get_base_context(self, mock_request):
        """Test base context generation."""
        mock_request.state.csrf_token = "test_csrf"
        mock_request.state.csp_nonce = "test_nonce"
        
        context = get_base_context(mock_request)
        
        # Check security context
        assert context["csrf_token"] == "test_csrf"
        assert context["csp_nonce"] == "test_nonce"
        assert context["request"] == mock_request
        
        # Check base context
        assert context["app_name"] == "De Onderbuik"
        assert context["app_version"] == "4.0"
        assert "supported_languages" in context
        assert "en" in context["supported_languages"]
        assert "nl" in context["supported_languages"]

    @pytest.mark.asyncio
    async def test_render_chat_success(self, mock_request):
        """Test successful chat interface rendering."""
        with patch('de_onderbuik_v4.interfaces.web.routes.ui.templates') as mock_templates:
            mock_templates.TemplateResponse.return_value = HTMLResponse("chat_html")
            
            # Import and test the route function
            from de_onderbuik_v4.interfaces.web.routes.ui import render_chat
            
            response = await render_chat(mock_request)
            
            # Verify template was called
            mock_templates.TemplateResponse.assert_called_once()
            call_args = mock_templates.TemplateResponse.call_args
            
            assert call_args[0][0] == "pages/chat.html"  # Template name
            context = call_args[0][1]  # Context
            assert "page_title" in context
            assert "Chat - De Onderbuik" in context["page_title"]
            assert context["show_welcome"] is True

    @pytest.mark.asyncio
    async def test_render_chat_template_error(self, mock_request):
        """Test chat rendering with template error."""
        with patch('de_onderbuik_v4.interfaces.web.routes.ui.templates') as mock_templates:
            mock_templates.TemplateResponse.side_effect = Exception("Template error")
            
            from de_onderbuik_v4.interfaces.web.routes.ui import render_chat
            
            with pytest.raises(HTTPException) as exc_info:
                await render_chat(mock_request)
            
            assert exc_info.value.status_code == 500
            assert "Template rendering failed" in str(exc_info.value.detail)

    @pytest.mark.asyncio
    async def test_render_dashboard(self, mock_request):
        """Test dashboard interface rendering."""
        with patch('de_onderbuik_v4.interfaces.web.routes.ui.templates') as mock_templates:
            mock_templates.TemplateResponse.return_value = HTMLResponse("dashboard_html")
            
            from de_onderbuik_v4.interfaces.web.routes.ui import render_dashboard
            
            response = await render_dashboard(mock_request)
            
            mock_templates.TemplateResponse.assert_called_once()
            call_args = mock_templates.TemplateResponse.call_args
            
            assert call_args[0][0] == "pages/dashboard.html"
            context = call_args[0][1]
            assert "Dashboard - De Onderbuik" in context["page_title"]
            assert context["show_filters"] is True

    @pytest.mark.asyncio
    async def test_render_health_page(self, mock_request):
        """Test health monitoring page rendering."""
        with patch('de_onderbuik_v4.interfaces.web.routes.ui.templates') as mock_templates:
            mock_templates.TemplateResponse.return_value = HTMLResponse("health_html")
            
            from de_onderbuik_v4.interfaces.web.routes.ui import render_health_page
            
            response = await render_health_page(mock_request)
            
            mock_templates.TemplateResponse.assert_called_once()
            call_args = mock_templates.TemplateResponse.call_args
            
            assert call_args[0][0] == "pages/health.html"
            context = call_args[0][1]
            assert "System Health - De Onderbuik" in context["page_title"]
            assert context["show_metrics"] is True

    @pytest.mark.asyncio
    async def test_not_found_handler_success(self, mock_request):
        """Test 404 error handler with successful template rendering."""
        exc = HTTPException(status_code=404)
        
        with patch('de_onderbuik_v4.interfaces.web.routes.ui.templates') as mock_templates:
            mock_templates.TemplateResponse.return_value = HTMLResponse("404_html", status_code=404)
            
            from de_onderbuik_v4.interfaces.web.routes.ui import not_found_handler
            
            response = await not_found_handler(mock_request, exc)
            
            mock_templates.TemplateResponse.assert_called_once()
            call_args = mock_templates.TemplateResponse.call_args
            
            assert call_args[0][0] == "errors/404.html"
            context = call_args[0][1]
            assert context["error_code"] == 404
            assert "doesn't exist" in context["error_message"]

    @pytest.mark.asyncio
    async def test_not_found_handler_template_error(self, mock_request):
        """Test 404 error handler with template rendering failure."""
        exc = HTTPException(status_code=404)
        
        with patch('de_onderbuik_v4.interfaces.web.routes.ui.templates') as mock_templates:
            mock_templates.TemplateResponse.side_effect = Exception("Template error")
            
            from de_onderbuik_v4.interfaces.web.routes.ui import not_found_handler
            
            response = await not_found_handler(mock_request, exc)
            
            # Should fallback to simple HTML
            assert isinstance(response, HTMLResponse)
            assert response.status_code == 404
            assert "404 - Page Not Found" in response.body.decode()

    @pytest.mark.asyncio
    async def test_server_error_handler_success(self, mock_request):
        """Test 500 error handler with successful template rendering."""
        exc = HTTPException(status_code=500)
        
        with patch('de_onderbuik_v4.interfaces.web.routes.ui.templates') as mock_templates:
            mock_templates.TemplateResponse.return_value = HTMLResponse("500_html", status_code=500)
            
            from de_onderbuik_v4.interfaces.web.routes.ui import server_error_handler
            
            response = await server_error_handler(mock_request, exc)
            
            mock_templates.TemplateResponse.assert_called_once()
            call_args = mock_templates.TemplateResponse.call_args
            
            assert call_args[0][0] == "errors/500.html"
            context = call_args[0][1]
            assert context["error_code"] == 500
            assert "went wrong" in context["error_message"]

    @pytest.mark.asyncio
    async def test_server_error_handler_template_error(self, mock_request):
        """Test 500 error handler with template rendering failure."""
        exc = HTTPException(status_code=500)
        
        with patch('de_onderbuik_v4.interfaces.web.routes.ui.templates') as mock_templates:
            mock_templates.TemplateResponse.side_effect = Exception("Template error")
            
            from de_onderbuik_v4.interfaces.web.routes.ui import server_error_handler
            
            response = await server_error_handler(mock_request, exc)
            
            # Should fallback to simple HTML
            assert isinstance(response, HTMLResponse)
            assert response.status_code == 500
            assert "500 - Server Error" in response.body.decode()


class TestTemplateFilters:
    """Test suite for Jinja2 template filters and globals."""

    @pytest.fixture
    def mock_templates(self):
        """Create mock Jinja2Templates with environment."""
        templates = Mock(spec=Jinja2Templates)
        templates.env = Mock()
        templates.env.filters = {}
        templates.env.globals = {}
        return templates

    def test_setup_template_filters(self, mock_templates):
        """Test template filter and global setup."""
        setup_template_filters(mock_templates)
        
        # Check filters were added
        assert "format_date" in mock_templates.env.filters
        assert "truncate" in mock_templates.env.filters
        assert "format_currency" in mock_templates.env.filters
        
        # Check globals were added
        assert "now" in mock_templates.env.globals
        assert "len" in mock_templates.env.globals
        assert "enumerate" in mock_templates.env.globals

    def test_format_date_filter(self, mock_templates):
        """Test date formatting filter."""
        setup_template_filters(mock_templates)
        format_date = mock_templates.env.filters["format_date"]
        
        # Test with datetime object
        from datetime import datetime
        date_obj = datetime(2024, 12, 19, 15, 30, 45)
        
        result = format_date(date_obj)
        assert result == "2024-12-19"
        
        result = format_date(date_obj, "%Y-%m-%d %H:%M")
        assert result == "2024-12-19 15:30"
        
        # Test with string
        result = format_date("not a date")
        assert result == "not a date"

    def test_truncate_filter(self, mock_templates):
        """Test text truncation filter."""
        setup_template_filters(mock_templates)
        truncate = mock_templates.env.filters["truncate"]
        
        # Test normal truncation
        text = "This is a long text that should be truncated"
        result = truncate(text, 20)
        assert len(result) <= 23  # 20 + "..."
        assert result.endswith("...")
        
        # Test text shorter than limit
        short_text = "Short"
        result = truncate(short_text, 20)
        assert result == "Short"
        
        # Test custom suffix
        result = truncate(text, 20, "...")
        assert result.endswith("...")

    def test_format_currency_filter(self, mock_templates):
        """Test currency formatting filter."""
        setup_template_filters(mock_templates)
        format_currency = mock_templates.env.filters["format_currency"]
        
        # Test default currency
        result = format_currency(25.50)
        assert result == "EUR 25.50"
        
        # Test custom currency
        result = format_currency(100.0, "USD")
        assert result == "USD 100.00"
        
        # Test integer
        result = format_currency(15)
        assert result == "EUR 15.00"

    def test_template_globals(self, mock_templates):
        """Test template global functions."""
        setup_template_filters(mock_templates)
        
        # Test now function
        now_func = mock_templates.env.globals["now"]
        result = now_func()
        
        # Should return current datetime
        from datetime import datetime
        assert isinstance(result, datetime)
        
        # Test len function
        len_func = mock_templates.env.globals["len"]
        assert len_func([1, 2, 3]) == 3
        
        # Test enumerate function
        enumerate_func = mock_templates.env.globals["enumerate"]
        result = list(enumerate_func(["a", "b", "c"]))
        assert result == [(0, "a"), (1, "b"), (2, "c")]


class TestTemplateConfiguration:
    """Test template configuration and path resolution."""

    def test_template_directory_path(self):
        """Test template directory path resolution."""
        from de_onderbuik_v4.interfaces.web.routes.ui import TEMPLATES_DIR
        
        # Should be a Path object
        assert isinstance(TEMPLATES_DIR, Path)
        
        # Should end with templates
        assert TEMPLATES_DIR.name == "templates"

    def test_static_directory_path(self):
        """Test static directory path resolution."""
        from de_onderbuik_v4.interfaces.web.routes.ui import STATIC_DIR
        
        # Should be a Path object
        assert isinstance(STATIC_DIR, Path)
        
        # Should end with static
        assert STATIC_DIR.name == "static"

    def test_router_configuration(self):
        """Test router configuration."""
        assert router.tags == ["ui"]
        # Router should have routes registered
        # Note: This would require actually importing the routes


class TestContextGeneration:
    """Test context generation edge cases and performance."""

    def test_security_context_performance(self):
        """Test security context generation performance."""
        import time
        
        mock_request = Mock()
        mock_request.state = Mock()
        
        start_time = time.time()
        for _ in range(100):
            context = get_security_context(mock_request)
        end_time = time.time()
        
        # Should complete quickly
        assert (end_time - start_time) < 1.0

    def test_base_context_consistency(self, mock_request):
        """Test base context consistency across calls."""
        mock_request.state.csrf_token = "test_token"
        mock_request.state.csp_nonce = "test_nonce"
        
        context1 = get_base_context(mock_request)
        context2 = get_base_context(mock_request)
        
        # Security tokens should be the same
        assert context1["csrf_token"] == context2["csrf_token"]
        assert context1["csp_nonce"] == context2["csp_nonce"]
        
        # Base values should be consistent
        assert context1["app_name"] == context2["app_name"]
        assert context1["supported_languages"] == context2["supported_languages"]

    def test_context_with_missing_state(self):
        """Test context generation with incomplete request state."""
        mock_request = Mock()
        mock_request.state = Mock()
        
        # Remove attributes to test graceful handling
        if hasattr(mock_request.state, 'csrf_token'):
            del mock_request.state.csrf_token
        if hasattr(mock_request.state, 'csp_nonce'):
            del mock_request.state.csp_nonce
        
        context = get_security_context(mock_request)
        
        # Should generate new tokens
        assert "csrf_token" in context
        assert "csp_nonce" in context
        assert len(context["csrf_token"]) > 0
        assert len(context["csp_nonce"]) > 0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
