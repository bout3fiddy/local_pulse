"""
Smart Service Router for AI Model API Calls

This module provides intelligent routing between OpenRouter and direct API calls
based on model type and cost optimization.

The routing logic:
- OpenRouter: For all Gemini/Anthropic/other third-party models
- OpenAI Direct: For OpenAI embeddings (50% cheaper than via OpenRouter)
- Future: Could add direct Anthropic, Google AI, etc.

@module: service_router
@author: De Onderbuik v3 Team
"""

import os
import logging
from typing import Optional, Dict, Any
from enum import Enum

from langchain_openai import ChatOpenAI
from de_onderbuik_v3.core.config.settings import Settings, get_settings
from de_onderbuik_v3.ai.config.models import AIModelRegistry, ModelCapability

logger = logging.getLogger(__name__)


class APIProvider(str, Enum):
    """Supported API providers for model routing."""
    OPENROUTER = "openrouter"
    OPENAI_DIRECT = "openai_direct"
    ANTHROPIC_DIRECT = "anthropic_direct"  # Future
    GOOGLE_DIRECT = "google_direct"  # Future


class ServiceRouter:
    """
    Intelligent router for AI service API calls.
    
    Determines the most cost-effective API endpoint based on:
    - Model type (embedding vs LLM)
    - Model provider (OpenAI, Google, etc.)
    - Cost optimization settings
    """
    
    # Model identifier patterns to API provider mapping
    ROUTING_RULES = {
        # OpenAI models can go direct for embeddings
        "text-embedding-": APIProvider.OPENAI_DIRECT,
        "openai/text-embedding-": APIProvider.OPENAI_DIRECT,
        
        # Everything else goes through OpenRouter
        "google/": APIProvider.OPENROUTER,
        "anthropic/": APIProvider.OPENROUTER,
        "meta/": APIProvider.OPENROUTER,
        "openai/gpt": APIProvider.OPENROUTER,  # GPT models via OpenRouter
        "openai/dall": APIProvider.OPENROUTER,  # DALL-E via OpenRouter
    }
    
    @classmethod
    def determine_provider(cls, model_identifier: str, capability: ModelCapability) -> APIProvider:
        """
        Determine which API provider to use for a given model.
        
        @param model_identifier: The model identifier (e.g., "google/gemini-2.0-flash-lite-001")
        @param capability: The model capability type
        @return: The API provider to use
        """
        # Special case: OpenAI embeddings should go direct
        if capability == ModelCapability.EMBEDDING:
            if "embedding" in model_identifier.lower():
                logger.debug(f"📍 Routing {model_identifier} to OpenAI Direct (embeddings)")
                return APIProvider.OPENAI_DIRECT
        
        # Check routing rules by prefix
        for prefix, provider in cls.ROUTING_RULES.items():
            if model_identifier.startswith(prefix):
                logger.debug(f"📍 Routing {model_identifier} to {provider.value}")
                return provider
        
        # Default to OpenRouter for unknown models
        logger.debug(f"📍 Routing {model_identifier} to OpenRouter (default)")
        return APIProvider.OPENROUTER
    
    @classmethod
    def create_llm_client(cls, 
                         capability: ModelCapability,
                         temperature: float = 0.7,
                         streaming: bool = False,
                         **kwargs) -> ChatOpenAI:
        """
        Create an LLM client with proper API routing.
        
        @param capability: The model capability needed
        @param temperature: Temperature setting for the model
        @param streaming: Whether to enable streaming
        @param kwargs: Additional arguments for ChatOpenAI
        @return: Configured ChatOpenAI instance
        """
        # Get model configuration
        model_config = AIModelRegistry.get_model(capability)
        model_identifier = model_config.identifier
        
        # Determine API provider
        provider = cls.determine_provider(model_identifier, capability)
        
        # Get settings
        settings = get_settings()
        
        # Configure based on provider
        if provider == APIProvider.OPENAI_DIRECT:
            # Direct OpenAI API
            api_key = os.getenv("OPENAI_API_KEY")
            if not api_key:
                raise ValueError("OPENAI_API_KEY not found for direct OpenAI access")
            
            logger.info(f"🎯 Creating OpenAI Direct client for {model_identifier}")
            
            return ChatOpenAI(
                model=model_identifier.replace("openai/", ""),  # Remove prefix for direct API
                temperature=temperature,
                openai_api_key=api_key,
                # No base_url means use OpenAI directly
                streaming=streaming,
                **kwargs
            )
        
        else:  # APIProvider.OPENROUTER (default)
            # OpenRouter API
            api_key = os.getenv("OPENROUTER_API_KEY")
            if not api_key and settings and hasattr(settings, 'openrouter_api_key'):
                try:
                    api_key = settings.openrouter_api_key.get_secret_value()
                except:
                    pass
            
            if not api_key:
                raise ValueError("OPENROUTER_API_KEY not found for OpenRouter access")
            
            logger.info(f"🌐 Creating OpenRouter client for {model_identifier}")
            
            return ChatOpenAI(
                model=model_identifier,
                temperature=temperature,
                openai_api_key=api_key,
                base_url="https://openrouter.ai/api/v1",
                streaming=streaming,
                **kwargs
            )
    
    @classmethod
    def create_embedding_service(cls):
        """
        Create the appropriate embedding service based on configuration.
        
        @return: Embedding service instance (OpenAI Direct or OpenRouter)
        """
        # Get embedding model configuration
        model_config = AIModelRegistry.get_model(ModelCapability.EMBEDDING)
        model_identifier = model_config.identifier
        
        # Determine provider
        provider = cls.determine_provider(model_identifier, ModelCapability.EMBEDDING)
        
        if provider == APIProvider.OPENAI_DIRECT:
            # Use direct OpenAI for embeddings (50% cheaper)
            from de_onderbuik_v3.ai.embeddings import OpenAIDirectEmbeddingService
            logger.info("🎯 Using OpenAI Direct for embeddings (50% cost savings)")
            return OpenAIDirectEmbeddingService()
        else:
            # Use OpenRouter for embeddings
            from de_onderbuik_v3.ai.embeddings import OpenRouterEmbeddingService
            logger.info("🌐 Using OpenRouter for embeddings")
            return OpenRouterEmbeddingService()
    
    @classmethod
    def get_api_costs(cls, capability: ModelCapability) -> Dict[str, float]:
        """
        Get cost comparison between different API providers for a capability.
        
        @param capability: The model capability
        @return: Dictionary of provider -> cost per million tokens
        """
        model_config = AIModelRegistry.get_model(capability)
        
        costs = {
            "model": model_config.identifier,
            "capability": capability.value,
            "costs": {}
        }
        
        if capability == ModelCapability.EMBEDDING:
            # OpenAI embeddings cost comparison
            costs["costs"] = {
                "openai_direct": 0.020,  # $0.020 per 1M tokens direct
                "openrouter": 0.020,     # Same price but with OpenRouter overhead
                "savings": "Use direct API for lower latency"
            }
        else:
            # LLM costs (all through OpenRouter currently)
            costs["costs"] = {
                "openrouter": model_config.cost_per_1m_input,
                "note": "All non-embedding models use OpenRouter"
            }
        
        return costs


# Convenience functions for backward compatibility
def create_llm_for_task(task_type: str, **kwargs) -> ChatOpenAI:
    """
    Create an LLM client for a specific task type with smart routing.
    
    @param task_type: The task type (conversation, classification, etc.)
    @param kwargs: Additional arguments for the LLM
    @return: Configured ChatOpenAI instance
    """
    # Map task type to capability
    capability_map = {
        "thinking": ModelCapability.THINKING,
        "conversation": ModelCapability.THINKING,
        "synthesis": ModelCapability.THINKING,
        "analysis": ModelCapability.THINKING,
        "extraction": ModelCapability.SIMPLE,
        "classification": ModelCapability.SIMPLE,
        "validation": ModelCapability.SIMPLE,
        "multimodal": ModelCapability.IMAGE,
        "poster_analysis": ModelCapability.IMAGE,
    }
    
    capability = capability_map.get(task_type, ModelCapability.SIMPLE)
    
    return ServiceRouter.create_llm_client(capability, **kwargs)


def create_embedding_service():
    """
    Create the appropriate embedding service with smart routing.
    
    @return: Embedding service instance
    """
    return ServiceRouter.create_embedding_service()
