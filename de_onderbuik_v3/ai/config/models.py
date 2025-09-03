"""
AI Model Configuration and Classification

This module defines model capabilities, classifications, and provides
centralized model selection based on task requirements.

Model Classifications:
- THINKING: High-reasoning models for complex analysis and synthesis
- IMAGE: Multimodal models optimized for image understanding  
- SIMPLE: Lightweight models for basic tasks like classification
- EMBEDDING: Specialized models for vector generation

@author: AI Engineering Team
@version: 1.0.0
"""

from enum import Enum
from typing import Dict, Optional, TYPE_CHECKING

if TYPE_CHECKING:
    pass
from pydantic import BaseModel, Field


class ModelCapability(str, Enum):
    """Model capability classifications based on reasoning and cost."""
    
    THINKING = "thinking"      # Complex reasoning, analysis, synthesis
    IMAGE = "image"           # Multimodal image understanding
    SIMPLE = "simple"         # Basic tasks, classification, validation
    EMBEDDING = "embedding"   # Vector generation and similarity


class ModelConfig(BaseModel):
    """Configuration for a specific model."""
    
    identifier: str = Field(description="OpenRouter model identifier")
    capability: ModelCapability = Field(description="Model capability level")
    cost_per_1m_input: float = Field(description="Cost per 1M input tokens in USD")
    cost_per_1m_output: float = Field(description="Cost per 1M output tokens in USD")
    cost_per_1k_images: Optional[float] = Field(default=None, description="Cost per 1K input images in USD")
    context_window: int = Field(description="Maximum context window in tokens")
    description: str = Field(description="Model description and use cases")


class AIModelRegistry:
    """
    Registry of available models classified by capability.
    
    Based on OpenRouter pricing and capabilities as of January 2025.
    Sources: 
    - https://openrouter.ai/google/gemini-2.5-flash-image-preview
    - OpenRouter model listings and pricing
    """
    
    MODELS: Dict[str, ModelConfig] = {
        # THINKING MODELS - Using cheap Gemini Flash Lite for all reasoning
        "thinking_primary": ModelConfig(
            identifier="google/gemini-2.0-flash-lite-001",
            capability=ModelCapability.THINKING,
            cost_per_1m_input=0.075,  # From OpenRouter pricing
            cost_per_1m_output=0.30,
            context_window=1048576,  # 1M tokens
            description="Ultra-fast, economical model for all tasks with quality on par with larger models"
        ),
        
        # IMAGE MODELS - Multimodal understanding
        "image_primary": ModelConfig(
            identifier="google/gemini-2.5-flash-image-preview",
            capability=ModelCapability.IMAGE,
            cost_per_1m_input=0.30,  # From OpenRouter pricing
            cost_per_1m_output=2.50,
            cost_per_1k_images=1.238,  # From OpenRouter pricing
            context_window=32768,
            description="State-of-the-art image generation and understanding model"
        ),
        
        # SIMPLE MODELS - Using same cheap model for consistency
        "simple_primary": ModelConfig(
            identifier="google/gemini-2.0-flash-lite-001",
            capability=ModelCapability.SIMPLE,
            cost_per_1m_input=0.075,  # From OpenRouter pricing
            cost_per_1m_output=0.30,
            context_window=1048576,  # 1M tokens
            description="Ultra-fast, economical model for simple tasks"
        ),
        
        # EMBEDDING MODELS - Vector generation (via OpenAI directly, not OpenRouter)
        "embedding_primary": ModelConfig(
            identifier="text-embedding-3-small",  # OpenAI direct, not via OpenRouter
            capability=ModelCapability.EMBEDDING,
            cost_per_1m_input=0.02,  # OpenAI pricing
            cost_per_1m_output=0.0,  # No output tokens for embeddings
            context_window=8191,
            description="High-quality embeddings with 1536 dimensions (reducible to 768)"
        ),
        
        # Fallback options - Use same cheap models as primary
        "thinking_fallback": ModelConfig(
            identifier="google/gemini-2.0-flash-lite-001",
            capability=ModelCapability.THINKING,
            cost_per_1m_input=0.075,
            cost_per_1m_output=0.30,
            context_window=1048576,
            description="Same economical model as primary (no fallback needed)"
        ),
        
        "simple_fallback": ModelConfig(
            identifier="google/gemini-2.0-flash-lite-001",
            capability=ModelCapability.SIMPLE,
            cost_per_1m_input=0.075,
            cost_per_1m_output=0.30,
            context_window=1048576,
            description="Same economical model as primary (no fallback needed)"
        )
    }
    
    @classmethod
    def get_model(cls, capability: ModelCapability, fallback: bool = False) -> ModelConfig:
        """
        Get model configuration by capability level.
        
        @param capability: The required model capability
        @param fallback: Whether to use fallback model
        @return: Model configuration
        @raises: ValueError if capability not found
        """
        suffix = "_fallback" if fallback else "_primary"
        key = f"{capability.value}{suffix}"
        
        if key not in cls.MODELS:
            # Try primary if fallback not available
            if fallback:
                key = f"{capability.value}_primary"
                if key in cls.MODELS:
                    return cls.MODELS[key]
            raise ValueError(f"No model found for capability: {capability}")
        
        return cls.MODELS[key]
    
    @classmethod
    def get_model_identifier(cls, capability: ModelCapability, fallback: bool = False) -> str:
        """
        Get OpenRouter model identifier by capability.
        
        @param capability: The required model capability
        @param fallback: Whether to use fallback model
        @return: OpenRouter model identifier string
        """
        return cls.get_model(capability, fallback).identifier
    
    @classmethod
    def estimate_cost(cls, capability: ModelCapability, input_tokens: int, output_tokens: int = 0, images: int = 0) -> float:
        """
        Estimate cost for a model operation.
        
        @param capability: The model capability being used
        @param input_tokens: Number of input tokens
        @param output_tokens: Number of output tokens
        @param images: Number of images (for multimodal models)
        @return: Estimated cost in USD
        """
        model = cls.get_model(capability)
        
        cost = 0.0
        cost += (input_tokens / 1_000_000) * model.cost_per_1m_input
        cost += (output_tokens / 1_000_000) * model.cost_per_1m_output
        
        if images > 0 and model.cost_per_1k_images:
            cost += (images / 1000) * model.cost_per_1k_images
        
        return cost
    
    @classmethod
    def list_models_by_capability(cls) -> Dict[ModelCapability, list[str]]:
        """
        List all available models grouped by capability.
        
        @return: Dictionary mapping capabilities to model identifiers
        """
        result = {}
        for capability in ModelCapability:
            result[capability] = []
            for key, model in cls.MODELS.items():
                if model.capability == capability:
                    result[capability].append(model.identifier)
        return result


class AISettings(BaseModel):
    """
    AI-specific settings managed by AI engineers.
    
    This class contains all model selections, AI parameters, and
    capability mappings that AI engineers need to tune.
    """
    
    # Model capability assignments
    thinking_model: str = Field(
        default="thinking_primary",
        description="Model key for complex reasoning tasks"
    )
    
    image_model: str = Field(
        default="image_primary", 
        description="Model key for image understanding tasks"
    )
    
    simple_model: str = Field(
        default="simple_primary",
        description="Model key for basic classification and simple tasks"
    )
    
    embedding_model: str = Field(
        default="embedding_primary",
        description="Model key for vector embedding generation"
    )
    
    # AI-specific parameters
    thinking_temperature: float = Field(
        default=0.7,
        ge=0.0,
        le=2.0,
        description="Temperature for thinking model (creativity vs consistency)"
    )
    
    simple_temperature: float = Field(
        default=0.1,
        ge=0.0,
        le=1.0,
        description="Temperature for simple model (precision focused)"
    )
    
    image_temperature: float = Field(
        default=0.3,
        ge=0.0,
        le=1.0,
        description="Temperature for image model (balanced accuracy)"
    )
    
    max_thinking_tokens: int = Field(
        default=2000,
        ge=100,
        le=4000,
        description="Maximum output tokens for thinking tasks"
    )
    
    max_simple_tokens: int = Field(
        default=500,
        ge=50,
        le=1000,
        description="Maximum output tokens for simple tasks"
    )
    
    # Feature toggles
    enable_fallback_models: bool = Field(
        default=True,
        description="Enable fallback to secondary models on failure"
    )
    
    enable_cost_optimization: bool = Field(
        default=True,
        description="Automatically select cheaper models for simple tasks"
    )
    
    def get_model_for_task(self, task_type: str) -> str:
        """
        Get appropriate model identifier for a specific task.
        
        @param task_type: Type of task (thinking/image/simple/embedding)
        @return: OpenRouter model identifier
        """
        capability_map = {
            "thinking": self.thinking_model,
            "image": self.image_model, 
            "simple": self.simple_model,
            "embedding": self.embedding_model,
            # Task-specific mappings
            "conversation": self.thinking_model,
            "synthesis": self.thinking_model,
            "analysis": self.thinking_model,
            "extraction": self.simple_model,
            "classification": self.simple_model,
            "validation": self.simple_model,
            "multimodal": self.image_model,
            "poster_analysis": self.image_model,
            "embeddings": self.embedding_model,
            "similarity": self.embedding_model
        }
        
        model_key = capability_map.get(task_type)
        if not model_key:
            raise ValueError(f"Unknown task type: {task_type}")
        
        # Get actual model identifier from registry
        try:
            # Extract capability from model key
            if "thinking" in model_key:
                capability = ModelCapability.THINKING
            elif "image" in model_key:
                capability = ModelCapability.IMAGE
            elif "simple" in model_key:
                capability = ModelCapability.SIMPLE
            elif "embedding" in model_key:
                capability = ModelCapability.EMBEDDING
            else:
                raise ValueError(f"Cannot determine capability for model key: {model_key}")
            
            fallback = "fallback" in model_key
            return AIModelRegistry.get_model_identifier(capability, fallback)
            
        except ValueError:
            # If model key is not in registry format, assume it's a direct identifier
            return model_key
    
    def get_temperature_for_task(self, task_type: str) -> float:
        """
        Get appropriate temperature for a specific task.
        
        @param task_type: Type of task
        @return: Temperature value
        """
        if task_type in ["thinking", "conversation", "synthesis", "analysis"]:
            return self.thinking_temperature
        elif task_type in ["image", "multimodal", "poster_analysis"]:
            return self.image_temperature
        else:
            return self.simple_temperature
    
    def get_max_tokens_for_task(self, task_type: str) -> int:
        """
        Get appropriate max tokens for a specific task.
        
        @param task_type: Type of task
        @return: Maximum tokens
        """
        if task_type in ["thinking", "conversation", "synthesis", "analysis"]:
            return self.max_thinking_tokens
        else:
            return self.max_simple_tokens


# Global AI settings instance
_ai_settings: Optional[AISettings] = None


def get_ai_settings() -> AISettings:
    """
    Get the global AI settings instance.
    
    @return: AI settings instance
    """
    global _ai_settings
    if _ai_settings is None:
        _ai_settings = AISettings()
    return _ai_settings


def get_model_for_task(task_type: str) -> str:
    """
    Convenience function to get model identifier for a task.
    
    @param task_type: Type of task (thinking/image/simple/embedding)
    @return: OpenRouter model identifier
    """
    return get_ai_settings().get_model_for_task(task_type)


def get_model_config_for_task(task_type: str) -> Dict[str, any]:
    """
    Get complete model configuration for a task.
    
    @param task_type: Type of task
    @return: Dictionary with model, temperature, max_tokens
    """
    ai_settings = get_ai_settings()
    
    return {
        "model": ai_settings.get_model_for_task(task_type),
        "temperature": ai_settings.get_temperature_for_task(task_type),
        "max_tokens": ai_settings.get_max_tokens_for_task(task_type)
    }
