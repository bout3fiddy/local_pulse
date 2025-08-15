"""
Secure Configuration Management System

This module provides a unified configuration system that abstracts secret loading
for both local development (.env files) and production (Google Secret Manager).
Implements zero hardcoded secrets and environment parity principles.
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
            
            # Define required secrets
            required_secrets = [
                'GOOGLE_API_KEY',
                'REPLICATE_API_TOKEN',
                'HUGGINGFACE_API_TOKEN'
            ]
            
            # Define optional configuration secrets
            optional_secrets = [
                'LANGCHAIN_API_KEY',
                'TELEGRAM_BOT_TOKEN',
                'TELEGRAM_SECRET_TOKEN'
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
            
            # Load LangSmith configuration
            self._load_langsmith_config()
            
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
                'prod-google-api-key': 'GOOGLE_API_KEY',
                'prod-replicate-api-token': 'REPLICATE_API_TOKEN',
                'prod-huggingface-api-token': 'HUGGINGFACE_API_TOKEN',
                'prod-langchain-api-key': 'LANGCHAIN_API_KEY',  # Optional for observability
                'prod-telegram-bot-token': 'TELEGRAM_BOT_TOKEN',  # Optional for Telegram bot
                'prod-telegram-secret-token': 'TELEGRAM_SECRET_TOKEN'  # Optional for Telegram bot
            }
            
            # Fetch secrets from Secret Manager
            failed_secrets = []
            optional_production_secrets = [
                'prod-langchain-api-key', 
                'prod-telegram-bot-token', 
                'prod-telegram-secret-token'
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
    
    def _load_langsmith_config(self) -> None:
        """
        Load LangSmith observability configuration.
        
        LangSmith configuration is loaded from environment variables and stored
        for easy access. These variables are also automatically detected by the
        LangSmith SDK when present in the environment.
        """
        try:
            # Load LangSmith configuration from environment
            langsmith_config = {
                'LANGCHAIN_TRACING_V2': os.getenv('LANGCHAIN_TRACING_V2', 'false'),
                'LANGCHAIN_ENDPOINT': os.getenv('LANGCHAIN_ENDPOINT', 'https://api.smith.langchain.com'),
                'LANGCHAIN_PROJECT': os.getenv('LANGCHAIN_PROJECT', 'Event Poster Pipeline'),
                'LANGCHAIN_API_KEY': self._secrets.get('LANGCHAIN_API_KEY', '')
            }
            
            # Store LangSmith configuration
            self.LANGSMITH_CONFIG = langsmith_config
            
            # Set environment variables for LangSmith SDK auto-detection
            for key, value in langsmith_config.items():
                if value:  # Only set non-empty values
                    os.environ[key] = str(value)
            
            # Determine if tracing is enabled
            tracing_enabled = langsmith_config['LANGCHAIN_TRACING_V2'].lower() == 'true'
            api_key_available = bool(langsmith_config['LANGCHAIN_API_KEY'])
            
            if tracing_enabled and api_key_available:
                logger.info(f"LangSmith tracing enabled for project: {langsmith_config['LANGCHAIN_PROJECT']}")
            elif tracing_enabled and not api_key_available:
                logger.warning("LangSmith tracing enabled but API key not available")
            else:
                logger.info("LangSmith tracing disabled")
                
        except Exception as e:
            logger.warning(f"Failed to load LangSmith configuration: {e}")
            # Set default configuration
            self.LANGSMITH_CONFIG = {
                'LANGCHAIN_TRACING_V2': 'false',
                'LANGCHAIN_ENDPOINT': 'https://api.smith.langchain.com',
                'LANGCHAIN_PROJECT': 'Event Poster Pipeline',
                'LANGCHAIN_API_KEY': ''
            }
    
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
        Initialize model configurations using loaded secrets.
        
        This method creates the model configuration dictionaries that were
        previously hardcoded, now using securely loaded API tokens.
        """
        # Get API tokens (may be None if not loaded)
        replicate_token = self._secrets.get('REPLICATE_API_TOKEN')
        huggingface_token = self._secrets.get('HUGGINGFACE_API_TOKEN')
        
        # YOLO Model Configurations
        self.YOLO_MODELS = {
        'replicate': {
            'endpoint': 'https://api.replicate.com/v1/predictions',
            'model_id': 'ultralytics/yolov9:6b31e1b9b25d29ebc1cc0d51f5d41131c0d26148e3e03b423d73f664b0e665003',
            'headers': {
                    'Authorization': f'Token {replicate_token}' if replicate_token else '',
                'Content-Type': 'application/json'
            }
        },
        'huggingface': {
            'endpoint': 'https://api-inference.huggingface.co/models/ultralytics/yolov9',
            'headers': {
                    'Authorization': f'Bearer {huggingface_token}' if huggingface_token else '',
                'Content-Type': 'application/json'
            }
        }
    }
    
        # TrOCR Model Configurations
        self.TROCR_MODELS = {
        'replicate': {
            'endpoint': 'https://api.replicate.com/v1/predictions',
            'model_id': 'microsoft/trocr-base-handwritten:1c93a3e3bdc1a15b433d8340c0f3b0d6f2d0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0',
            'headers': {
                    'Authorization': f'Token {replicate_token}' if replicate_token else '',
                'Content-Type': 'application/json'
            }
        },
        'huggingface': {
            'endpoint': 'https://api-inference.huggingface.co/models/microsoft/trocr-base-handwritten',
            'headers': {
                    'Authorization': f'Bearer {huggingface_token}' if huggingface_token else '',
                'Content-Type': 'application/json'
            }
        }
    }
    
        # Pipeline Configuration
        self.PIPELINE_CONFIG = {
            'poster_detection': {
                'confidence_threshold': 0.7,
                'max_detections': 10,
                'preferred_provider': 'replicate'
            },
            'ocr': {
                'preferred_provider': 'replicate',
                'enhance_before_ocr': True
            },
            'validation': {
                'min_confidence': 0.6,
                'required_fields': ['title', 'date']
            }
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
    def google_api_key(self) -> Optional[str]:
        """Get Google API key securely."""
        return self._secrets.get('GOOGLE_API_KEY')
    
    @property
    def replicate_api_token(self) -> Optional[str]:
        """Get Replicate API token securely."""
        return self._secrets.get('REPLICATE_API_TOKEN')
    
    @property
    def huggingface_api_token(self) -> Optional[str]:
        """Get Hugging Face API token securely."""
        return self._secrets.get('HUGGINGFACE_API_TOKEN')
    
    @property
    def langchain_api_key(self) -> Optional[str]:
        """Get LangChain API key securely."""
        return self._secrets.get('LANGCHAIN_API_KEY')
    
    @property
    def langsmith_tracing_enabled(self) -> bool:
        """Check if LangSmith tracing is enabled."""
        return getattr(self, 'LANGSMITH_CONFIG', {}).get('LANGCHAIN_TRACING_V2', 'false').lower() == 'true'
    
    @property
    def langsmith_project(self) -> str:
        """Get LangSmith project name."""
        return getattr(self, 'LANGSMITH_CONFIG', {}).get('LANGCHAIN_PROJECT', 'Event Poster Pipeline')
    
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
    
    This class provides the same interface as the old Config class
    but delegates to the new secure Settings system.
    """
    
    def __init__(self):
        self._settings = get_settings()
    
    @property
    def GOOGLE_API_KEY(self) -> Optional[str]:
        return self._settings.google_api_key
    
    @property
    def REPLICATE_API_TOKEN(self) -> Optional[str]:
        return self._settings.replicate_api_token
    
    @property
    def HUGGINGFACE_API_TOKEN(self) -> Optional[str]:
        return self._settings.huggingface_api_token
    
    @property
    def YOLO_MODELS(self) -> Dict[str, Any]:
        return self._settings.YOLO_MODELS
    
    @property
    def TROCR_MODELS(self) -> Dict[str, Any]:
        return self._settings.TROCR_MODELS
    
    @property
    def PIPELINE_CONFIG(self) -> Dict[str, Any]:
        return self._settings.PIPELINE_CONFIG


# Create instances for easy import
settings = get_settings()
config = Config()  # For backward compatibility