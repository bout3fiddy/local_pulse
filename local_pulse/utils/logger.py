"""
Logging utilities for Local Pulse

Provides very verbose logging capabilities with structured output for debugging
and monitoring poster analysis pipeline.

@author: Local Pulse Team
@version: 3.0.0
"""

import logging
import time
from typing import Dict, Any, Optional
from datetime import datetime


# Logging Configuration (defined here to avoid circular imports)
LOGGING_CONFIG = {
    'verbose_logging': True,
    'log_api_requests': True,
    'log_processing_steps': True,
    'log_level': 'DEBUG',
    'log_format': '%(asctime)s - %(name)s - %(levelname)s - %(filename)s:%(lineno)d - %(message)s',
    'detailed_error_messages': True,
}


# Global logger instance
_logger = None


def setup_logger(verbose: bool = True, log_level: str = 'DEBUG') -> logging.Logger:
    """
    Setup and configure the Local Pulse logger.
    
    @param verbose: Enable verbose logging
    @param log_level: Logging level (DEBUG, INFO, WARNING, ERROR)
    @return: Configured logger instance
    """
    global _logger
    
    if _logger is None:
        _logger = logging.getLogger('local_pulse')
        
        # Clear any existing handlers
        _logger.handlers.clear()
        
        # Set level
        level = getattr(logging, log_level.upper(), logging.DEBUG)
        _logger.setLevel(level if verbose else logging.INFO)
        
        # Create console handler
        handler = logging.StreamHandler()
        handler.setLevel(level if verbose else logging.INFO)
        
        # Create formatter with default format to avoid circular import issues
        default_format = '%(asctime)s - %(name)s - %(levelname)s - %(filename)s:%(lineno)d - %(message)s'
        try:
            format_str = LOGGING_CONFIG.get('log_format', default_format)
        except (NameError, AttributeError):
            format_str = default_format
            
        formatter = logging.Formatter(format_str)
        handler.setFormatter(formatter)
        
        # Add handler to logger
        _logger.addHandler(handler)
        
        # Prevent propagation to root logger
        _logger.propagate = False
    
    return _logger


def get_logger() -> logging.Logger:
    """
    Get the configured logger instance.
    
    @return: Logger instance
    """
    global _logger
    if _logger is None:
        _logger = setup_logger()
    return _logger


def log_step(step_name: str, details: Optional[str] = None, timing: Optional[float] = None):
    """
    Log processing steps with consistent formatting.
    
    @param step_name: Name of the processing step
    @param details: Optional additional details
    @param timing: Optional timing in seconds
    """
    logger = get_logger()
    
    try:
        should_log = LOGGING_CONFIG.get('log_processing_steps', True)
    except (NameError, AttributeError):
        should_log = True
        
    if should_log:
        timing_str = f" ({timing:.3f}s)" if timing else ""
        details_str = f" - {details}" if details else ""
        logger.info(f"🔄 {step_name}{timing_str}{details_str}")


def log_api_call(provider: str, endpoint: str, request_size: int, 
                response_size: int = 0, timing: float = 0, status: str = "success"):
    """
    Log API calls with detailed information.
    
    @param provider: API provider name
    @param endpoint: API endpoint called
    @param request_size: Size of request data in bytes
    @param response_size: Size of response data in bytes  
    @param timing: API call timing in seconds
    @param status: Call status (success, error, timeout)
    """
    logger = get_logger()
    
    try:
        should_log = LOGGING_CONFIG.get('log_api_requests', True)
    except (NameError, AttributeError):
        should_log = True
        
    if should_log:
        status_emoji = "✅" if status == "success" else "❌" if status == "error" else "⏱️"
        logger.info(f"📡 API Call: {provider} -> {endpoint} {status_emoji}")
        logger.info(f"   Request: {_format_bytes(request_size)}")
        logger.info(f"   Response: {_format_bytes(response_size)}")
        logger.info(f"   Timing: {timing:.3f}s")
        if status != "success":
            logger.info(f"   Status: {status}")


def log_analysis_start(image_path: str, config: Dict[str, Any]):
    """
    Log analysis start with configuration details.
    
    @param image_path: Path to image being analyzed
    @param config: Analysis configuration
    """
    logger = get_logger()
    logger.info(f"🚀 Starting Local Pulse analysis: {image_path}")
    logger.debug(f"   Configuration: confidence={config.get('confidence_threshold')}, "
                f"max_tokens={config.get('max_tokens')}, temp={config.get('temperature')}")


def log_analysis_complete(success: bool, events_found: int, total_time: float, error: str = None):
    """
    Log analysis completion with results summary.
    
    @param success: Whether analysis succeeded
    @param events_found: Number of events extracted
    @param total_time: Total processing time in seconds
    @param error: Error message if failed
    """
    logger = get_logger()
    
    if success:
        logger.info(f"🎉 Local Pulse analysis completed successfully!")
        logger.info(f"   📊 {events_found} events extracted")
        logger.info(f"   ⏱️  Total processing time: {total_time:.3f} seconds")
    else:
        logger.error(f"❌ Local Pulse analysis failed: {error}")
        logger.info(f"   ⏱️  Failed after: {total_time:.3f} seconds")


def log_image_processing(image_path: str, dimensions: tuple, file_size: int, timing: float):
    """
    Log image processing details.
    
    @param image_path: Path to image file
    @param dimensions: Image dimensions (width, height)
    @param file_size: File size in bytes
    @param timing: Processing time in seconds
    """
    logger = get_logger()
    logger.info(f"📸 Image loaded: {dimensions[0]}x{dimensions[1]}, "
               f"{_format_bytes(file_size)}, {timing:.3f}s")
    logger.debug(f"   Source: {image_path}")


def log_poster_detection(detections_found: int, valid_posters: int, timing: float):
    """
    Log poster detection results.
    
    @param detections_found: Number of raw detections
    @param valid_posters: Number of valid poster crops
    @param timing: Detection time in seconds
    """
    logger = get_logger()
    logger.info(f"🤖 Poster detection completed: {detections_found} detections, "
               f"{valid_posters} valid posters, {timing:.3f}s")


def log_multimodal_analysis(poster_index: int, total_posters: int, 
                           success: bool, confidence: float = 0):
    """
    Log multimodal analysis results for individual poster.
    
    @param poster_index: Index of current poster (1-based)
    @param total_posters: Total number of posters
    @param success: Whether extraction succeeded
    @param confidence: Extraction confidence if successful
    """
    logger = get_logger()
    
    if success:
        logger.info(f"🧠 Poster {poster_index}/{total_posters} analysis: ✅ Success "
                   f"(confidence: {confidence:.3f})")
    else:
        logger.warning(f"🧠 Poster {poster_index}/{total_posters} analysis: ❌ No events extracted")


def log_error(error_type: str, message: str, context: Dict[str, Any] = None):
    """
    Log errors with context information.
    
    @param error_type: Type/category of error
    @param message: Error message
    @param context: Additional context information
    """
    logger = get_logger()
    logger.error(f"❌ {error_type}: {message}")
    
    try:
        detailed_errors = LOGGING_CONFIG.get('detailed_error_messages', True)
    except (NameError, AttributeError):
        detailed_errors = True
        
    if context and detailed_errors:
        for key, value in context.items():
            logger.debug(f"   {key}: {value}")


def _format_bytes(size_bytes: int) -> str:
    """
    Format byte size for human-readable display.
    
    @param size_bytes: Size in bytes
    @return: Formatted string
    """
    if size_bytes == 0:
        return "0 bytes"
    elif size_bytes < 1024:
        return f"{size_bytes} bytes"
    elif size_bytes < 1024 * 1024:
        return f"{size_bytes / 1024:.1f} KB"
    else:
        return f"{size_bytes / (1024 * 1024):.1f} MB"


class TimingContext:
    """Context manager for timing operations."""
    
    def __init__(self, operation_name: str, log_result: bool = True):
        self.operation_name = operation_name
        self.log_result = log_result
        self.start_time = None
        self.duration = None
    
    def __enter__(self):
        self.start_time = time.perf_counter()
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        self.duration = time.perf_counter() - self.start_time
        
        if self.log_result:
            logger = get_logger()
            if exc_type is None:
                logger.debug(f"⏱️  {self.operation_name}: {self.duration:.3f}s")
            else:
                logger.debug(f"⏱️  {self.operation_name}: failed after {self.duration:.3f}s")


def timing_context(operation_name: str, log_result: bool = True) -> TimingContext:
    """
    Create a timing context manager.
    
    @param operation_name: Name of operation being timed
    @param log_result: Whether to log the timing result
    @return: TimingContext manager
    """
    return TimingContext(operation_name, log_result)
