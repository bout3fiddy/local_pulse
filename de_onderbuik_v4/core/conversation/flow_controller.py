"""
Conversation Flow Controller - Natural Conversation Management

Purpose:
    Controls conversation flow with natural transitions,
    clarifications, and multi-turn interactions.

Critical Components:
    - FlowController: Main flow management
    - ClarificationManager: Handles ambiguity
    - TopicTracker: Maintains topic continuity
    - TransitionHandler: Smooth topic changes

Navigation Guide:
    1. Start with control_flow() for main flow management
    2. See handle_clarification() for ambiguity resolution
    3. Check track_topic() for topic continuity
    4. Review transition_topic() for smooth changes

Design Decisions:
    - Implicit topic tracking
    - Proactive clarifications
    - Natural transitions
    - Trade-off: Clarity vs. conversation length

Dependencies:
    - Used by: ConversationManager
    - Depends on: ConversationContext, MemorySynthesis
    - External: None

Example Usage:
    controller = FlowController()
    flow_decision = await controller.control_flow(
        context=context,
        user_message=message,
        conversation_history=history
    )

Performance Notes:
    - Flow analysis: <30ms
    - Topic tracking: <20ms
    - Clarification detection: <10ms
    - Memory usage: ~500KB per conversation
"""

from typing import Optional, Dict, List, Any, Tuple
from datetime import datetime, timedelta
from dataclasses import dataclass, field
from enum import Enum
import re

from ..observability.structured_logger import get_logger

logger = get_logger(__name__)

# ============================================================================
# DATA MODELS
# ============================================================================

class FlowType(Enum):
    """Types of conversation flows."""
    LINEAR = "linear"                # Simple question → answer
    CLARIFICATION = "clarification"  # Ambiguous → clarify → answer
    EXPLORATION = "exploration"      # Broad → refine → specific
    BRANCH = "branch"               # Topic A → digression → return to A
    MULTI_STEP = "multi_step"       # Complex task across multiple turns

class FlowState(Enum):
    """Current flow state."""
    STARTING = "starting"
    CONTINUING = "continuing"
    CLARIFYING = "clarifying"
    EXPLORING = "exploring"
    BRANCHING = "branching"
    COMPLETING = "completing"

@dataclass
class FlowDecision:
    """Decision about conversation flow."""
    flow_type: FlowType
    flow_state: FlowState
    requires_clarification: bool
    clarification_questions: List[str] = field(default_factory=list)
    suggested_transitions: List[str] = field(default_factory=list)
    topic_continuity_score: float = 0.0
    confidence: float = 0.0
    metadata: Dict[str, Any] = field(default_factory=dict)

@dataclass
class TopicState:
    """Current topic state tracking."""
    current_topic: Optional[str] = None
    topic_confidence: float = 0.0
    topic_entities: List[str] = field(default_factory=list)
    topic_start_turn: int = 0
    topic_duration_turns: int = 0
    previous_topics: List[str] = field(default_factory=list)

@dataclass
class ClarificationContext:
    """Context for clarification needs."""
    ambiguous_entities: List[str] = field(default_factory=list)
    missing_information: List[str] = field(default_factory=list)
    conflicting_preferences: List[str] = field(default_factory=list)
    unclear_intent: bool = False
    confidence_threshold: float = 0.5

# ============================================================================
# CONFIGURATION
# ============================================================================

FLOW_CONFIG = {
    # Topic tracking
    'topic_confidence_threshold': 0.6,
    'topic_transition_threshold': 0.4,
    'max_topic_duration': 10,  # turns
    
    # Clarification triggers
    'clarification_confidence_threshold': 0.5,
    'max_clarification_attempts': 3,
    'ambiguity_threshold': 0.7,
    
    # Flow patterns
    'linear_flow_confidence': 0.8,
    'exploration_depth_limit': 5,
    'branch_return_probability': 0.7,
    
    # Response strategies
    'proactive_clarification': True,
    'natural_transitions': True,
    'topic_continuity_priority': 0.8
}

# ============================================================================
# FLOW CONTROLLER
# ============================================================================

class FlowController:
    """
    Controls natural conversation flow with transitions and clarifications.

    Manages conversation patterns, topic tracking, and clarification
    strategies for smooth multi-turn interactions.
    """

    def __init__(self):
        """Initialize flow controller."""
        self.clarification_manager = ClarificationManager()
        self.topic_tracker = TopicTracker()
        self.transition_handler = TransitionHandler()
        self.active_topics: Dict[str, TopicState] = {}  # session_id -> topic_state

    async def control_flow(self,
                          session_id: str,
                          user_message: str,
                          context: Dict[str, Any],
                          conversation_history: List[Dict[str, Any]]) -> FlowDecision:
        """
        Analyze and control conversation flow.
        
        @param session_id: Session identifier
        @type session_id: str
        @param user_message: Current user message
        @type user_message: str
        @param context: Conversation context
        @type context: Dict[str, Any]
        @param conversation_history: Previous conversation turns
        @type conversation_history: List[Dict[str, Any]]
        @return: Flow decision
        @rtype: FlowDecision
        """
        try:
            # Track current topic
            topic_state = await self.topic_tracker.track_topic(
                session_id, user_message, conversation_history
            )
            
            # Determine flow type
            flow_type = self._determine_flow_type(
                user_message, context, topic_state, conversation_history
            )
            
            # Determine flow state
            flow_state = self._determine_flow_state(
                flow_type, topic_state, conversation_history
            )
            
            # Check if clarification is needed
            clarification_context = await self.clarification_manager.assess_clarification_needs(
                user_message, context, conversation_history
            )
            
            # Generate clarification questions if needed
            clarification_questions = []
            if clarification_context.unclear_intent or clarification_context.ambiguous_entities:
                clarification_questions = await self.clarification_manager.generate_clarifications(
                    clarification_context
                )
            
            # Generate transition suggestions
            transition_suggestions = await self.transition_handler.suggest_transitions(
                topic_state, context, flow_type
            )
            
            # Calculate topic continuity score
            continuity_score = self._calculate_continuity_score(topic_state, conversation_history)
            
            # Calculate overall confidence
            confidence = self._calculate_flow_confidence(
                flow_type, topic_state, clarification_context
            )
            
            decision = FlowDecision(
                flow_type=flow_type,
                flow_state=flow_state,
                requires_clarification=len(clarification_questions) > 0,
                clarification_questions=clarification_questions,
                suggested_transitions=transition_suggestions,
                topic_continuity_score=continuity_score,
                confidence=confidence,
                metadata={
                    "current_topic": topic_state.current_topic,
                    "topic_duration": topic_state.topic_duration_turns,
                    "ambiguous_entities": clarification_context.ambiguous_entities,
                    "missing_info": clarification_context.missing_information
                }
            )
            
            logger.debug(
                f"Flow decision made: {flow_type.value}",
                extra={
                    "session_id": session_id,
                    "flow_type": flow_type.value,
                    "flow_state": flow_state.value,
                    "requires_clarification": decision.requires_clarification,
                    "topic": topic_state.current_topic,
                    "confidence": confidence
                }
            )
            
            return decision
            
        except Exception as e:
            logger.error(f"Flow control failed: {e}", exc_info=True)
            # Return safe default
            return FlowDecision(
                flow_type=FlowType.LINEAR,
                flow_state=FlowState.CONTINUING,
                requires_clarification=False,
                confidence=0.5
            )

    def _determine_flow_type(self,
                           user_message: str,
                           context: Dict[str, Any],
                           topic_state: TopicState,
                           history: List[Dict[str, Any]]) -> FlowType:
        """
        Determine the type of conversation flow.
        
        @param user_message: Current message
        @param context: Conversation context
        @param topic_state: Current topic state
        @param history: Conversation history
        @return: Flow type
        """
        message_lower = user_message.lower()
        
        # Check for clarification patterns
        clarification_patterns = [
            "what do you mean", "can you clarify", "i don't understand",
            "could you explain", "what exactly", "be more specific"
        ]
        if any(pattern in message_lower for pattern in clarification_patterns):
            return FlowType.CLARIFICATION
        
        # Check for exploration patterns
        exploration_patterns = [
            "tell me more", "what about", "any other", "what else",
            "expand on", "go deeper", "more details"
        ]
        if any(pattern in message_lower for pattern in exploration_patterns):
            return FlowType.EXPLORATION
        
        # Check for topic branching
        if topic_state.current_topic and len(topic_state.previous_topics) > 0:
            # Check if user is returning to previous topic
            for prev_topic in topic_state.previous_topics:
                if prev_topic.lower() in message_lower:
                    return FlowType.BRANCH
        
        # Check for multi-step patterns
        multi_step_patterns = [
            "first", "then", "after that", "next", "finally",
            "step by step", "one by one", "in order"
        ]
        if any(pattern in message_lower for pattern in multi_step_patterns):
            return FlowType.MULTI_STEP
        
        # Default to linear flow
        return FlowType.LINEAR

    def _determine_flow_state(self,
                            flow_type: FlowType,
                            topic_state: TopicState,
                            history: List[Dict[str, Any]]) -> FlowState:
        """
        Determine current flow state.
        
        @param flow_type: Determined flow type
        @param topic_state: Topic state
        @param history: Conversation history
        @return: Flow state
        """
        if not history:
            return FlowState.STARTING
        
        if flow_type == FlowType.CLARIFICATION:
            return FlowState.CLARIFYING
        
        if flow_type == FlowType.EXPLORATION:
            return FlowState.EXPLORING
        
        if flow_type == FlowType.BRANCH:
            return FlowState.BRANCHING
        
        # Check if conversation seems to be wrapping up
        if len(history) > 5:
            last_messages = [turn.get("content", "") for turn in history[-3:]]
            completion_patterns = [
                "thank", "thanks", "that's all", "perfect", "great",
                "exactly what i needed", "that helps", "got it"
            ]
            
            if any(any(pattern in msg.lower() for pattern in completion_patterns) 
                   for msg in last_messages):
                return FlowState.COMPLETING
        
        return FlowState.CONTINUING

    def _calculate_continuity_score(self,
                                  topic_state: TopicState,
                                  history: List[Dict[str, Any]]) -> float:
        """
        Calculate topic continuity score.
        
        @param topic_state: Current topic state
        @param history: Conversation history
        @return: Continuity score (0-1)
        """
        if not topic_state.current_topic or not history:
            return 0.0
        
        # Base score from topic confidence
        base_score = topic_state.topic_confidence
        
        # Boost for topic duration consistency
        if topic_state.topic_duration_turns > 1:
            duration_boost = min(topic_state.topic_duration_turns * 0.1, 0.3)
            base_score += duration_boost
        
        # Penalty for topic jumping
        if len(topic_state.previous_topics) > 3:
            jumping_penalty = len(topic_state.previous_topics) * 0.05
            base_score -= jumping_penalty
        
        return max(0.0, min(1.0, base_score))

    def _calculate_flow_confidence(self,
                                 flow_type: FlowType,
                                 topic_state: TopicState,
                                 clarification_context: ClarificationContext) -> float:
        """
        Calculate overall flow confidence.
        
        @param flow_type: Flow type
        @param topic_state: Topic state
        @param clarification_context: Clarification context
        @return: Flow confidence (0-1)
        """
        base_confidence = {
            FlowType.LINEAR: 0.8,
            FlowType.CLARIFICATION: 0.6,
            FlowType.EXPLORATION: 0.7,
            FlowType.BRANCH: 0.5,
            FlowType.MULTI_STEP: 0.6
        }.get(flow_type, 0.5)
        
        # Adjust based on topic confidence
        topic_adjustment = topic_state.topic_confidence * 0.2
        
        # Penalty for unclear intent
        clarity_penalty = 0.0
        if clarification_context.unclear_intent:
            clarity_penalty = 0.2
        
        if clarification_context.ambiguous_entities:
            clarity_penalty += len(clarification_context.ambiguous_entities) * 0.1
        
        final_confidence = base_confidence + topic_adjustment - clarity_penalty
        return max(0.0, min(1.0, final_confidence))

# ============================================================================
# CLARIFICATION MANAGER
# ============================================================================

class ClarificationManager:
    """Manages clarification needs and generation."""

    async def assess_clarification_needs(self,
                                       user_message: str,
                                       context: Dict[str, Any],
                                       history: List[Dict[str, Any]]) -> ClarificationContext:
        """
        Assess if clarification is needed.
        
        @param user_message: Current message
        @param context: Conversation context
        @param history: Conversation history
        @return: Clarification context
        """
        clarification_ctx = ClarificationContext()
        
        # Check for ambiguous entities
        ambiguous_entities = self._detect_ambiguous_entities(user_message)
        clarification_ctx.ambiguous_entities = ambiguous_entities
        
        # Check for missing information
        missing_info = self._detect_missing_information(user_message, context)
        clarification_ctx.missing_information = missing_info
        
        # Check for unclear intent
        intent_clarity = self._assess_intent_clarity(user_message, history)
        clarification_ctx.unclear_intent = intent_clarity < FLOW_CONFIG['clarification_confidence_threshold']
        
        # Check for conflicting preferences
        conflicts = self._detect_preference_conflicts(user_message, context)
        clarification_ctx.conflicting_preferences = conflicts
        
        return clarification_ctx

    async def generate_clarifications(self,
                                    clarification_context: ClarificationContext) -> List[str]:
        """
        Generate clarification questions.
        
        @param clarification_context: Clarification context
        @return: List of clarification questions
        """
        questions = []
        
        # Handle ambiguous entities
        if clarification_context.ambiguous_entities:
            for entity in clarification_context.ambiguous_entities[:2]:  # Limit to 2
                questions.append(f"When you mention '{entity}', could you be more specific?")
        
        # Handle missing information
        if clarification_context.missing_information:
            for missing in clarification_context.missing_information[:2]:
                if missing == "location":
                    questions.append("What city or area are you interested in?")
                elif missing == "time":
                    questions.append("When are you looking for events?")
                elif missing == "category":
                    questions.append("What type of events interest you?")
                elif missing == "price":
                    questions.append("Do you have a budget in mind?")
        
        # Handle unclear intent
        if clarification_context.unclear_intent:
            questions.append("Could you help me understand what you're looking for?")
        
        # Handle conflicting preferences
        if clarification_context.conflicting_preferences:
            conflicts_text = ", ".join(clarification_context.conflicting_preferences[:2])
            questions.append(f"I notice some conflicting preferences about {conflicts_text}. Could you clarify?")
        
        return questions[:FLOW_CONFIG['max_clarification_attempts']]

    def _detect_ambiguous_entities(self, message: str) -> List[str]:
        """Detect ambiguous entities in message."""
        ambiguous = []
        message_lower = message.lower()
        
        # Ambiguous pronouns
        pronouns = ["it", "that", "this", "they", "them"]
        for pronoun in pronouns:
            if f" {pronoun} " in f" {message_lower} ":
                ambiguous.append(pronoun)
        
        # Vague terms
        vague_terms = ["something", "anything", "stuff", "things", "place"]
        for term in vague_terms:
            if term in message_lower:
                ambiguous.append(term)
        
        return list(set(ambiguous))

    def _detect_missing_information(self, 
                                  message: str, 
                                  context: Dict[str, Any]) -> List[str]:
        """Detect missing information for complete response."""
        missing = []
        message_lower = message.lower()
        
        # Check for missing location
        location_indicators = ["find", "search", "looking for", "events", "concerts"]
        location_terms = ["amsterdam", "rotterdam", "utrecht", "netherlands", "where", "location"]
        
        if (any(indicator in message_lower for indicator in location_indicators) and
            not any(term in message_lower for term in location_terms) and
            not context.get("user_preferences", {}).get("city")):
            missing.append("location")
        
        # Check for missing time
        time_indicators = ["when", "what time", "schedule"]
        time_terms = ["tonight", "tomorrow", "weekend", "today", "next week", "date"]
        
        if (any(indicator in message_lower for indicator in time_indicators) and
            not any(term in message_lower for term in time_terms)):
            missing.append("time")
        
        # Check for missing category
        if ("events" in message_lower or "find" in message_lower) and len(message.split()) < 4:
            # Short, vague event request
            category_terms = ["music", "art", "theater", "sports", "food", "comedy"]
            if not any(term in message_lower for term in category_terms):
                missing.append("category")
        
        return missing

    def _assess_intent_clarity(self, message: str, history: List[Dict[str, Any]]) -> float:
        """Assess clarity of user intent."""
        message_lower = message.lower()
        
        # Clear intent patterns
        clear_patterns = [
            "find", "search for", "looking for", "show me", "i want",
            "book", "buy", "reserve", "tell me about", "what is"
        ]
        
        clear_score = sum(1 for pattern in clear_patterns if pattern in message_lower)
        
        # Vague patterns (reduce clarity)
        vague_patterns = [
            "maybe", "perhaps", "i think", "not sure", "kind of",
            "something like", "anything", "whatever"
        ]
        
        vague_score = sum(1 for pattern in vague_patterns if pattern in message_lower)
        
        # Base clarity from message length and structure
        base_clarity = min(len(message.split()) / 10, 1.0)
        
        # Combine scores
        clarity = base_clarity + (clear_score * 0.2) - (vague_score * 0.3)
        
        return max(0.0, min(1.0, clarity))

    def _detect_preference_conflicts(self, 
                                   message: str, 
                                   context: Dict[str, Any]) -> List[str]:
        """Detect conflicting preferences."""
        conflicts = []
        message_lower = message.lower()
        user_prefs = context.get("user_preferences", {})
        
        # Check price conflicts
        if "cheap" in message_lower and "expensive" in message_lower:
            conflicts.append("price range")
        
        # Check time conflicts
        if "morning" in message_lower and "evening" in message_lower:
            conflicts.append("time preference")
        
        # Check location conflicts
        cities = ["amsterdam", "rotterdam", "utrecht"]
        mentioned_cities = [city for city in cities if city in message_lower]
        if len(mentioned_cities) > 1:
            conflicts.append("location preference")
        
        return conflicts

# ============================================================================
# TOPIC TRACKER
# ============================================================================

class TopicTracker:
    """Tracks conversation topics and transitions."""

    async def track_topic(self,
                         session_id: str,
                         user_message: str,
                         history: List[Dict[str, Any]]) -> TopicState:
        """
        Track conversation topic.
        
        @param session_id: Session identifier
        @param user_message: Current message
        @param history: Conversation history
        @return: Topic state
        """
        # Extract potential topics from message
        current_topics = self._extract_topics(user_message)
        
        # Get previous topic state
        previous_state = self._get_topic_state(session_id)
        
        # Determine current topic
        if current_topics:
            # Use highest confidence topic
            new_topic = max(current_topics, key=lambda x: x[1])
            topic_name, confidence = new_topic
            
            # Check if this is a topic transition
            if (previous_state.current_topic and 
                topic_name != previous_state.current_topic and
                confidence > FLOW_CONFIG['topic_transition_threshold']):
                
                # Topic transition
                previous_state.previous_topics.append(previous_state.current_topic)
                previous_state.current_topic = topic_name
                previous_state.topic_confidence = confidence
                previous_state.topic_start_turn = len(history)
                previous_state.topic_duration_turns = 1
            
            elif previous_state.current_topic == topic_name:
                # Continuing same topic
                previous_state.topic_duration_turns += 1
                # Boost confidence with repetition
                previous_state.topic_confidence = min(
                    previous_state.topic_confidence + 0.1, 1.0
                )
            
            else:
                # New topic
                if previous_state.current_topic:
                    previous_state.previous_topics.append(previous_state.current_topic)
                
                previous_state.current_topic = topic_name
                previous_state.topic_confidence = confidence
                previous_state.topic_start_turn = len(history)
                previous_state.topic_duration_turns = 1
        
        # Extract entities for this topic
        previous_state.topic_entities = self._extract_topic_entities(user_message)
        
        # Store updated state
        self._store_topic_state(session_id, previous_state)
        
        return previous_state

    def _extract_topics(self, message: str) -> List[Tuple[str, float]]:
        """Extract topics with confidence scores."""
        topics = []
        message_lower = message.lower()
        
        # Event type topics
        event_topics = {
            "music": ["music", "concert", "band", "singer", "jazz", "rock", "pop"],
            "arts": ["art", "exhibition", "gallery", "painting", "museum"],
            "theater": ["theater", "play", "drama", "comedy", "musical"],
            "sports": ["sports", "game", "match", "football", "basketball"],
            "food": ["food", "restaurant", "dining", "chef", "cuisine"]
        }
        
        for topic, keywords in event_topics.items():
            matches = sum(1 for keyword in keywords if keyword in message_lower)
            if matches > 0:
                confidence = min(matches * 0.3, 1.0)
                topics.append((topic, confidence))
        
        return topics

    def _extract_topic_entities(self, message: str) -> List[str]:
        """Extract entities related to current topic."""
        entities = []
        message_lower = message.lower()
        
        # Locations
        locations = ["amsterdam", "rotterdam", "utrecht", "the hague"]
        entities.extend([loc.title() for loc in locations if loc in message_lower])
        
        # Time expressions
        time_exprs = ["tonight", "tomorrow", "weekend", "today", "next week"]
        entities.extend([time for time in time_exprs if time in message_lower])
        
        # Venues
        venues = ["concertgebouw", "paradiso", "melkweg", "carré"]
        entities.extend([venue.title() for venue in venues if venue in message_lower])
        
        return list(set(entities))

    def _get_topic_state(self, session_id: str) -> TopicState:
        """Get current topic state for session."""
        # In production, this would be stored in ChromaDB
        # For now, use in-memory storage
        if not hasattr(self, '_topic_states'):
            self._topic_states = {}
        
        if session_id not in self._topic_states:
            self._topic_states[session_id] = TopicState()
        
        return self._topic_states[session_id]

    def _store_topic_state(self, session_id: str, state: TopicState) -> None:
        """Store topic state for session."""
        if not hasattr(self, '_topic_states'):
            self._topic_states = {}
        
        self._topic_states[session_id] = state

# ============================================================================
# TRANSITION HANDLER
# ============================================================================

class TransitionHandler:
    """Handles smooth topic transitions."""

    async def suggest_transitions(self,
                                topic_state: TopicState,
                                context: Dict[str, Any],
                                flow_type: FlowType) -> List[str]:
        """
        Suggest natural topic transitions.
        
        @param topic_state: Current topic state
        @param context: Conversation context
        @param flow_type: Current flow type
        @return: Transition suggestions
        """
        suggestions = []
        
        if not topic_state.current_topic:
            return suggestions
        
        # Topic-specific transitions
        topic_transitions = {
            "music": [
                "Would you like to explore other music genres?",
                "Are you interested in music festivals as well?",
                "Should we look at venues known for live music?"
            ],
            "arts": [
                "Would you like to see theater performances too?",
                "Are you interested in art workshops or classes?",
                "Should we explore museums and cultural centers?"
            ],
            "theater": [
                "Would you like to see musical performances as well?",
                "Are you interested in comedy shows?",
                "Should we look at smaller theater venues?"
            ]
        }
        
        current_topic = topic_state.current_topic.lower()
        if current_topic in topic_transitions:
            suggestions.extend(topic_transitions[current_topic][:2])  # Limit to 2
        
        # Flow-specific transitions
        if flow_type == FlowType.EXPLORATION:
            suggestions.append("Would you like to dive deeper into any specific aspect?")
        
        elif flow_type == FlowType.BRANCH and topic_state.previous_topics:
            prev_topic = topic_state.previous_topics[-1]
            suggestions.append(f"Should we return to discussing {prev_topic}?")
        
        return suggestions[:3]  # Limit to 3 suggestions
