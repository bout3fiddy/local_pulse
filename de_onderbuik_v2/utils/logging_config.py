"""
LLM-interpretable structured logging without emojis or decorations.
"""

import logging
import json
from datetime import datetime
from typing import Dict, Any, Optional
import sys


class StructuredLogger:
    """LLM-interpretable structured logging without emojis or decorations."""
    
    def __init__(self, name: str):
        self.logger = logging.getLogger(name)
        self.logger.setLevel(logging.DEBUG)
        
        # Remove all existing handlers
        self.logger.handlers = []
        
        # Create structured JSON formatter
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(JSONLogFormatter())
        self.logger.addHandler(handler)
    
    def log_api_call(self, service: str, operation: str, request: Dict[str, Any], 
                     response: Dict[str, Any], duration_ms: float, cost_usd: float):
        """Log API calls with full request/response and cost."""
        self.logger.info(json.dumps({
            "timestamp": datetime.utcnow().isoformat(),
            "event": "api_call",
            "service": service,
            "operation": operation,
            "request": request,
            "response": response,
            "duration_ms": duration_ms,
            "cost_usd": cost_usd
        }))
    
    def log_llm_interaction(self, model: str, prompt: str, response: str, 
                           input_tokens: int, output_tokens: int, cost_usd: float):
        """Log LLM interactions with full prompt and response."""
        self.logger.info(json.dumps({
            "timestamp": datetime.utcnow().isoformat(),
            "event": "llm_interaction",
            "model": model,
            "prompt": prompt,
            "response": response,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "cost_usd": cost_usd
        }))
    
    def log_workflow_step(self, workflow: str, step: str, input_data: Dict[str, Any],
                         output_data: Dict[str, Any], duration_ms: float):
        """Log workflow execution steps."""
        self.logger.info(json.dumps({
            "timestamp": datetime.utcnow().isoformat(),
            "event": "workflow_step",
            "workflow": workflow,
            "step": step,
            "input": input_data,
            "output": output_data,
            "duration_ms": duration_ms
        }))
    
    def log_error(self, error_type: str, error_message: str, context: Dict[str, Any]):
        """Log errors with context."""
        self.logger.error(json.dumps({
            "timestamp": datetime.utcnow().isoformat(),
            "event": "error",
            "error_type": error_type,
            "error_message": error_message,
            "context": context
        }))


class JSONLogFormatter(logging.Formatter):
    """JSON formatter for structured logs."""
    
    def format(self, record):
        if isinstance(record.msg, str) and record.msg.startswith('{'):
            # Already JSON formatted
            return record.msg
        
        # Convert to structured format
        log_obj = {
            "timestamp": datetime.utcnow().isoformat(),
            "level": record.levelname,
            "module": record.module,
            "function": record.funcName,
            "line": record.lineno,
            "message": record.getMessage()
        }
        return json.dumps(log_obj)


def get_logger(name: str) -> StructuredLogger:
    """Get a structured logger instance."""
    return StructuredLogger(name)
