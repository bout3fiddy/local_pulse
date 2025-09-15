"""
Observability Package
Purpose: Comprehensive observability for v4 architecture with Rich logging
Components: Rich Logging, Metrics, Health Checks, Performance Tracking
"""

from .health_implementation import health_checker
from .metrics_implementation import metrics
from .rich_logger import (
    get_rich_logger,
    set_correlation_id,
    set_session_id,
    set_user_id,
    LoggerSetup,
    ComprehensiveLogger,
    log_startup,
    log_shutdown,
    log_health_check,
    log_user_activity,
    log_system_event
)
from .structured_logger import get_logger  # Keep for backward compatibility

__all__ = [
    # Rich logging (primary)
    'get_rich_logger',
    'set_correlation_id',
    'set_session_id', 
    'set_user_id',
    'LoggerSetup',
    'ComprehensiveLogger',
    'log_startup',
    'log_shutdown',
    'log_health_check',
    'log_user_activity',
    'log_system_event',
    
    # Legacy (backward compatibility)
    'get_logger',
    
    # Other observability
    'metrics',
    'health_checker'
]
