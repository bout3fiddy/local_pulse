# core/observability/logging_contract.py

"""
File: Structured Logging Contract
Purpose: Define the logging interface that all components must implement
Critical Components: LogEntry dataclass, StructuredLogger interface
Navigation: Start with LogEntry schema, then Logger interface, then implementation
Design Decisions: 
  - JSON format for machine parsing
  - Correlation IDs for request tracing
  - Separate interface from implementation
Dependencies: None (pure interface)
Example Usage:
  logger = get_logger("component_name")
  logger.info("Processing query", correlation_id="abc-123", query_text="...")
"""

from typing import Protocol, Dict, Any, Optional
from dataclasses import dataclass
from enum import Enum

class LogLevel(Enum):
    """Log levels with consistent naming."""
    DEBUG = "DEBUG"
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"
    CRITICAL = "CRITICAL"

@dataclass
class LogEntry:
    """
    CONTRACT: Structured log entry schema.
    All log entries MUST conform to this structure.
    """
    timestamp: float
    level: str
    message: str
    correlation_id: str
    component: str
    function: str
    
    # Performance fields
    latency_ms: Optional[float] = None
    cost_usd: Optional[float] = None
    
    # Context fields
    metadata: Optional[Dict[str, Any]] = None

class LoggerInterface(Protocol):
    """
    CONTRACT: Logger interface that all loggers must implement.
    This defines what the system expects from any logger.
    """
    
    def debug(self, message: str, correlation_id: Optional[str] = None, **kwargs): ...
    def info(self, message: str, correlation_id: Optional[str] = None, **kwargs): ...
    def warning(self, message: str, correlation_id: Optional[str] = None, **kwargs): ...
    def error(self, message: str, error: Optional[Exception] = None, 
              correlation_id: Optional[str] = None, **kwargs): ...
