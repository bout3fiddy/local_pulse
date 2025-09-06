"""
Response generation module.

This module provides response generation with cost-optimized strategies
including templates, hybrid, and full LLM generation.
"""

from .template_generator import TemplateResponseGenerator
from .orchestrator import ResponseOrchestrator, ResponseStrategy, ResponseResult

__all__ = ['TemplateResponseGenerator', 'ResponseOrchestrator', 'ResponseStrategy', 'ResponseResult']
