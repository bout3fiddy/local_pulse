"""
Configuration management for de_onderbuik system.

This module provides centralized configuration loading, validation, and access
with support for environment variable overrides and default values.
"""

import os
import yaml
from pathlib import Path
from typing import Dict, Any, Optional, Union
from dataclasses import dataclass, field

try:
    from dotenv import load_dotenv
    DOTENV_AVAILABLE = True
except ImportError:
    DOTENV_AVAILABLE = False

from de_onderbuik.utils.logging_config import get_logger

logger = get_logger(__name__)


@dataclass
class SearchConfig:
    """Search provider configuration."""
    provider: str = "tavily"
    tavily_max_results: int = 5
    tavily_search_depth: str = "basic"
    serpapi_max_results: int = 5
    serpapi_gl: str = "us"
    serpapi_hl: str = "en"
    serpapi_country: str = "netherlands"
    fallback_enabled: bool = True
    min_results_threshold: int = 2
    music_data_threshold: int = 3


@dataclass
class LLMConfig:
    """LLM configuration."""
    provider: str = "openrouter"
    base_url: str = "https://openrouter.ai/api/v1"
    multimodal_model: str = "google/gemini-2.5-flash-lite"
    synthesis_model: str = "google/gemini-2.5-flash-lite"
    query_builder_model: str = "google/gemini-2.5-flash-lite"
    max_tokens: int = 800
    temperature: float = 0.3
    timeout_seconds: float = 30.0
    max_description_words: int = 150
    max_biography_words: int = 200
    retry_attempts: int = 2
    json_validation: bool = True


@dataclass
class ImageConfig:
    """Image processing configuration."""
    max_size_mb: int = 10
    min_dimension: int = 300
    max_dimension: int = 4096
    supported_formats: list = field(default_factory=lambda: ["JPEG", "PNG", "JPG", "MPO", "WebP"])
    similarity_threshold: int = 5
    similarity_algorithm: str = "phash"
    detection_model: str = "grounding-dino"
    confidence_threshold: float = 0.3
    max_detections: int = 10


@dataclass
class PerformanceConfig:
    """Performance and rate limiting configuration."""
    default_timeout: float = 30.0
    search_timeout: float = 15.0
    llm_timeout: float = 30.0
    image_processing_timeout: float = 60.0
    planning_timeout: float = 15.0
    tavily_delay: float = 0.3
    openrouter_delay: float = 0.5
    parallel_requests: int = 5
    max_context_tokens: int = 8000
    token_warning_threshold: int = 6000
    cache_enabled: bool = True
    cache_ttl_hours: int = 24
    cache_max_size_mb: int = 100


@dataclass
class CostConfig:
    """Cost management configuration."""
    daily_limit: float = 10.0
    per_request_limit: float = 1.0
    warning_threshold: float = 0.8
    prefer_cache: bool = True
    batch_requests: bool = True
    max_batch_size: int = 10
    cost_aware_provider_selection: bool = True


@dataclass
class DeOnderbuikConfig:
    """Main configuration container."""
    search: SearchConfig = field(default_factory=SearchConfig)
    llm: LLMConfig = field(default_factory=LLMConfig)
    image: ImageConfig = field(default_factory=ImageConfig)
    performance: PerformanceConfig = field(default_factory=PerformanceConfig)
    cost: CostConfig = field(default_factory=CostConfig)
    
    # API Keys (from environment)
    tavily_api_key: Optional[str] = None
    serpapi_api_key: Optional[str] = None
    openrouter_api_key: Optional[str] = None
    replicate_api_key: Optional[str] = None


class ConfigManager:
    """
    Centralized configuration manager for de_onderbuik system.
    
    Loads configuration from YAML file with environment variable overrides.
    """
    
    _instance: Optional['ConfigManager'] = None
    _config: Optional[DeOnderbuikConfig] = None
    
    def __new__(cls) -> 'ConfigManager':
        """Singleton pattern implementation."""
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance
    
    def __init__(self):
        """Initialize configuration manager."""
        if self._config is None:
            self._config = self._load_config()
    
    @property
    def config(self) -> DeOnderbuikConfig:
        """Get the current configuration."""
        return self._config
    
    def _load_config(self) -> DeOnderbuikConfig:
        """Load configuration from YAML file and environment variables."""
        # Load .env file if available
        self._load_dotenv_file()
        
        # Find config file
        config_path = self._find_config_file()
        
        # Load YAML config
        yaml_config = self._load_yaml_config(config_path)
        
        # Create config objects
        config = DeOnderbuikConfig(
            search=self._create_search_config(yaml_config.get('search', {})),
            llm=self._create_llm_config(yaml_config.get('llm', {})),
            image=self._create_image_config(yaml_config.get('image', {})),
            performance=self._create_performance_config(yaml_config.get('performance', {})),
            cost=self._create_cost_config(yaml_config.get('cost', {})),
        )
        
        # Load API keys from environment (with typo handling)
        config.tavily_api_key = os.getenv('TAVILY_API_KEY')
        config.serpapi_api_key = self._get_serpapi_key()
        config.openrouter_api_key = os.getenv('OPENROUTER_API_KEY')
        config.replicate_api_key = os.getenv('REPLICATE_API_KEY')
        
        # Configure centralized logging
        self._configure_logging(yaml_config)
        
        logger.info(f"Configuration loaded from {config_path}")
        return config
    
    def _load_dotenv_file(self) -> None:
        """Load .env file if available."""
        if not DOTENV_AVAILABLE:
            return
            
        # Look for .env file in current directory and parent directories
        current_dir = Path.cwd()
        for path in [current_dir, current_dir.parent, current_dir.parent.parent]:
            env_file = path / ".env"
            if env_file.exists():
                load_dotenv(env_file)
                logger.info(f"Loaded environment variables from {env_file}")
                return
                
        # Also check the project root (where this file is located)
        project_root = Path(__file__).parent.parent.parent
        env_file = project_root / ".env"
        if env_file.exists():
            load_dotenv(env_file)
            logger.info(f"Loaded environment variables from {env_file}")
    
    def _get_serpapi_key(self) -> Optional[str]:
        """Get SerpApi key, handling common typos."""
        # Try the correct spelling first
        api_key = os.getenv('SERP_API_KEY')
        if api_key:
            return api_key
            
        # Try common typos
        typos = ['SERP_API_KEy', 'SERPAPI_KEY', 'SERP_API_key', 'SERPAPI_API_KEY']
        for typo in typos:
            api_key = os.getenv(typo)
            if api_key:
                logger.warning(f"Found SerpApi key under typo '{typo}', consider fixing to 'SERP_API_KEY'")
                return api_key
                
        return None
    
    def _find_config_file(self) -> Path:
        """Find the configuration file."""
        # Check environment variable first
        config_path = os.getenv('DE_ONDERBUIK_CONFIG')
        if config_path and Path(config_path).exists():
            return Path(config_path)
        
        # Check current directory and parent directories
        current_dir = Path(__file__).parent
        for path in [current_dir, current_dir.parent, current_dir.parent.parent]:
            config_file = path / "config.yaml"
            if config_file.exists():
                return config_file
        
        # Default to config in same directory as this file
        default_path = Path(__file__).parent / "config.yaml"
        if not default_path.exists():
            logger.warning(f"Config file not found, will use defaults. Looked for: {default_path}")
        
        return default_path
    
    def _load_yaml_config(self, config_path: Path) -> Dict[str, Any]:
        """Load YAML configuration file."""
        if not config_path.exists():
            logger.warning(f"Config file {config_path} not found, using defaults")
            return {}
        
        try:
            with open(config_path, 'r', encoding='utf-8') as f:
                return yaml.safe_load(f) or {}
        except Exception as e:
            logger.error(f"Error loading config from {config_path}: {e}")
            return {}
    
    def _create_search_config(self, yaml_config: Dict[str, Any]) -> SearchConfig:
        """Create search configuration with environment overrides."""
        return SearchConfig(
            provider=self._get_config_value(
                'SEARCH_PROVIDER', 
                yaml_config.get('provider', 'tavily')
            ),
            tavily_max_results=int(self._get_config_value(
                'TAVILY_MAX_RESULTS',
                yaml_config.get('tavily', {}).get('max_results', 5)
            )),
            tavily_search_depth=self._get_config_value(
                'TAVILY_SEARCH_DEPTH',
                yaml_config.get('tavily', {}).get('search_depth', 'basic')
            ),
            serpapi_max_results=int(self._get_config_value(
                'SERPAPI_MAX_RESULTS',
                yaml_config.get('serpapi', {}).get('max_results', 5)
            )),
            serpapi_gl=self._get_config_value(
                'SERPAPI_GL',
                yaml_config.get('serpapi', {}).get('gl', 'us')
            ),
            serpapi_hl=self._get_config_value(
                'SERPAPI_HL',
                yaml_config.get('serpapi', {}).get('hl', 'en')
            ),
            serpapi_country=self._get_config_value(
                'SERPAPI_COUNTRY',
                yaml_config.get('serpapi', {}).get('country', 'netherlands')
            ),
            fallback_enabled=self._get_bool_config_value(
                'SEARCH_FALLBACK_ENABLED',
                yaml_config.get('fallback', {}).get('enabled', True)
            ),
            min_results_threshold=int(self._get_config_value(
                'SEARCH_MIN_RESULTS_THRESHOLD',
                yaml_config.get('fallback', {}).get('min_results_threshold', 2)
            )),
            music_data_threshold=int(self._get_config_value(
                'SEARCH_MUSIC_DATA_THRESHOLD',
                yaml_config.get('fallback', {}).get('music_data_threshold', 3)
            ))
        )
    
    def _create_llm_config(self, yaml_config: Dict[str, Any]) -> LLMConfig:
        """Create LLM configuration with environment overrides."""
        return LLMConfig(
            provider=self._get_config_value(
                'LLM_PROVIDER',
                yaml_config.get('provider', 'openrouter')
            ),
            base_url=self._get_config_value(
                'OPENROUTER_BASE_URL',
                yaml_config.get('base_url', 'https://openrouter.ai/api/v1')
            ),
            multimodal_model=self._get_config_value(
                'OPENROUTER_MULTIMODAL_MODEL',
                yaml_config.get('models', {}).get('multimodal', 'google/gemini-2.5-flash-lite')
            ),
            synthesis_model=self._get_config_value(
                'OPENROUTER_SYNTHESIS_MODEL',
                yaml_config.get('models', {}).get('synthesis', 'google/gemini-2.5-flash-lite')
            ),
            query_builder_model=self._get_config_value(
                'OPENROUTER_QUERY_BUILDER_MODEL',
                yaml_config.get('models', {}).get('query_builder', 'google/gemini-2.5-flash-lite')
            ),
            max_tokens=int(self._get_config_value(
                'LLM_MAX_TOKENS',
                yaml_config.get('generation', {}).get('max_tokens', 800)
            )),
            temperature=float(self._get_config_value(
                'LLM_TEMPERATURE',
                yaml_config.get('generation', {}).get('temperature', 0.3)
            )),
            timeout_seconds=float(self._get_config_value(
                'LLM_TIMEOUT_SECONDS',
                yaml_config.get('generation', {}).get('timeout_seconds', 30.0)
            )),
            max_description_words=int(self._get_config_value(
                'LLM_MAX_DESCRIPTION_WORDS',
                yaml_config.get('synthesis', {}).get('max_description_words', 150)
            )),
            max_biography_words=int(self._get_config_value(
                'LLM_MAX_BIOGRAPHY_WORDS',
                yaml_config.get('synthesis', {}).get('max_biography_words', 200)
            )),
            retry_attempts=int(self._get_config_value(
                'LLM_RETRY_ATTEMPTS',
                yaml_config.get('synthesis', {}).get('retry_attempts', 2)
            )),
            json_validation=self._get_bool_config_value(
                'LLM_JSON_VALIDATION',
                yaml_config.get('synthesis', {}).get('json_validation', True)
            )
        )
    
    def _create_image_config(self, yaml_config: Dict[str, Any]) -> ImageConfig:
        """Create image configuration with environment overrides."""
        return ImageConfig(
            max_size_mb=int(self._get_config_value(
                'MAX_IMAGE_SIZE_MB',
                yaml_config.get('validation', {}).get('max_size_mb', 10)
            )),
            min_dimension=int(self._get_config_value(
                'MIN_IMAGE_DIMENSION',
                yaml_config.get('validation', {}).get('min_dimension', 300)
            )),
            max_dimension=int(self._get_config_value(
                'MAX_IMAGE_DIMENSION',
                yaml_config.get('validation', {}).get('max_dimension', 4096)
            )),
            similarity_threshold=int(self._get_config_value(
                'PHASH_SIMILARITY_THRESHOLD',
                yaml_config.get('similarity', {}).get('threshold', 5)
            )),
            similarity_algorithm=self._get_config_value(
                'IMAGE_SIMILARITY_ALGORITHM',
                yaml_config.get('similarity', {}).get('algorithm', 'phash')
            ),
            detection_model=self._get_config_value(
                'REPLICATE_DETECTION_MODEL',
                yaml_config.get('detection', {}).get('model', 'grounding-dino')
            ),
            confidence_threshold=float(self._get_config_value(
                'IMAGE_CONFIDENCE_THRESHOLD',
                yaml_config.get('detection', {}).get('confidence_threshold', 0.3)
            )),
            max_detections=int(self._get_config_value(
                'IMAGE_MAX_DETECTIONS',
                yaml_config.get('detection', {}).get('max_detections', 10)
            ))
        )
    
    def _create_performance_config(self, yaml_config: Dict[str, Any]) -> PerformanceConfig:
        """Create performance configuration with environment overrides."""
        return PerformanceConfig(
            default_timeout=float(self._get_config_value(
                'DEFAULT_TIMEOUT',
                yaml_config.get('timeouts', {}).get('default', 30.0)
            )),
            search_timeout=float(self._get_config_value(
                'SEARCH_TIMEOUT',
                yaml_config.get('timeouts', {}).get('search', 15.0)
            )),
            llm_timeout=float(self._get_config_value(
                'LLM_TIMEOUT',
                yaml_config.get('timeouts', {}).get('llm', 30.0)
            )),
            image_processing_timeout=float(self._get_config_value(
                'IMAGE_PROCESSING_TIMEOUT',
                yaml_config.get('timeouts', {}).get('image_processing', 60.0)
            )),
            planning_timeout=float(self._get_config_value(
                'PLANNING_TIMEOUT',
                yaml_config.get('timeouts', {}).get('planning', 15.0)
            )),
            tavily_delay=float(self._get_config_value(
                'TAVILY_RATE_LIMIT_DELAY',
                yaml_config.get('rate_limits', {}).get('tavily_delay', 0.3)
            )),
            openrouter_delay=float(self._get_config_value(
                'OPENROUTER_RATE_LIMIT_DELAY',
                yaml_config.get('rate_limits', {}).get('openrouter_delay', 0.5)
            )),
            parallel_requests=int(self._get_config_value(
                'MAX_PARALLEL_REQUESTS',
                yaml_config.get('rate_limits', {}).get('parallel_requests', 5)
            )),
            max_context_tokens=int(self._get_config_value(
                'MAX_CONTEXT_TOKENS',
                yaml_config.get('tokens', {}).get('max_context', 8000)
            )),
            token_warning_threshold=int(self._get_config_value(
                'TOKEN_WARNING_THRESHOLD',
                yaml_config.get('tokens', {}).get('warning_threshold', 6000)
            )),
            cache_enabled=self._get_bool_config_value(
                'CACHE_ENABLED',
                yaml_config.get('cache', {}).get('enabled', True)
            ),
            cache_ttl_hours=int(self._get_config_value(
                'CACHE_TTL_HOURS',
                yaml_config.get('cache', {}).get('ttl_hours', 24)
            )),
            cache_max_size_mb=int(self._get_config_value(
                'CACHE_MAX_SIZE_MB',
                yaml_config.get('cache', {}).get('max_size_mb', 100)
            ))
        )
    
    def _create_cost_config(self, yaml_config: Dict[str, Any]) -> CostConfig:
        """Create cost configuration with environment overrides."""
        return CostConfig(
            daily_limit=float(self._get_config_value(
                'DAILY_COST_LIMIT',
                yaml_config.get('budget', {}).get('daily_limit', 10.0)
            )),
            per_request_limit=float(self._get_config_value(
                'PER_REQUEST_COST_LIMIT',
                yaml_config.get('budget', {}).get('per_request_limit', 1.0)
            )),
            warning_threshold=float(self._get_config_value(
                'COST_WARNING_THRESHOLD',
                yaml_config.get('budget', {}).get('warning_threshold', 0.8)
            )),
            prefer_cache=self._get_bool_config_value(
                'PREFER_CACHE',
                yaml_config.get('optimization', {}).get('prefer_cache', True)
            ),
            batch_requests=self._get_bool_config_value(
                'BATCH_REQUESTS',
                yaml_config.get('optimization', {}).get('batch_requests', True)
            ),
            max_batch_size=int(self._get_config_value(
                'MAX_BATCH_SIZE',
                yaml_config.get('optimization', {}).get('max_batch_size', 10)
            )),
            cost_aware_provider_selection=self._get_bool_config_value(
                'COST_AWARE_PROVIDER_SELECTION',
                yaml_config.get('optimization', {}).get('cost_aware_provider_selection', True)
            )
        )
    
    def _configure_logging(self, yaml_config: Dict[str, Any]) -> None:
        """Configure centralized logging from YAML configuration."""
        from de_onderbuik.utils.logging_config import configure_from_config
        configure_from_config(yaml_config)
    
    def _get_config_value(self, env_key: str, default_value: Union[str, int, float]) -> Union[str, int, float]:
        """Get configuration value with environment variable override."""
        env_value = os.getenv(env_key)
        if env_value is not None:
            # Try to preserve type
            if isinstance(default_value, int):
                try:
                    return int(env_value)
                except ValueError:
                    pass
            elif isinstance(default_value, float):
                try:
                    return float(env_value)
                except ValueError:
                    pass
            return env_value
        return default_value
    
    def _get_bool_config_value(self, env_key: str, default_value: bool) -> bool:
        """Get boolean configuration value with environment variable override."""
        env_value = os.getenv(env_key)
        if env_value is not None:
            return env_value.lower() in ('true', '1', 'yes', 'on', 'enabled')
        return default_value
    
    def get_search_provider_config(self) -> Dict[str, Any]:
        """Get configuration for the selected search provider."""
        provider = self.config.search.provider
        
        if provider == "tavily":
            config = {
                "api_key": self.config.tavily_api_key,
                "max_results": self.config.search.tavily_max_results,
                "search_depth": self.config.search.tavily_search_depth
            }
            if not config["api_key"]:
                logger.warning("Tavily API key not found. Set TAVILY_API_KEY environment variable.")
            return config
            
        elif provider == "serpapi":
            config = {
                "api_key": self.config.serpapi_api_key,
                "max_results": self.config.search.serpapi_max_results,
                "gl": self.config.search.serpapi_gl,
                "hl": self.config.search.serpapi_hl,
                "country": self.config.search.serpapi_country
            }
            if not config["api_key"]:
                logger.warning("SerpApi API key not found. Set SERP_API_KEY environment variable.")
            return config
            
        else:
            raise ValueError(f"Unknown search provider: {provider}")
    
    def reload_config(self) -> None:
        """Reload configuration from file."""
        self._config = self._load_config()
        logger.info("Configuration reloaded")


# Global configuration instance
config_manager = ConfigManager()


def get_config() -> DeOnderbuikConfig:
    """Get the global configuration instance."""
    return config_manager.config


def get_search_provider_config() -> Dict[str, Any]:
    """Get configuration for the current search provider."""
    return config_manager.get_search_provider_config()