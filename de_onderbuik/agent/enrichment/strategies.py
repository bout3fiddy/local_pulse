"""
Core strategy interface and enrichment plan for the plan-and-execute architecture.

This module defines the foundational components for the new enrichment system:
- EnrichmentPlan: Holds a list of enrichment steps to execute
- BaseEnrichmentStrategy: Abstract interface for all enrichment strategies
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Dict, Any, List
import logging
from de_onderbuik.utils.logging_config import get_logger

logger = get_logger(__name__)


@dataclass
class EnrichmentStep:
    """
    Represents a single enrichment step in the plan.
    
    Attributes:
        entity_name: Name of the entity to enrich (e.g., "Martin Garrix", "Paradiso")
        entity_type: Type of entity (e.g., "artist", "venue", "instructor")
        strategies: List of strategy names to apply (e.g., ["web_search", "llm_synthesis"])
        context: Additional context for the enrichment (location, event type, etc.)
        priority: Priority level (1=highest, 5=lowest) for execution ordering
    """
    entity_name: str
    entity_type: str
    strategies: List[str]
    context: Dict[str, Any] = field(default_factory=dict)
    priority: int = 3


@dataclass
class EnrichmentPlan:
    """
    Holds a complete enrichment plan with multiple steps.
    
    This is the core data structure that planners create and the execution
    engine processes. It contains all the steps needed to enrich an event.
    
    Attributes:
        steps: List of enrichment steps to execute
        event_type: Type of event this plan is for (e.g., "workshop", "music_event")
        metadata: Additional metadata about the plan (creation time, planner used, etc.)
    """
    steps: List[EnrichmentStep] = field(default_factory=list)
    event_type: str = "unknown"
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def add_step(self, entity_name: str, entity_type: str, strategies: List[str], 
                 context: Dict[str, Any] = None, priority: int = 3) -> None:
        """
        Add an enrichment step to the plan.
        
        Args:
            entity_name: Name of the entity to enrich
            entity_type: Type of entity
            strategies: List of strategy names to apply
            context: Additional context for enrichment
            priority: Priority level for execution ordering
        """
        step = EnrichmentStep(
            entity_name=entity_name,
            entity_type=entity_type,
            strategies=strategies,
            context=context or {},
            priority=priority
        )
        self.steps.append(step)
    
    def get_steps_by_priority(self) -> List[EnrichmentStep]:
        """
        Get steps sorted by priority (highest priority first).
        
        Returns:
            List of steps sorted by priority
        """
        return sorted(self.steps, key=lambda step: step.priority)
    
    def get_steps_by_entity_type(self, entity_type: str) -> List[EnrichmentStep]:
        """
        Get all steps for a specific entity type.
        
        Args:
            entity_type: The entity type to filter by
            
        Returns:
            List of steps for the specified entity type
        """
        return [step for step in self.steps if step.entity_type == entity_type]
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert the plan to a dictionary for serialization."""
        return {
            'steps': [
                {
                    'entity_name': step.entity_name,
                    'entity_type': step.entity_type,
                    'strategies': step.strategies,
                    'context': step.context,
                    'priority': step.priority
                }
                for step in self.steps
            ],
            'event_type': self.event_type,
            'metadata': self.metadata
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'EnrichmentPlan':
        """Create an EnrichmentPlan from a dictionary."""
        plan = cls(
            event_type=data.get('event_type', 'unknown'),
            metadata=data.get('metadata', {})
        )
        
        for step_data in data.get('steps', []):
            plan.add_step(
                entity_name=step_data['entity_name'],
                entity_type=step_data['entity_type'],
                strategies=step_data['strategies'],
                context=step_data.get('context', {}),
                priority=step_data.get('priority', 3)
            )
        
        return plan
    
    def __len__(self) -> int:
        """Return the number of steps in the plan."""
        return len(self.steps)
    
    def __bool__(self) -> bool:
        """Return True if the plan has steps."""
        return len(self.steps) > 0


class BaseEnrichmentStrategy(ABC):
    """
    Abstract base class for all enrichment strategies.
    
    Each strategy represents a specific way to gather and process information
    about an entity (e.g., web search, API calls, LLM synthesis).
    """
    
    @property
    @abstractmethod
    def strategy_name(self) -> str:
        """
        Return the unique name identifier for this strategy.
        
        Returns:
            String identifier for the strategy (e.g., "web_search", "llm_synthesis")
        """
        pass
    
    @abstractmethod
    async def execute(self, entity_name: str, context: Dict[str, Any]) -> Dict[str, Any]:
        """
        Execute the enrichment strategy for a given entity.
        
        Args:
            entity_name: Name of the entity to enrich
            context: Additional context information for the enrichment
            
        Returns:
            Dictionary containing the enriched data from this strategy
            
        Raises:
            Exception: If the strategy execution fails
        """
        pass
    
    def validate_context(self, context: Dict[str, Any]) -> bool:
        """
        Validate that the context contains required information for this strategy.
        
        Args:
            context: Context dictionary to validate
            
        Returns:
            True if context is valid, False otherwise
        """
        # Default implementation - strategies can override for specific validation
        return True
    
    def get_required_context_keys(self) -> List[str]:
        """
        Get list of required context keys for this strategy.
        
        Returns:
            List of required context keys
        """
        # Default implementation - strategies can override
        return []
    
    def __str__(self) -> str:
        """String representation of the strategy."""
        return f"{self.__class__.__name__}(name='{self.strategy_name}')"
    
    def __repr__(self) -> str:
        """Detailed string representation of the strategy."""
        return self.__str__()


class StrategyExecutionError(Exception):
    """
    Exception raised when a strategy execution fails.
    
    Attributes:
        strategy_name: Name of the strategy that failed
        entity_name: Name of the entity being enriched
        original_error: The original exception that caused the failure
    """
    
    def __init__(self, strategy_name: str, entity_name: str, original_error: Exception):
        self.strategy_name = strategy_name
        self.entity_name = entity_name
        self.original_error = original_error
        
        message = f"Strategy '{strategy_name}' failed for entity '{entity_name}': {original_error}"
        super().__init__(message)


class StrategyRegistry:
    """
    Registry for managing available enrichment strategies.
    
    This class provides a centralized way to register and retrieve
    enrichment strategies by name.
    """
    
    def __init__(self):
        self._strategies: Dict[str, BaseEnrichmentStrategy] = {}
    
    def register(self, strategy: BaseEnrichmentStrategy) -> None:
        """
        Register a strategy in the registry.
        
        Args:
            strategy: The strategy instance to register
        """
        self._strategies[strategy.strategy_name] = strategy
        logger.info(f"Registered enrichment strategy: {strategy.strategy_name}")
    
    def get(self, strategy_name: str) -> BaseEnrichmentStrategy:
        """
        Get a strategy by name.
        
        Args:
            strategy_name: Name of the strategy to retrieve
            
        Returns:
            The strategy instance
            
        Raises:
            KeyError: If the strategy is not registered
        """
        if strategy_name not in self._strategies:
            available = list(self._strategies.keys())
            raise KeyError(f"Strategy '{strategy_name}' not found. Available: {available}")
        
        return self._strategies[strategy_name]
    
    def list_strategies(self) -> List[str]:
        """
        Get list of all registered strategy names.
        
        Returns:
            List of strategy names
        """
        return list(self._strategies.keys())
    
    def is_registered(self, strategy_name: str) -> bool:
        """
        Check if a strategy is registered.
        
        Args:
            strategy_name: Name of the strategy to check
            
        Returns:
            True if registered, False otherwise
        """
        return strategy_name in self._strategies


# Global strategy registry instance
strategy_registry = StrategyRegistry()
