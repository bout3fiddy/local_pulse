"""
Memory Synthesis - Extract and Store Conversation Insights

Purpose:
    Synthesizes conversation content into structured memories
    for long-term retention and future reference.

Critical Components:
    - MemorySynthesizer: Main synthesis logic
    - InformationExtractor: Extracts key facts
    - PreferenceDetector: Identifies preferences
    - IntentClassifier: Understands user goals

Navigation Guide:
    1. Start with synthesize() for main synthesis flow
    2. See extract_information() for fact extraction
    3. Check detect_preferences() for preference learning
    4. Review classify_intent() for goal understanding

Design Decisions:
    - Synthesis every 5 turns
    - Structured extraction with schemas
    - Preference confidence scoring
    - Trade-off: Processing cost vs. memory quality

Dependencies:
    - Used by: ConversationManager
    - Depends on: ConversationTurn models
    - External: None (could integrate with LLM for better synthesis)

Example Usage:
    synthesizer = MemorySynthesizer()
    memories = await synthesizer.synthesize(
        conversation_turns=turns,
        user_profile=profile
    )

Performance Notes:
    - Synthesis time: <100ms
    - Memory extraction: <50ms
    - Preference detection: <30ms
    - Memory usage: ~500KB per synthesis
"""

from typing import Optional, Dict, List, Any, Tuple
from datetime import datetime, timedelta
from dataclasses import dataclass, field
from collections import Counter, defaultdict
import re
import json

from ..observability.structured_logger import get_logger

logger = get_logger(__name__)

# ============================================================================
# DATA MODELS
# ============================================================================

@dataclass
class Entity:
    """Extracted entity with metadata."""
    name: str
    entity_type: str  # 'person', 'location', 'event', 'venue', 'time'
    confidence: float
    mentions: int
    first_seen: datetime
    last_seen: datetime
    context: List[str] = field(default_factory=list)

@dataclass
class ConversationMemory:
    """Synthesized conversation memory."""
    # Identity
    memory_id: str
    conversation_id: str
    user_id: str

    # Temporal
    timestamp: datetime
    turn_range: Tuple[int, int]

    # Content
    summary: str
    key_facts: List[str]
    entities: List[Entity]

    # Preferences
    expressed_preferences: Dict[str, Any]
    preference_confidence: Dict[str, float]

    # Intent
    primary_intent: str
    secondary_intents: List[str]

    # Outcome
    resolved: bool
    satisfaction_score: Optional[float]
    
    # Metadata
    synthesis_version: str = "1.0"
    processing_time_ms: int = 0

@dataclass
class PreferenceInsight:
    """Detected preference from conversation."""
    preference_type: str  # 'category', 'location', 'price', 'time', 'venue'
    value: str
    confidence: float
    evidence: List[str]
    first_expressed: datetime
    reinforcement_count: int

@dataclass
class IntentClassification:
    """Classified user intent."""
    primary_intent: str
    confidence: float
    secondary_intents: List[Tuple[str, float]]
    evidence_turns: List[int]

# ============================================================================
# CONFIGURATION
# ============================================================================

SYNTHESIS_CONFIG = {
    # Processing intervals
    'synthesis_interval': 5,  # turns
    'min_turns_for_synthesis': 3,
    
    # Confidence thresholds
    'min_preference_confidence': 0.6,
    'min_intent_confidence': 0.5,
    'min_entity_confidence': 0.4,
    
    # Memory limits
    'max_key_facts': 10,
    'max_entities': 15,
    'max_preferences': 8,
    
    # Intent categories
    'intent_patterns': {
        'search_events': ['find', 'search', 'looking for', 'what events', 'show me'],
        'get_recommendations': ['recommend', 'suggest', 'what should', 'any ideas'],
        'get_information': ['tell me about', 'what is', 'how does', 'explain'],
        'book_tickets': ['book', 'buy tickets', 'reserve', 'purchase'],
        'compare_options': ['compare', 'which is better', 'difference between'],
        'plan_activity': ['plan', 'organize', 'schedule', 'when should'],
        'express_preference': ['I like', 'I prefer', 'I love', 'I enjoy', 'I hate']
    }
}

# ============================================================================
# MEMORY SYNTHESIZER
# ============================================================================

class MemorySynthesizer:
    """
    Synthesizes conversation content into structured memories.

    Extracts key information, preferences, and intents from
    conversation turns for long-term storage and learning.
    """

    def __init__(self):
        """Initialize memory synthesizer."""
        self.information_extractor = InformationExtractor()
        self.preference_detector = PreferenceDetector()
        self.intent_classifier = IntentClassifier()

    async def synthesize(self,
                        conversation_turns: List[Any],
                        user_id: str,
                        conversation_id: str,
                        user_profile: Optional[Dict[str, Any]] = None) -> ConversationMemory:
        """
        Synthesize conversation turns into structured memory.
        
        @param conversation_turns: List of conversation turns
        @param user_id: User identifier
        @param conversation_id: Conversation identifier
        @param user_profile: User profile for context
        @return: Synthesized memory
        @raises ValueError: If insufficient turns for synthesis
        """
        start_time = datetime.now()
        
        if len(conversation_turns) < SYNTHESIS_CONFIG['min_turns_for_synthesis']:
            raise ValueError("Insufficient turns for synthesis")
        
        # Extract key information
        key_facts = await self.information_extractor.extract_facts(conversation_turns)
        entities = await self.information_extractor.extract_entities(conversation_turns)
        
        # Detect preferences
        preferences = await self.preference_detector.detect_preferences(
            conversation_turns, user_profile
        )
        
        # Classify intents
        intent_classification = await self.intent_classifier.classify_intents(conversation_turns)
        
        # Generate summary
        summary = self._generate_summary(conversation_turns, entities, intent_classification)
        
        # Determine resolution status
        resolved, satisfaction = self._assess_outcome(conversation_turns, intent_classification)
        
        # Create memory
        memory_id = f"mem_{user_id}_{int(datetime.now().timestamp())}"
        turn_range = (0, len(conversation_turns) - 1)
        
        # Calculate processing time
        processing_time = max(1, int((datetime.now() - start_time).total_seconds() * 1000))
        
        memory = ConversationMemory(
            memory_id=memory_id,
            conversation_id=conversation_id,
            user_id=user_id,
            timestamp=datetime.now(),
            turn_range=turn_range,
            summary=summary,
            key_facts=key_facts,
            entities=entities,
            expressed_preferences={p.preference_type: p.value for p in preferences},
            preference_confidence={p.preference_type: p.confidence for p in preferences},
            primary_intent=intent_classification.primary_intent,
            secondary_intents=[intent for intent, _ in intent_classification.secondary_intents],
            resolved=resolved,
            satisfaction_score=satisfaction,
            processing_time_ms=processing_time
        )
        
        logger.info(
            f"Synthesized conversation memory: {memory_id}",
            extra={
                "user_id": user_id,
                "conversation_id": conversation_id,
                "turns_processed": len(conversation_turns),
                "key_facts": len(key_facts),
                "entities": len(entities),
                "preferences": len(preferences),
                "primary_intent": intent_classification.primary_intent,
                "processing_time_ms": memory.processing_time_ms
            }
        )
        
        return memory

    def _generate_summary(self,
                         turns: List[Any],
                         entities: List[Entity],
                         intent: IntentClassification) -> str:
        """
        Generate conversation summary.
        
        @param turns: Conversation turns
        @param entities: Extracted entities
        @param intent: Intent classification
        @return: Generated summary
        """
        # Extract key elements for summary
        main_topics = []
        if entities:
            # Group entities by type
            entity_groups = defaultdict(list)
            for entity in entities[:5]:  # Top 5 entities
                entity_groups[entity.entity_type].append(entity.name)
            
            for entity_type, names in entity_groups.items():
                if len(names) == 1:
                    main_topics.append(f"{names[0]}")
                else:
                    main_topics.append(f"{', '.join(names[:2])}")
        
        # Build summary based on intent
        intent_summaries = {
            'search_events': f"User searched for events",
            'get_recommendations': f"User requested event recommendations",
            'get_information': f"User inquired about event information",
            'book_tickets': f"User attempted to book tickets",
            'compare_options': f"User compared event options",
            'plan_activity': f"User planned activities",
            'express_preference': f"User expressed preferences"
        }
        
        base_summary = intent_summaries.get(intent.primary_intent, "User had a conversation")
        
        if main_topics:
            summary = f"{base_summary} related to {', '.join(main_topics)}"
        else:
            summary = base_summary
        
        # Add turn count
        summary += f" ({len(turns)} turns)"
        
        return summary

    def _assess_outcome(self,
                       turns: List[Any],
                       intent: IntentClassification) -> Tuple[bool, Optional[float]]:
        """
        Assess conversation outcome and satisfaction.
        
        @param turns: Conversation turns
        @param intent: Intent classification
        @return: (resolved, satisfaction_score)
        """
        # Simple heuristics for outcome assessment
        if not turns:
            return False, None
        
        last_turn = turns[-1]
        last_content = last_turn.content.lower() if hasattr(last_turn, 'content') else ""
        
        # Check for positive indicators
        positive_indicators = [
            'thank', 'thanks', 'perfect', 'great', 'excellent', 
            'exactly', 'that works', 'sounds good'
        ]
        
        negative_indicators = [
            'no', 'not what', 'wrong', 'not helpful', 'disappointed',
            'not working', 'problem'
        ]
        
        positive_score = sum(1 for indicator in positive_indicators if indicator in last_content)
        negative_score = sum(1 for indicator in negative_indicators if indicator in last_content)
        
        if positive_score > negative_score:
            resolved = True
            satisfaction = 0.8 + (positive_score * 0.1)
        elif negative_score > positive_score:
            resolved = False
            satisfaction = 0.3 - (negative_score * 0.1)
        else:
            # Neutral - assume partially resolved
            resolved = len(turns) > 3  # Longer conversations more likely resolved
            satisfaction = 0.6
        
        # Clamp satisfaction score
        satisfaction = max(0.0, min(1.0, satisfaction)) if satisfaction else None
        
        return resolved, satisfaction

# ============================================================================
# INFORMATION EXTRACTOR
# ============================================================================

class InformationExtractor:
    """Extracts key facts and entities from conversation."""
    
    async def extract_facts(self, turns: List[Any]) -> List[str]:
        """
        Extract key facts from conversation turns.
        
        @param turns: Conversation turns
        @return: List of key facts
        """
        facts = []
        
        for turn in turns:
            if not hasattr(turn, 'content') or turn.role != 'user':
                continue
            
            content = turn.content.lower()
            
            # Extract factual statements (simple pattern matching)
            fact_patterns = [
                r"i (like|love|enjoy|prefer) (.+)",
                r"i am (looking for|interested in|searching for) (.+)",
                r"i want (.+)",
                r"i need (.+)",
                r"my budget is (.+)",
                r"i live in (.+)",
                r"i work (.+)",
                r"i usually (.+)"
            ]
            
            for pattern in fact_patterns:
                matches = re.findall(pattern, content)
                for match in matches:
                    if isinstance(match, tuple):
                        fact = f"User {match[0]} {match[1]}"
                    else:
                        fact = f"User {match}"
                    facts.append(fact.strip())
        
        # Remove duplicates and limit
        unique_facts = list(set(facts))
        return unique_facts[:SYNTHESIS_CONFIG['max_key_facts']]
    
    async def extract_entities(self, turns: List[Any]) -> List[Entity]:
        """
        Extract entities from conversation turns.
        
        @param turns: Conversation turns
        @return: List of extracted entities
        """
        entity_mentions = defaultdict(lambda: {
            'count': 0,
            'contexts': [],
            'first_seen': None,
            'last_seen': None,
            'type': 'unknown'
        })
        
        # Entity patterns
        patterns = {
            'location': [
                'amsterdam', 'rotterdam', 'utrecht', 'the hague', 'eindhoven',
                'netherlands', 'holland', 'europe'
            ],
            'event_type': [
                'concert', 'show', 'exhibition', 'festival', 'workshop',
                'conference', 'theater', 'opera', 'ballet', 'comedy'
            ],
            'venue': [
                'concertgebouw', 'paradiso', 'melkweg', 'carré', 'ziggo dome',
                'theater', 'museum', 'gallery', 'club', 'hall'
            ],
            'time': [
                'tonight', 'tomorrow', 'weekend', 'today', 'next week',
                'monday', 'tuesday', 'wednesday', 'thursday', 'friday',
                'saturday', 'sunday'
            ]
        }
        
        for turn in turns:
            if not hasattr(turn, 'content'):
                continue
                
            content = turn.content.lower()
            timestamp = getattr(turn, 'timestamp', datetime.now())
            
            # Find entity mentions
            for entity_type, keywords in patterns.items():
                for keyword in keywords:
                    if keyword in content:
                        entity_data = entity_mentions[keyword]
                        entity_data['count'] += 1
                        entity_data['contexts'].append(content[:50])  # First 50 chars
                        entity_data['type'] = entity_type
                        
                        if entity_data['first_seen'] is None:
                            entity_data['first_seen'] = timestamp
                        entity_data['last_seen'] = timestamp
        
        # Convert to Entity objects
        entities = []
        for entity_name, data in entity_mentions.items():
            if data['count'] >= 1:  # At least one mention
                confidence = min(0.4 + (data['count'] * 0.2), 1.0)
                
                entity = Entity(
                    name=entity_name.title(),
                    entity_type=data['type'],
                    confidence=confidence,
                    mentions=data['count'],
                    first_seen=data['first_seen'],
                    last_seen=data['last_seen'],
                    context=data['contexts'][:3]  # Keep top 3 contexts
                )
                entities.append(entity)
        
        # Sort by relevance (mentions * confidence)
        entities.sort(key=lambda e: e.mentions * e.confidence, reverse=True)
        
        return entities[:SYNTHESIS_CONFIG['max_entities']]

# ============================================================================
# PREFERENCE DETECTOR
# ============================================================================

class PreferenceDetector:
    """Detects user preferences from conversation."""
    
    async def detect_preferences(self,
                               turns: List[Any],
                               user_profile: Optional[Dict[str, Any]] = None) -> List[PreferenceInsight]:
        """
        Detect user preferences from conversation turns.
        
        @param turns: Conversation turns
        @param user_profile: Existing user profile for context
        @return: List of preference insights
        """
        preferences = []
        
        # Preference patterns
        preference_patterns = {
            'category': {
                'patterns': [r"i (like|love|enjoy|prefer) (.+)", r"i'm into (.+)"],
                'keywords': ['music', 'art', 'theater', 'sports', 'food', 'comedy']
            },
            'location': {
                'patterns': [r"i live in (.+)", r"i prefer (.+) area", r"close to (.+)"],
                'keywords': ['amsterdam', 'rotterdam', 'utrecht', 'center', 'north', 'south']
            },
            'price': {
                'patterns': [r"budget is (.+)", r"can spend (.+)", r"max (.+) euro"],
                'keywords': ['cheap', 'expensive', 'affordable', 'free', 'budget']
            },
            'time': {
                'patterns': [r"i prefer (.+) events", r"usually go (.+)"],
                'keywords': ['evening', 'afternoon', 'weekend', 'weekday', 'morning']
            }
        }
        
        for turn in turns:
            if not hasattr(turn, 'content') or turn.role != 'user':
                continue
            
            content = turn.content.lower()
            timestamp = getattr(turn, 'timestamp', datetime.now())
            
            for pref_type, config in preference_patterns.items():
                # Pattern matching
                for pattern in config['patterns']:
                    matches = re.findall(pattern, content)
                    for match in matches:
                        if isinstance(match, tuple):
                            value = match[-1].strip()  # Last group
                        else:
                            value = match.strip()
                        
                        if value and len(value) > 2:  # Valid preference
                            confidence = 0.7  # Pattern-based confidence
                            
                            preference = PreferenceInsight(
                                preference_type=pref_type,
                                value=value,
                                confidence=confidence,
                                evidence=[content],
                                first_expressed=timestamp,
                                reinforcement_count=1
                            )
                            preferences.append(preference)
                
                # Keyword matching
                for keyword in config['keywords']:
                    if keyword in content:
                        confidence = 0.5  # Lower confidence for keywords
                        
                        preference = PreferenceInsight(
                            preference_type=pref_type,
                            value=keyword,
                            confidence=confidence,
                            evidence=[content],
                            first_expressed=timestamp,
                            reinforcement_count=1
                        )
                        preferences.append(preference)
        
        # Consolidate similar preferences
        consolidated = self._consolidate_preferences(preferences)
        
        # Filter by confidence threshold
        filtered = [
            p for p in consolidated 
            if p.confidence >= SYNTHESIS_CONFIG['min_preference_confidence']
        ]
        
        return filtered[:SYNTHESIS_CONFIG['max_preferences']]
    
    def _consolidate_preferences(self, preferences: List[PreferenceInsight]) -> List[PreferenceInsight]:
        """
        Consolidate similar preferences.
        
        @param preferences: Raw preferences
        @return: Consolidated preferences
        """
        # Group by type and similar values
        groups = defaultdict(list)
        
        for pref in preferences:
            key = f"{pref.preference_type}:{pref.value.lower()}"
            groups[key].append(pref)
        
        consolidated = []
        for group in groups.values():
            if len(group) == 1:
                consolidated.append(group[0])
            else:
                # Merge multiple instances
                merged = group[0]
                merged.reinforcement_count = len(group)
                merged.confidence = min(0.9, merged.confidence + (len(group) - 1) * 0.1)
                merged.evidence = [p.evidence[0] for p in group[:3]]  # Keep top 3 evidence
                consolidated.append(merged)
        
        return consolidated

# ============================================================================
# INTENT CLASSIFIER
# ============================================================================

class IntentClassifier:
    """Classifies user intents from conversation."""
    
    async def classify_intents(self, turns: List[Any]) -> IntentClassification:
        """
        Classify primary and secondary intents from conversation.
        
        @param turns: Conversation turns
        @return: Intent classification
        """
        intent_scores = defaultdict(float)
        evidence_turns = defaultdict(list)
        
        for i, turn in enumerate(turns):
            if not hasattr(turn, 'content') or turn.role != 'user':
                continue
            
            content = turn.content.lower()
            
            # Score each intent based on patterns
            for intent, patterns in SYNTHESIS_CONFIG['intent_patterns'].items():
                score = 0
                for pattern in patterns:
                    if pattern in content:
                        score += 1
                
                if score > 0:
                    # Weight by position (later turns more important)
                    position_weight = (i + 1) / len(turns)
                    weighted_score = score * (0.5 + position_weight * 0.5)
                    intent_scores[intent] += weighted_score
                    evidence_turns[intent].append(i)
        
        if not intent_scores:
            # Default intent if no patterns match
            return IntentClassification(
                primary_intent='general_inquiry',
                confidence=0.3,
                secondary_intents=[],
                evidence_turns=[]
            )
        
        # Sort intents by score
        sorted_intents = sorted(intent_scores.items(), key=lambda x: x[1], reverse=True)
        
        # Primary intent
        primary_intent, primary_score = sorted_intents[0]
        primary_confidence = min(primary_score / len(turns), 1.0)
        
        # Secondary intents
        secondary_intents = []
        for intent, score in sorted_intents[1:3]:  # Top 2 secondary
            confidence = min(score / len(turns), 1.0)
            if confidence >= SYNTHESIS_CONFIG['min_intent_confidence']:
                secondary_intents.append((intent, confidence))
        
        return IntentClassification(
            primary_intent=primary_intent,
            confidence=primary_confidence,
            secondary_intents=secondary_intents,
            evidence_turns=evidence_turns[primary_intent]
        )
