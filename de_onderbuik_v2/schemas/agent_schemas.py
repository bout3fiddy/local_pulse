"""
Schema definitions for De Onderbuik v2 agents.
Replaces verbose YAML schema definitions with type-safe Pydantic models.
"""

from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field, field_validator
from enum import Enum
from datetime import datetime


# ============================================================================
# Common Enums and Base Models
# ============================================================================

class EnrichmentLevel(str, Enum):
    """Enrichment level options."""
    BASIC = "basic"
    STANDARD = "standard"
    COMPREHENSIVE = "comprehensive"


class EntityType(str, Enum):
    """Named entity types."""
    PERSON = "PERSON"
    ORGANIZATION = "ORGANIZATION"
    LOCATION = "LOCATION"
    EVENT = "EVENT"
    DATE = "DATE"
    GENRE = "GENRE"
    PRICE = "PRICE"


class ProcessingStatus(str, Enum):
    """Processing status options."""
    SUCCESS = "success"
    PARTIAL = "partial"
    FAILED = "failed"
    DUPLICATE_FOUND = "duplicate_found"
    ERROR = "error"


class Entity(BaseModel):
    """Named entity model."""
    name: str = Field(..., min_length=1, max_length=200)
    type: EntityType
    role: Optional[str] = None
    confidence: float = Field(0.5, ge=0.0, le=1.0)
    context: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = {}


class CostBreakdown(BaseModel):
    """Cost tracking model."""
    total_cost_usd: float = Field(0.0, ge=0.0)
    openrouter_cost: float = Field(0.0, ge=0.0)
    tavily_cost: float = Field(0.0, ge=0.0)
    serpapi_cost: float = Field(0.0, ge=0.0)
    firestore_cost: float = Field(0.0, ge=0.0)
    replicate_cost: float = Field(0.0, ge=0.0)
    vertex_ai_cost: float = Field(0.0, ge=0.0)


# ============================================================================
# Image Processor Agent Schemas
# ============================================================================

class ImageProcessorInput(BaseModel):
    """Input schema for Image Processing Agent."""
    image_path: str = Field(..., pattern=r"^.+\.(jpg|jpeg|png|webp|tiff)$")
    image_bytes: Optional[bytes] = None
    enrichment_level: EnrichmentLevel = EnrichmentLevel.STANDARD
    force_reprocess: bool = False
    
    @field_validator('image_path')
    @classmethod
    def validate_image_path(cls, v):
        """Ensure image path is valid."""
        if not v:
            raise ValueError("image_path must be provided")
        return v


class ImageProcessorOutput(BaseModel):
    """Output schema for Image Processing Agent."""
    status: ProcessingStatus
    event_id: str
    is_duplicate: bool = False
    extracted_entities: List[Entity] = []
    processing_metadata: Dict[str, Any] = {}
    similarity_score: Optional[float] = None
    cost_breakdown: Optional[CostBreakdown] = None
    processing_time_ms: float = Field(0.0, ge=0.0)
    cache_hit: bool = False


# ============================================================================
# Entity Enricher Agent Schemas
# ============================================================================

class EntityEnricherInput(BaseModel):
    """Input schema for Entity Enrichment Agent."""
    event_id: str = Field(..., pattern=r"^[a-zA-Z0-9_-]+$")
    entities: List[Entity] = Field(..., min_length=1, max_length=50)
    enrichment_level: EnrichmentLevel = EnrichmentLevel.STANDARD
    perceptual_hash: Optional[str] = None
    force_refresh: bool = False


class EnrichmentMetadata(BaseModel):
    """Enrichment metadata model."""
    spotify_ids: List[str] = []
    instagram_handles: List[str] = []
    websites: List[str] = []
    knowledge_graph_ids: List[str] = []
    description: Optional[str] = None
    confidence_scores: Dict[str, float] = {}
    source_quality: Dict[str, float] = {}
    entity_relationships: List[Dict[str, Any]] = []


class ProcessingSummary(BaseModel):
    """Processing summary model."""
    entities_processed: int = 0
    entities_enriched: int = 0
    search_queries_executed: int = 0
    total_search_results: int = 0
    processing_time_ms: float = 0.0
    cost_breakdown: CostBreakdown = Field(default_factory=CostBreakdown)


class EntityEnricherOutput(BaseModel):
    """Output schema for Entity Enrichment Agent."""
    enriched_event_id: str
    enrichment_status: ProcessingStatus
    processing_summary: ProcessingSummary
    enrichment_metadata: EnrichmentMetadata
    errors: List[Dict[str, Any]] = []


# ============================================================================
# Query Processor Agent Schemas
# ============================================================================

class QueryIntent(str, Enum):
    """Query intent types."""
    STRUCTURED = "structured"
    SEMANTIC = "semantic"
    ENTITY_LOOKUP = "entity_lookup"
    HYBRID = "hybrid"


class ResponseFormat(str, Enum):
    """Response format options."""
    CONVERSATIONAL = "conversational"
    STRUCTURED = "structured"
    MINIMAL = "minimal"


class UserContext(BaseModel):
    """User context for query processing."""
    location: Optional[str] = None
    preferences: Optional[Dict[str, Any]] = {}
    conversation_history: List[str] = []
    session_id: Optional[str] = None


class QueryProcessorInput(BaseModel):
    """Input schema for Query Processing Agent."""
    user_query: str = Field(..., min_length=1, max_length=500)
    limit: int = Field(10, ge=1, le=100)
    include_metadata: bool = False
    user_context: Optional[UserContext] = None
    response_format: ResponseFormat = ResponseFormat.CONVERSATIONAL
    language: str = Field("en", pattern=r"^(en|nl)$")


class EventResult(BaseModel):
    """Event result model."""
    event_id: str
    event_name: str
    date: datetime
    venue: Dict[str, Any]
    entities: List[Entity]
    relevance_score: float = Field(0.0, ge=0.0, le=1.0)
    metadata: Optional[Dict[str, Any]] = None


class QueryMetadata(BaseModel):
    """Query processing metadata."""
    query_type: QueryIntent
    parsing_confidence: float = Field(0.0, ge=0.0, le=1.0)
    total_results_found: int = 0
    search_strategy_used: str = ""
    processing_time_ms: float = 0.0


class QueryProcessorOutput(BaseModel):
    """Output schema for Query Processing Agent."""
    results: List[EventResult] = []
    query_metadata: QueryMetadata
    response_text: Optional[str] = None
    suggestions: List[str] = []
    conversation_context: Optional[Dict[str, Any]] = None
    cost_breakdown: Optional[CostBreakdown] = None


# ============================================================================
# Workflow Schemas
# ============================================================================

class WorkflowTrigger(BaseModel):
    """Workflow trigger model."""
    event: str
    condition: Optional[str] = None
    payload: Dict[str, Any] = {}


class WorkflowStep(BaseModel):
    """Workflow step model."""
    name: str
    tool: Optional[str] = None
    type: Optional[str] = None  # condition, parallel, sub_workflow, event
    inputs: Dict[str, Any] = {}
    outputs: Dict[str, Any] = {}
    condition: Optional[str] = None
    error_handler: Optional[Dict[str, Any]] = None


class WorkflowOutput(BaseModel):
    """Generic workflow output model."""
    status: ProcessingStatus
    steps_executed: List[str] = []
    final_output: Dict[str, Any] = {}
    errors: List[Dict[str, Any]] = []
    processing_time_ms: float = 0.0
    cost_breakdown: Optional[CostBreakdown] = None


# ============================================================================
# Validation Helpers
# ============================================================================

def validate_schema(data: dict, schema_class: BaseModel) -> tuple[bool, Optional[str]]:
    """
    Validate data against a schema.
    
    Returns:
        Tuple of (is_valid, error_message)
    """
    try:
        schema_class(**data)
        return True, None
    except Exception as e:
        return False, str(e)


def get_schema_for_agent(agent_name: str, schema_type: str = "input") -> BaseModel:
    """
    Get the appropriate schema class for an agent.
    
    Args:
        agent_name: Name of the agent
        schema_type: "input" or "output"
        
    Returns:
        The appropriate Pydantic model class
    """
    schema_map = {
        "image_processor": {
            "input": ImageProcessorInput,
            "output": ImageProcessorOutput
        },
        "entity_enricher": {
            "input": EntityEnricherInput,
            "output": EntityEnricherOutput
        },
        "query_processor": {
            "input": QueryProcessorInput,
            "output": QueryProcessorOutput
        }
    }
    
    agent_key = agent_name.lower().replace(" ", "_").replace("agent", "").strip("_")
    
    if agent_key in schema_map and schema_type in schema_map[agent_key]:
        return schema_map[agent_key][schema_type]
    
    raise ValueError(f"No schema found for agent '{agent_name}' with type '{schema_type}'")
