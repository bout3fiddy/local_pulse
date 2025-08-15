"""
Secure Configuration Management System - Dual Provider Architecture

This module provides a unified configuration system that abstracts secret loading
for both local development (.env files) and production (Google Secret Manager).
Implements zero hardcoded secrets and environment parity principles.

Dual Provider Configuration:
- Hugging Face: YOLO object detection (HUGGINGFACE_API_TOKEN)
- Portkey: LLM multimodal analysis (PORTKEY_API_KEY, PORTKEY_CONFIG_ID)

Key Features:
- Environment-aware secret loading (local .env vs production Secret Manager)
- Comprehensive API key validation and secure storage
- Cost estimation parameters for both providers
- Fallback configuration for high availability
- Telegram bot integration support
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
                'PORTKEY_API_KEY',
                'HUGGINGFACE_API_TOKEN'
            ]
            
            # Define optional configuration secrets
            optional_secrets = [
                'TELEGRAM_BOT_TOKEN',
                'TELEGRAM_SECRET_TOKEN',
                'PORTKEY_CONFIG_ID',
                'PORTKEY_BASE_URL'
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
            
            # Load Telegram bot configuration
            self._load_telegram_config()
            
            if missing_secrets:
                logger.warning(f"Missing local secrets: {missing_secrets}")
                logger.info("Copy .env.example to .env and fill in your development keys")
            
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
                'prod-portkey-api-key': 'PORTKEY_API_KEY',
                'prod-huggingface-api-token': 'HUGGINGFACE_API_TOKEN',
                'prod-telegram-bot-token': 'TELEGRAM_BOT_TOKEN',  # Optional for Telegram bot
                'prod-telegram-secret-token': 'TELEGRAM_SECRET_TOKEN',  # Optional for Telegram bot
                'prod-portkey-config-id': 'PORTKEY_CONFIG_ID',  # Optional for routing
                'prod-portkey-base-url': 'PORTKEY_BASE_URL'  # Optional for custom endpoint
            }
            
            # Fetch secrets from Secret Manager
            failed_secrets = []
            optional_production_secrets = [
                'prod-telegram-bot-token', 
                'prod-telegram-secret-token',
                'prod-portkey-config-id',
                'prod-portkey-base-url'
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
            
            # Load LangSmith configuration
            self._load_langsmith_config()
            
            # Load Telegram bot configuration
            self._load_telegram_config()
            
            if failed_secrets:
                error_msg = f"Failed to load critical production secrets: {failed_secrets}"
                logger.critical(error_msg)
                raise RuntimeError(error_msg)
            
            logger.info(f"Successfully loaded {len(self._secrets)} secrets from Google Secret Manager")
            
        except Exception as e:
            error_msg = f"Failed to load production secrets: {e}"
            logger.critical(error_msg)
            raise RuntimeError(error_msg) from e
    

    def _load_telegram_config(self) -> None:
        """
        Load Telegram bot configuration.
        
        Telegram bot configuration is loaded from environment variables and stored
        for easy access. Includes validation for security requirements.
        """
        try:
            # Load Telegram configuration from environment
            telegram_config = {
                'TELEGRAM_BOT_TOKEN': self._secrets.get('TELEGRAM_BOT_TOKEN', ''),
                'TELEGRAM_SECRET_TOKEN': self._secrets.get('TELEGRAM_SECRET_TOKEN', ''),
                'BASE_WEBHOOK_URL': os.getenv('BASE_WEBHOOK_URL', '')
            }
            
            # Validate secret token length for security
            secret_token = telegram_config['TELEGRAM_SECRET_TOKEN']
            if secret_token and len(secret_token) < 32:
                logger.warning("Telegram secret token should be at least 32 characters for security")
            
            # Store Telegram configuration
            self.TELEGRAM_CONFIG = telegram_config
            
            # Determine if Telegram bot is enabled
            bot_token_available = bool(telegram_config['TELEGRAM_BOT_TOKEN'])
            secret_token_available = bool(telegram_config['TELEGRAM_SECRET_TOKEN'])
            webhook_url_available = bool(telegram_config['BASE_WEBHOOK_URL'])
            
            if bot_token_available and secret_token_available and webhook_url_available:
                logger.info("Telegram bot configuration complete and ready")
            elif bot_token_available:
                logger.info("Telegram bot token available but configuration incomplete")
            else:
                logger.info("Telegram bot disabled (no token provided)")
                
        except Exception as e:
            logger.warning(f"Failed to load Telegram configuration: {e}")
            # Set default configuration
            self.TELEGRAM_CONFIG = {
                'TELEGRAM_BOT_TOKEN': '',
                'TELEGRAM_SECRET_TOKEN': '',
                'BASE_WEBHOOK_URL': ''
            }
    
    def _init_model_configs(self) -> None:
        """
        Initialize AI provider configurations for optimal performance and cost.
        
        Uses a dual-provider architecture for best-in-class performance:
        - Hugging Face: Object detection (YOLO models - 100x cheaper, 10x faster)
        - Portkey: Multimodal analysis (LLM flexibility with provider switching)
        
        This configuration ensures API keys are properly loaded and used by
        the respective provider factories.
        """
        # Get API keys from securely loaded secrets
        portkey_api_key = self._secrets.get('PORTKEY_API_KEY')
        portkey_config_id = self._secrets.get('PORTKEY_CONFIG_ID')
        portkey_base_url = self._secrets.get('PORTKEY_BASE_URL')
        huggingface_api_key = self._secrets.get('HUGGINGFACE_API_TOKEN')
        
        # Dual AI Provider Configuration (Best tool for each job)
        self.AI_PROVIDER_CONFIG = {
            'object_detection': {
                'factory_type': 'huggingface',
                'api_key': huggingface_api_key,  # Used by HuggingFaceObjectDetector
                'model': 'hustvl/yolos-tiny',  # Fast, accurate YOLO model
                'provider': 'huggingface',
                'confidence_threshold': 0.7,
                'max_detections': 10,
                'cost_estimate_per_inference': 0.0001,  # ~100x cheaper than GPT-4V
                'fallback': {
                    'model': 'facebook/detr-resnet-50',  # Alternative object detection
                    'cost_estimate_per_inference': 0.0002
                }
            },
            'multimodal_analysis': {
                'factory_type': 'portkey',
                'api_key': portkey_api_key,  # Used by PortkeyMultiModalAnalyzer
                'config_id': portkey_config_id,  # Optional routing configuration
                'base_url': portkey_base_url,  # Optional custom endpoint
                'model': 'gemini-2.5-flash',  # Primary model for analysis
                'provider': 'google',
                'temperature': 0.1,
                'max_tokens': 4000,
                'cost_estimate_per_1k_tokens': 0.001,  # Much cheaper than GPT-4V
                'fallback': {
                    'model': 'gpt-4o-mini',  # 60% cheaper than GPT-3.5
                    'provider': 'openai',
                    'cost_estimate_per_1k_tokens': 0.0015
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
            'DATABASE_PATH': os.getenv('SEGMENTED_POSTER_DB_PATH', 'segmented_poster_hashes.db'),
            'ENABLE_DATABASE_CLEANUP': os.getenv('SEGMENTED_DB_CLEANUP_ENABLED', 'true').lower() == 'true',
            'CLEANUP_DAYS_OLD': int(os.getenv('SEGMENTED_DB_CLEANUP_DAYS', 30)),
            
            # Logging and debugging
            'LOG_DETAILED_METRICS': os.getenv('SEGMENTED_VALIDATION_DETAILED_LOGS', 'false').lower() == 'true',
            'SAVE_ENHANCED_IMAGES_DEBUG': os.getenv('SEGMENTED_SAVE_DEBUG_IMAGES', 'false').lower() == 'true',
            'DEBUG_OUTPUT_DIR': os.getenv('SEGMENTED_DEBUG_OUTPUT_DIR', '/tmp/poster_validation_debug')
        }
        
        # Cost Monitoring Configuration
        self.COST_CONFIG = {
            'monitoring_enabled': True,
            'budget_alerts': True,
            'default_hourly_budget': 10.0,  # USD
            'alert_thresholds': [0.8, 0.9, 1.0]  # 80%, 90%, 100% of budget
        }
    
    # Property accessors for secrets (secure access)
    @property
    def portkey_api_key(self) -> Optional[str]:
        """Get Portkey API key securely."""
        return self._secrets.get('PORTKEY_API_KEY')
    
    @property
    def portkey_config_id(self) -> Optional[str]:
        """Get Portkey config ID securely."""
        return self._secrets.get('PORTKEY_CONFIG_ID')
    
    @property
    def portkey_base_url(self) -> Optional[str]:
        """Get Portkey base URL securely."""
        return self._secrets.get('PORTKEY_BASE_URL')
    
    @property
    def huggingface_api_token(self) -> Optional[str]:
        """Get Hugging Face API token securely for YOLO object detection."""
        return self._secrets.get('HUGGINGFACE_API_TOKEN')
    
    @property
    def telegram_bot_token(self) -> Optional[str]:
        """Get Telegram bot token securely."""
        return self._secrets.get('TELEGRAM_BOT_TOKEN')
    
    @property
    def telegram_secret_token(self) -> Optional[str]:
        """Get Telegram secret token securely."""
        return self._secrets.get('TELEGRAM_SECRET_TOKEN')
    
    @property
    def base_webhook_url(self) -> str:
        """Get base webhook URL."""
        return getattr(self, 'TELEGRAM_CONFIG', {}).get('BASE_WEBHOOK_URL', '')
    
    @property
    def telegram_bot_enabled(self) -> bool:
        """Check if Telegram bot is fully configured."""
        config = getattr(self, 'TELEGRAM_CONFIG', {})
        return all([
            config.get('TELEGRAM_BOT_TOKEN'),
            config.get('TELEGRAM_SECRET_TOKEN'),
            config.get('BASE_WEBHOOK_URL')
        ])
    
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
    def PORTKEY_API_KEY(self) -> Optional[str]:
        return self._settings.portkey_api_key
    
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