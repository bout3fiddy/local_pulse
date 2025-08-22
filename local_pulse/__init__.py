"""
Local Pulse - Simple Event Poster Analysis

A simplified, database-free, importable Python module for extracting event 
information from poster images using OpenRouter and Replicate APIs.

Key Features:
- No database dependencies
- Very verbose logging
- Direct parameter configuration  
- Functional programming approach
- Memory-safe and performant
- Extensible and reusable

Usage:
    from local_pulse import analyze_poster
    
    # Basic usage
    result = analyze_poster("path/to/image.jpg")
    
    # With custom parameters
    result = analyze_poster(
        image_path="path/to/image.jpg",
        openrouter_api_key="your-key",
        replicate_api_key="your-key",
        confidence_threshold=0.6,
        verbose=True
    )

@author: Local Pulse Team
@version: 3.0.0
@since: 2024-12
"""

import asyncio
import time
import os
from typing import Dict, Any, Optional
from datetime import datetime
from pathlib import Path

from .config import get_config
from .utils.config_validation import validate_api_keys
from .utils.logger import setup_logger, get_logger, log_analysis_start, log_analysis_complete, log_image_processing
from .services.analysis.poster_detection import detect_and_extract_posters
from .services.analysis.multimodal_analysis import analyze_poster_complete
# Remove unused import

__version__ = "3.0.0"
__author__ = "Local Pulse Team"

# Re-export commonly used exceptions
from .services.analysis.poster_detection import PosterDetectionError
from .services.analysis.multimodal_analysis import MultimodalInferenceError

# Re-export utility functions
from .utils.image_processing import load_image, ImageError

# Re-export configuration
from .config import DEFAULT_CONFIG
from .services.analysis.prompts import get_master_prompt


class LocalPulseError(Exception):
    """Base exception for Local Pulse module."""
    pass


async def analyze_poster(
    image_path: str,
    openrouter_api_key: Optional[str] = None,
    replicate_api_key: Optional[str] = None,
    confidence_threshold: float = 0.5,
    max_tokens: int = 3000,
    temperature: float = 0.1,
    current_year: Optional[int] = None,
    verbose: bool = True,
    **kwargs
) -> Dict[str, Any]:
    """
    Analyze an event poster image and extract structured event information.
    
    This is the main function of the Local Pulse module. It processes a single image
    and returns structured event data in JSON format.
    
    @param image_path: Path to the poster image file
    @param openrouter_api_key: OpenRouter API key (or use OPENROUTER_API_KEY env var)
    @param replicate_api_key: Replicate API key (or use REPLICATE_API_KEY env var) 
    @param confidence_threshold: Minimum confidence for poster detection (0.0-1.0)
    @param max_tokens: Maximum tokens for LLM analysis
    @param temperature: Temperature for LLM analysis (0.0-1.0)
    @param current_year: Current year for date validation (defaults to current year)
    @param verbose: Enable verbose logging
    @param kwargs: Additional configuration parameters
    @return: Dictionary containing extracted event data and metadata
    
    @raise LocalPulseError: If analysis fails
    @raise ImageError: If image cannot be processed
    @raise PosterDetectionError: If poster detection fails
    @raise MultimodalInferenceError: If multimodal analysis fails
    """
    overall_start_time = time.perf_counter()
    
    # Setup logging
    setup_logger(verbose=verbose, log_level='DEBUG' if verbose else 'INFO')
    logger = get_logger()
    
    # Set current year if not provided
    if current_year is None:
        current_year = datetime.now().year
    
    # Build configuration
    config = get_config(
        openrouter_api_key=openrouter_api_key,
        replicate_api_key=replicate_api_key,
        confidence_threshold=confidence_threshold,
        max_tokens=max_tokens,
        temperature=temperature,
        current_year=current_year,
        verbose_logging=verbose,
        **kwargs
    )
    
    log_analysis_start(image_path, config)
    
    try:
        # Validate API keys
        validate_api_keys(config)
        
        # Load and validate image
        image = load_image(image_path)
        file_size = os.path.getsize(image_path)
        dimensions = (image.shape[1], image.shape[0])  # (width, height)
        log_image_processing(image_path, dimensions, file_size, 0.0)
        
        # Detect and extract posters
        poster_crops = await detect_and_extract_posters(image, config)
        
        # Analyze each poster crop
        all_events = []
        for i, poster_crop in enumerate(poster_crops):
            logger.info(f"🔍 Analyzing poster {i+1}/{len(poster_crops)}")
            
            event_data = await analyze_poster_complete(poster_crop, config)
            
            if event_data:
                all_events.append(event_data)
                confidence = event_data.get('extractionConfidence', 0.0)
                logger.info(f"✅ Successfully extracted event from poster {i+1} (confidence: {confidence:.3f})")
            else:
                logger.warning(f"⚠️ No event data extracted from poster {i+1}")
        
        # Prepare final result
        total_time = time.perf_counter() - overall_start_time
        
        result = {
            "success": True,
            "events": all_events,
            "total_posters_analyzed": len(poster_crops),
            "successful_extractions": len(all_events),
            "processing_time_seconds": round(total_time, 3),
            "metadata": {
                "image_path": image_path,
                "image_dimensions": list(dimensions),
                "analysis_timestamp": datetime.now().isoformat(),
                "package_version": __version__,
                "configuration": {
                    "confidence_threshold": config['confidence_threshold'],
                    "max_tokens": config['max_tokens'], 
                    "temperature": config['temperature'],
                    "openrouter_model": config.get('openrouter_model'),
                    "replicate_model": config.get('replicate_model')
                }
            }
        }
        
        log_analysis_complete(True, len(all_events), total_time)
        return result
        
    except Exception as e:
        total_time = time.perf_counter() - overall_start_time
        error_message = str(e)
        error_type = type(e).__name__
        
        log_analysis_complete(False, 0, total_time, error_message)
        
        return {
            "success": False,
            "events": [],
            "error": error_message,
            "error_type": error_type,
            "processing_time_seconds": round(total_time, 3),
            "metadata": {
                "image_path": image_path,
                "analysis_timestamp": datetime.now().isoformat(),
                "package_version": __version__,
                "failure_point": "analysis_pipeline"
            }
        }


def analyze_poster_sync(image_path: str, **kwargs) -> Dict[str, Any]:
    """
    Synchronous wrapper for analyze_poster function.
    
    @param image_path: Path to the poster image file
    @param kwargs: Additional parameters passed to analyze_poster
    @return: Analysis results
    """
    try:
        # Check if we're already in an event loop
        try:
            loop = asyncio.get_running_loop()
            # We're in an event loop, need to handle differently
            import concurrent.futures
            with concurrent.futures.ThreadPoolExecutor() as executor:
                future = executor.submit(lambda: asyncio.run(analyze_poster(image_path, **kwargs)))
                return future.result()
        except RuntimeError:
            # No running event loop, safe to use asyncio.run
            return asyncio.run(analyze_poster(image_path, **kwargs))
    except Exception as e:
        # Fallback error handling
        return {
            "success": False,
            "events": [],
            "error": str(e),
            "error_type": "SynchronousWrapperError",
            "processing_time_seconds": 0,
            "metadata": {
                "image_path": image_path,
                "analysis_timestamp": datetime.now().isoformat(),
                "package_version": __version__,
                "failure_point": "synchronous_wrapper"
            }
        }


# Convenience aliases
analyze = analyze_poster_sync
process_image = analyze_poster_sync


# Package metadata
__all__ = [
    # Main API functions
    'analyze_poster',
    'analyze_poster_sync', 
    'analyze',
    'process_image',
    
    # Exceptions
    'LocalPulseError',
    'PosterDetectionError',
    'MultimodalInferenceError', 
    'ImageError',
    
    # Configuration
    'get_config',
    'DEFAULT_CONFIG',
    'get_master_prompt',
    
    # Utilities
    'load_image',
    
    # Package info
    '__version__',
    '__author__'
]


# Package initialization
def _initialize_package():
    """Initialize package on import."""
    # Ensure logging is set up with sane defaults
    setup_logger(verbose=False)  # Default to non-verbose on import


# Initialize the package
_initialize_package()
