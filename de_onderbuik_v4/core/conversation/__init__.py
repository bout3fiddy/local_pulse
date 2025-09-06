"""
Conversation Management Package - Stateful Multi-turn Conversation System

Purpose:
    Provides comprehensive conversation history management with context preservation,
    memory synthesis, and intelligent flow control for natural interactions.

Critical Components:
    - ConversationManager: High-level conversation orchestration
    - ContextBuilder: Intelligent context assembly from multiple sources
    - MemorySynthesis: Extract and store conversation insights
    - FlowController: Natural conversation management
    - HistorySearch: Semantic search through past conversations

Navigation Guide:
    1. Start with ConversationManager for main conversation flow
    2. Use ContextBuilder for assembling rich context
    3. MemorySynthesis for extracting insights
    4. HistorySearch for finding past conversations

Design Decisions:
    - Sliding window context (last 10 turns)
    - Automatic memory synthesis after 5 turns
    - Dynamic context window (2K-8K tokens)
    - Trade-off: Context richness vs. response latency

Dependencies:
    - Used by: API endpoints, MainAgent
    - Depends on: Sessions/Conversations collections, ProfileManager
    - External: None

Example Usage:
    from core.conversation import ConversationManager
    
    manager = ConversationManager(db_manager)
    response = await manager.process_turn(
        user_id="usr_123",
        session_id="sess_456", 
        message="What events are happening tonight?"
    )
"""
