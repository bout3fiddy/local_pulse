"""
Schema definitions for De Onderbuik v2.
Provides type-safe Pydantic models for agent inputs/outputs.
"""

from .agent_schemas import (
    # Common types
    EnrichmentLevel,
    EntityType,
    ProcessingStatus,
    Entity,
    CostBreakdown,
    
    # Agent schemas
    ImageProcessorInput,
    ImageProcessorOutput,
    EntityEnricherInput,
    EntityEnricherOutput,
    QueryProcessorInput,
    QueryProcessorOutput,
    
    # Workflow schemas
    WorkflowTrigger,
    WorkflowStep,
    WorkflowOutput,
    
    # Utilities
    validate_schema,
    get_schema_for_agent
)

__all__ = [
    # Common types
    "EnrichmentLevel",
    "EntityType", 
    "ProcessingStatus",
    "Entity",
    "CostBreakdown",
    
    # Agent schemas
    "ImageProcessorInput",
    "ImageProcessorOutput",
    "EntityEnricherInput", 
    "EntityEnricherOutput",
    "QueryProcessorInput",
    "QueryProcessorOutput",
    
    # Workflow schemas
    "WorkflowTrigger",
    "WorkflowStep", 
    "WorkflowOutput",
    
    # Utilities
    "validate_schema",
    "get_schema_for_agent"
]
