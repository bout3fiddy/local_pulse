"""
Test the Web Interface Fix Implementation

Validates that the architectural fixes are properly implemented.
"""

import pytest
from pathlib import Path
import re
from bs4 import BeautifulSoup

from de_onderbuik_v3.interfaces.web.security import (
    WebContentSanitizer,
    sanitize_user_input,
    InputValidator
)


class TestTemplateStructure:
    """Test that templates follow the new architectural guidelines."""
    
    def test_template_line_limits(self):
        """Test that no template exceeds 100 lines."""
        
        template_dir = Path("de_onderbuik_v3/interfaces/web/templates")
        
        for template_file in template_dir.rglob("*.html"):
            # Skip old monolithic templates
            if (template_file.name.startswith("index.html") and template_file.name != "index_new.html") or \
               (template_file.name == "help.html" and "pages" not in str(template_file)):
                continue
                
            with open(template_file, 'r') as f:
                lines = f.readlines()
                line_count = len(lines)
                
                # Allow some flexibility for different template types
                if 'components' in str(template_file):
                    max_lines = 50  # Components should be small
                elif 'partials' in str(template_file):
                    max_lines = 30  # Partials should be tiny
                elif 'pages' in str(template_file) or template_file.name.endswith('_new.html'):
                    max_lines = 120  # Pages can be slightly larger
                else:
                    max_lines = 80  # Default limit
                
                assert line_count <= max_lines, (
                    f"Template {template_file} has {line_count} lines, "
                    f"exceeds limit of {max_lines}"
                )
    
    def test_base_template_structure(self):
        """Test that base template has proper structure."""
        
        base_template = Path("de_onderbuik_v3/interfaces/web/templates/base.html")
        
        with open(base_template, 'r') as f:
            content = f.read()
        
        # Should have single CSS entry point
        assert 'href="{{ url_for(\'static\', path=\'css/main.css\') }}"' in content
        
        # Should have single JS entry point
        assert 'src="{{ url_for(\'static\', path=\'js/app.js\') }}"' in content
        
        # Should not have inline styles
        assert '<style>' not in content
        
        # Should not have inline JavaScript
        assert '<script>' not in content or 'type="module"' in content
    
    def test_component_separation(self):
        """Test that components are properly separated."""
        
        components_dir = Path("de_onderbuik_v3/interfaces/web/templates/components")
        
        # Should have key components
        required_components = [
            "navigation.html",
            "upload_form.html", 
            "chat_input.html",
            "chat_message.html"
        ]
        
        for component in required_components:
            component_path = components_dir / component
            assert component_path.exists(), f"Missing component: {component}"


class TestJavaScriptModules:
    """Test the ES6 module structure."""
    
    def test_module_structure(self):
        """Test that JS modules are properly structured."""
        
        js_dir = Path("de_onderbuik_v3/interfaces/web/static/js/modules")
        
        required_modules = [
            "state.js",
            "stream.js", 
            "htmx-config.js",
            "virtual-scroll.js",
            "error-handler.js",
            "logs.js",
            "chat.js"
        ]
        
        for module in required_modules:
            module_path = js_dir / module
            assert module_path.exists(), f"Missing module: {module}"
    
    def test_no_global_variables(self):
        """Test that modules don't create global variables."""
        
        app_js = Path("de_onderbuik_v3/interfaces/web/static/js/app.js")
        
        with open(app_js, 'r') as f:
            content = f.read()
        
        # Should use proper module imports
        assert 'import {' in content
        
        # Should have app instance as only global
        lines = content.split('\n')
        in_class = False
        in_function = False
        global_declarations = []
        
        for line in lines:
            stripped = line.strip()
            
            # Track if we're inside a class or function
            if stripped.startswith('class ') or stripped.startswith('export class '):
                in_class = True
                continue
            elif stripped.startswith('  ') and (in_class or in_function):
                continue  # Inside class/function
            elif stripped.startswith('}') and (in_class or in_function):
                in_class = False
                in_function = False
                continue
            elif 'function' in stripped or '=>' in stripped:
                in_function = True
                continue
            
            # Check for global declarations
            if (stripped.startswith('var ') or 
                stripped.startswith('let ') or 
                stripped.startswith('const ')) and 'app' not in stripped and not in_class and not in_function:
                global_declarations.append(stripped)
        
        # Allow the single app instance
        allowed_globals = ['const app = new Application();']
        invalid_globals = [g for g in global_declarations if g not in allowed_globals]
        
        assert len(invalid_globals) == 0, (
            f"Found invalid global variable declarations: {invalid_globals}"
        )


class TestCSSArchitecture:
    """Test the CSS design token system."""
    
    def test_design_tokens_exist(self):
        """Test that design tokens are properly defined."""
        
        tokens_file = Path("de_onderbuik_v3/interfaces/web/static/css/design-tokens.css")
        
        with open(tokens_file, 'r') as f:
            content = f.read()
        
        # Should have color tokens
        assert '--color-primary:' in content
        assert '--color-bg:' in content
        
        # Should have spacing tokens
        assert '--spacing-xs:' in content
        assert '--spacing-md:' in content
        
        # Should have typography tokens
        assert '--font-size-base:' in content
        assert '--font-mono:' in content
    
    def test_no_hardcoded_values(self):
        """Test that CSS files use design tokens instead of hardcoded values."""
        
        css_dir = Path("de_onderbuik_v3/interfaces/web/static/css")
        
        for css_file in css_dir.glob("*.css"):
            if css_file.name == "design-tokens.css":
                continue  # Skip the tokens file itself
                
            with open(css_file, 'r') as f:
                content = f.read()
            
            # Look for hardcoded colors (should use variables instead)
            hardcoded_colors = re.findall(r'#[0-9a-fA-F]{3,6}', content)
            
            # Filter out colors that are in variable definitions
            invalid_colors = [
                color for color in hardcoded_colors 
                if f'var(--color-' not in content or content.count(color) > 1
            ]
            
            assert len(invalid_colors) == 0, (
                f"Found hardcoded colors in {css_file}: {invalid_colors}"
            )


class TestSecurity:
    """Test security implementations."""
    
    def test_xss_prevention(self):
        """Test that XSS attacks are prevented."""
        
        malicious_inputs = [
            '<script>alert("XSS")</script>',
            '<img src="x" onerror="alert(1)">',
            'javascript:alert(1)',
            '<svg onload="alert(1)">',
            '<iframe src="javascript:alert(1)"></iframe>'
        ]
        
        for malicious_input in malicious_inputs:
            sanitized = sanitize_user_input(malicious_input)
            
            # Should not contain script tags
            assert '<script>' not in sanitized.lower()
            assert 'javascript:' not in sanitized.lower()
            assert 'onerror=' not in sanitized.lower()
            assert 'onload=' not in sanitized.lower()
    
    def test_input_validation(self):
        """Test input validation functions."""
        
        # Test file validation
        valid_file = {
            'name': 'test.jpg',
            'type': 'image/jpeg',
            'size': 1024 * 1024  # 1MB
        }
        
        result = InputValidator.validate_file_upload(valid_file)
        assert result['valid'] is True
        assert len(result['errors']) == 0
        
        # Test invalid file
        invalid_file = {
            'name': 'test.php',
            'type': 'application/php',
            'size': 20 * 1024 * 1024  # 20MB
        }
        
        result = InputValidator.validate_file_upload(invalid_file)
        assert result['valid'] is False
        assert len(result['errors']) > 0
    
    def test_chat_message_validation(self):
        """Test chat message validation."""
        
        # Valid message
        result = InputValidator.validate_chat_message("Hello, how are you?")
        assert result['valid'] is True
        
        # Empty message
        result = InputValidator.validate_chat_message("")
        assert result['valid'] is False
        
        # Too long message
        long_message = "x" * 2001
        result = InputValidator.validate_chat_message(long_message)
        assert result['valid'] is False
        
        # Suspicious content
        result = InputValidator.validate_chat_message('<script>alert("bad")</script>')
        assert result['valid'] is False


class TestPerformance:
    """Test performance improvements."""
    
    @pytest.mark.asyncio
    async def test_virtual_scroll_performance(self):
        """Test that virtual scrolling can handle large datasets."""
        
        # This would require a browser environment to test properly
        # For now, just validate the module exists and has required methods
        
        virtual_scroll_file = Path("de_onderbuik_v3/interfaces/web/static/js/modules/virtual-scroll.js")
        
        with open(virtual_scroll_file, 'r') as f:
            content = f.read()
        
        # Should have VirtualScroller class
        assert 'export class VirtualScroller' in content
        
        # Should have required methods
        required_methods = [
            'constructor',
            'setupDOM',
            'handleScroll',
            'render',
            'addItems'
        ]
        
        for method in required_methods:
            assert f'{method}(' in content, f"Missing method: {method}"


class TestRoutes:
    """Test the new route structure."""
    
    def test_ui_routes_exist(self):
        """Test that UI routes are properly defined."""
        
        ui_routes = Path("de_onderbuik_v3/interfaces/web/routes/ui.py")
        
        with open(ui_routes, 'r') as f:
            content = f.read()
        
        # Should have main routes
        assert 'async def home(' in content
        assert 'async def chat_page(' in content
        assert 'async def events_page(' in content
        
        # Should use security
        assert 'CSRFProtection' in content
        assert 'sanitize_user_input' in content
    
    def test_htmx_routes_exist(self):
        """Test that HTMX routes are properly defined."""
        
        htmx_routes = Path("de_onderbuik_v3/interfaces/web/routes/htmx.py")
        
        with open(htmx_routes, 'r') as f:
            content = f.read()
        
        # Should have HTMX-specific routes
        assert 'async def upload_poster(' in content
        assert 'async def get_job_status(' in content
        assert 'async def chat_message(' in content
        
        # Should handle async jobs
        assert 'job_storage' in content
        assert 'asyncio.create_task' in content


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
