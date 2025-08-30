"""
Configuration loader for De Onderbuik v2.
"""

import os
from pathlib import Path
from typing import Dict, Any, Optional, List
import yaml
from dotenv import load_dotenv
from pydantic import BaseModel
from pydantic_settings import BaseSettings


class DeOnderbuikSettings(BaseSettings):
    """Settings for De Onderbuik v2 that can be set using environment variables."""
    
    # API Keys
    openrouter_api_key: Optional[str] = None
    replicate_api_key: Optional[str] = None
    tavily_api_key: Optional[str] = None
    serp_api_key: Optional[str] = None
    
    # Google Cloud
    google_cloud_project: Optional[str] = None
    google_application_credentials: Optional[str] = None
    
    # Processing settings
    max_image_size_mb: int = 10
    similarity_threshold: int = 5
    cache_ttl_hours: int = 24
    
    # Cost tracking
    enable_cost_tracking: bool = True
    cost_alert_threshold_per_request: float = 0.50
    cost_alert_threshold_per_hour: float = 5.00
    cost_alert_threshold_per_day: float = 50.00
    
    # Model settings
    default_model: str = "google/gemini-2.5-flash-lite"
    max_tokens: int = 800
    temperature: float = 0.3
    
    model_config = {"env_file": ".env", "case_sensitive": False}


def load_config() -> DeOnderbuikSettings:
    """Load configuration from environment variables and .env file."""
    # Load .env file if it exists
    env_file = Path(".env")
    if env_file.exists():
        load_dotenv(env_file)
    
    return DeOnderbuikSettings()


def load_yaml_config(file_path: str) -> Dict[str, Any]:
    """Load YAML configuration file."""
    path = Path(file_path)
    if not path.exists():
        return {}
    
    with open(path, 'r') as f:
        return yaml.safe_load(f) or {}


def interpolate_env_vars(config: Dict[str, Any]) -> Dict[str, Any]:
    """Interpolate environment variables in configuration."""
    def _interpolate_value(value):
        if isinstance(value, str) and value.startswith('${') and value.endswith('}'):
            env_var = value[2:-1]
            return os.getenv(env_var, value)
        elif isinstance(value, dict):
            return {k: _interpolate_value(v) for k, v in value.items()}
        elif isinstance(value, list):
            return [_interpolate_value(item) for item in value]
        return value
    
    return _interpolate_value(config)


def get_toolkit_config(toolkit_name: str, profile: str = "default") -> Dict[str, Any]:
    """Get configuration for a specific toolkit with profile support."""
    config_path = f"config/toolkits/{toolkit_name}.yaml"
    config = load_yaml_config(config_path)
    config = interpolate_env_vars(config)
    
    # If toolkit has profiles, return the specific profile config
    if 'profiles' in config and profile in config['profiles']:
        # Merge base config with profile-specific config
        base_config = config.get('base_config', {})
        profile_config = config['profiles'][profile]
        
        # Create merged config
        merged_config = {**base_config, **profile_config}
        return {'toolkit': config['toolkit'], 'config': merged_config}
    
    # Fallback to original config structure
    return config


def validate_required_env_vars() -> Dict[str, bool]:
    """Validate that required environment variables are set."""
    required_vars = [
        'OPENROUTER_API_KEY',
        'GOOGLE_CLOUD_PROJECT',
        'GOOGLE_APPLICATION_CREDENTIALS'
    ]
    
    optional_vars = [
        'REPLICATE_API_KEY',
        'TAVILY_API_KEY',
        'SERP_API_KEY'
    ]
    
    validation = {}
    
    for var in required_vars:
        validation[var] = {
            'required': True,
            'present': bool(os.getenv(var)),
            'value_set': bool(os.getenv(var, '').strip())
        }
    
    for var in optional_vars:
        validation[var] = {
            'required': False,
            'present': bool(os.getenv(var)),
            'value_set': bool(os.getenv(var, '').strip())
        }
    
    return validation


def get_missing_env_vars() -> List[str]:
    """Get list of missing required environment variables."""
    validation = validate_required_env_vars()
    missing = []
    
    for var, status in validation.items():
        if status['required'] and not status['value_set']:
            missing.append(var)
    
    return missing
