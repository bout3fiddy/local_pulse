"""Template filters for Jinja2 templates.

@module: filters
@requires: jinja2
"""

from typing import Any, Optional
from datetime import datetime
import json
import logging

from ..security import sanitize_content

logger = logging.getLogger(__name__)


class TemplateFilters:
    """Custom Jinja2 template filters for TUI display.
    
    @type TemplateFilters: class
    """
    
    @staticmethod
    def terminal_box(content: str, width: int = 60, title: Optional[str] = None) -> str:
        """Create a terminal-style box around content.
        
        @param content: Content to box
        @type content: str
        @param width: Box width
        @type width: int
        @param title: Optional box title
        @type title: Optional[str]
        @return: Boxed content
        @rtype: str
        """
        lines = content.split('\n')
        max_line_length = min(width - 4, max(len(line) for line in lines))
        box_width = max_line_length + 4
        
        # Top border
        if title:
            title_text = f" {title} "
            padding = (box_width - len(title_text) - 2) // 2
            top = f"╔{'═' * padding}{title_text}{'═' * (box_width - padding - len(title_text) - 2)}╗"
        else:
            top = f"╔{'═' * (box_width - 2)}╗"
        
        # Content lines
        boxed_lines = [top]
        for line in lines:
            padded_line = line.ljust(max_line_length)
            boxed_lines.append(f"║ {padded_line} ║")
        
        # Bottom border
        boxed_lines.append(f"╚{'═' * (box_width - 2)}╝")
        
        return '\n'.join(boxed_lines)
    
    @staticmethod
    def format_date(date_value: Any, format_str: str = "%Y-%m-%d %H:%M") -> str:
        """Format date for terminal display.
        
        @param date_value: Date to format
        @type date_value: Any
        @param format_str: Date format string
        @type format_str: str
        @return: Formatted date
        @rtype: str
        """
        if isinstance(date_value, str):
            try:
                date_value = datetime.fromisoformat(date_value)
            except ValueError:
                return date_value
        
        if isinstance(date_value, datetime):
            return date_value.strftime(format_str)
        
        return str(date_value)
    
    @staticmethod
    def format_price(price: Any, currency: str = "€") -> str:
        """Format price for display.
        
        @param price: Price value
        @type price: Any
        @param currency: Currency symbol
        @type currency: str
        @return: Formatted price
        @rtype: str
        """
        if price is None:
            return "Free"
        
        try:
            price_float = float(price)
            if price_float == 0:
                return "Free"
            return f"{currency}{price_float:.2f}"
        except (TypeError, ValueError):
            return str(price)
    
    @staticmethod
    def truncate(text: str, length: int = 50, suffix: str = "...") -> str:
        """Truncate text to specified length.
        
        @param text: Text to truncate
        @type text: str
        @param length: Maximum length
        @type length: int
        @param suffix: Suffix to add
        @type suffix: str
        @return: Truncated text
        @rtype: str
        """
        if len(text) <= length:
            return text
        return text[:length - len(suffix)] + suffix
    
    @staticmethod
    def terminal_color(text: str, color: str = "green") -> str:
        """Add terminal color codes to text.
        
        @param text: Text to color
        @type text: str
        @param color: Color name
        @type color: str
        @return: Text with color codes
        @rtype: str
        """
        color_map = {
            "green": "#00ff00",
            "red": "#ff0000",
            "yellow": "#ffff00",
            "blue": "#0099ff",
            "cyan": "#00ffff",
            "magenta": "#ff00ff",
            "white": "#ffffff",
            "gray": "#888888"
        }
        
        color_code = color_map.get(color, "#00ff00")
        return f'<span style="color: {color_code};">{text}</span>'
    
    @staticmethod
    def progress_bar(
        current: int,
        total: int,
        width: int = 20,
        filled_char: str = "■",
        empty_char: str = "□"
    ) -> str:
        """Create a terminal-style progress bar.
        
        @param current: Current value
        @type current: int
        @param total: Total value
        @type total: int
        @param width: Bar width
        @type width: int
        @param filled_char: Character for filled portion
        @type filled_char: str
        @param empty_char: Character for empty portion
        @type empty_char: str
        @return: Progress bar string
        @rtype: str
        """
        if total <= 0:
            return empty_char * width
        
        percentage = min(100, int((current / total) * 100))
        filled = int((percentage / 100) * width)
        empty = width - filled
        
        bar = f"[{filled_char * filled}{empty_char * empty}] {percentage}%"
        return bar
    
    @staticmethod
    def json_pretty(data: Any, indent: int = 2) -> str:
        """Pretty print JSON data.
        
        @param data: Data to format
        @type data: Any
        @param indent: Indentation level
        @type indent: int
        @return: Pretty printed JSON
        @rtype: str
        """
        try:
            if isinstance(data, str):
                data = json.loads(data)
            return json.dumps(data, indent=indent, ensure_ascii=False)
        except (TypeError, ValueError) as e:
            logger.warning("Failed to format JSON: %s", e)
            return str(data)
    
    @staticmethod
    def safe_html(content: str) -> str:
        """Sanitize HTML content for safe display.
        
        @param content: HTML content
        @type content: str
        @return: Sanitized HTML
        @rtype: str
        
        @warning: Always use this filter for user-generated content
        """
        return sanitize_content(content)
    
    @staticmethod
    def terminal_prompt(user: str = "user", cwd: str = "~") -> str:
        """Generate terminal prompt string.
        
        @param user: Username
        @type user: str
        @param cwd: Current directory
        @type cwd: str
        @return: Terminal prompt
        @rtype: str
        """
        return f"{user}@de-onderbuik:{cwd}$"
    
    @classmethod
    def register_filters(cls, app):
        """Register all filters with Jinja2 environment.
        
        @param app: Jinja2 environment or app with jinja_env
        @type app: Any
        """
        filters = {
            'terminal_box': cls.terminal_box,
            'format_date': cls.format_date,
            'format_price': cls.format_price,
            'truncate': cls.truncate,
            'terminal_color': cls.terminal_color,
            'progress_bar': cls.progress_bar,
            'json_pretty': cls.json_pretty,
            'safe_html': cls.safe_html,
            'terminal_prompt': cls.terminal_prompt
        }
        
        # Handle different app types
        if hasattr(app, 'jinja_env'):
            # Flask-style app
            for name, func in filters.items():
                app.jinja_env.filters[name] = func
        elif hasattr(app, 'filters'):
            # Direct Jinja2 environment
            for name, func in filters.items():
                app.filters[name] = func
        else:
            # Assume it's a dict-like object
            for name, func in filters.items():
                app[name] = func
        
        logger.info("Registered %d template filters", len(filters))
