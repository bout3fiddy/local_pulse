"""
Agent input/output schemas for MCP server endpoints.

These schemas define the structure of API requests and responses,
ensuring type safety and clear contracts for agent interactions.
"""

from typing import List, Dict, Any, Optional
from datetime import datetime
from pydantic import BaseModel, Field, validator


class ResearchInput(BaseModel):
    """Input schema for research agent endpoint."""
    
    query: str = Field(
        ...,
        description="The research query or question about events, venues, or artists",
        json_schema_extra={"example": "What jazz concerts are happening this weekend at Paradiso?"}
    )
    
    max_results: int = Field(
        default=10,
        ge=1,
        le=50,
        description="Maximum number of results to return"
    )
    
    include_enrichment: bool = Field(
        default=True,
        description="Whether to enrich results with venue and artist details"
    )
    
    search_web: bool = Field(
        default=True,
        description="Whether to search the web for additional information"
    )
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "query": "Find me electronic music events with international DJs next month",
                "max_results": 5,
                "include_enrichment": True,
                "search_web": True
            }
        }
    }


class ResearchOutput(BaseModel):
    """Output schema for research agent endpoint."""
    
    success: bool = Field(
        description="Whether the research was completed successfully"
    )
    
    response: str = Field(
        description="The synthesized research response"
    )
    
    events_found: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="List of events discovered during research"
    )
    
    sources: List[str] = Field(
        default_factory=list,
        description="Sources used for the research (database, web, etc.)"
    )
    
    metadata: Dict[str, Any] = Field(
        default_factory=dict,
        description="Additional metadata about the research process"
    )
    
    processing_time: float = Field(
        description="Time taken to complete the research in seconds"
    )
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "success": True,
                "response": "I found 3 electronic music events next month featuring international DJs...",
                "events_found": [
                    {
                        "eventName": "Techno Titans",
                        "venue": "Melkweg",
                        "date": "2024-02-15",
                        "artists": ["Carl Cox", "Charlotte de Witte"]
                    }
                ],
                "sources": ["database", "web_search"],
                "metadata": {
                    "tools_used": ["search_events", "enrich_event", "web_search"],
                    "total_tool_calls": 5
                },
                "processing_time": 3.45
            }
        }
    }


class EventDiscoveryInput(BaseModel):
    """Input schema for event discovery agent endpoint."""
    
    query: str = Field(
        ...,
        description="Natural language query about events",
        json_schema_extra={"example": "Show me free outdoor concerts this summer"}
    )
    
    image_url: Optional[str] = Field(
        default=None,
        description="URL of a poster image to analyze"
    )
    
    filters: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Optional pre-parsed filters to apply"
    )
    
    conversation_id: Optional[str] = Field(
        default=None,
        description="ID for maintaining conversation context"
    )
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "query": "What's happening tonight?",
                "filters": {
                    "date_range": ["2024-01-20", "2024-01-20"],
                    "price_range": [0, 50]
                }
            }
        }
    }


class EventDiscoveryOutput(BaseModel):
    """Output schema for event discovery agent endpoint."""
    
    success: bool = Field(
        description="Whether the discovery was successful"
    )
    
    message: str = Field(
        description="Conversational response about the discovered events"
    )
    
    events: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="List of discovered events"
    )
    
    filters_applied: Dict[str, Any] = Field(
        default_factory=dict,
        description="Filters that were applied to the search"
    )
    
    suggestions: List[str] = Field(
        default_factory=list,
        description="Suggestions for follow-up queries"
    )
    
    conversation_id: Optional[str] = Field(
        default=None,
        description="Conversation ID for context maintenance"
    )
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "success": True,
                "message": "I found 5 events happening tonight! Here are the highlights...",
                "events": [
                    {
                        "eventName": "Jazz Night",
                        "venue": "Bimhuis",
                        "time": "20:00"
                    }
                ],
                "filters_applied": {
                    "date": "2024-01-20"
                },
                "suggestions": [
                    "Would you like to see events for tomorrow?",
                    "Interested in specific music genres?"
                ],
                "conversation_id": "conv_123456"
            }
        }
    }


class AgentError(BaseModel):
    """Error schema for agent endpoints."""
    
    error: str = Field(
        description="Error message"
    )
    
    error_type: str = Field(
        description="Type of error (validation, processing, etc.)"
    )
    
    details: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Additional error details"
    )
    
    timestamp: datetime = Field(
        default_factory=datetime.utcnow,
        description="When the error occurred"
    )
    
    request_id: Optional[str] = Field(
        default=None,
        description="Request ID for debugging"
    )
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "error": "Failed to process query",
                "error_type": "processing_error",
                "details": {
                    "tool": "search_events",
                    "reason": "Database connection timeout"
                },
                "timestamp": "2024-01-20T10:30:00Z",
                "request_id": "req_abc123"
            }
        }
    }


class HealthCheckResponse(BaseModel):
    """Health check response schema."""
    
    status: str = Field(
        description="Service status"
    )
    
    version: str = Field(
        description="API version"
    )
    
    agents_available: List[str] = Field(
        description="List of available agent endpoints"
    )
    
    timestamp: datetime = Field(
        default_factory=datetime.utcnow,
        description="Current server time"
    )
