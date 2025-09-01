"""
Context management module for conversation system.

This module provides:
- Context assembly with token management
- Context compression for large inputs
- History summarization
- Optimal context formatting for LLMs
"""

from .assembler import ContextAssembler, AssembledContext
from .compressor import ContextCompressor

__all__ = [
    'ContextAssembler',
    'AssembledContext',
    'ContextCompressor'
]
