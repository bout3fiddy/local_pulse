"""
Strategy Loader - Auto-discovers and loads YAML enrichment strategies

Purpose:
    Automatically discovers event type strategies from YAML files
    and provides type-safe access to enrichment rules.
    
Design:
    - Loads all YAML files from strategies/ directory on initialization
    - Caches strategies in memory for performance
    - Provides fallback to 'general' strategy if event type unknown
    - Thread-safe and reusable across requests
    
Example Usage:
    loader = StrategyLoader()
    strategy = loader.get_strategy('music')
    prompt = strategy.get_consolidation_prompt()
"""

import logging
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml

logger = logging.getLogger(__name__)


class EnrichmentStrategy:
    """
    Represents a loaded enrichment strategy for an event type.
    
    Provides type-safe access to query generation rules and
    consolidation prompts for a specific event type.
    
    @param yaml_data: Loaded YAML data for the strategy
    @type yaml_data: Dict[str, Any]
    """
    
    def __init__(self, yaml_data: Dict[str, Any]):
        """
        Initialize enrichment strategy from YAML data.
        
        @param yaml_data: Strategy configuration from YAML file
        @type yaml_data: Dict[str, Any]
        """
        self.event_type = yaml_data['event_type']
        self.description = yaml_data.get('description', '')
        self.query_generation = yaml_data.get('query_generation', {})
        self.consolidation = yaml_data.get('consolidation', {})
        
        logger.debug(f"Initialized strategy for event_type='{self.event_type}'")
        
    def get_query_config(self, provider: str) -> Dict[str, Any]:
        """
        Get query configuration for a specific provider.
        
        @param provider: Provider name (spotify, google_cse, google_places)
        @type provider: str
        @return: Provider configuration dictionary
        @rtype: Dict[str, Any]
        """
        return self.query_generation.get(provider, {})
    
    def get_consolidation_prompt(self) -> str:
        """
        Get consolidation prompt template for this event type.
        
        @return: Consolidation prompt text
        @rtype: str
        """
        return self.consolidation.get('prompt', '')
    
    def get_relevance_criteria(self) -> Dict[str, Any]:
        """
        Get relevance filtering criteria.
        
        @return: Relevance criteria configuration
        @rtype: Dict[str, Any]
        """
        return self.consolidation.get('relevance_criteria', {})
    
    def is_provider_enabled(self, provider: str, entity_type: Optional[str] = None) -> bool:
        """
        Check if a provider is enabled for this strategy.
        
        @param provider: Provider name (spotify, google_cse, google_places)
        @type provider: str
        @param entity_type: Optional entity type for type-specific restrictions
        @type entity_type: Optional[str]
        @return: True if provider is enabled
        @rtype: bool
        """
        config = self.get_query_config(provider)
        
        # Check if provider is explicitly disabled
        if not config.get('enabled', True):
            logger.debug(f"Provider '{provider}' disabled for event_type='{self.event_type}'")
            return False
            
        # Check entity type restrictions (case-insensitive)
        if entity_type and 'enabled_for_types' in config:
            enabled_types = config['enabled_for_types']
            enabled_types_lower = [t.lower() for t in enabled_types]
            is_enabled = entity_type.lower() in enabled_types_lower
            logger.debug(
                f"Provider '{provider}' for entity_type='{entity_type}': "
                f"{'enabled' if is_enabled else 'disabled'} "
                f"(allowed types: {enabled_types})"
            )
            return is_enabled
            
        return True
    
    def get_query_template(self, provider: str) -> str:
        """
        Get query template for provider.
        
        @param provider: Provider name
        @type provider: str
        @return: Query template string
        @rtype: str
        """
        config = self.get_query_config(provider)
        return config.get('query_template', '')
    
    def should_add_genre_hints(self, provider: str) -> bool:
        """
        Check if genre hints should be added to queries.
        
        @param provider: Provider name
        @type provider: str
        @return: True if genre hints should be added
        @rtype: bool
        """
        config = self.get_query_config(provider)
        return config.get('add_genre_hints', False)
    
    def should_add_location(self, provider: str) -> bool:
        """
        Check if location should be added to queries.
        
        @param provider: Provider name
        @type provider: str
        @return: True if location should be added
        @rtype: bool
        """
        config = self.get_query_config(provider)
        return config.get('add_location', False)
    
    def should_add_movement_tags(self, provider: str) -> bool:
        """
        Check if movement tags should be added to queries (activism).
        
        @param provider: Provider name
        @type provider: str
        @return: True if movement tags should be added
        @rtype: bool
        """
        config = self.get_query_config(provider)
        return config.get('add_movement_tags', False)
    
    def should_add_art_style_tags(self, provider: str) -> bool:
        """
        Check if art style tags should be added to queries.
        
        @param provider: Provider name
        @type provider: str
        @return: True if art style tags should be added
        @rtype: bool
        """
        config = self.get_query_config(provider)
        return config.get('add_art_style_tags', False)


class StrategyLoader:
    """
    Auto-discovers and loads enrichment strategies from YAML files.
    
    Scans the strategies/ directory and loads all .yaml files,
    making them available for enrichment operations.
    
    @param strategies_dir: Directory containing strategy YAML files
    @type strategies_dir: Optional[Path]
    """
    
    def __init__(self, strategies_dir: Optional[Path] = None):
        """
        Initialize strategy loader and load all available strategies.
        
        @param strategies_dir: Optional path to strategies directory
        @type strategies_dir: Optional[Path]
        """
        if strategies_dir is None:
            strategies_dir = Path(__file__).parent / "strategies"
        
        self.strategies_dir = Path(strategies_dir)
        self.strategies: Dict[str, EnrichmentStrategy] = {}
        self._load_all_strategies()
        
    def _load_all_strategies(self) -> None:
        """
        Auto-discover and load all YAML strategy files.
        
        Scans the strategies directory for .yaml files and loads each one.
        Logs errors for files that fail to load but continues loading others.
        """
        if not self.strategies_dir.exists():
            logger.warning(
                f"Strategies directory not found: {self.strategies_dir}. "
                f"No enrichment strategies loaded."
            )
            return
        
        yaml_files = list(self.strategies_dir.glob("*.yaml"))
        
        if not yaml_files:
            logger.warning(f"No YAML files found in {self.strategies_dir}")
            return
        
        logger.info(f"Loading enrichment strategies from {self.strategies_dir}")
        
        for yaml_file in yaml_files:
            try:
                with open(yaml_file, 'r', encoding='utf-8') as f:
                    data = yaml.safe_load(f)
                    
                    if not data or 'event_type' not in data:
                        logger.error(
                            f"Invalid strategy file {yaml_file.name}: "
                            f"missing 'event_type' field"
                        )
                        continue
                    
                    strategy = EnrichmentStrategy(data)
                    self.strategies[strategy.event_type] = strategy
                    logger.info(
                        f"✅ Loaded strategy: {strategy.event_type} "
                        f"from {yaml_file.name}"
                    )
                    
            except yaml.YAMLError as e:
                logger.error(f"Failed to parse YAML in {yaml_file}: {e}")
            except Exception as e:
                logger.error(f"Failed to load strategy {yaml_file}: {e}")
        
        logger.info(
            f"Loaded {len(self.strategies)} enrichment strategies: "
            f"{', '.join(self.strategies.keys())}"
        )
    
    def get_strategy(self, event_type: str) -> EnrichmentStrategy:
        """
        Get strategy for event type, fallback to 'general' if not found.
        
        @param event_type: Event type identifier
        @type event_type: str
        @return: Enrichment strategy for the event type
        @rtype: EnrichmentStrategy
        @raises ValueError: If no strategy found and no general fallback exists
        """
        strategy = self.strategies.get(event_type)
        
        if strategy is None:
            logger.warning(
                f"No strategy found for event_type='{event_type}', "
                f"falling back to 'general'"
            )
            strategy = self.strategies.get('general')
            
        if strategy is None:
            available = ', '.join(self.strategies.keys()) if self.strategies else 'none'
            raise ValueError(
                f"No general fallback strategy available. "
                f"Available strategies: {available}"
            )
            
        return strategy
    
    def available_event_types(self) -> List[str]:
        """
        List all available event types.
        
        @return: List of event type identifiers
        @rtype: List[str]
        """
        return list(self.strategies.keys())
    
    def has_strategy(self, event_type: str) -> bool:
        """
        Check if a strategy exists for the given event type.
        
        @param event_type: Event type identifier
        @type event_type: str
        @return: True if strategy exists
        @rtype: bool
        """
        return event_type in self.strategies
    
    def reload_strategies(self) -> None:
        """
        Reload all strategies from disk.
        
        Useful for development when strategy files are modified.
        """
        logger.info("Reloading all enrichment strategies")
        self.strategies.clear()
        self._load_all_strategies()

