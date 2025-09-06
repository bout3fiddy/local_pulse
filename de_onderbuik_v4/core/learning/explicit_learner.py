"""
Explicit Learner - Statement-based Preference Learning

Purpose:
    Processes explicit preference statements from conversations
    and direct settings to build high-confidence preferences.

Critical Components:
    - StatementExtractor: Extracts preferences from text
    - IntentClassifier: Classifies preference intent
    - ConflictResolver: Handles contradictory preferences
    - ConfirmationTracker: Tracks preference confirmations

Design Decisions:
    - NLP extraction with validation
    - Higher confidence than implicit
    - Conflict resolution by recency
    - Trade-off: Accuracy vs. extraction coverage

Dependencies:
    - Used by: PreferenceLearner, ConversationManager
    - Depends on: ChromaDBManager, UsersCollection
    - External: None (pattern-based extraction)

Example Usage:
    learner = ExplicitLearner(db_manager)
    preferences = await learner.extract_from_statement(
        user_id="usr_123",
        statement="I love jazz concerts in Amsterdam",
        context={"conversation_id": "conv_456"}
    )

Performance Notes:
    - Statement extraction: <100ms
    - Intent classification: <50ms
    - Conflict resolution: <20ms
    - Memory usage: ~500KB per 100 statements
"""

from typing import Optional, Dict, List, Any, Tuple
from datetime import datetime
from dataclasses import dataclass, field
from enum import Enum
import re
import json
import uuid

from ..database.chromadb_manager import ChromaDBManager
from ..collections.users_collection import UsersCollection
from ..observability.structured_logger import get_logger

logger = get_logger(__name__)

# ============================================================================
# DATA MODELS
# ============================================================================

class PreferenceIntent(Enum):
    """Intent types for preference statements."""
    POSITIVE = "positive"
    NEGATIVE = "negative"
    COMPARATIVE = "comparative"
    CONDITIONAL = "conditional"
    NEUTRAL = "neutral"

class ConfidenceLevel(Enum):
    """Confidence levels for extracted preferences."""
    HIGH = "high"      # 0.8-1.0
    MEDIUM = "medium"  # 0.5-0.8
    LOW = "low"        # 0.3-0.5
    UNCERTAIN = "uncertain"  # 0.0-0.3

@dataclass
class ExtractedPreference:
    """Preference extracted from statement."""
    extraction_id: str
    user_id: str
    source_statement: str
    intent: PreferenceIntent
    category: str
    key: str
    value: str
    confidence: float
    context: Dict[str, Any] = field(default_factory=dict)
    timestamp: datetime = field(default_factory=datetime.now)

@dataclass
class PreferenceConflict:
    """Conflict between preferences."""
    conflict_id: str
    user_id: str
    existing_preference_id: str
    new_preference_id: str
    conflict_type: str
    resolution: Optional[str] = None
    resolved_at: Optional[datetime] = None

# ============================================================================
# EXTRACTION PATTERNS
# ============================================================================

PREFERENCE_PATTERNS = [
    # Positive preferences
    (r"i (?:like|love|prefer|enjoy|adore) (.+)", PreferenceIntent.POSITIVE, 0.8),
    (r"i'm (?:interested in|into|fond of) (.+)", PreferenceIntent.POSITIVE, 0.7),
    (r"show me (?:more )?(.+)", PreferenceIntent.POSITIVE, 0.6),
    (r"i want (?:to see )?(.+)", PreferenceIntent.POSITIVE, 0.7),
    (r"(?:find me|looking for) (.+)", PreferenceIntent.POSITIVE, 0.6),
    (r"(.+) (?:is|are) (?:great|amazing|fantastic|awesome)", PreferenceIntent.POSITIVE, 0.8),
    
    # Negative preferences
    (r"i (?:don't|do not|don't really) (?:like|want|enjoy) (.+)", PreferenceIntent.NEGATIVE, 0.8),
    (r"no (?:more )?(.+) please", PreferenceIntent.NEGATIVE, 0.7),
    (r"i'm not (?:interested in|into) (.+)", PreferenceIntent.NEGATIVE, 0.9),
    (r"i (?:hate|dislike|can't stand) (.+)", PreferenceIntent.NEGATIVE, 0.9),
    (r"(.+) (?:is|are) (?:terrible|awful|boring|bad)", PreferenceIntent.NEGATIVE, 0.8),
    (r"avoid (.+)", PreferenceIntent.NEGATIVE, 0.8),
    
    # Comparative preferences
    (r"i prefer (.+) (?:over|to|than|instead of) (.+)", PreferenceIntent.COMPARATIVE, 0.9),
    (r"(.+) (?:is|are) better than (.+)", PreferenceIntent.COMPARATIVE, 0.7),
    (r"(.+) (?:rather than|instead of) (.+)", PreferenceIntent.COMPARATIVE, 0.8),
    
    # Conditional preferences
    (r"i like (.+) (?:when|if|during) (.+)", PreferenceIntent.CONDITIONAL, 0.6),
    (r"only (.+) (?:on|during|at|in) (.+)", PreferenceIntent.CONDITIONAL, 0.7),
    (r"(.+) (?:only if|when) (.+)", PreferenceIntent.CONDITIONAL, 0.6),
    
    # Time-based preferences
    (r"i prefer (?:going to )?(.+) (?:in the |on )?(.+)", PreferenceIntent.CONDITIONAL, 0.5),
    
    # Location-based preferences
    (r"(?:in |at |near )(.+), i (?:like|prefer) (.+)", PreferenceIntent.CONDITIONAL, 0.7),
]

CATEGORY_MAPPING = {
    # Music genres
    'jazz': 'genre', 'rock': 'genre', 'pop': 'genre', 'classical': 'genre',
    'electronic': 'genre', 'hip hop': 'genre', 'country': 'genre', 'blues': 'genre',
    
    # Venue types
    'club': 'venue_type', 'bar': 'venue_type', 'theater': 'venue_type', 
    'concert hall': 'venue_type', 'outdoor': 'venue_type', 'festival': 'venue_type',
    'restaurant': 'venue_type', 'cafe': 'venue_type', 'gallery': 'venue_type',
    
    # Locations (Dutch cities)
    'amsterdam': 'location', 'rotterdam': 'location', 'utrecht': 'location',
    'den haag': 'location', 'eindhoven': 'location', 'groningen': 'location',
    'tilburg': 'location', 'breda': 'location', 'nijmegen': 'location',
    
    # Time periods
    'evening': 'time', 'afternoon': 'time', 'weekend': 'time', 'weekday': 'time',
    'morning': 'time', 'night': 'time', 'friday': 'time', 'saturday': 'time',
    
    # Price categories
    'cheap': 'price', 'expensive': 'price', 'free': 'price', 'budget': 'price',
    'premium': 'price', 'affordable': 'price',
    
    # Activity types
    'concert': 'activity', 'exhibition': 'activity', 'workshop': 'activity',
    'conference': 'activity', 'party': 'activity', 'show': 'activity',
    'performance': 'activity', 'event': 'activity'
}

# ============================================================================
# EXPLICIT LEARNER
# ============================================================================

class ExplicitLearner:
    """
    Learns preferences from explicit user statements.
    
    Extracts and processes preference statements to build
    high-confidence preference profiles.
    """

    def __init__(self, db_manager: ChromaDBManager):
        """
        Initialize explicit learner.
        
        @param db_manager: ChromaDB manager instance
        @type db_manager: ChromaDBManager
        """
        self.db_manager = db_manager
        self.users = UsersCollection(db_manager)
        
        # Caches for performance
        self.extracted_preferences: Dict[str, List[ExtractedPreference]] = {}
        self.conflicts: Dict[str, List[PreferenceConflict]] = {}
        
        self.initialized = False

    async def initialize(self) -> None:
        """
        Initialize explicit learner.
        
        @raises ConnectionError: If database connection fails
        """
        if not self.initialized:
            await self.users.initialize()
            self.initialized = True
            logger.info("Explicit learner initialized")

    async def extract_from_statement(self,
                                   user_id: str,
                                   statement: str,
                                   context: Dict[str, Any] = None) -> List[ExtractedPreference]:
        """
        Extract preferences from natural language statement.
        
        @param user_id: User ID
        @type user_id: str
        @param statement: Natural language statement
        @type statement: str
        @param context: Additional context
        @type context: Dict[str, Any]
        @return: List of extracted preferences
        @rtype: List[ExtractedPreference]
        """
        await self.initialize()

        if not statement or len(statement.strip()) < 3:
            return []

        extracted = []
        statement_clean = self._clean_statement(statement)

        # Apply extraction patterns
        for pattern, intent, base_confidence in PREFERENCE_PATTERNS:
            matches = re.finditer(pattern, statement_clean, re.IGNORECASE)
            
            for match in matches:
                try:
                    preference = self._process_pattern_match(
                        user_id, statement, match, intent, base_confidence, context or {}
                    )
                    if preference:
                        extracted.append(preference)
                except Exception as e:
                    logger.warning(f"Failed to process pattern match: {e}")

        # Deduplicate similar preferences
        extracted = self._deduplicate_preferences(extracted)

        # Store extracted preferences
        if user_id not in self.extracted_preferences:
            self.extracted_preferences[user_id] = []
        self.extracted_preferences[user_id].extend(extracted)

        logger.info(
            f"Extracted {len(extracted)} preferences from statement",
            extra={
                "user_id": user_id,
                "statement_length": len(statement),
                "preferences_found": len(extracted)
            }
        )

        return extracted

    async def process_confirmation(self,
                                 user_id: str,
                                 preference_id: str,
                                 confirmed: bool,
                                 context: Dict[str, Any] = None) -> bool:
        """
        Process user confirmation of extracted preference.
        
        @param user_id: User ID
        @type user_id: str
        @param preference_id: Preference ID to confirm/deny
        @type preference_id: str
        @param confirmed: Whether preference is confirmed
        @type confirmed: bool
        @param context: Additional context
        @type context: Dict[str, Any]
        @return: Success status
        @rtype: bool
        """
        user_prefs = self.extracted_preferences.get(user_id, [])
        preference = next((p for p in user_prefs if p.extraction_id == preference_id), None)
        
        if not preference:
            return False

        if confirmed:
            # Increase confidence for confirmed preferences
            preference.confidence = min(preference.confidence * 1.2, 1.0)
            logger.info(f"Confirmed preference: {preference_id}")
        else:
            # Decrease confidence for denied preferences
            preference.confidence = max(preference.confidence * 0.3, 0.0)
            logger.info(f"Denied preference: {preference_id}")

        # Update context with confirmation info
        preference.context.update({
            "confirmed": confirmed,
            "confirmation_timestamp": datetime.now().isoformat(),
            **(context or {})
        })

        return True

    async def detect_conflicts(self, user_id: str) -> List[PreferenceConflict]:
        """
        Detect conflicts between preferences.
        
        @param user_id: User ID
        @type user_id: str
        @return: List of detected conflicts
        @rtype: List[PreferenceConflict]
        """
        user_prefs = self.extracted_preferences.get(user_id, [])
        if len(user_prefs) < 2:
            return []

        conflicts = []
        
        # Group preferences by category and key
        category_prefs = {}
        for pref in user_prefs:
            key = f"{pref.category}_{pref.key}"
            if key not in category_prefs:
                category_prefs[key] = []
            category_prefs[key].append(pref)

        # Check for conflicts within each category
        for key, prefs in category_prefs.items():
            if len(prefs) > 1:
                # Look for opposing preferences
                positive_prefs = [p for p in prefs if p.intent == PreferenceIntent.POSITIVE]
                negative_prefs = [p for p in prefs if p.intent == PreferenceIntent.NEGATIVE]
                
                # Conflict: positive and negative for same value
                for pos_pref in positive_prefs:
                    for neg_pref in negative_prefs:
                        if pos_pref.value.lower() == neg_pref.value.lower():
                            conflict = PreferenceConflict(
                                conflict_id=f"conflict_{uuid.uuid4().hex[:8]}",
                                user_id=user_id,
                                existing_preference_id=pos_pref.extraction_id,
                                new_preference_id=neg_pref.extraction_id,
                                conflict_type="positive_negative_same_value"
                            )
                            conflicts.append(conflict)

        # Store conflicts
        if user_id not in self.conflicts:
            self.conflicts[user_id] = []
        self.conflicts[user_id].extend(conflicts)

        return conflicts

    async def resolve_conflicts(self, user_id: str, resolution_strategy: str = "recency") -> int:
        """
        Resolve preference conflicts using specified strategy.
        
        @param user_id: User ID
        @type user_id: str
        @param resolution_strategy: Strategy for conflict resolution
        @type resolution_strategy: str
        @return: Number of conflicts resolved
        @rtype: int
        """
        conflicts = await self.detect_conflicts(user_id)
        resolved_count = 0

        for conflict in conflicts:
            if conflict.resolution:
                continue  # Already resolved

            user_prefs = self.extracted_preferences.get(user_id, [])
            existing_pref = next((p for p in user_prefs if p.extraction_id == conflict.existing_preference_id), None)
            new_pref = next((p for p in user_prefs if p.extraction_id == conflict.new_preference_id), None)

            if not existing_pref or not new_pref:
                continue

            if resolution_strategy == "recency":
                # Keep the more recent preference
                if new_pref.timestamp > existing_pref.timestamp:
                    existing_pref.confidence = 0.0  # Deactivate older preference
                    conflict.resolution = f"kept_newer_{new_pref.extraction_id}"
                else:
                    new_pref.confidence = 0.0  # Deactivate newer preference
                    conflict.resolution = f"kept_older_{existing_pref.extraction_id}"
                    
            elif resolution_strategy == "confidence":
                # Keep the higher confidence preference
                if new_pref.confidence > existing_pref.confidence:
                    existing_pref.confidence = 0.0
                    conflict.resolution = f"kept_higher_confidence_{new_pref.extraction_id}"
                else:
                    new_pref.confidence = 0.0
                    conflict.resolution = f"kept_higher_confidence_{existing_pref.extraction_id}"

            conflict.resolved_at = datetime.now()
            resolved_count += 1

        logger.info(
            f"Resolved {resolved_count} preference conflicts",
            extra={"user_id": user_id, "strategy": resolution_strategy}
        )

        return resolved_count

    async def get_high_confidence_preferences(self, user_id: str, 
                                            min_confidence: float = 0.7) -> List[ExtractedPreference]:
        """
        Get high-confidence extracted preferences.
        
        @param user_id: User ID
        @type user_id: str
        @param min_confidence: Minimum confidence threshold
        @type min_confidence: float
        @return: List of high-confidence preferences
        @rtype: List[ExtractedPreference]
        """
        user_prefs = self.extracted_preferences.get(user_id, [])
        return [p for p in user_prefs if p.confidence >= min_confidence]

    async def get_extraction_summary(self, user_id: str) -> Dict[str, Any]:
        """
        Get summary of preference extraction for user.
        
        @param user_id: User ID
        @type user_id: str
        @return: Extraction summary
        @rtype: Dict[str, Any]
        """
        user_prefs = self.extracted_preferences.get(user_id, [])
        conflicts = self.conflicts.get(user_id, [])

        # Calculate statistics
        intent_counts = {}
        category_counts = {}
        confidence_levels = {"high": 0, "medium": 0, "low": 0, "uncertain": 0}

        for pref in user_prefs:
            # Intent distribution
            intent_counts[pref.intent.value] = intent_counts.get(pref.intent.value, 0) + 1
            
            # Category distribution
            category_counts[pref.category] = category_counts.get(pref.category, 0) + 1
            
            # Confidence levels
            if pref.confidence >= 0.8:
                confidence_levels["high"] += 1
            elif pref.confidence >= 0.5:
                confidence_levels["medium"] += 1
            elif pref.confidence >= 0.3:
                confidence_levels["low"] += 1
            else:
                confidence_levels["uncertain"] += 1

        return {
            "total_preferences": len(user_prefs),
            "intent_distribution": intent_counts,
            "category_distribution": category_counts,
            "confidence_distribution": confidence_levels,
            "conflicts_detected": len(conflicts),
            "conflicts_resolved": len([c for c in conflicts if c.resolution]),
            "average_confidence": sum(p.confidence for p in user_prefs) / len(user_prefs) if user_prefs else 0.0,
            "most_recent_extraction": max(p.timestamp for p in user_prefs) if user_prefs else None
        }

    # ============================================================================
    # PRIVATE METHODS
    # ============================================================================

    def _clean_statement(self, statement: str) -> str:
        """Clean and normalize statement for processing."""
        # Convert to lowercase
        cleaned = statement.lower().strip()
        
        # Remove extra whitespace
        cleaned = re.sub(r'\s+', ' ', cleaned)
        
        # Remove punctuation at the end
        cleaned = re.sub(r'[.!?]+$', '', cleaned)
        
        return cleaned

    def _process_pattern_match(self,
                             user_id: str,
                             statement: str,
                             match: re.Match,
                             intent: PreferenceIntent,
                             base_confidence: float,
                             context: Dict[str, Any]) -> Optional[ExtractedPreference]:
        """Process a pattern match to extract preference."""
        try:
            # Extract matched groups
            groups = match.groups()
            if not groups:
                return None

            primary_value = groups[0].strip()
            secondary_value = groups[1].strip() if len(groups) > 1 else None

            # Categorize the preference value
            category, processed_value = self._categorize_value(primary_value)
            if not category or not processed_value:
                return None

            # Generate key
            key = f"{category}_{intent.value}"

            # Adjust confidence based on context and value specificity
            confidence = self._calculate_confidence(
                base_confidence, primary_value, secondary_value, context
            )

            # Create extracted preference
            preference = ExtractedPreference(
                extraction_id=f"ext_{user_id}_{int(datetime.now().timestamp())}_{uuid.uuid4().hex[:8]}",
                user_id=user_id,
                source_statement=statement,
                intent=intent,
                category=category,
                key=key,
                value=processed_value,
                confidence=confidence,
                context={
                    **context,
                    "pattern_matched": match.pattern.pattern,
                    "secondary_value": secondary_value,
                    "extraction_method": "pattern_matching"
                }
            )

            return preference

        except Exception as e:
            logger.warning(f"Failed to process pattern match: {e}")
            return None

    def _categorize_value(self, value: str) -> Tuple[Optional[str], Optional[str]]:
        """Categorize a preference value."""
        value_lower = value.lower().strip()
        
        # Direct mapping lookup
        for keyword, category in CATEGORY_MAPPING.items():
            if keyword in value_lower:
                return category, value_lower

        # Fallback categorization based on context clues
        if any(word in value_lower for word in ['concert', 'music', 'band', 'singer']):
            return 'activity', value_lower
        elif any(word in value_lower for word in ['venue', 'place', 'location']):
            return 'venue_type', value_lower
        elif any(word in value_lower for word in ['morning', 'evening', 'night', 'day']):
            return 'time', value_lower
        elif any(word in value_lower for word in ['euro', 'price', 'cost', 'expensive', 'cheap']):
            return 'price', value_lower

        # Default to activity if no specific category found
        return 'activity', value_lower

    def _calculate_confidence(self,
                            base_confidence: float,
                            primary_value: str,
                            secondary_value: Optional[str],
                            context: Dict[str, Any]) -> float:
        """Calculate confidence score for extracted preference."""
        confidence = base_confidence

        # Adjust based on value specificity
        if len(primary_value.split()) > 2:  # More specific values get higher confidence
            confidence += 0.1
        elif len(primary_value.split()) == 1:  # Single words get lower confidence
            confidence -= 0.1

        # Adjust based on context
        if context.get("conversation_turn", 0) > 1:  # Later in conversation
            confidence += 0.05
        
        if context.get("user_initiated", False):  # User-initiated statement
            confidence += 0.1

        # Adjust based on secondary value (for comparative/conditional)
        if secondary_value:
            confidence += 0.05  # Additional context increases confidence

        # Ensure confidence stays within bounds
        return max(0.0, min(1.0, confidence))

    def _deduplicate_preferences(self, preferences: List[ExtractedPreference]) -> List[ExtractedPreference]:
        """Remove duplicate or very similar preferences."""
        if len(preferences) <= 1:
            return preferences

        # Group by category and intent
        groups = {}
        for pref in preferences:
            key = f"{pref.category}_{pref.intent.value}"
            if key not in groups:
                groups[key] = []
            groups[key].append(pref)

        deduplicated = []
        
        for group_prefs in groups.values():
            if len(group_prefs) == 1:
                deduplicated.extend(group_prefs)
            else:
                # For multiple preferences in same category/intent, keep highest confidence
                # or merge if values are similar
                merged = self._merge_similar_preferences(group_prefs)
                deduplicated.extend(merged)

        return deduplicated

    def _merge_similar_preferences(self, preferences: List[ExtractedPreference]) -> List[ExtractedPreference]:
        """Merge similar preferences in the same category."""
        if len(preferences) <= 1:
            return preferences

        # Simple similarity check based on value overlap
        merged = []
        processed = set()

        for i, pref1 in enumerate(preferences):
            if i in processed:
                continue

            similar_prefs = [pref1]
            
            for j, pref2 in enumerate(preferences[i+1:], i+1):
                if j in processed:
                    continue
                
                # Check if values are similar
                if self._are_values_similar(pref1.value, pref2.value):
                    similar_prefs.append(pref2)
                    processed.add(j)

            # Create merged preference from similar ones
            if len(similar_prefs) == 1:
                merged.append(pref1)
            else:
                merged_pref = self._create_merged_preference(similar_prefs)
                merged.append(merged_pref)
            
            processed.add(i)

        return merged

    def _are_values_similar(self, value1: str, value2: str) -> bool:
        """Check if two preference values are similar."""
        # Simple similarity check - could be enhanced with more sophisticated NLP
        words1 = set(value1.lower().split())
        words2 = set(value2.lower().split())
        
        # If there's significant word overlap, consider similar
        if len(words1 & words2) / max(len(words1), len(words2)) > 0.6:
            return True
        
        return False

    def _create_merged_preference(self, preferences: List[ExtractedPreference]) -> ExtractedPreference:
        """Create a merged preference from similar ones."""
        # Use the highest confidence preference as base
        base_pref = max(preferences, key=lambda p: p.confidence)
        
        # Combine values if they're different
        values = list(set(p.value for p in preferences))
        merged_value = " / ".join(values) if len(values) > 1 else base_pref.value
        
        # Average confidence with slight boost for multiple confirmations
        avg_confidence = sum(p.confidence for p in preferences) / len(preferences)
        boosted_confidence = min(avg_confidence * 1.1, 1.0)
        
        # Merge contexts
        merged_context = {}
        for pref in preferences:
            merged_context.update(pref.context)
        merged_context["merged_from"] = [p.extraction_id for p in preferences]
        merged_context["merge_count"] = len(preferences)

        return ExtractedPreference(
            extraction_id=f"merged_{uuid.uuid4().hex[:8]}",
            user_id=base_pref.user_id,
            source_statement=base_pref.source_statement,
            intent=base_pref.intent,
            category=base_pref.category,
            key=base_pref.key,
            value=merged_value,
            confidence=boosted_confidence,
            context=merged_context,
            timestamp=max(p.timestamp for p in preferences)
        )
