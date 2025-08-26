"""
Centralized logging configuration for de_onderbuik system.

This module provides a standardized logging setup that displays relative file paths
from the project root, making it easier to identify where log messages originate.

Key Features:
- Relative path display from project root
- Consistent formatting across all modules
- Configurable log levels per component
- Integration with existing config system
"""

import logging
import os
import sys
from pathlib import Path
from typing import Optional, Dict, Any


class RelativePathFormatter(logging.Formatter):
    """
    Custom formatter that displays relative paths from project root.
    
    This formatter automatically converts absolute file paths to relative paths
    from the de_onderbuik project root, making logs more readable and consistent.
    """
    
    def __init__(self, fmt: Optional[str] = None, datefmt: Optional[str] = None):
        """
        Initialize the formatter with relative path support.
        
        @param fmt: Log format string
        @param datefmt: Date format string
        """
        super().__init__(fmt, datefmt)
        self.project_root = self._find_project_root()
    
    def _find_project_root(self) -> Path:
        """
        Find the project root directory containing de_onderbuik.
        
        @return: Path to project root directory
        """
        # Start from current file and work up to find de_onderbuik root
        current_path = Path(__file__).resolve()
        
        # Look for de_onderbuik directory or pyproject.toml
        while current_path.parent != current_path:
            if (current_path / 'de_onderbuik').exists() or (current_path / 'pyproject.toml').exists():
                return current_path
            current_path = current_path.parent
        
        # Fallback to current working directory
        return Path.cwd()
    
    def format(self, record: logging.LogRecord) -> str:
        """
        Format log record with relative path.
        
        @param record: Log record to format
        @return: Formatted log message
        """
        # Convert absolute path to relative path
        if hasattr(record, 'pathname'):
            try:
                abs_path = Path(record.pathname)
                rel_path = abs_path.relative_to(self.project_root)
                record.pathname = str(rel_path)
                record.filename = rel_path.name
            except (ValueError, OSError):
                # If relative path calculation fails, keep original
                pass
        
        return super().format(record)


def _suppress_noisy_loggers() -> None:
    """
    Suppress verbose logging from external libraries that clutter the terminal.
    
    This function sets higher log levels for known noisy loggers, particularly
    HTTP trace logs from httpcore, httpx, and other networking libraries.
    """
    # HTTP libraries that produce excessive trace logs
    noisy_loggers = [
        'httpcore',
        'httpx',
        'httpcore._trace',
        'httpcore._config',
        'httpcore._backends',
        'httpcore._sync',
        'httpcore._async',
        'urllib3',
        'urllib3.connectionpool',
        'requests',
        'requests.packages.urllib3',
        'replicate.client',
        'replicate.prediction',
        # Replicate SDK internal loggers
        'replicate',
        # General HTTP client loggers
        '_client',
        '_trace',
        '_config',
    ]
    
    for logger_name in noisy_loggers:
        logger = logging.getLogger(logger_name)
        logger.setLevel(logging.WARNING)  # Only show warnings and errors
        # Prevent propagation to avoid duplicate messages
        logger.propagate = False


def setup_logging(
    level: str = "INFO",
    format_style: str = "structured",
    component_levels: Optional[Dict[str, str]] = None
) -> None:
    """
    Set up centralized logging configuration.
    
    @param level: Default logging level
    @param format_style: Logging format style ('simple', 'structured', 'json')
    @param component_levels: Per-component logging levels
    """
    # Define format strings
    formats = {
        'simple': '%(levelname)s - %(name)s - %(message)s',
        'structured': '%(levelname)s | %(pathname)s:%(lineno)d | %(funcName)s | %(message)s',
        'json': '{"level": "%(levelname)s", "file": "%(pathname)s", "line": %(lineno)d, "function": "%(funcName)s", "message": "%(message)s", "timestamp": "%(asctime)s"}'
    }
    
    # Get format string
    log_format = formats.get(format_style, formats['structured'])
    
    # Create formatter with relative path support
    formatter = RelativePathFormatter(
        fmt=log_format,
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    
    # Configure root logger
    root_logger = logging.getLogger()
    root_logger.setLevel(getattr(logging, level.upper()))
    
    # Remove existing handlers
    for handler in root_logger.handlers[:]:
        root_logger.removeHandler(handler)
    
    # Create console handler
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(formatter)
    root_logger.addHandler(console_handler)
    
    # Set component-specific levels
    if component_levels:
        for component, comp_level in component_levels.items():
            logger = logging.getLogger(f'de_onderbuik.{component}')
            logger.setLevel(getattr(logging, comp_level.upper()))
    
    # Suppress noisy HTTP trace logs from external libraries
    _suppress_noisy_loggers()


def get_logger(name: str) -> logging.Logger:
    """
    Get a logger instance with standardized configuration.
    
    This function should be used instead of logging.getLogger(__name__)
    to ensure consistent logging behavior across the codebase.
    
    @param name: Logger name (typically __name__)
    @return: Configured logger instance
    """
    # Convert module name to relative path format
    if name.startswith('de_onderbuik.'):
        # Already has proper prefix
        logger_name = name
    elif name == '__main__':
        # Handle main module
        logger_name = 'de_onderbuik.main'
    else:
        # Add de_onderbuik prefix if not present
        logger_name = f'de_onderbuik.{name}' if not name.startswith('de_onderbuik') else name
    
    return logging.getLogger(logger_name)


def configure_from_config(config: Optional[Dict[str, Any]] = None) -> None:
    """
    Configure logging from configuration dictionary.
    
    @param config: Configuration dictionary with logging settings
    """
    if not config:
        # Use default configuration
        setup_logging()
        return
    
    logging_config = config.get('logging', {})
    
    level = logging_config.get('level', 'INFO')
    format_style = logging_config.get('format', 'structured')
    component_levels = logging_config.get('components', {})
    
    setup_logging(
        level=level,
        format_style=format_style,
        component_levels=component_levels
    )


# Initialize logging on import if not already configured
if not logging.getLogger().handlers:
    setup_logging()
else:
    # Even if logging is already configured, suppress noisy loggers
    _suppress_noisy_loggers()
