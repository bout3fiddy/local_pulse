"""
Enhanced centralized logging with colors, emojis, and aesthetic formatting.
Balances visual appeal with structured logging for both development and production.
"""

import logging
import json
import sys
from datetime import datetime
from typing import Dict, Any, Optional, Union, List
from pathlib import Path
from enum import Enum

try:
    from rich.console import Console
    from rich.logging import RichHandler
    from rich.text import Text
    from rich.panel import Panel
    from rich.table import Table
    from rich.syntax import Syntax
    from rich import box
    RICH_AVAILABLE = True
except ImportError:
    RICH_AVAILABLE = False

try:
    import colorama
    from colorama import Fore, Back, Style
    colorama.init(autoreset=True)
    COLORAMA_AVAILABLE = True
except ImportError:
    COLORAMA_AVAILABLE = False


class LogLevel(Enum):
    """Enhanced log levels with emojis and colors."""
    DEBUG = ("🔍", "cyan", "DEBUG")
    INFO = ("ℹ️", "blue", "INFO") 
    SUCCESS = ("✅", "green", "SUCCESS")
    WARNING = ("⚠️", "yellow", "WARNING")
    ERROR = ("❌", "red", "ERROR")
    CRITICAL = ("🚨", "magenta", "CRITICAL")
    
    def __init__(self, emoji: str, color: str, name: str):
        self.emoji = emoji
        self.color = color
        self.level_name = name


class EventType(Enum):
    """Event types with contextual emojis."""
    API_CALL = ("🌐", "External API interaction")
    LLM_INTERACTION = ("🤖", "Language model processing") 
    WORKFLOW_STEP = ("⚙️", "Workflow execution step")
    DATABASE_OP = ("💾", "Database operation")
    COST_TRACKING = ("💰", "Cost and billing")
    CACHE_HIT = ("⚡", "Cache operation")
    USER_ACTION = ("👤", "User-initiated action")
    SYSTEM_EVENT = ("🖥️", "System-level event")
    SECURITY = ("🔒", "Security-related event")
    PERFORMANCE = ("📊", "Performance metric")
    ERROR_RECOVERY = ("🔄", "Error recovery attempt")
    
    def __init__(self, emoji: str, description: str):
        self.emoji = emoji
        self.description = description


class AestheticFormatter(logging.Formatter):
    """Custom formatter for beautiful, structured logs."""
    
    def __init__(self, use_colors: bool = True, use_emojis: bool = True, 
                 environment: str = "development"):
        super().__init__()
        self.use_colors = use_colors and (RICH_AVAILABLE or COLORAMA_AVAILABLE)
        self.use_emojis = use_emojis
        self.environment = environment
        self.console = Console() if RICH_AVAILABLE else None
        
    def format(self, record: logging.LogRecord) -> str:
        """Format log record with colors and structure."""
        # Handle JSON messages (structured logs)
        if isinstance(record.msg, str) and record.msg.startswith('{'):
            try:
                log_data = json.loads(record.msg)
                return self._format_structured_log(log_data, record)
            except json.JSONDecodeError:
                pass
        
        # Handle regular messages
        return self._format_regular_log(record)
    
    def _format_structured_log(self, log_data: Dict[str, Any], record: logging.LogRecord) -> str:
        """Format structured JSON logs aesthetically."""
        timestamp = log_data.get('timestamp', datetime.utcnow().isoformat())
        event_type = log_data.get('event', 'unknown')
        level = record.levelname
        
        # Get emoji and color for event type
        event_emoji = self._get_event_emoji(event_type)
        level_info = self._get_level_info(level)
        
        if self.environment == "production":
            # Production: JSON with minimal visual enhancements
            enhanced_data = {
                **log_data,
                "level_emoji": level_info.emoji if self.use_emojis else "",
                "event_emoji": event_emoji if self.use_emojis else "",
                "formatted_timestamp": self._format_timestamp(timestamp)
            }
            return json.dumps(enhanced_data)
        
        else:
            # Development: Rich visual formatting
            return self._format_dev_structured_log(log_data, level_info, event_emoji)
    
    def _format_dev_structured_log(self, log_data: Dict[str, Any], 
                                  level_info: LogLevel, event_emoji: str) -> str:
        """Format structured log for development with rich visuals."""
        timestamp = log_data.get('timestamp', datetime.utcnow().isoformat())
        event_type = log_data.get('event', 'unknown')
        
        # Create header line
        header_parts = []
        
        if self.use_emojis:
            header_parts.append(f"{level_info.emoji} {event_emoji}")
        
        if self.use_colors and COLORAMA_AVAILABLE:
            color = getattr(Fore, level_info.color.upper(), Fore.WHITE)
            header_parts.append(f"{color}{level_info.level_name}{Style.RESET_ALL}")
        else:
            header_parts.append(level_info.level_name)
        
        header_parts.append(f"[{self._format_timestamp(timestamp)}]")
        header_parts.append(f"Event: {event_type}")
        
        header = " ".join(header_parts)
        
        # Format key information
        lines = [header]
        
        # Add key fields with visual hierarchy
        important_fields = ['service', 'operation', 'workflow', 'step', 'request_id']
        for field in important_fields:
            if field in log_data:
                value = log_data[field]
                if self.use_colors and COLORAMA_AVAILABLE:
                    lines.append(f"  {Fore.CYAN}{field.title()}{Style.RESET_ALL}: {value}")
                else:
                    lines.append(f"  {field.title()}: {value}")
        
        # Add cost information prominently
        if 'cost_usd' in log_data:
            cost = log_data['cost_usd']
            cost_emoji = "💰" if self.use_emojis else ""
            if self.use_colors and COLORAMA_AVAILABLE:
                cost_str = f"  {cost_emoji} {Fore.GREEN}Cost{Style.RESET_ALL}: ${cost:.6f}"
            else:
                cost_str = f"  {cost_emoji} Cost: ${cost:.6f}"
            lines.append(cost_str)
        
        # Add duration if available
        if 'duration_ms' in log_data:
            duration = log_data['duration_ms']
            duration_emoji = "⏱️" if self.use_emojis else ""
            if self.use_colors and COLORAMA_AVAILABLE:
                duration_str = f"  {duration_emoji} {Fore.YELLOW}Duration{Style.RESET_ALL}: {duration:.2f}ms"
            else:
                duration_str = f"  {duration_emoji} Duration: {duration:.2f}ms"
            lines.append(duration_str)
        
        # Add error information if present
        if log_data.get('event') == 'error':
            error_type = log_data.get('error_type', 'Unknown')
            error_message = log_data.get('error_message', 'No message')
            
            if self.use_colors and COLORAMA_AVAILABLE:
                lines.append(f"  {Fore.RED}Error Type{Style.RESET_ALL}: {error_type}")
                lines.append(f"  {Fore.RED}Message{Style.RESET_ALL}: {error_message}")
            else:
                lines.append(f"  Error Type: {error_type}")
                lines.append(f"  Message: {error_message}")
        
        # Add a subtle separator for readability
        if self.use_colors and COLORAMA_AVAILABLE:
            lines.append(f"  {Fore.BLACK}{Style.BRIGHT}{'─' * 50}{Style.RESET_ALL}")
        else:
            lines.append(f"  {'─' * 50}")
        
        return "\n".join(lines)
    
    def _format_regular_log(self, record: logging.LogRecord) -> str:
        """Format regular log messages."""
        level_info = self._get_level_info(record.levelname)
        timestamp = self._format_timestamp(datetime.utcnow().isoformat())
        
        # Create formatted message
        prefix_parts = []
        
        if self.use_emojis:
            prefix_parts.append(level_info.emoji)
        
        if self.use_colors and COLORAMA_AVAILABLE:
            color = getattr(Fore, level_info.color.upper(), Fore.WHITE)
            prefix_parts.append(f"{color}{level_info.level_name}{Style.RESET_ALL}")
        else:
            prefix_parts.append(level_info.level_name)
        
        prefix_parts.append(f"[{timestamp}]")
        prefix_parts.append(f"[{record.name}]")
        
        prefix = " ".join(prefix_parts)
        
        # Format the message
        message = record.getMessage()
        
        if self.environment == "development" and len(message) > 100:
            # Multi-line formatting for long messages in development
            lines = [prefix]
            lines.append(f"  {message}")
            return "\n".join(lines)
        else:
            return f"{prefix} {message}"
    
    def _get_level_info(self, level_name: str) -> LogLevel:
        """Get level information with emoji and color."""
        try:
            return LogLevel[level_name]
        except KeyError:
            return LogLevel.INFO
    
    def _get_event_emoji(self, event_type: str) -> str:
        """Get emoji for event type."""
        if not self.use_emojis:
            return ""
        
        event_mapping = {
            'api_call': EventType.API_CALL.emoji,
            'llm_interaction': EventType.LLM_INTERACTION.emoji,
            'workflow_step': EventType.WORKFLOW_STEP.emoji,
            'database_op': EventType.DATABASE_OP.emoji,
            'cost_tracking': EventType.COST_TRACKING.emoji,
            'cache_hit': EventType.CACHE_HIT.emoji,
            'user_action': EventType.USER_ACTION.emoji,
            'system_event': EventType.SYSTEM_EVENT.emoji,
            'security': EventType.SECURITY.emoji,
            'performance': EventType.PERFORMANCE.emoji,
            'error': EventType.ERROR_RECOVERY.emoji,
            'request_cost_summary': EventType.COST_TRACKING.emoji,
            'firestore_operation': EventType.DATABASE_OP.emoji,
        }
        
        return event_mapping.get(event_type, "📝")
    
    def _format_timestamp(self, timestamp_str: str) -> str:
        """Format timestamp for display."""
        try:
            dt = datetime.fromisoformat(timestamp_str.replace('Z', '+00:00'))
            return dt.strftime('%H:%M:%S')
        except ValueError:
            return timestamp_str[:8] if len(timestamp_str) > 8 else timestamp_str


class CentralizedLogger:
    """Centralized logging system with aesthetic formatting."""
    
    def __init__(self, name: str, level: str = "DEBUG", 
                 environment: str = "development", 
                 log_file: Optional[str] = None,
                 use_colors: bool = True, 
                 use_emojis: bool = True):
        
        self.name = name
        self.environment = environment
        self.logger = logging.getLogger(name)
        self.logger.setLevel(getattr(logging, level.upper()))
        
        # Clear existing handlers
        self.logger.handlers = []
        
        # Console handler with aesthetic formatting
        console_handler = logging.StreamHandler(sys.stdout)
        console_formatter = AestheticFormatter(
            use_colors=use_colors, 
            use_emojis=use_emojis,
            environment=environment
        )
        console_handler.setFormatter(console_formatter)
        self.logger.addHandler(console_handler)
        
        # File handler for production logs
        if log_file:
            file_handler = logging.FileHandler(log_file)
            file_formatter = AestheticFormatter(
                use_colors=False,  # No colors in files
                use_emojis=False,  # No emojis in files for parsing
                environment="production"
            )
            file_handler.setFormatter(file_formatter)
            self.logger.addHandler(file_handler)
        
        self.logger.propagate = False
    
    def log_structured(self, level: str, event_type: str, data: Dict[str, Any]):
        """Log structured data with consistent formatting."""
        log_entry = {
            "timestamp": datetime.utcnow().isoformat(),
            "event": event_type,
            "environment": self.environment,
            **data
        }
        
        log_method = getattr(self.logger, level.lower(), self.logger.info)
        log_method(json.dumps(log_entry))
    
    def log_api_call(self, service: str, operation: str, request: Dict[str, Any],
                     response: Dict[str, Any], duration_ms: float, cost_usd: float,
                     request_id: str = None):
        """Log API calls with enhanced formatting."""
        self.log_structured("info", "api_call", {
            "service": service,
            "operation": operation,
            "request": request,
            "response": response,
            "duration_ms": duration_ms,
            "cost_usd": cost_usd,
            "request_id": request_id
        })
    
    def log_llm_interaction(self, model: str, prompt: str, response: str,
                           input_tokens: int, output_tokens: int, cost_usd: float,
                           request_id: str = None):
        """Log LLM interactions with token and cost info."""
        self.log_structured("info", "llm_interaction", {
            "model": model,
            "prompt": prompt[:500] + "..." if len(prompt) > 500 else prompt,
            "response": response[:500] + "..." if len(response) > 500 else response,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "total_tokens": input_tokens + output_tokens,
            "cost_usd": cost_usd,
            "cost_per_token": cost_usd / (input_tokens + output_tokens) if (input_tokens + output_tokens) > 0 else 0,
            "request_id": request_id
        })
    
    def log_workflow_step(self, workflow: str, step: str, input_data: Dict[str, Any],
                         output_data: Dict[str, Any], duration_ms: float,
                         request_id: str = None):
        """Log workflow execution steps."""
        self.log_structured("info", "workflow_step", {
            "workflow": workflow,
            "step": step,
            "input": input_data,
            "output": output_data,
            "duration_ms": duration_ms,
            "request_id": request_id
        })
    
    def log_cost_summary(self, request_id: str, total_cost: float, 
                        service_breakdown: Dict[str, float], operation_count: int):
        """Log cost summary with visual emphasis."""
        self.log_structured("info", "request_cost_summary", {
            "request_id": request_id,
            "total_cost_usd": total_cost,
            "service_breakdown": service_breakdown,
            "operation_count": operation_count,
            "avg_cost_per_operation": total_cost / operation_count if operation_count > 0 else 0
        })
    
    def log_performance_metric(self, metric_name: str, value: float, 
                              unit: str, tags: Dict[str, str] = None):
        """Log performance metrics."""
        self.log_structured("info", "performance", {
            "metric_name": metric_name,
            "value": value,
            "unit": unit,
            "tags": tags or {}
        })
    
    def log_success(self, message: str, **kwargs):
        """Log success messages with green styling."""
        self.logger.log(25, message, **kwargs)  # Custom level between INFO and WARNING
    
    def log_error(self, error_type: str, error_message: str, 
                  context: Dict[str, Any], request_id: str = None):
        """Log errors with context."""
        self.log_structured("error", "error", {
            "error_type": error_type,
            "error_message": error_message,
            "context": context,
            "request_id": request_id
        })
    
    def log_security_event(self, event_type: str, details: Dict[str, Any]):
        """Log security-related events."""
        self.log_structured("warning", "security", {
            "security_event": event_type,
            "details": details
        })
    
    def log_cache_operation(self, operation: str, cache_type: str, 
                           hit: bool, key: str = None):
        """Log cache operations."""
        self.log_structured("debug", "cache_hit" if hit else "cache_miss", {
            "operation": operation,
            "cache_type": cache_type,
            "hit": hit,
            "key": key
        })
    
    def create_progress_panel(self, title: str, items: List[str], 
                             completed: List[bool] = None) -> str:
        """Create a visual progress panel (development only)."""
        if self.environment != "development" or not RICH_AVAILABLE:
            return f"{title}: {len([c for c in completed if c]) if completed else 0}/{len(items)} completed"
        
        console = Console()
        table = Table(show_header=False, box=box.SIMPLE)
        table.add_column("Status", width=3)
        table.add_column("Item")
        
        for i, item in enumerate(items):
            is_completed = completed[i] if completed and i < len(completed) else False
            status = "✅" if is_completed else "⏳"
            table.add_row(status, item)
        
        panel = Panel(table, title=title, border_style="blue")
        
        with console.capture() as capture:
            console.print(panel)
        
        return capture.get()


# Global logger registry
_loggers: Dict[str, CentralizedLogger] = {}


def get_logger(name: str, level: str = "DEBUG", 
               environment: str = "development",
               log_file: Optional[str] = None,
               use_colors: bool = True,
               use_emojis: bool = True) -> CentralizedLogger:
    """Get or create a centralized logger instance."""
    
    if name not in _loggers:
        _loggers[name] = CentralizedLogger(
            name=name,
            level=level,
            environment=environment,
            log_file=log_file,
            use_colors=use_colors,
            use_emojis=use_emojis
        )
    
    return _loggers[name]


def configure_global_logging(level: str = "DEBUG",
                           environment: str = "development",
                           log_dir: Optional[str] = None,
                           use_colors: bool = True,
                           use_emojis: bool = True):
    """Configure global logging settings."""
    
    # Set up log directory
    if log_dir:
        log_path = Path(log_dir)
        log_path.mkdir(parents=True, exist_ok=True)
        log_file = str(log_path / "de_onderbuik.log")
    else:
        log_file = None
    
    # Configure root logger
    root_logger = get_logger(
        "de_onderbuik",
        level=level,
        environment=environment,
        log_file=log_file,
        use_colors=use_colors,
        use_emojis=use_emojis
    )
    
    # Log configuration startup
    root_logger.log_structured("info", "system_event", {
        "message": "Centralized logging system initialized",
        "level": level,
        "environment": environment,
        "colors_enabled": use_colors,
        "emojis_enabled": use_emojis,
        "log_file": log_file,
        "rich_available": RICH_AVAILABLE,
        "colorama_available": COLORAMA_AVAILABLE
    })
    
    return root_logger


# Convenience functions for common logging patterns
def log_startup(service_name: str, version: str, environment: str):
    """Log service startup."""
    logger = get_logger("startup")
    logger.log_structured("info", "system_event", {
        "message": f"{service_name} starting up",
        "service": service_name,
        "version": version,
        "environment": environment,
        "startup_time": datetime.utcnow().isoformat()
    })


def log_request_start(request_id: str, endpoint: str, method: str = "POST"):
    """Log request start."""
    logger = get_logger("requests")
    logger.log_structured("info", "user_action", {
        "message": f"Request started: {method} {endpoint}",
        "request_id": request_id,
        "endpoint": endpoint,
        "method": method,
        "start_time": datetime.utcnow().isoformat()
    })


def log_request_end(request_id: str, status_code: int, duration_ms: float):
    """Log request completion."""
    logger = get_logger("requests")
    level = "info" if status_code < 400 else "error"
    logger.log_structured(level, "user_action", {
        "message": f"Request completed: {status_code}",
        "request_id": request_id,
        "status_code": status_code,
        "duration_ms": duration_ms,
        "end_time": datetime.utcnow().isoformat()
    })
