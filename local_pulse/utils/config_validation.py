"""
Configuration Validation Utilities for Local Pulse

Contains utilities for validating API keys and configuration settings.

@author: Local Pulse Team
@version: 3.0.0
"""


def validate_api_keys(config: dict) -> None:
    """
    Validate that required API keys are present in configuration.
    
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


def get_validated_config(**overrides) -> dict:
    """
    Get configuration with validation.
    
    This combines configuration retrieval with API key validation
    to ensure all required settings are present and valid.
    
    @param overrides: Configuration values to override defaults
    @return: Validated configuration dictionary
    @raise ValueError: If configuration is invalid
    """
    # Import here to avoid circular imports
    from ..config import get_config
    
    config = get_config(**overrides)
    validate_api_keys(config)
    return config
