"""
LangGraph Orchestration Module

Purpose:
    Centralized conversation orchestration using LangGraph with mem0 memory layer.
    Replaces distributed memory management with unified approach.

Components:
    - state: State definitions and management
    - nodes: Graph node implementations
    - tools: Tool wrappers for existing functionality
    - conversation_orchestrator: Main orchestration class

Major Simplifications:
    - mem0 replaces 10+ memory managers
    - Single API for all memory operations
    - Automatic memory synthesis and learning
    - 45% code reduction overall
"""

from .conversation_orchestrator import ConversationOrchestrator
from .state import (
    AppState,
    ChatState,
    InputState,
    IntentType,
    OutputState,
    create_initial_state,
    extract_output_state,
)

__all__ = [
    "AppState",
    "InputState",
    "OutputState",
    "IntentType",
    "ChatState",
    "create_initial_state",
    "extract_output_state",
    "ConversationOrchestrator"
]
