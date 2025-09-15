"""
Rich Logger Configuration - Centralized Rich Logging System

Purpose:
    Provides centralized rich logging configuration with beautiful console output,
    structured JSON logging, and comprehensive observability features.

Critical Components:
    - RichLoggerConfig: Centralized configuration for all logging
    - get_rich_logger: Factory function for creating loggers
    - LoggerSetup: One-time setup for the entire application
    - CorrelationIDFilter: Automatic correlation ID injection

Navigation Guide:
    1. LoggerSetup.configure() - Call once at app startup
    2. get_rich_logger() - Use throughout codebase for logger instances
    3. RichLoggerConfig - Modify for different environments
    4. Performance tracking and cost logging built-in

Design Decisions:
    - Rich console for development (beautiful output)
    - JSON file logging for production (structured data)
    - Automatic correlation ID propagation
    - Performance metrics and cost tracking integrated
    - Emoji indicators for quick visual parsing

Dependencies:
    - rich: Beautiful console logging with colors and formatting
    - contextvars: Correlation ID context management
    - logging: Standard Python logging as base

Example Usage:
    # At application startup
    LoggerSetup.configure(environment="development", log_level="INFO")
    
    # In any module
    from de_onderbuik_v4.core.observability.rich_logger import get_rich_logger
    logger = get_rich_logger(__name__)
    
    logger.info("Processing request", extra={"user_id": "123", "cost_usd": 0.001})
    logger.error("Failed to process", exc_info=True)

Performance Notes:
    - Rich console: 1-5ms overhead per log
    - JSON file: <1ms overhead per log
    - Correlation ID lookup: <0.1ms
    - Cost tracking: <0.1ms per log
"""

import json
import logging
import os
import sys
import time
import traceback
from contextvars import ContextVar
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional, Union

from rich.console import Console
from rich.logging import RichHandler
from rich.traceback import install as install_rich_traceback

# Context variables for request tracking
correlation_context: ContextVar[str] = ContextVar('correlation_id', default='')
session_context: ContextVar[str] = ContextVar('session_id', default='')
user_context: ContextVar[str] = ContextVar('user_id', default='')
cost_context: ContextVar[float] = ContextVar('cost_usd', default=0.0)

# Global console for rich output
console = Console(force_terminal=True, width=120)

class RichLoggerConfig:
    """Centralized logging configuration for the entire application."""
    
    def __init__(self):
        """Initialize with environment-based defaults."""
        self.environment = os.getenv("ENVIRONMENT", "development")
        self.log_level = os.getenv("LOG_LEVEL", "INFO").upper()
        self.enable_rich_console = os.getenv("ENABLE_RICH_CONSOLE", "true").lower() == "true"
        self.enable_json_file = os.getenv("ENABLE_JSON_LOGGING", "true").lower() == "true"
        self.log_file_path = os.getenv("LOG_FILE_PATH", "./logs/de_onderbuik_v4.log")
        self.max_log_file_mb = int(os.getenv("MAX_LOG_FILE_MB", "100"))
        self.log_retention_days = int(os.getenv("LOG_RETENTION_DAYS", "30"))
        
        # Rich console configuration
        self.rich_console_width = int(os.getenv("RICH_CONSOLE_WIDTH", "120"))
        self.rich_show_time = os.getenv("RICH_SHOW_TIME", "true").lower() == "true"
        self.rich_show_path = os.getenv("RICH_SHOW_PATH", "false").lower() == "true"
        self.rich_markup = os.getenv("RICH_MARKUP", "true").lower() == "true"
        
        # Performance and cost tracking
        self.track_performance = os.getenv("TRACK_PERFORMANCE", "true").lower() == "true"
        self.track_costs = os.getenv("TRACK_COSTS", "true").lower() == "true"
        self.log_slow_operations_ms = int(os.getenv("LOG_SLOW_OPERATIONS_MS", "1000"))
        self.log_expensive_operations_usd = float(os.getenv("LOG_EXPENSIVE_OPERATIONS_USD", "0.01"))
        
        # Component-specific log levels
        self.component_levels = {
            "de_onderbuik_v4.api": self.log_level,
            "de_onderbuik_v4.core": self.log_level,
            "de_onderbuik_v4.workers": self.log_level,
            "de_onderbuik_v4.interfaces": self.log_level,
            # External libraries
            "chromadb": "WARNING",
            "aiohttp": "WARNING",
            "uvicorn": "INFO",
            "fastapi": "INFO"
        }

class CorrelationIDFilter(logging.Filter):
    """Automatically inject correlation ID and context into log records."""
    
    def filter(self, record):
        """Add context variables to log record."""
        record.correlation_id = correlation_context.get('')
        record.session_id = session_context.get('')
        record.user_id = user_context.get('')
        record.cost_usd = cost_context.get(0.0)
        record.timestamp_iso = datetime.now().isoformat()
        return True

class JSONFormatter(logging.Formatter):
    """JSON formatter for structured logging to files."""
    
    def format(self, record):
        """Format log record as JSON."""
        log_entry = {
            "timestamp": datetime.fromtimestamp(record.created).isoformat(),
            "level": record.levelname,
            "component": record.name,
            "function": getattr(record, 'funcName', ''),
            "message": record.getMessage(),
            "correlation_id": getattr(record, 'correlation_id', ''),
            "session_id": getattr(record, 'session_id', ''),
            "user_id": getattr(record, 'user_id', ''),
            "cost_usd": getattr(record, 'cost_usd', 0.0),
            "filename": record.filename,
            "line_number": record.lineno
        }
        
        # Add exception info if present
        if record.exc_info:
            log_entry["exception"] = {
                "type": record.exc_info[0].__name__ if record.exc_info[0] else None,
                "message": str(record.exc_info[1]) if record.exc_info[1] else None,
                "traceback": traceback.format_exception(*record.exc_info)
            }
        
        # Add extra fields from logger calls
        if hasattr(record, 'extra_data'):
            log_entry.update(record.extra_data)
            
        return json.dumps(log_entry, default=str)

class RichContextHandler(RichHandler):
    """Rich handler with context injection and emoji indicators."""
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        
    def emit(self, record):
        """Emit log record with rich formatting and emoji indicators."""
        # Add emoji indicators based on log level and content
        message = record.getMessage()
        
        # Add emoji prefixes for visual parsing
        emoji_map = {
            "DEBUG": "🔍",
            "INFO": "ℹ️",
            "WARNING": "⚠️",
            "ERROR": "❌",
            "CRITICAL": "🚨"
        }
        
        # Special emoji for specific operations
        if "api" in message.lower() or "request" in message.lower():
            emoji_map["INFO"] = "🌐"
        elif "database" in message.lower() or "chromadb" in message.lower():
            emoji_map["INFO"] = "🗄️"
        elif "queue" in message.lower() or "job" in message.lower():
            emoji_map["INFO"] = "📋"
        elif "worker" in message.lower() or "processing" in message.lower():
            emoji_map["INFO"] = "⚙️"
        elif "enrichment" in message.lower() or "api call" in message.lower():
            emoji_map["INFO"] = "🔍"
        elif "extraction" in message.lower() or "poster" in message.lower():
            emoji_map["INFO"] = "📄"
        elif "cost" in message.lower() or "budget" in message.lower():
            emoji_map["INFO"] = "💰"
        elif "cache" in message.lower():
            emoji_map["INFO"] = "⚡"
        elif "health" in message.lower() or "status" in message.lower():
            emoji_map["INFO"] = "🏥"
        
        # Prepend emoji to message
        emoji = emoji_map.get(record.levelname, "")
        if emoji:
            record.msg = f"{emoji} {record.msg}"
            
        super().emit(record)

class PerformanceTracker:
    """Tracks performance metrics in logs."""
    
    @staticmethod
    def log_operation_time(logger, operation: str, duration_ms: float, threshold_ms: float = 1000):
        """Log operation time with appropriate level based on duration."""
        extra = {"operation": operation, "duration_ms": duration_ms}
        
        if duration_ms > threshold_ms:
            logger.warning(f"Slow operation: {operation} took {duration_ms:.1f}ms", extra=extra)
        elif duration_ms > threshold_ms / 2:
            logger.info(f"Operation completed: {operation} took {duration_ms:.1f}ms", extra=extra)
        else:
            logger.debug(f"Fast operation: {operation} took {duration_ms:.1f}ms", extra=extra)
    
    @staticmethod
    def log_cost(logger, operation: str, cost_usd: float, threshold_usd: float = 0.01):
        """Log operation cost with appropriate level based on amount."""
        extra = {"operation": operation, "cost_usd": cost_usd}
        
        if cost_usd > threshold_usd:
            logger.warning(f"Expensive operation: {operation} cost ${cost_usd:.4f}", extra=extra)
        elif cost_usd > 0:
            logger.info(f"Operation cost: {operation} cost ${cost_usd:.4f}", extra=extra)
        else:
            logger.debug(f"Free operation: {operation}", extra=extra)

class ComprehensiveLogger:
    """Comprehensive logging utilities for detailed request/response tracking."""
    
    @staticmethod
    def log_api_request(logger, method: str, url: str, headers: Dict[str, Any] = None,
                       payload: Any = None, correlation_id: str = None):
        """Log outgoing API request with full details."""
        # Sanitize sensitive headers
        safe_headers = {}
        if headers:
            for key, value in headers.items():
                if any(sensitive in key.lower() for sensitive in ['authorization', 'api-key', 'token']):
                    safe_headers[key] = f"***{value[-4:] if len(str(value)) > 4 else '***'}"
                else:
                    safe_headers[key] = value
        
        # Truncate large payloads for readability
        payload_info = "None"
        if payload:
            if isinstance(payload, (dict, list)):
                payload_str = json.dumps(payload, default=str)
                if len(payload_str) > 1000:
                    payload_info = f"{payload_str[:1000]}... (truncated, full size: {len(payload_str)} chars)"
                else:
                    payload_info = payload_str
            else:
                payload_str = str(payload)
                if len(payload_str) > 1000:
                    payload_info = f"{payload_str[:1000]}... (truncated, full size: {len(payload_str)} chars)"
                else:
                    payload_info = payload_str
        
        logger.info(
            f"📤 API Request: {method} {url}",
            extra={
                "api_direction": "outgoing",
                "method": method,
                "url": url,
                "headers": safe_headers,
                "payload": payload_info,
                "payload_size": len(str(payload)) if payload else 0,
                "correlation_id": correlation_id or get_correlation_id()
            }
        )
    
    @staticmethod
    def log_api_response(logger, method: str, url: str, status_code: int, 
                        response_data: Any = None, duration_ms: float = 0,
                        cost_usd: float = 0.0, correlation_id: str = None):
        """Log API response with full details."""
        # Truncate large responses for readability
        response_info = "None"
        if response_data:
            if isinstance(response_data, (dict, list)):
                response_str = json.dumps(response_data, default=str)
                if len(response_str) > 2000:
                    response_info = f"{response_str[:2000]}... (truncated, full size: {len(response_str)} chars)"
                else:
                    response_info = response_str
            else:
                response_str = str(response_data)
                if len(response_str) > 2000:
                    response_info = f"{response_str[:2000]}... (truncated, full size: {len(response_str)} chars)"
                else:
                    response_info = response_str
        
        success = 200 <= status_code < 300
        level = "info" if success else "error"
        
        getattr(logger, level)(
            f"📥 API Response: {method} {url} -> {status_code}",
            extra={
                "api_direction": "incoming",
                "method": method,
                "url": url,
                "status_code": status_code,
                "success": success,
                "response_data": response_info,
                "response_size": len(str(response_data)) if response_data else 0,
                "duration_ms": duration_ms,
                "cost_usd": cost_usd,
                "correlation_id": correlation_id or get_correlation_id()
            }
        )
    
    @staticmethod
    def log_enrichment_process(logger, entity_name: str, entity_type: str,
                              before_data: Dict[str, Any], after_data: Dict[str, Any],
                              source: str, confidence: float, cost_usd: float = 0.0):
        """Log enrichment process with before/after data."""
        # Show what was added/changed
        added_fields = []
        changed_fields = []
        
        for key, value in after_data.items():
            if key not in before_data:
                added_fields.append(f"{key}: {value}")
            elif before_data[key] != value:
                changed_fields.append(f"{key}: {before_data[key]} -> {value}")
        
        logger.info(
            f"🔍 Entity enriched: {entity_name} ({entity_type})",
            extra={
                "entity_name": entity_name,
                "entity_type": entity_type,
                "source": source,
                "confidence": confidence,
                "cost_usd": cost_usd,
                "before_data": before_data,
                "after_data": after_data,
                "added_fields": added_fields,
                "changed_fields": changed_fields,
                "fields_added_count": len(added_fields),
                "fields_changed_count": len(changed_fields)
            }
        )
    
    @staticmethod
    def log_database_query(logger, operation: str, collection: str, query: Dict[str, Any] = None,
                          results: Any = None, duration_ms: float = 0, count: int = 0):
        """Log database operations with query and result details."""
        # Sanitize query for logging
        safe_query = query.copy() if query else {}
        
        # Truncate large result sets
        results_info = "None"
        if results:
            if isinstance(results, (dict, list)):
                results_str = json.dumps(results, default=str)
                if len(results_str) > 1500:
                    results_info = f"{results_str[:1500]}... (truncated, full size: {len(results_str)} chars)"
                else:
                    results_info = results_str
            else:
                results_str = str(results)
                if len(results_str) > 1500:
                    results_info = f"{results_str[:1500]}... (truncated, full size: {len(results_str)} chars)"
                else:
                    results_info = results_str
        
        logger.info(
            f"🗄️ Database {operation}: {collection}",
            extra={
                "operation": operation,
                "collection": collection,
                "query": safe_query,
                "results": results_info,
                "result_count": count,
                "duration_ms": duration_ms,
                "query_size": len(str(query)) if query else 0,
                "result_size": len(str(results)) if results else 0
            }
        )
    
    @staticmethod
    def log_job_processing(logger, job_id: str, job_type: str, payload: Dict[str, Any],
                          result: Dict[str, Any] = None, duration_ms: float = 0,
                          success: bool = True, error: str = None):
        """Log job processing with full payload and result details."""
        # Sanitize payload (remove large binary data)
        safe_payload = payload.copy() if payload else {}
        if 'content' in safe_payload and isinstance(safe_payload['content'], str):
            content = safe_payload['content']
            if len(content) > 500:
                safe_payload['content'] = f"{content[:500]}... (truncated, full size: {len(content)} chars)"
        
        # Truncate large results
        result_info = "None"
        if result:
            result_str = json.dumps(result, default=str)
            if len(result_str) > 2000:
                result_info = f"{result_str[:2000]}... (truncated, full size: {len(result_str)} chars)"
            else:
                result_info = result_str
        
        level = "info" if success else "error"
        emoji = "✅" if success else "❌"
        
        getattr(logger, level)(
            f"{emoji} Job {job_type}: {job_id}",
            extra={
                "job_id": job_id,
                "job_type": job_type,
                "payload": safe_payload,
                "result": result_info,
                "duration_ms": duration_ms,
                "success": success,
                "error": error,
                "payload_size": len(str(payload)) if payload else 0,
                "result_size": len(str(result)) if result else 0
            }
        )
    
    @staticmethod
    def log_extraction_process(logger, content_type: str, content_preview: str,
                              extracted_data: Dict[str, Any], confidence: float,
                              model_used: str = None, cost_usd: float = 0.0):
        """Log extraction process with input content and extracted data."""
        logger.info(
            f"📄 Content extracted: {content_type}",
            extra={
                "content_type": content_type,
                "content_preview": content_preview,
                "extracted_data": extracted_data,
                "confidence": confidence,
                "model_used": model_used,
                "cost_usd": cost_usd,
                "fields_extracted": list(extracted_data.keys()) if extracted_data else [],
                "extraction_quality": "high" if confidence > 0.8 else "medium" if confidence > 0.5 else "low"
            }
        )
    
    @staticmethod
    def log_cache_operation(logger, operation: str, key: str, hit: bool = None,
                           data: Any = None, ttl_seconds: int = None):
        """Log cache operations with data details."""
        # Truncate large cached data
        data_info = "None"
        if data:
            data_str = json.dumps(data, default=str) if not isinstance(data, str) else data
            if len(data_str) > 800:
                data_info = f"{data_str[:800]}... (truncated, full size: {len(data_str)} chars)"
            else:
                data_info = data_str
        
        emoji = "⚡" if hit else "💾" if operation == "set" else "🔍"
        
        logger.debug(
            f"{emoji} Cache {operation}: {key}",
            extra={
                "cache_operation": operation,
                "cache_key": key,
                "cache_hit": hit,
                "data": data_info,
                "ttl_seconds": ttl_seconds,
                "data_size": len(str(data)) if data else 0
            }
        )
    
    @staticmethod
    def log_user_interaction(logger, interaction_type: str, user_input: str,
                            system_response: str, user_id: str = None,
                            session_id: str = None, intent: str = None):
        """Log user interactions with full conversation context."""
        logger.info(
            f"👤 User interaction: {interaction_type}",
            extra={
                "interaction_type": interaction_type,
                "user_input": user_input,
                "system_response": system_response,
                "user_id": user_id,
                "session_id": session_id,
                "detected_intent": intent,
                "input_length": len(user_input),
                "response_length": len(system_response)
            }
        )

class LoggerSetup:
    """One-time setup for the entire application logging system."""
    
    _configured = False
    _config: Optional[RichLoggerConfig] = None
    
    @classmethod
    def configure(cls, 
                  environment: str = None, 
                  log_level: str = None,
                  enable_rich: bool = None,
                  log_file: str = None) -> RichLoggerConfig:
        """
        Configure logging for the entire application.
        
        This should be called ONCE at application startup.
        
        @param environment: Override environment (development/production)
        @param log_level: Override log level (DEBUG/INFO/WARNING/ERROR)
        @param enable_rich: Override rich console enable/disable
        @param log_file: Override log file path
        @return: Configuration used
        """
        if cls._configured:
            return cls._config
            
        # Create configuration
        config = RichLoggerConfig()
        
        # Apply overrides
        if environment:
            config.environment = environment
        if log_level:
            config.log_level = log_level.upper()
        if enable_rich is not None:
            config.enable_rich_console = enable_rich
        if log_file:
            config.log_file_path = log_file
            
        cls._config = config
        
        # Install rich traceback for better error display
        if config.enable_rich_console:
            install_rich_traceback(
                console=console,
                show_locals=config.environment == "development",
                suppress=["uvicorn", "fastapi", "starlette"]
            )
        
        # Create log directory if needed
        if config.enable_json_file:
            log_dir = Path(config.log_file_path).parent
            log_dir.mkdir(parents=True, exist_ok=True)
        
        # Configure root logger
        root_logger = logging.getLogger()
        root_logger.setLevel(getattr(logging, config.log_level))
        
        # Clear existing handlers
        for handler in root_logger.handlers[:]:
            root_logger.removeHandler(handler)
        
        # Add correlation ID filter to all handlers
        correlation_filter = CorrelationIDFilter()
        
        # Rich console handler for development
        if config.enable_rich_console:
            rich_handler = RichContextHandler(
                console=console,
                show_time=config.rich_show_time,
                show_path=config.rich_show_path,
                markup=config.rich_markup,
                rich_tracebacks=True,
                tracebacks_show_locals=config.environment == "development"
            )
            rich_handler.addFilter(correlation_filter)
            rich_handler.setLevel(getattr(logging, config.log_level))
            root_logger.addHandler(rich_handler)
        
        # JSON file handler for production/analysis
        if config.enable_json_file:
            from logging.handlers import RotatingFileHandler
            file_handler = RotatingFileHandler(
                config.log_file_path,
                maxBytes=config.max_log_file_mb * 1024 * 1024,
                backupCount=config.log_retention_days
            )
            file_handler.setFormatter(JSONFormatter())
            file_handler.addFilter(correlation_filter)
            file_handler.setLevel(logging.DEBUG)  # Capture everything to file
            root_logger.addHandler(file_handler)
        
        # Set component-specific levels
        for component, level in config.component_levels.items():
            component_logger = logging.getLogger(component)
            component_logger.setLevel(getattr(logging, level))
        
        cls._configured = True
        
        # Log the configuration
        setup_logger = logging.getLogger("de_onderbuik_v4.logging_setup")
        setup_logger.info(
            "🚀 Rich logging system configured",
            extra={
                "environment": config.environment,
                "log_level": config.log_level,
                "rich_console": config.enable_rich_console,
                "json_file": config.enable_json_file,
                "log_file": config.log_file_path if config.enable_json_file else None,
                "track_performance": config.track_performance,
                "track_costs": config.track_costs
            }
        )
        
        return config
    
    @classmethod
    def get_config(cls) -> Optional[RichLoggerConfig]:
        """Get current logging configuration."""
        return cls._config
    
    @classmethod
    def is_configured(cls) -> bool:
        """Check if logging has been configured."""
        return cls._configured

def get_rich_logger(name: str) -> logging.Logger:
    """
    Get a rich logger instance for a component.
    
    This is the main function used throughout the codebase.
    
    @param name: Logger name (usually __name__)
    @return: Configured logger instance
    """
    # Ensure logging is configured
    if not LoggerSetup.is_configured():
        LoggerSetup.configure()
    
    logger = logging.getLogger(name)
    
    # Add helper methods to logger for convenience
    if not hasattr(logger, 'log_performance'):
        def log_performance(operation: str, duration_ms: float, extra: Dict[str, Any] = None):
            """Log performance metrics."""
            config = LoggerSetup.get_config()
            if config and config.track_performance:
                log_extra = {"operation": operation, "duration_ms": duration_ms}
                if extra:
                    log_extra.update(extra)
                PerformanceTracker.log_operation_time(
                    logger, operation, duration_ms, config.log_slow_operations_ms
                )
        
        def log_cost(operation: str, cost_usd: float, extra: Dict[str, Any] = None):
            """Log cost metrics."""
            config = LoggerSetup.get_config()
            if config and config.track_costs:
                log_extra = {"operation": operation, "cost_usd": cost_usd}
                if extra:
                    log_extra.update(extra)
                PerformanceTracker.log_cost(
                    logger, operation, cost_usd, config.log_expensive_operations_usd
                )
        
        def log_api_call(service: str, endpoint: str, status_code: int, 
                        duration_ms: float, cost_usd: float = 0.0, 
                        request_data: Any = None, response_data: Any = None):
            """Log API call with all relevant metrics and full request/response data."""
            ComprehensiveLogger.log_api_response(
                logger, "POST", endpoint, status_code, response_data, 
                duration_ms, cost_usd
            )
            
            logger.info(
                f"API call to {service}",
                extra={
                    "service": service,
                    "endpoint": endpoint,
                    "status_code": status_code,
                    "duration_ms": duration_ms,
                    "cost_usd": cost_usd,
                    "success": 200 <= status_code < 300,
                    "request_data": request_data,
                    "response_data": response_data
                }
            )
        
        def log_database_operation(operation: str, collection: str, 
                                 duration_ms: float, count: int = 1,
                                 query: Dict[str, Any] = None, results: Any = None):
            """Log database operations with query and result details."""
            ComprehensiveLogger.log_database_query(
                logger, operation, collection, query, results, duration_ms, count
            )
        
        def log_queue_operation(operation: str, job_type: str, job_id: str = None, 
                              duration_ms: float = 0, payload: Dict[str, Any] = None,
                              result: Dict[str, Any] = None):
            """Log queue operations with full payload and result details."""
            if payload or result:
                ComprehensiveLogger.log_job_processing(
                    logger, job_id or "unknown", job_type, payload or {}, 
                    result, duration_ms, True
                )
            else:
                extra = {
                    "operation": operation,
                    "job_type": job_type,
                    "duration_ms": duration_ms
                }
                if job_id:
                    extra["job_id"] = job_id
                    
                logger.info(f"Queue {operation}", extra=extra)
        
        def log_worker_activity(worker_id: str, activity: str, job_id: str = None,
                              duration_ms: float = 0, success: bool = True,
                              job_payload: Dict[str, Any] = None, job_result: Dict[str, Any] = None):
            """Log worker activity with job details."""
            if job_payload or job_result:
                ComprehensiveLogger.log_job_processing(
                    logger, job_id or "unknown", activity, job_payload or {},
                    job_result, duration_ms, success
                )
            else:
                extra = {
                    "worker_id": worker_id,
                    "activity": activity,
                    "duration_ms": duration_ms,
                    "success": success
                }
                if job_id:
                    extra["job_id"] = job_id
                    
                level = "info" if success else "error"
                getattr(logger, level)(f"Worker {activity}", extra=extra)
        
        def log_enrichment(entity_name: str, entity_type: str, before_data: Dict[str, Any],
                          after_data: Dict[str, Any], source: str, confidence: float,
                          cost_usd: float = 0.0):
            """Log enrichment process with before/after data."""
            ComprehensiveLogger.log_enrichment_process(
                logger, entity_name, entity_type, before_data, after_data,
                source, confidence, cost_usd
            )
        
        def log_extraction(content_type: str, content_preview: str, extracted_data: Dict[str, Any],
                          confidence: float, model_used: str = None, cost_usd: float = 0.0):
            """Log extraction process with input and output data."""
            ComprehensiveLogger.log_extraction_process(
                logger, content_type, content_preview, extracted_data,
                confidence, model_used, cost_usd
            )
        
        def log_cache(operation: str, key: str, hit: bool = None, data: Any = None,
                     ttl_seconds: int = None):
            """Log cache operations with data details."""
            ComprehensiveLogger.log_cache_operation(
                logger, operation, key, hit, data, ttl_seconds
            )
        
        def log_user_interaction(interaction_type: str, user_input: str, system_response: str,
                               user_id: str = None, session_id: str = None, intent: str = None):
            """Log user interactions with full conversation context."""
            ComprehensiveLogger.log_user_interaction(
                logger, interaction_type, user_input, system_response,
                user_id, session_id, intent
            )
        
        # Attach helper methods to logger
        logger.log_performance = log_performance
        logger.log_cost = log_cost
        logger.log_api_call = log_api_call
        logger.log_database_operation = log_database_operation
        logger.log_queue_operation = log_queue_operation
        logger.log_worker_activity = log_worker_activity
        logger.log_enrichment = log_enrichment
        logger.log_extraction = log_extraction
        logger.log_cache = log_cache
        logger.log_user_interaction = log_user_interaction
    
    return logger

def set_correlation_id(correlation_id: str) -> None:
    """Set correlation ID for current context."""
    correlation_context.set(correlation_id)

def set_session_id(session_id: str) -> None:
    """Set session ID for current context."""
    session_context.set(session_id)

def set_user_id(user_id: str) -> None:
    """Set user ID for current context."""
    user_context.set(user_id)

def set_cost_context(cost_usd: float) -> None:
    """Set cost context for current operation."""
    cost_context.set(cost_usd)

def get_correlation_id() -> str:
    """Get current correlation ID."""
    return correlation_context.get('')

def get_session_id() -> str:
    """Get current session ID."""
    return session_context.get('')

def get_user_id() -> str:
    """Get current user ID."""
    return user_context.get('')

def get_cost_context() -> float:
    """Get current cost context."""
    return cost_context.get(0.0)

class LoggingContextManager:
    """Context manager for setting logging context."""
    
    def __init__(self, correlation_id: str = None, session_id: str = None, 
                 user_id: str = None, cost_usd: float = None):
        """Initialize context manager with values to set."""
        self.correlation_id = correlation_id
        self.session_id = session_id
        self.user_id = user_id
        self.cost_usd = cost_usd
        
        # Store previous values for restoration
        self.prev_correlation_id = None
        self.prev_session_id = None
        self.prev_user_id = None
        self.prev_cost_usd = None
    
    def __enter__(self):
        """Set context values."""
        if self.correlation_id:
            self.prev_correlation_id = get_correlation_id()
            set_correlation_id(self.correlation_id)
        if self.session_id:
            self.prev_session_id = get_session_id()
            set_session_id(self.session_id)
        if self.user_id:
            self.prev_user_id = get_user_id()
            set_user_id(self.user_id)
        if self.cost_usd is not None:
            self.prev_cost_usd = get_cost_context()
            set_cost_context(self.cost_usd)
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """Restore previous context values."""
        if self.prev_correlation_id is not None:
            set_correlation_id(self.prev_correlation_id)
        if self.prev_session_id is not None:
            set_session_id(self.prev_session_id)
        if self.prev_user_id is not None:
            set_user_id(self.prev_user_id)
        if self.prev_cost_usd is not None:
            set_cost_context(self.prev_cost_usd)

def with_logging_context(correlation_id: str = None, session_id: str = None,
                        user_id: str = None, cost_usd: float = None):
    """Decorator for setting logging context."""
    def decorator(func):
        async def async_wrapper(*args, **kwargs):
            with LoggingContextManager(correlation_id, session_id, user_id, cost_usd):
                return await func(*args, **kwargs)
        
        def sync_wrapper(*args, **kwargs):
            with LoggingContextManager(correlation_id, session_id, user_id, cost_usd):
                return func(*args, **kwargs)
        
        return async_wrapper if asyncio.iscoroutinefunction(func) else sync_wrapper
    return decorator

# Convenience functions for common logging patterns
def log_startup(component: str, version: str = "4.0.0", **kwargs):
    """Log component startup."""
    logger = get_rich_logger(f"de_onderbuik_v4.{component}")
    logger.info(
        f"🚀 {component.title()} starting up",
        extra={"component": component, "version": version, **kwargs}
    )

def log_shutdown(component: str, **kwargs):
    """Log component shutdown."""
    logger = get_rich_logger(f"de_onderbuik_v4.{component}")
    logger.info(
        f"👋 {component.title()} shutting down",
        extra={"component": component, **kwargs}
    )

def log_health_check(component: str, status: str, details: Dict[str, Any] = None):
    """Log health check results."""
    logger = get_rich_logger(f"de_onderbuik_v4.{component}")
    emoji = "✅" if status == "healthy" else "⚠️" if status == "degraded" else "❌"
    logger.info(
        f"{emoji} Health check: {status}",
        extra={"component": component, "health_status": status, "details": details or {}}
    )

def log_user_activity(activity: str, user_id: str = None, session_id: str = None, **kwargs):
    """Log user activity."""
    logger = get_rich_logger("de_onderbuik_v4.user_activity")
    with LoggingContextManager(user_id=user_id, session_id=session_id):
        logger.info(
            f"👤 User activity: {activity}",
            extra={"activity": activity, "user_id": user_id, "session_id": session_id, **kwargs}
        )

def log_system_event(event: str, level: str = "info", **kwargs):
    """Log system-wide events."""
    logger = get_rich_logger("de_onderbuik_v4.system")
    getattr(logger, level.lower())(
        f"🎯 System event: {event}",
        extra={"event": event, **kwargs}
    )

# Import asyncio for decorator
import asyncio
