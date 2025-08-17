"""
Configuration module for Local Pulse

Contains all default settings, API configurations, and processing parameters.
All values can be overridden via function parameters or environment variables.

@author: Local Pulse Team
@version: 3.0.0
"""

import os
from typing import Dict, Any
from pathlib import Path

# Load environment variables from .env file
try:
    from dotenv import load_dotenv
    # Look for .env file in project root (parent of local_pulse package)
    env_file = Path(__file__).parent.parent / '.env'
    if env_file.exists():
        load_dotenv(env_file)
        print(f"✅ Loaded environment variables from {env_file}")
    else:
        # Try current directory as fallback
        load_dotenv()
except ImportError:
    print("⚠️ python-dotenv not installed. Install with: pip install python-dotenv")
except Exception as e:
    print(f"⚠️ Could not load .env file: {e}")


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
    
    # Replicate API Configuration
    'replicate_base_url': 'https://api.replicate.com/v1',
    'replicate_model': 'adirik/grounding-dino:efd10a8ddc57ea28773327e881ce95e20cc1d734c589f7dd01d2036921ed78aa',
    'replicate_timeout_seconds': 30,
    'replicate_poll_interval_seconds': 1,  # Not used with SDK but kept for compatibility
}

# Analysis Parameters
ANALYSIS_CONFIG = {
    'confidence_threshold': 0.5,
    'max_tokens': 3000,
    'temperature': 0.1,
    'current_year': None,  # Will be set dynamically when needed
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

# DINO Model Configuration
DINO_CONFIG = {
    'prompt': 'page',                    # Query text for DINO model
    'box_threshold': 0.4,               # Confidence threshold for bounding box detection
    'text_threshold': 0.2,              # Text detection threshold  
    'show_visualisation': False,        # Whether to return visualization image
}

# Note: Master prompt template moved to prompt.py

# Combined Default Configuration
DEFAULT_CONFIG = {
    **API_CONFIG,
    **ANALYSIS_CONFIG, 
    **LOGGING_CONFIG,
    **IMAGE_CONFIG,
    **ERROR_CONFIG,
    **DINO_CONFIG,
}


def get_config(**overrides) -> Dict[str, Any]:
    """
    Get configuration with optional overrides.
    
    Only non-None values in overrides will replace defaults.
    Sets current_year dynamically if not provided.
    
    @param overrides: Configuration values to override defaults
    @return: Complete configuration dictionary
    """
    config = DEFAULT_CONFIG.copy()
    
    # Set current_year dynamically if not provided
    if config['current_year'] is None and 'current_year' not in overrides:
        from datetime import datetime
        config['current_year'] = datetime.now().year
    
    # Only update with non-None values to preserve .env loaded API keys
    for key, value in overrides.items():
        if value is not None:
            config[key] = value
            
    return config


# Note: Utility functions (validate_api_keys, get_validated_config) moved to utils.py
# Note: Prompt functions (get_master_prompt) moved to prompt.py
