# core/observability/structured_logger.py

"""
File: Structured Logger Implementation
Purpose: Implement structured JSON logging with correlation ID support
Critical Components: StructuredLogger class, correlation context management
Navigation: Context vars first, then Logger implementation, then formatter
Design Decisions:
  - Use contextvars for correlation ID tracking
  - JSON output for log aggregation systems
  - Separate formatter for flexibility
Dependencies: logging_contract.py
Example Usage: See logging_contract.py
"""

import logging
import json
import time
import sys
import traceback
from contextvars import ContextVar
from typing import Optional

from core.observability.logging_contract import LogEntry, LogLevel, LoggerInterface

# Context variable for correlation ID tracking
correlation_context: ContextVar[str] = ContextVar('correlation_id', default='')

class StructuredLogger:
    """
    Structured logger implementation with correlation ID support.
    Replaces all print() statements and basic logging calls.
    """

    def __init__(self, component: str):
        self.component = component
        self.logger = logging.getLogger(component)
        self.logger.setLevel(logging.DEBUG)
        
        # Clear existing handlers
        for handler in self.logger.handlers[:]:
            self.logger.removeHandler(handler)
        
        # Add structured JSON handler
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(StructuredFormatter())
        self.logger.addHandler(handler)
        self.logger.propagate = False

    def debug(self, message: str, correlation_id: Optional[str] = None, **kwargs):
        self._log(LogLevel.DEBUG, message, correlation_id, **kwargs)

    def info(self, message: str, correlation_id: Optional[str] = None, **kwargs):
        self._log(LogLevel.INFO, message, correlation_id, **kwargs)

    def warning(self, message: str, correlation_id: Optional[str] = None, **kwargs):
        self._log(LogLevel.WARNING, message, correlation_id, **kwargs)

    def error(self, message: str, error: Optional[Exception] = None,
              correlation_id: Optional[str] = None, **kwargs):
        error_context = {}
        if error:
            error_context.update({
                'error_type': type(error).__name__,
                'error_message': str(error),
                'stack_trace': traceback.format_exc()
            })
        self._log(LogLevel.ERROR, message, correlation_id, **error_context, **kwargs)

    def _log(self, level: LogLevel, message: str, 
             correlation_id: Optional[str] = None, **kwargs):
        """Internal logging method with structured entry creation."""
        if not correlation_id:
            correlation_id = correlation_context.get('')
        
        frame = sys._getframe(2)
        function_name = frame.f_code.co_name
        
        entry = LogEntry(
            timestamp=time.time(),
            level=level.value,
            message=message,
            correlation_id=correlation_id,
            component=self.component,
            function=function_name,
            metadata=kwargs if kwargs else None
        )
        
        log_method = getattr(self.logger, level.value.lower())
        log_method(entry)

class StructuredFormatter(logging.Formatter):
    """Custom formatter that outputs structured JSON logs."""
    
    def format(self, record) -> str:
        if isinstance(record.msg, LogEntry):
            log_dict = {
                'timestamp': time.strftime('%Y-%m-%dT%H:%M:%S.%fZ', 
                                         time.gmtime(record.msg.timestamp)),
                'level': record.msg.level,
                'message': record.msg.message,
                'correlation_id': record.msg.correlation_id,
                'component': record.msg.component,
                'function': record.msg.function
            }
            
            if record.msg.latency_ms is not None:
                log_dict['latency_ms'] = record.msg.latency_ms
            if record.msg.cost_usd is not None:
                log_dict['cost_usd'] = record.msg.cost_usd
            if record.msg.metadata:
                log_dict.update(record.msg.metadata)
                
            return json.dumps(log_dict, default=str)
        else:
            return json.dumps({
                'timestamp': time.strftime('%Y-%m-%dT%H:%M:%S.%fZ', time.gmtime()),
                'level': record.levelname,
                'message': str(record.msg),
                'component': 'unknown'
            })

def set_correlation_id(correlation_id: str):
    """Set correlation ID in context for automatic inclusion in logs."""
    correlation_context.set(correlation_id)

def get_logger(component: str) -> StructuredLogger:
    """Get structured logger for component."""
    return StructuredLogger(component)
