# core/contracts/prompts.py

"""
Prompt contracts - prompts as public interface contracts.

Following the principle that "Prompts are Public Contracts",
all LLM prompts are defined here as the critical interface
between our system and AI models.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import Enum
from typing import Any, Dict, List, Optional


class PromptPurpose(Enum):
    """Purpose of the prompt in the system."""
    EXTRACTION = "extraction"          # Extract structured data
    CLASSIFICATION = "classification"  # Classify queries
    GENERATION = "generation"          # Generate responses
    TRANSLATION = "translation"        # Translate text
    ENRICHMENT = "enrichment"         # Enrich entities

@dataclass
class PromptTemplate:
    """
    Prompt template as a contract.

    Prompts MUST be at file top in implementation.
    Prompts MUST be auditable and versioned.
    Prompts MUST include expected input/output format.
    """
    name: str
    purpose: PromptPurpose
    template: str
    input_schema: dict[str, Any]  # Expected input format
    output_schema: dict[str, Any]  # Expected output format
    model_requirements: dict[str, Any]  # Min model capabilities
    version: str = "1.0.0"

    def format(self, **kwargs) -> str:
        """Format template with provided values."""
        return self.template.format(**kwargs)

class PromptRegistry(ABC):
    """Registry for all system prompts."""

    @abstractmethod
    def register(
        self,
        prompt: PromptTemplate
    ) -> None:
        """Register a prompt template."""
        pass

    @abstractmethod
    def get(
        self,
        name: str,
        version: Optional[str] = None  # noqa: ARG002
    ) -> PromptTemplate:
        """Get prompt by name and optional version."""
        pass

    @abstractmethod
    def list_prompts(
        self,
        purpose: Optional[PromptPurpose] = None  # noqa: ARG002
    ) -> list[PromptTemplate]:
        """List all prompts, optionally filtered by purpose."""
        pass

# Example prompt definitions (would be in separate files)

QUERY_CLASSIFIER_PROMPT = PromptTemplate(
    name="query_classifier",
    purpose=PromptPurpose.CLASSIFICATION,
    template="""
    Classify the following query into one of these categories:
    - GREETING: Simple greeting or small talk
    - SIMPLE_STRUCTURED: Query with clear date/location/venue
    - COMPLEX_SEMANTIC: Abstract query about vibes/feelings

    Query: {query}

    Respond with only the category name.
    """,
    input_schema={"query": "string"},
    output_schema={"category": "enum[GREETING,SIMPLE_STRUCTURED,COMPLEX_SEMANTIC]"},
    model_requirements={"min_context": 4000, "function_calling": False}
)

EVENT_EXTRACTOR_PROMPT = PromptTemplate(
    name="event_extractor",
    purpose=PromptPurpose.EXTRACTION,
    template="""
    Extract event information from this poster text.

    Text: {poster_text}

    Extract:
    - Event name
    - Venue
    - Date (ISO format)
    - Time (HH:MM format)
    - Price (number or 'free')
    - Description (1-2 sentences)

    Respond in JSON format.
    """,
    input_schema={"poster_text": "string"},
    output_schema={
        "event_name": "string",
        "venue": "string",
        "date": "string (ISO)",
        "time": "string (HH:MM)",
        "price": "number|string",
        "description": "string"
    },
    model_requirements={"min_context": 8000, "function_calling": True}
)
