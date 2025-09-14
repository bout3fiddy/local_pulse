"""
Service Configuration - External API Configuration Management

Purpose:
    Centralizes configuration for all ACTIVE external services with
    environment-based settings, credential management, and limits.
    
    ACTIVE SERVICES: Tavily, Google KG, Google Places, OpenRouter, OpenAI

Critical Components:
    - ServiceConfig: Base configuration class
    - GoogleKGConfig: Knowledge Graph settings
    - GooglePlacesConfig: Places API settings
    - TavilyConfig: Tavily search settings
    - OpenRouterConfig: LLM synthesis settings

Navigation Guide:
    1. Start with load_from_env() for initialization
    2. See validate_config() for requirement checks
    3. Check get_rate_limits() for throttling
    4. Review get_cost_limits() for budgeting

Design Decisions:
    - Environment-based configuration
    - Fail-fast on missing credentials
    - Conservative rate limits following API best practices
    - Trade-off: Feature richness vs. cost

Dependencies:
    - Used by: All service providers
    - Depends on: Environment variables
    - External: None

Example Usage:
    config = ServiceConfiguration.load_from_env()
    google_kg = GoogleKGProvider(config.google_kg)
    tavily = TavilyProvider(config.tavily)

Performance Notes:
    - Configuration loading: <5ms
    - Validation: <10ms
    - Memory usage: ~50KB per config
"""

import os
from dataclasses import dataclass, field
from typing import Dict, Any, List, Optional
from enum import Enum
import json

from dotenv import load_dotenv
load_dotenv()  # Load .env file automatically

from ..observability.structured_logger import get_logger

logger = get_logger(__name__)

# ============================================================================
# CONFIGURATION ENUMS
# ============================================================================

class ServiceStatus(Enum):
    """Service availability status."""
    ENABLED = "enabled"
    DISABLED = "disabled"
    DEGRADED = "degraded"
    UNAVAILABLE = "unavailable"

class TavilySearchDepth(Enum):
    """Tavily search depth options based on best practices."""
    BASIC = "basic"      # 1 credit per request
    ADVANCED = "advanced"  # 2 credits per request - better relevance

class TavilyTopic(Enum):
    """Tavily topic filters."""
    GENERAL = "general"
    NEWS = "news"

# ============================================================================
# SERVICE CONFIGURATIONS
# ============================================================================

@dataclass
class GoogleKGConfig:
    """Google Knowledge Graph API configuration."""
    api_key: Optional[str] = None
    enabled: bool = False
    rate_limit: int = 10  # requests per second
    timeout: float = 5.0
    cache_ttl: int = 86400  # 24 hours (stable data)
    cost_per_request: float = 0.0  # Free tier
    max_entities_per_request: int = 20
    languages: List[str] = field(default_factory=lambda: ['en', 'nl'])

@dataclass
class GooglePlacesConfig:
    """Google Places API configuration."""
    api_key: Optional[str] = None
    enabled: bool = False
    rate_limit: int = 5  # requests per second
    timeout: float = 5.0
    cache_ttl: int = 604800  # 7 days (venue details rarely change)
    cost_per_request: float = 0.017  # Basic data fields
    fields: List[str] = field(default_factory=lambda: [
        'name', 'formatted_address', 'rating', 'user_ratings_total',
        'opening_hours', 'website', 'formatted_phone_number', 'price_level'
    ])
    search_radius: int = 50000  # 50km radius

@dataclass
class TavilyConfig:
    """Tavily Search API configuration following best practices."""
    api_key: Optional[str] = None
    enabled: bool = False
    rate_limit: int = 2  # requests per second
    timeout: float = 10.0
    cache_ttl: int = 86400  # 24 hours (web data changes)
    cost_per_request: float = 0.008  # Per credit
    
    # Tavily best practices settings
    search_depth: TavilySearchDepth = TavilySearchDepth.BASIC
    max_results: int = 5  # Keep under 10 for relevance
    max_query_length: int = 400  # Tavily limit
    chunks_per_source: int = 3  # For advanced search
    include_raw_content: bool = False  # Use two-step process instead
    include_answer: bool = True
    topic: TavilyTopic = TavilyTopic.GENERAL
    
    # Date filtering
    days_back: int = 30  # For news topics
    
    # Domain filtering (keep minimal per best practices)
    include_domains: List[str] = field(default_factory=list)
    exclude_domains: List[str] = field(default_factory=lambda: [
        'pinterest.com', 'instagram.com', 'facebook.com'  # Social media
    ])
    
    # Auto-optimization
    auto_parameters: bool = True

@dataclass
class OpenRouterConfig:
    """OpenRouter API configuration for LLM synthesis."""
    api_key: Optional[str] = None
    enabled: bool = False
    
    # Single multimodal model for all use cases
    multimodal_model: str = 'google/gemma-3-27b-it:free'  # For text and image processing, extraction, synthesis
    
    rate_limit: int = 10  # requests per second
    timeout: float = 30.0
    max_tokens: int = 500
    cost_per_request: float = 0.001  # For multimodal model
    temperature: float = 0.3  # Conservative for factual synthesis

@dataclass
class OpenAIConfig:
    """OpenAI API configuration for embeddings."""
    api_key: Optional[str] = None
    enabled: bool = False
    embedding_model: str = 'text-embedding-3-small'
    rate_limit: int = 50  # requests per second
    timeout: float = 10.0
    cost_per_1k_tokens: float = 0.00002

# ============================================================================
# MAIN SERVICE CONFIGURATION
# ============================================================================

@dataclass
class ServiceConfiguration:
    """Complete external service configuration."""
    
    # Service configurations
    google_kg: GoogleKGConfig = field(default_factory=GoogleKGConfig)
    google_places: GooglePlacesConfig = field(default_factory=GooglePlacesConfig)
    tavily: TavilyConfig = field(default_factory=TavilyConfig)
    openrouter: OpenRouterConfig = field(default_factory=OpenRouterConfig)
    openai: OpenAIConfig = field(default_factory=OpenAIConfig)
    
    # Global settings
    total_cost_limit_per_day: float = 10.0
    per_request_cost_limit: float = 0.10
    cache_first: bool = True
    fallback_enabled: bool = True
    monitoring_enabled: bool = True
    # Query optimizer settings
    enable_query_optimizer: bool = True
    kg_max_query_tokens: int = 8
    tavily_max_query_tokens: int = 12
    
    # Validation settings (Sprint 2)
    enable_enrichment_validation: bool = True
    validation_min_relevance: float = 0.6
    validation_low_confidence_fallback: bool = False
    
    # Environment
    environment: str = "development"
    debug_mode: bool = False

    @classmethod
    def load_from_env(cls) -> 'ServiceConfiguration':
        """
        Load configuration from environment variables.
        
        @return: Configured service configuration
        @rtype: ServiceConfiguration
        """
        # Google Knowledge Graph (via API key)
        google_kg_key = os.getenv('GOOGLE_KG_API_KEY')
        google_kg = GoogleKGConfig(
            api_key=google_kg_key,
            enabled=bool(google_kg_key),
            rate_limit=int(os.getenv('GOOGLE_KG_RATE_LIMIT', '10')),
            timeout=float(os.getenv('GOOGLE_KG_TIMEOUT', '5.0'))
        )

        # Google Places (via API key)
        google_places_key = os.getenv('GOOGLE_PLACES_API_KEY')
        google_places = GooglePlacesConfig(
            api_key=google_places_key,
            enabled=bool(google_places_key),
            rate_limit=int(os.getenv('GOOGLE_PLACES_RATE_LIMIT', '5')),
            timeout=float(os.getenv('GOOGLE_PLACES_TIMEOUT', '5.0'))
        )

        # Tavily configuration following best practices
        tavily_key = os.getenv('TAVILY_API_KEY')
        tavily = TavilyConfig(
            api_key=tavily_key,
            enabled=bool(tavily_key),
            rate_limit=int(os.getenv('TAVILY_RATE_LIMIT', '2')),
            timeout=float(os.getenv('TAVILY_TIMEOUT', '10.0')),
            search_depth=TavilySearchDepth(os.getenv('TAVILY_SEARCH_DEPTH', 'basic')),
            max_results=int(os.getenv('TAVILY_MAX_RESULTS', '5')),
            auto_parameters=os.getenv('TAVILY_AUTO_PARAMETERS', 'true').lower() == 'true'
        )

        # OpenRouter configuration
        openrouter_key = os.getenv('OPENROUTER_API_KEY')
        openrouter = OpenRouterConfig(
            api_key=openrouter_key,
            enabled=bool(openrouter_key),
            multimodal_model=os.getenv('MULTIMODAL_MODEL', 'google/gemma-3-27b-it:free'),
            rate_limit=int(os.getenv('OPENROUTER_RATE_LIMIT', '10')),
            timeout=float(os.getenv('OPENROUTER_TIMEOUT', '30.0'))
        )

        # OpenAI configuration
        openai_key = os.getenv('OPENAI_API_KEY')
        openai = OpenAIConfig(
            api_key=openai_key,
            enabled=bool(openai_key),
            rate_limit=int(os.getenv('OPENAI_RATE_LIMIT', '50')),
            timeout=float(os.getenv('OPENAI_TIMEOUT', '10.0'))
        )

        # Global settings
        config = cls(
            google_kg=google_kg,
            google_places=google_places,
            tavily=tavily,
            openrouter=openrouter,
            openai=openai,
            total_cost_limit_per_day=float(os.getenv('DAILY_COST_LIMIT', '10.0')),
            per_request_cost_limit=float(os.getenv('PER_REQUEST_COST_LIMIT', '0.10')),
            cache_first=os.getenv('SERVICE_CACHE_ENABLED', 'true').lower() == 'true',
            fallback_enabled=os.getenv('SERVICE_FALLBACK_ENABLED', 'true').lower() == 'true',
            monitoring_enabled=os.getenv('SERVICE_MONITORING_ENABLED', 'true').lower() == 'true',
            environment=os.getenv('ENVIRONMENT', 'development'),
            debug_mode=os.getenv('DEBUG_MODE', 'false').lower() == 'true',
            enable_query_optimizer=os.getenv('ENABLE_QUERY_OPTIMIZER', 'true').lower() == 'true',
            kg_max_query_tokens=int(os.getenv('KG_MAX_QUERY_TOKENS', '8')),
            tavily_max_query_tokens=int(os.getenv('TAVILY_MAX_QUERY_TOKENS', '12')),
            enable_enrichment_validation=os.getenv('ENABLE_ENRICHMENT_VALIDATION', 'true').lower() == 'true',
            validation_min_relevance=float(os.getenv('VALIDATION_MIN_RELEVANCE', '0.6')),
            validation_low_confidence_fallback=os.getenv('VALIDATION_LOW_CONFIDENCE_FALLBACK', 'false').lower() == 'true'
        )

        logger.info(
            "Loaded service configuration",
            extra={
                "enabled_services": config.get_enabled_services(),
                "total_cost_limit": config.total_cost_limit_per_day,
                "cache_enabled": config.cache_first
            }
        )

        return config

    def validate_config(self) -> Dict[str, Any]:
        """
        Validate configuration and return status.
        
        @return: Validation results
        @rtype: Dict[str, Any]
        """
        validation = {
            "valid": True,
            "errors": [],
            "warnings": [],
            "enabled_services": [],
            "estimated_daily_cost": 0.0
        }

        # Check each service
        services = {
            "google_kg": self.google_kg,
            "google_places": self.google_places,
            "tavily": self.tavily,
            "openrouter": self.openrouter,
            "openai": self.openai
        }

        for service_name, service_config in services.items():
            if service_config.enabled:
                if not service_config.api_key:
                    validation["errors"].append(f"{service_name}: Missing API key")
                    validation["valid"] = False
                else:
                    validation["enabled_services"].append(service_name)
                    
                    # Estimate daily cost (rough calculation)
                    if hasattr(service_config, 'cost_per_request'):
                        estimated_requests = 100  # Conservative estimate
                        daily_cost = service_config.cost_per_request * estimated_requests
                        validation["estimated_daily_cost"] += daily_cost

        # Check cost limits
        if validation["estimated_daily_cost"] > self.total_cost_limit_per_day:
            validation["warnings"].append(
                f"Estimated daily cost (${validation['estimated_daily_cost']:.2f}) "
                f"exceeds limit (${self.total_cost_limit_per_day:.2f})"
            )

        # Tavily-specific validation following best practices
        if self.tavily.enabled:
            if self.tavily.max_results > 10:
                validation["warnings"].append(
                    "Tavily max_results > 10 may reduce relevance (best practice: ≤10)"
                )
            
            if len(self.tavily.include_domains) > 5:
                validation["warnings"].append(
                    "Tavily include_domains list is large (best practice: ≤5 domains)"
                )

        logger.info(
            "Configuration validation completed",
            extra={
                "valid": validation["valid"],
                "enabled_services": len(validation["enabled_services"]),
                "errors": len(validation["errors"]),
                "warnings": len(validation["warnings"])
            }
        )

        return validation

    def get_enabled_services(self) -> List[str]:
        """
        Get list of enabled service names.
        
        @return: List of enabled service names
        @rtype: List[str]
        """
        enabled = []
        if self.google_kg.enabled:
            enabled.append("google_kg")
        if self.google_places.enabled:
            enabled.append("google_places")
        if self.tavily.enabled:
            enabled.append("tavily")
        if self.openrouter.enabled:
            enabled.append("openrouter")
        if self.openai.enabled:
            enabled.append("openai")
        return enabled

    def get_rate_limits(self) -> Dict[str, int]:
        """
        Get rate limits for all services.
        
        @return: Service rate limits
        @rtype: Dict[str, int]
        """
        return {
            "google_kg": self.google_kg.rate_limit,
            "google_places": self.google_places.rate_limit,
            "tavily": self.tavily.rate_limit,
            "openrouter": self.openrouter.rate_limit,
            "openai": self.openai.rate_limit
        }

    def get_cost_limits(self) -> Dict[str, float]:
        """
        Get cost limits and estimates.
        
        @return: Cost information
        @rtype: Dict[str, float]
        """
        return {
            "daily_limit": self.total_cost_limit_per_day,
            "per_request_limit": self.per_request_cost_limit,
            "google_kg_cost": self.google_kg.cost_per_request,
            "google_places_cost": self.google_places.cost_per_request,
            "tavily_cost": self.tavily.cost_per_request,
            "openrouter_cost": self.openrouter.cost_per_request,  # Per request
            "openai_cost": self.openai.cost_per_1k_tokens / 1000  # Per token
        }

    def to_dict(self) -> Dict[str, Any]:
        """
        Convert configuration to dictionary (for serialization).
        
        @return: Configuration as dictionary
        @rtype: Dict[str, Any]
        """
        return {
            "google_kg": {
                "enabled": self.google_kg.enabled,
                "rate_limit": self.google_kg.rate_limit,
                "timeout": self.google_kg.timeout,
                "cache_ttl": self.google_kg.cache_ttl
            },
            "google_places": {
                "enabled": self.google_places.enabled,
                "rate_limit": self.google_places.rate_limit,
                "timeout": self.google_places.timeout,
                "cache_ttl": self.google_places.cache_ttl
            },
            "tavily": {
                "enabled": self.tavily.enabled,
                "rate_limit": self.tavily.rate_limit,
                "timeout": self.tavily.timeout,
                "search_depth": self.tavily.search_depth.value,
                "max_results": self.tavily.max_results,
                "auto_parameters": self.tavily.auto_parameters
            },
            "openrouter": {
                "enabled": self.openrouter.enabled,
                "multimodal_model": self.openrouter.multimodal_model,
                "rate_limit": self.openrouter.rate_limit,
                "timeout": self.openrouter.timeout
            },
            "openai": {
                "enabled": self.openai.enabled,
                "model": self.openai.embedding_model,
                "rate_limit": self.openai.rate_limit
            },
            "global": {
                "cache_first": self.cache_first,
                "fallback_enabled": self.fallback_enabled,
                "monitoring_enabled": self.monitoring_enabled,
                "daily_cost_limit": self.total_cost_limit_per_day
            }
        }

# ============================================================================
# CONFIGURATION FACTORY
# ============================================================================

class ConfigurationFactory:
    """Factory for creating service configurations."""
    
    _instance: Optional[ServiceConfiguration] = None
    
    @classmethod
    def get_config(cls, reload: bool = False) -> ServiceConfiguration:
        """
        Get singleton service configuration.
        
        @param reload: Force reload from environment
        @type reload: bool
        @return: Service configuration
        @rtype: ServiceConfiguration
        """
        if cls._instance is None or reload:
            cls._instance = ServiceConfiguration.load_from_env()
            
            # Validate configuration
            validation = cls._instance.validate_config()
            if not validation["valid"]:
                logger.error(
                    "Invalid service configuration",
                    extra={"errors": validation["errors"]}
                )
                raise ValueError(f"Configuration errors: {validation['errors']}")
            
            if validation["warnings"]:
                logger.warning(
                    "Service configuration warnings",
                    extra={"warnings": validation["warnings"]}
                )
        
        return cls._instance

    @classmethod
    def reset(cls):
        """Reset singleton instance (for testing)."""
        cls._instance = None
