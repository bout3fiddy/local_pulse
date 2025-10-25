"""
Feed In Service Configuration

Purpose:
    Load and validate configuration from environment variables.
    Current implementation: Telegram Bot
"""

import os
from typing import Optional


class Config:
    """
    Configuration for Telegram bot service.
    
    @ivar TELEGRAM_BOT_TOKEN: Telegram Bot API token
    @type TELEGRAM_BOT_TOKEN: str
    
    @ivar INGESTION_API_URL: URL of the ingestion API
    @type INGESTION_API_URL: str
    
    @ivar WEBHOOK_URL: Public webhook URL (auto-set by Cloud Run)
    @type WEBHOOK_URL: Optional[str]
    
    @ivar PORT: Server port
    @type PORT: int
    
    @ivar LOG_LEVEL: Logging level
    @type LOG_LEVEL: str
    """
    
    def __init__(self):
        """Initialize configuration from environment variables."""
        self.TELEGRAM_BOT_TOKEN = self._get_required("TELEGRAM_BOT_TOKEN")
        self.INGESTION_API_URL = self._get_required("INGESTION_API_URL")
        self.WEBHOOK_URL = os.getenv("WEBHOOK_URL")  # Optional, can be auto-detected
        self.PORT = int(os.getenv("PORT", "8080"))
        self.LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
        
    def _get_required(self, key: str) -> str:
        """
        Get required environment variable.
        
        @param key: Environment variable name
        @type key: str
        
        @return: Environment variable value
        @rtype: str
        
        @raise ValueError: If environment variable is not set
        """
        value = os.getenv(key)
        if not value:
            raise ValueError(f"Missing required environment variable: {key}")
        return value
    
    @property
    def telegram_api_base_url(self) -> str:
        """
        Get Telegram Bot API base URL.
        
        @return: Base URL for Telegram Bot API
        @rtype: str
        """
        return f"https://api.telegram.org/bot{self.TELEGRAM_BOT_TOKEN}"
    
    def validate(self) -> None:
        """
        Validate configuration.
        
        @raise ValueError: If configuration is invalid
        """
        if not self.TELEGRAM_BOT_TOKEN:
            raise ValueError("TELEGRAM_BOT_TOKEN is required")
        
        if not self.INGESTION_API_URL:
            raise ValueError("INGESTION_API_URL is required")
        
        if not self.INGESTION_API_URL.startswith("http"):
            raise ValueError("INGESTION_API_URL must start with http:// or https://")


# Global config instance (lazily initialized)
_config = None


def get_config() -> Config:
    """
    Get or create the global configuration instance.
    
    @return: Configuration instance
    @rtype: Config
    """
    global _config
    if _config is None:
        _config = Config()
    return _config

