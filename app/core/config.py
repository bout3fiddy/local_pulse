"""
Secure Configuration Management System - Dual Provider Architecture

This module provides a unified configuration system that abstracts secret loading
for both local development (.env files) and production (Google Secret Manager).
Implements zero hardcoded secrets and environment parity principles.

Dual Provider Configuration:
- Hugging Face: YOLO object detection (HUGGINGFACE_API_TOKEN)
- OpenRouter: LLM multimodal analysis (OPENROUTER_API_KEY)

Key Features:
- Environment-aware secret loading (local .env vs production Secret Manager)
- Comprehensive API key validation and secure storage
- Cost estimation parameters for both providers
- Single API key access to multiple LLM models via OpenRouter
- Production-ready security practices
"""

import os
import logging
from typing import Dict, Any, Optional
from functools import lru_cache
from dotenv import load_dotenv

# Only import GCP client if needed to avoid dependency issues in local dev
try:
    from .clients.gcp_secret_manager import GCPSecretManagerClient
    GCP_AVAILABLE = True
except ImportError:
    GCPSecretManagerClient = None
    GCP_AVAILABLE = False

logger = logging.getLogger(__name__)


class Settings:
    """
    Unified configuration management with secure secrets handling.
    
    This class abstracts the loading mechanism for secrets, supporting both
    local development (.env files) and production (Google Secret Manager).
    
    The application code only needs to know that secrets are available,
    not how they are loaded.
    """
    
    def __init__(self):
        """
        Initialize the settings based on the environment.
        
        Determines the environment from APP_ENV and loads secrets accordingly:
        - APP_ENV=local: Load from .env file
        - APP_ENV=production: Load from Google Secret Manager
        """
        self.app_env = os.getenv('APP_ENV', 'local').lower()
        self.project_id = os.getenv('GCP_PROJECT_ID', '')
        
        # Initialize secrets storage
        self._secrets: Dict[str, str] = {}
        self._secret_client: Optional[GCPSecretManagerClient] = None
        
        # Load secrets based on environment
        self._load_secrets()
        
        # Initialize derived configurations
        self._init_model_configs()
        
        logger.info(f"Settings initialized for environment: {self.app_env}")
    
    def _load_secrets(self) -> None:
        """
        Load secrets based on the current environment.
        
        Raises:
            RuntimeError: If secrets cannot be loaded
        """
        if self.app_env == 'production':
            self._load_production_secrets()
        else:
            self._load_local_secrets()
    
    def _load_local_secrets(self) -> None:
        """
        Load secrets from .env file for local development.
        
        Raises:
            RuntimeError: If .env file cannot be loaded
        """
        try:
            # Load .env file
            env_loaded = load_dotenv()
            if not env_loaded:
                logger.warning("No .env file found, using environment variables only")
            
            # Define required secrets for dual-provider architecture
            required_secrets = [
                'OPENROUTER_API_KEY',
                'HUGGINGFACE_API_TOKEN'
            ]
            
            # Define optional configuration secrets
            optional_secrets = [
                'OPENROUTER_SITE_URL',
                'OPENROUTER_SITE_NAME'
            ]
            
            # Load required secrets from environment
            missing_secrets = []
            for secret_name in required_secrets:
                value = os.getenv(secret_name)
                if value:
                    self._secrets[secret_name] = value
                    logger.debug(f"Loaded local secret: {secret_name}")
                else:
                    missing_secrets.append(secret_name)
            
            # Load optional secrets from environment
            for secret_name in optional_secrets:
                value = os.getenv(secret_name)
                if value:
                    self._secrets[secret_name] = value
                    logger.debug(f"Loaded optional secret: {secret_name}")
            
            if missing_secrets:
                logger.warning(f"Missing local secrets: {missing_secrets}")
                logger.info("Add OPENROUTER_API_KEY and HUGGINGFACE_API_TOKEN to your .env file")
            
            logger.info(f"Loaded {len(self._secrets)} secrets from local environment")
            
        except Exception as e:
            error_msg = f"Failed to load local secrets: {e}"
            logger.error(error_msg)
            raise RuntimeError(error_msg) from e
    
    def _load_production_secrets(self) -> None:
        """
        Load secrets from Google Secret Manager for production.
        
        Raises:
            RuntimeError: If production secrets cannot be loaded
        """
        if not GCP_AVAILABLE:
            error_msg = "Google Cloud Secret Manager client not available in production mode"
            logger.critical(error_msg)
            raise RuntimeError(error_msg)
        
        if not self.project_id:
            error_msg = "GCP_PROJECT_ID environment variable required for production mode"
            logger.critical(error_msg)
            raise RuntimeError(error_msg)
        
        try:
            # Initialize GCP Secret Manager client
            self._secret_client = GCPSecretManagerClient(self.project_id)
            
            # Define production secret mappings (secret_id -> env_var_name)
            production_secrets = {
                'prod-openrouter-api-key': 'OPENROUTER_API_KEY',
                'prod-huggingface-api-token': 'HUGGINGFACE_API_TOKEN',
                'prod-openrouter-site-url': 'OPENROUTER_SITE_URL',  # Optional for rankings
                'prod-openrouter-site-name': 'OPENROUTER_SITE_NAME'  # Optional for rankings
            }
            
            # Fetch secrets from Secret Manager
            failed_secrets = []
            optional_production_secrets = [
                'prod-openrouter-site-url',
                'prod-openrouter-site-name'
            ]
            
            for secret_id, env_var_name in production_secrets.items():
                try:
                    secret_value = self._secret_client.get_secret(secret_id)
                    self._secrets[env_var_name] = secret_value
                    logger.debug(f"Loaded production secret: {env_var_name}")
                except Exception as e:
                    if secret_id in optional_production_secrets:
                        logger.warning(f"Optional secret '{secret_id}' not available: {e}")
                    else:
                        logger.error(f"Failed to load secret '{secret_id}': {e}")
                        failed_secrets.append(secret_id)
            
            if failed_secrets:
                error_msg = f"Failed to load critical production secrets: {failed_secrets}"
                logger.critical(error_msg)
                raise RuntimeError(error_msg)
            
            logger.info(f"Successfully loaded {len(self._secrets)} secrets from Google Secret Manager")
            
        except Exception as e:
            error_msg = f"Failed to load production secrets: {e}"
            logger.critical(error_msg)
            raise RuntimeError(error_msg) from e
    
    def _init_model_configs(self) -> None:
        """
        Initialize AI provider configurations for optimal performance and cost.
        
        Uses a dual-provider architecture for best-in-class performance:
        - Hugging Face: Object detection (YOLO models - specialized, fast, cost-effective)
        - OpenRouter: Multimodal analysis (single API key, multiple models, built-in observability)
        
        This configuration ensures API keys are properly loaded and used by
        the respective provider factories.
        """
        # Get API keys from securely loaded secrets
        openrouter_api_key = self._secrets.get('OPENROUTER_API_KEY')
        openrouter_site_url = self._secrets.get('OPENROUTER_SITE_URL')
        openrouter_site_name = self._secrets.get('OPENROUTER_SITE_NAME')
        huggingface_api_key = self._secrets.get('HUGGINGFACE_API_TOKEN')
        
        # Dual AI Provider Configuration (Best tool for each job)
        self.AI_PROVIDER_CONFIG = {
            'object_detection': {
                'factory_type': 'huggingface',
                'api_key': huggingface_api_key,  # Used by HuggingFaceObjectDetector
                'model': 'facebook/detr-resnet-50',  # DETR object detection - proven working
                'provider': 'huggingface',
                'confidence_threshold': 0.4,
                'max_detections': 10,
                'cost_estimate_per_inference': 0.0001,  # ~100x cheaper than GPT-4V
                'fallback': {
                    'model': 'facebook/detr-resnet-50',  # Alternative object detection
                    'cost_estimate_per_inference': 0.0002
                }
            },
            'multimodal_analysis': {
                'factory_type': 'openrouter',
                'api_key': openrouter_api_key,  # Used by OpenRouterMultiModalAnalyzer
                'site_url': openrouter_site_url,  # Optional for OpenRouter rankings
                'site_name': openrouter_site_name or 'Local Pulse Event Processor',  # Optional for OpenRouter rankings
                'model': 'google/gemini-2.5-flash-lite',  # Primary model for analysis
                'provider': 'openrouter',
                'temperature': 0.1,
                'max_tokens': 4000,
                'cost_estimate_per_1k_tokens': 0.000075,  # Gemini 2.5 Flash Lite pricing
                'fallback': {
                    'model': 'google/gemini-2.5-flash',  # Standard Gemini if Lite unavailable
                    'provider': 'openrouter',
                    'cost_estimate_per_1k_tokens': 0.0003
                }
            }
        }
        
        # Pipeline Configuration (simplified)
        self.PIPELINE_CONFIG = {
            'validation': {
                'min_confidence': 0.6,
                'required_fields': ['eventName', 'venue']
            }
        }
        
        # Segmented Poster Validation Configuration
        self.SEGMENTED_POSTER_VALIDATION_CONFIG = {
            # Quality validation thresholds
            'MIN_POSTER_SIZE': int(os.getenv('SEGMENTED_POSTER_MIN_SIZE', 200)),
            'MAX_POSTER_SIZE': int(os.getenv('SEGMENTED_POSTER_MAX_SIZE', 4000)),
            'MIN_ASPECT_RATIO': float(os.getenv('SEGMENTED_POSTER_MIN_ASPECT_RATIO', 0.3)),
            'MAX_ASPECT_RATIO': float(os.getenv('SEGMENTED_POSTER_MAX_ASPECT_RATIO', 3.0)),
            'BLUR_THRESHOLD': float(os.getenv('SEGMENTED_POSTER_BLUR_THRESHOLD', 80.0)),
            'CONTRAST_THRESHOLD': int(os.getenv('SEGMENTED_POSTER_CONTRAST_THRESHOLD', 40)),
            'MIN_TEXT_DENSITY_SCORE': float(os.getenv('SEGMENTED_POSTER_MIN_TEXT_DENSITY', 0.2)),
            
            # Perceptual hash settings
            'POSTER_PHASH_TOLERANCE': int(os.getenv('SEGMENTED_POSTER_PHASH_TOLERANCE', 3)),
            'HASH_SIZE': int(os.getenv('SEGMENTED_POSTER_HASH_SIZE', 8)),
            
            # Enhancement settings
            'ENABLE_ENHANCEMENT': os.getenv('POSTER_ENHANCEMENT_ENABLED', 'true').lower() == 'true',
            'ENABLE_HISTOGRAM_EQUALIZATION': os.getenv('POSTER_HISTOGRAM_EQUALIZATION', 'true').lower() == 'true',
            'ENABLE_NOISE_REDUCTION': os.getenv('POSTER_NOISE_REDUCTION', 'true').lower() == 'true',
            'ENABLE_SHARPENING': os.getenv('POSTER_SHARPENING', 'true').lower() == 'true',
            'TARGET_POSTER_SIZE': int(os.getenv('POSTER_TARGET_SIZE', 1024)),
            
            # Processing settings
            'ENABLE_PARALLEL_VALIDATION': os.getenv('SEGMENTED_VALIDATION_PARALLEL', 'true').lower() == 'true',
            'MAX_CONCURRENT_VALIDATIONS': int(os.getenv('SEGMENTED_MAX_CONCURRENT_VALIDATIONS', 4)),
            'VALIDATION_TIMEOUT': float(os.getenv('SEGMENTED_VALIDATION_TIMEOUT', 30.0)),
            
            # Database settings
            'DATABASE_PATH': os.getenv('SEGMENTED_POSTER_DB_PATH', 'data/segmented_poster_hashes.db'),
            'ENABLE_DATABASE_CLEANUP': os.getenv('SEGMENTED_DB_CLEANUP_ENABLED', 'true').lower() == 'true',
            'CLEANUP_DAYS_OLD': int(os.getenv('SEGMENTED_DB_CLEANUP_DAYS', 30)),
            
            # Logging and debugging
            'LOG_DETAILED_METRICS': os.getenv('SEGMENTED_VALIDATION_DETAILED_LOGS', 'false').lower() == 'true',
            'SAVE_ENHANCED_IMAGES_DEBUG': os.getenv('SEGMENTED_SAVE_DEBUG_IMAGES', 'false').lower() == 'true',
            'DEBUG_OUTPUT_DIR': os.getenv('SEGMENTED_DEBUG_OUTPUT_DIR', '/tmp/poster_validation_debug'),
            
            # Poster debug output settings
            'DEBUG_POSTER_OUTPUT_DIR': os.getenv('DEBUG_POSTER_OUTPUT_DIR', 'debug/segmented_posters'),
            'ENABLE_POSTER_DEBUG_OUTPUT': os.getenv('ENABLE_POSTER_DEBUG_OUTPUT', 'true').lower() == 'true',
            
            # Validation control (can disable for testing)
            'ENABLE_SEGMENTED_VALIDATION': os.getenv('ENABLE_SEGMENTED_VALIDATION', 'false').lower() == 'true'
        }
        

    # Property accessors for secrets (secure access)
    @property
    def openrouter_api_key(self) -> Optional[str]:
        """Get OpenRouter API key securely."""
        return self._secrets.get('OPENROUTER_API_KEY')
    
    @property
    def openrouter_site_url(self) -> Optional[str]:
        """Get OpenRouter site URL securely."""
        return self._secrets.get('OPENROUTER_SITE_URL')
    
    @property
    def openrouter_site_name(self) -> Optional[str]:
        """Get OpenRouter site name securely."""
        return self._secrets.get('OPENROUTER_SITE_NAME')
    
    @property
    def huggingface_api_token(self) -> Optional[str]:
        """Get Hugging Face API token securely for YOLO object detection."""
        return self._secrets.get('HUGGINGFACE_API_TOKEN')
    

    def get_secret(self, secret_name: str) -> Optional[str]:
        """
        Get a secret value by name.
        
        Args:
            secret_name: Name of the secret to retrieve
            
        Returns:
            Secret value or None if not found
        """
        return self._secrets.get(secret_name)
    
    def has_secret(self, secret_name: str) -> bool:
        """
        Check if a secret is available.
        
        Args:
            secret_name: Name of the secret to check
            
        Returns:
            True if secret is available, False otherwise
        """
        return secret_name in self._secrets and bool(self._secrets[secret_name])
    
    def get_config_summary(self) -> Dict[str, Any]:
        """
        Get a summary of the configuration (without sensitive data).
        
        Returns:
            Dictionary with configuration summary
        """
        return {
            'environment': self.app_env,
            'project_id': self.project_id if self.app_env == 'production' else 'N/A',
            'secrets_loaded': len(self._secrets),
            'available_secrets': list(self._secrets.keys()),
            'gcp_client_available': GCP_AVAILABLE,
            'secret_client_initialized': self._secret_client is not None
        }


# Create a singleton instance with caching
@lru_cache()
def get_settings() -> Settings:
    """
    Get the application settings instance.
    
    This function uses LRU cache to ensure settings are loaded only once
    per application lifecycle, improving performance and consistency.
    
    Returns:
        Configured Settings instance
    """
    return Settings()


# Legacy Config class for backward compatibility
class Config:
    """
    Legacy configuration class for backward compatibility.
    
    This class provides access to the new AI provider configuration
    through the secure Settings system.
    """
    
    def __init__(self):
        self._settings = get_settings()
    
    @property
    def OPENROUTER_API_KEY(self) -> Optional[str]:
        return self._settings.openrouter_api_key
    
    @property
    def HUGGINGFACE_API_TOKEN(self) -> Optional[str]:
        return self._settings.huggingface_api_token
    
    @property
    def AI_PROVIDER_CONFIG(self) -> Dict[str, Any]:
        return self._settings.AI_PROVIDER_CONFIG
    
    @property
    def PIPELINE_CONFIG(self) -> Dict[str, Any]:
        return self._settings.PIPELINE_CONFIG
    
    @property
    def SEGMENTED_POSTER_VALIDATION_CONFIG(self) -> Dict[str, Any]:
        return self._settings.SEGMENTED_POSTER_VALIDATION_CONFIG


# Create instances for easy import
settings = get_settings()
config = Config()  # For backward compatibility