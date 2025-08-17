"""
Configuration module for Local Pulse

Contains all default settings, API configurations, and processing parameters.
All values can be overridden via function parameters or environment variables.

@author: Local Pulse Team
@version: 3.0.0
"""

import os
from typing import Dict, Any, Optional
from datetime import datetime


# API Configuration
API_CONFIG = {
    # API Keys (can be overridden via parameters or environment variables)
    'openrouter_api_key': os.getenv('OPENROUTER_API_KEY'),
    'replicate_api_key': os.getenv('REPLICATE_API_KEY'),
    
    # OpenRouter Configuration
    'openrouter_base_url': 'https://openrouter.ai/api/v1/chat/completions',
    'openrouter_model': 'google/gemini-2.5-flash-lite',
    'openrouter_site_url': 'https://local-pulse.ai',
    'openrouter_site_name': 'Local Pulse',
    
    # Replicate Configuration
    'replicate_base_url': 'https://api.replicate.com/v1',
    'replicate_model': 'gfodor/grounding-dino',
    'replicate_prompt': 'page',
    'replicate_text_threshold': 0.25,
    'replicate_timeout_seconds': 30,
    'replicate_poll_interval_seconds': 1,
}

# Analysis Parameters
ANALYSIS_CONFIG = {
    'confidence_threshold': 0.5,
    'max_tokens': 3000,
    'temperature': 0.1,
    'current_year': datetime.now().year,  # Dynamically fetch current year
    'min_poster_size': 50,
    'max_detections': 10,
}

# Logging Configuration
LOGGING_CONFIG = {
    'verbose_logging': True,
    'log_api_requests': True,
    'log_processing_steps': True,
    'log_level': 'DEBUG',
    'log_format': '%(asctime)s - %(name)s - %(levelname)s - %(filename)s:%(lineno)d - %(message)s',
}

# Image Processing Configuration
IMAGE_CONFIG = {
    'encoding_format': 'png',
    'encoding_quality': 1,  # Highest quality for PNG
    'max_image_size_mb': 20,  # Maximum image size for API calls
}

# Error Handling Configuration
ERROR_CONFIG = {
    'max_retries': 3,
    'retry_delay_seconds': 1,
    'graceful_fallback': True,
    'detailed_error_messages': True,
}

# Master Prompt Template
MASTER_PROMPT_TEMPLATE = """Current year: {current_year}.

Analyze this event poster image and extract structured event information. 
Extract all visible text, dates, locations, prices, and event details.
An image may contain multiple posters.

Return ONLY valid JSON with this exact schema:

{{
  "eventName": "string or null",
  "artists": ["string"],
  "venue": {{
    "name": "string or null", 
    "address": "string or null"
  }},
  "date": {{
    "rawText": "string or null",
    "iso_8601": "YYYY-MM-DD or null"
  }},
  "time": {{
    "rawText": "string or null", 
    "iso_24h": "HH:MM or null"
  }},
  "price": {{
    "rawText": "string or null",
    "amount": "float or null",
    "isFree": "boolean"
  }},
  "contactInfo": {{
    "website": "string or null",
    "email": "string or null",
    "phone": "string or null"
  }},
  "sponsors": ["string"],
  "qrCodeURL": "string or null",
  "fullExtractedText": "string",
  "detectedLanguage": "string (ISO 639-1) or null",
  "extractionConfidence": "float (0.0 to 1.0)"
}}

Focus on accuracy. Extract exactly what you see. Use null for missing information."""

# Combined Default Configuration
DEFAULT_CONFIG = {
    **API_CONFIG,
    **ANALYSIS_CONFIG, 
    **LOGGING_CONFIG,
    **IMAGE_CONFIG,
    **ERROR_CONFIG,
}


def get_config(**overrides) -> Dict[str, Any]:
    """
    Get configuration with optional overrides.
    
    @param overrides: Configuration values to override defaults
    @return: Complete configuration dictionary
    """
    config = DEFAULT_CONFIG.copy()
    config.update(overrides)
    return config


def validate_api_keys(config: Dict[str, Any]) -> None:
    """
    Validate that required API keys are present.
    
    @param config: Configuration dictionary
    @raise ValueError: If required API keys are missing
    """
    if not config.get('openrouter_api_key'):
        raise ValueError(
            "OpenRouter API key is required. Set OPENROUTER_API_KEY environment variable "
            "or pass openrouter_api_key parameter."
        )
    
    if not config.get('replicate_api_key'):
        raise ValueError(
            "Replicate API key is required. Set REPLICATE_API_KEY environment variable "
            "or pass replicate_api_key parameter."
        )


def get_validated_config(**overrides) -> Dict[str, Any]:
    """
    Get configuration with validation.
    
    @param overrides: Configuration values to override defaults
    @return: Validated configuration dictionary
    @raise ValueError: If configuration is invalid
    """
    config = get_config(**overrides)
    validate_api_keys(config)
    return config


def get_master_prompt(current_year: Optional[int] = None) -> str:
    """
    Get the formatted master prompt template.
    
    @param current_year: Current year for date validation (defaults to current year)
    @return: Formatted prompt string
    """
    if current_year is None:
        current_year = datetime.now().year
    return MASTER_PROMPT_TEMPLATE.format(current_year=current_year)
