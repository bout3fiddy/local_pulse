"""
Agent implementations for the de_onderbuik system.

This module contains concrete implementations of agents that inherit from BaseAgent.
"""

from .data_retrieval import DataRetrievalAgent
from .image_processing import ImageProcessingAgent
from .query_builder import QueryBuilderAgent
from .response_formatter import ResponseFormatterAgent
from .entity_recognition import EntityRecognitionAgent
from .enrichment_orchestrator import EnrichmentOrchestratorAgent

__all__ = [
    'DataRetrievalAgent',
    'ImageProcessingAgent',
    'QueryBuilderAgent',
    'ResponseFormatterAgent',
    'EntityRecognitionAgent',
    'EnrichmentOrchestratorAgent'
]
