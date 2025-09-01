"""
Structured Logging Configuration for De Onderbuik v3

This module provides structured logging setup with correlation IDs for request tracing
as specified in Phase 1 requirements. Uses structlog for structured output with
proper formatting and filtering.

Key Features:
- Structured logging with JSON output
- Correlation ID tracking for request tracing
- Environment-specific log levels
- Rich formatting for development
- Performance monitoring integration

@author: De Onderbuik v3 Team
@version: 1.0.0
"""

import logging
import sys
import uuid
from contextvars import ContextVar
from typing import Any, Dict, Optional

import structlog
from structlog.typing import EventDict, Processor

from .settings import Settings


# Context variable for correlation ID tracking
correlation_id: ContextVar[Optional[str]] = ContextVar("correlation_id", default=None)


def add_correlation_id(logger: Any, method_name: str, event_dict: EventDict) -> EventDict:
    """
    Add correlation ID to every log entry for request tracing.
    
    @param logger: The logger instance (unused but required by structlog)
    @param method_name: The logging method name (unused but required by structlog)
    @param event_dict: The event dictionary to modify
    @return: Modified event dictionary with correlation ID
    @rtype: EventDict
    """
    cid = correlation_id.get()
    if cid:
        event_dict["correlation_id"] = cid
    return event_dict


def add_service_metadata(logger: Any, method_name: str, event_dict: EventDict) -> EventDict:
    """
    Add service metadata to every log entry.
    
    @param logger: The logger instance (unused but required by structlog)
    @param method_name: The logging method name (unused but required by structlog)
    @param event_dict: The event dictionary to modify
    @return: Modified event dictionary with service metadata
    @rtype: EventDict
    """
    event_dict.setdefault("service_name", "de_onderbuik_v3")
    event_dict.setdefault("version", "1.0.0")
    return event_dict


def add_environment_info(settings: Settings) -> Processor:
    """
    Create a processor that adds environment information to log entries.
    
    @param settings: Application settings containing environment info
    @return: Processor function that adds environment data
    @rtype: Processor
    """
    def processor(logger: Any, method_name: str, event_dict: EventDict) -> EventDict:
        event_dict["environment"] = settings.environment
        return event_dict
    
    return processor


def filter_sensitive_data(logger: Any, method_name: str, event_dict: EventDict) -> EventDict:
    """
    Filter sensitive data from log entries for security.
    
    @param logger: The logger instance (unused but required by structlog)
    @param method_name: The logging method name (unused but required by structlog)
    @param event_dict: The event dictionary to filter
    @return: Filtered event dictionary with sensitive data removed
    @rtype: EventDict
    """
    # List of keys that should be filtered
    sensitive_keys = {
        "api_key", "password", "token", "secret", "credentials",
        "authorization", "auth", "key", "pinecone_api_key", 
        "openrouter_api_key"
    }
    
    def filter_dict(d: Dict[str, Any]) -> Dict[str, Any]:
        """Recursively filter sensitive keys from nested dictionaries."""
        if not isinstance(d, dict):
            return d
        
        filtered = {}
        for key, value in d.items():
            if any(sensitive_key in key.lower() for sensitive_key in sensitive_keys):
                filtered[key] = "***REDACTED***"
            elif isinstance(value, dict):
                filtered[key] = filter_dict(value)
            elif isinstance(value, list):
                filtered[key] = [
                    filter_dict(item) if isinstance(item, dict) else item
                    for item in value
                ]
            else:
                filtered[key] = value
        return filtered
    
    return filter_dict(event_dict)


def setup_logging(settings: Settings) -> None:
    """
    Configure structured logging based on application settings.
    
    This function sets up structlog with appropriate processors, formatters,
    and output configuration based on the environment and settings.
    
    @param settings: Application settings containing logging configuration
    """
    # Configure standard library logging
    logging.basicConfig(
        format="%(message)s",
        stream=sys.stdout,
        level=getattr(logging, settings.log_level),
    )
    
    # Configure processors based on environment
    processors = [
        add_correlation_id,
        add_service_metadata,
        add_environment_info(settings),
        filter_sensitive_data,
        structlog.stdlib.add_log_level,
        structlog.stdlib.add_logger_name,
        structlog.processors.TimeStamper(fmt="ISO"),
        structlog.processors.StackInfoRenderer(),
    ]
    
    if settings.is_development():
        # Pretty formatting for development
        processors.extend([
            structlog.dev.ConsoleRenderer(colors=True),
        ])
    else:
        # JSON formatting for production
        processors.extend([
            structlog.processors.format_exc_info,
            structlog.processors.JSONRenderer(),
        ])
    
    # Configure structlog
    structlog.configure(
        processors=processors,
        wrapper_class=structlog.stdlib.BoundLogger,
        logger_factory=structlog.stdlib.LoggerFactory(),
        context_class=dict,
        cache_logger_on_first_use=True,
    )
    
    # Set up correlation ID for this session
    if not correlation_id.get():
        correlation_id.set(str(uuid.uuid4()))


def get_logger(name: str) -> structlog.BoundLogger:
    """
    Get a structured logger instance with the specified name.
    
    @param name: Logger name (typically __name__ of the module)
    @return: Configured structured logger instance
    @rtype: structlog.BoundLogger
    """
    return structlog.get_logger(name)


def set_correlation_id(cid: str) -> None:
    """
    Set the correlation ID for the current context.
    
    @param cid: Correlation ID to set
    """
    correlation_id.set(cid)


def get_correlation_id() -> Optional[str]:
    """
    Get the current correlation ID.
    
    @return: Current correlation ID or None if not set
    @rtype: Optional[str]
    """
    return correlation_id.get()


def new_correlation_id() -> str:
    """
    Generate and set a new correlation ID for the current context.
    
    @return: The newly generated correlation ID
    @rtype: str
    """
    cid = str(uuid.uuid4())
    set_correlation_id(cid)
    return cid


class LoggingContext:
    """
    Context manager for logging with specific correlation ID and metadata.
    
    Usage:
        with LoggingContext(correlation_id="req-123", user_id="user-456"):
            logger.info("Processing request")
    """
    
    def __init__(self, correlation_id: Optional[str] = None, **metadata):
        """
        Initialize logging context with optional correlation ID and metadata.
        
        @param correlation_id: Optional correlation ID to use
        @param metadata: Additional metadata to include in logs
        """
        self.correlation_id = correlation_id or str(uuid.uuid4())
        self.metadata = metadata
        self.previous_correlation_id = None
        
    def __enter__(self):
        """Enter the logging context."""
        self.previous_correlation_id = get_correlation_id()
        set_correlation_id(self.correlation_id)
        
        # Bind metadata to the logger context
        if self.metadata:
            structlog.contextvars.bind_contextvars(**self.metadata)
        
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """Exit the logging context."""
        # Restore previous correlation ID
        if self.previous_correlation_id:
            set_correlation_id(self.previous_correlation_id)
        else:
            correlation_id.set(None)
        
        # Clear bound metadata
        if self.metadata:
            structlog.contextvars.clear_contextvars()


def log_performance(operation: str):
    """
    Decorator to log performance metrics for functions.
    
    @param operation: Name of the operation being measured
    @return: Decorator function
    """
    def decorator(func):
        def wrapper(*args, **kwargs):
            import time
            
            logger = get_logger(func.__module__)
            start_time = time.time()
            
            logger.debug(
                "Operation started",
                operation=operation,
                function=func.__name__
            )
            
            try:
                result = func(*args, **kwargs)
                duration_ms = (time.time() - start_time) * 1000
                
                logger.info(
                    "Operation completed",
                    operation=operation,
                    function=func.__name__,
                    duration_ms=round(duration_ms, 2),
                    success=True
                )
                
                return result
            
            except Exception as e:
                duration_ms = (time.time() - start_time) * 1000
                
                logger.error(
                    "Operation failed",
                    operation=operation,
                    function=func.__name__,
                    duration_ms=round(duration_ms, 2),
                    success=False,
                    error=str(e),
                    error_type=type(e).__name__
                )
                
                raise
        
        return wrapper
    return decorator
