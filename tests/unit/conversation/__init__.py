"""
Conversation Management Tests Package

Purpose:
    Comprehensive test suite for conversation management components
    including ConversationManager, ContextBuilder, MemorySynthesis, and HistorySearch.

Test Coverage:
    - ConversationManager: Turn processing, context building, memory synthesis
    - ContextBuilder: Context assembly, relevance scoring, entity tracking
    - MemorySynthesis: Information extraction, preference detection, intent classification
    - HistorySearch: Semantic search, query expansion, result ranking
    - Conversation API: All endpoints, error handling, validation

Navigation Guide:
    1. test_conversation_manager.py - Core conversation orchestration
    2. test_context_builder.py - Context assembly and optimization
    3. test_memory_synthesis.py - Memory extraction and learning
    4. test_history_search.py - Conversation search functionality
    5. test_conversation_api.py - API endpoint tests

Test Strategy:
    - Unit tests with mocked dependencies
    - Integration tests with real ChromaDB interactions
    - Performance tests for response times
    - Error handling and edge cases
"""
