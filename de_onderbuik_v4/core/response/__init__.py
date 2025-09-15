"""
Response generation module.

This module provides response generation with cost-optimized strategies
including templates, hybrid, and full LLM generation.
"""

from .orchestrator import ResponseOrchestrator, ResponseResult, ResponseStrategy
from .template_generator import TemplateResponseGenerator

__all__ = ['TemplateResponseGenerator', 'ResponseOrchestrator', 'ResponseStrategy', 'ResponseResult']
