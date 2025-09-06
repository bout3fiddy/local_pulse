"""
Preference Learner - Intelligent User Preference Learning System

Purpose:
    Learns user preferences from both implicit behavior and explicit statements,
    maintaining confidence scores and temporal patterns for personalization.

Critical Components:
    - PreferenceLearner: Main orchestrator for preference learning
    - BehaviorAnalyzer: Analyzes implicit signals
    - StatementProcessor: Processes explicit preferences
    - ConfidenceCalculator: Computes preference confidence

Navigation Guide:
    1. Start with learn_from_interaction() for main flow
    2. See analyze_behavior() for implicit learning
    3. Check process_statement() for explicit preferences
    4. Review calculate_confidence() for scoring logic

Design Decisions:
    - Event-sourced learning for auditability
    - Exponential decay for old preferences (90-day half-life)
    - Multi-signal confidence calculation
    - Trade-off: Real-time learning vs. batch processing

Dependencies:
    - Used by: MainAgent, SearchEngine, RecommendationEngine
    - Depends on: UsersCollection, AnalyticsCollection
    - External: None

Example Usage:
    learner = PreferenceLearner()
    await learner.learn_from_interaction(
        user_id=user_id,
        interaction_type="event_click",
        data={"event_id": "evt_123", "dwell_time": 45}
    )
    preferences = await learner.get_preferences(user_id)

Performance Notes:
    - Interaction processing: <50ms
    - Batch learning: <5ms per interaction
    - Preference retrieval: <10ms
    - Memory usage: ~2MB per 1000 interactions
"""

from typing import Optional, Dict, List, Any, Tuple
from datetime import datetime, timedelta
from dataclasses import dataclass, field
from enum import Enum
import json
import math
import uuid
from collections import defaultdict

from ..database.chromadb_manager import ChromaDBManager
from ..collections.users_collection import UsersCollection
from ..observability.structured_logger import get_logger

logger = get_logger(__name__)

# ============================================================================
# DATA MODELS
# ============================================================================

class PreferenceType(Enum):
    """Types of preferences that can be learned."""
    POSITIVE = "positive"
    NEGATIVE = "negative"
    COMPARATIVE = "comparative"
    CONDITIONAL = "conditional"

class LearningSource(Enum):
    """Source of preference learning."""
    IMPLICIT = "implicit"
    EXPLICIT = "explicit"
    HYBRID = "hybrid"

@dataclass
class InteractionSignal:
    """Single interaction signal for learning."""
    signal_id: str
    user_id: str
    interaction_type: str
    timestamp: datetime
    data: Dict[str, Any]
    weight: float
    confidence: float = 0.5
    source: LearningSource = LearningSource.IMPLICIT

@dataclass
class LearnedPreference:
    """A learned preference with metadata."""
    # Identity
    preference_id: str
    user_id: str
    category: str  # venue, time, price, genre, etc.

    # Preference
    key: str  # e.g., "venue_type"
    value: Any  # e.g., "jazz_club"
    preference_type: PreferenceType

    # Confidence
    confidence: float  # 0.0 to 1.0
    signal_count: int  # number of supporting signals
    last_signal: datetime

    # Learning
    learned_from: LearningSource
    first_seen: datetime
    update_count: int

    # Metadata
    context: Dict[str, Any] = field(default_factory=dict)
    active: bool = True

# ============================================================================
# CONFIGURATION
# ============================================================================

BEHAVIOR_SIGNALS = {
    # Search behaviors
    'search_query': {'weight': 0.3, 'decay': 0.9},
    'search_refinement': {'weight': 0.4, 'decay': 0.9},
    'filter_selection': {'weight': 0.5, 'decay': 0.85},

    # Click behaviors
    'event_click': {'weight': 0.6, 'decay': 0.8},
    'event_save': {'weight': 0.9, 'decay': 0.7},
    'event_share': {'weight': 0.8, 'decay': 0.75},

    # Engagement behaviors
    'dwell_time': {'weight': 0.5, 'decay': 0.85},
    'return_visit': {'weight': 0.7, 'decay': 0.8},
    'recommendation_accept': {'weight': 0.8, 'decay': 0.7},

    # Negative signals
    'bounce': {'weight': -0.3, 'decay': 0.95},
    'search_abandonment': {'weight': -0.2, 'decay': 0.95},
    'recommendation_reject': {'weight': -0.4, 'decay': 0.9}
}

LEARNING_CONFIG = {
    # Learning parameters
    'min_signals_for_preference': 3,
    'confidence_threshold': 0.3,
    'max_preferences_per_category': 20,

    # Decay settings
    'preference_half_life_days': 90,
    'min_confidence': 0.1,
    'decay_check_interval': 86400,  # daily

    # Implicit learning
    'implicit_learning_enabled': True,
    'implicit_confidence_multiplier': 0.7,

    # Explicit learning
    'explicit_learning_enabled': True,
    'explicit_confidence_multiplier': 1.2,

    # Personalization
    'personalization_strength': 0.5,  # 0-1
    'diversity_factor': 0.2,
    'explanation_enabled': True
}

# ============================================================================
# PREFERENCE LEARNER
# ============================================================================

class PreferenceLearner:
    """
    Main orchestrator for preference learning.
    
    Coordinates implicit and explicit learning to build
    comprehensive user preference profiles.
    """

    def __init__(self, db_manager: ChromaDBManager):
        """
        Initialize preference learner.
        
        @param db_manager: ChromaDB manager instance
        @type db_manager: ChromaDBManager
        """
        self.db_manager = db_manager
        self.users = UsersCollection(db_manager)
        
        # In-memory caches for performance
        self.signals_cache: Dict[str, List[InteractionSignal]] = defaultdict(list)
        self.preferences_cache: Dict[str, Dict[str, LearnedPreference]] = defaultdict(dict)
        
        self.initialized = False

    async def initialize(self) -> None:
        """
        Initialize preference learner.
        
        @raises ConnectionError: If database connection fails
        """
        if not self.initialized:
            await self.users.initialize()
            self.initialized = True
            logger.info("Preference learner initialized")

    async def learn_from_interaction(self,
                                   user_id: str,
                                   interaction_type: str,
                                   data: Dict[str, Any]) -> str:
        """
        Process single interaction for learning.
        
        @param user_id: User ID
        @type user_id: str
        @param interaction_type: Type of interaction
        @type interaction_type: str
        @param data: Interaction data
        @type data: Dict[str, Any]
        @return: Signal ID
        @rtype: str
        @raises ValueError: If interaction data is invalid
        """
        await self.initialize()

        # Create interaction signal
        signal_id = f"sig_{user_id}_{int(datetime.now().timestamp())}_{uuid.uuid4().hex[:8]}"
        
        # Get signal configuration
        signal_config = BEHAVIOR_SIGNALS.get(interaction_type, {'weight': 1.0, 'decay': 0.9})
        
        signal = InteractionSignal(
            signal_id=signal_id,
            user_id=user_id,
            interaction_type=interaction_type,
            timestamp=datetime.now(),
            data=data,
            weight=signal_config['weight'],
            source=LearningSource.IMPLICIT
        )

        # Store signal
        self.signals_cache[user_id].append(signal)
        
        # Limit cache size
        if len(self.signals_cache[user_id]) > 1000:
            self.signals_cache[user_id] = self.signals_cache[user_id][-500:]

        # Process implicit learning
        if LEARNING_CONFIG['implicit_learning_enabled']:
            await self._process_implicit_signal(signal)

        logger.debug(
            f"Processed interaction signal: {interaction_type}",
            extra={
                "user_id": user_id,
                "signal_id": signal_id,
                "weight": signal.weight
            }
        )

        return signal_id

    async def learn_from_statement(self,
                                 user_id: str,
                                 statement: str,
                                 context: Dict[str, Any] = None) -> List[str]:
        """
        Process explicit preference statement.
        
        @param user_id: User ID
        @type user_id: str
        @param statement: Natural language preference statement
        @type statement: str
        @param context: Additional context
        @type context: Dict[str, Any]
        @return: List of preference IDs created/updated
        @rtype: List[str]
        """
        await self.initialize()

        if not LEARNING_CONFIG['explicit_learning_enabled']:
            return []

        # Extract preferences from statement
        extracted_prefs = self._extract_preferences_from_statement(statement, context or {})
        
        preference_ids = []
        
        for pref_data in extracted_prefs:
            # Create explicit signal
            signal = InteractionSignal(
                signal_id=f"exp_{user_id}_{int(datetime.now().timestamp())}_{uuid.uuid4().hex[:8]}",
                user_id=user_id,
                interaction_type="explicit_statement",
                timestamp=datetime.now(),
                data={
                    "statement": statement,
                    "extracted_preference": pref_data,
                    "context": context
                },
                weight=pref_data.get('confidence', 0.8),
                confidence=pref_data.get('confidence', 0.8),
                source=LearningSource.EXPLICIT
            )

            # Process explicit preference
            pref_id = await self._process_explicit_preference(signal, pref_data)
            if pref_id:
                preference_ids.append(pref_id)

        logger.info(
            f"Processed explicit statement: {len(preference_ids)} preferences",
            extra={
                "user_id": user_id,
                "statement_preview": statement[:50],
                "preferences_created": len(preference_ids)
            }
        )

        return preference_ids

    async def batch_learn(self, user_id: str, interactions: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Process multiple interactions efficiently.
        
        @param user_id: User ID
        @type user_id: str
        @param interactions: List of interaction data
        @type interactions: List[Dict[str, Any]]
        @return: Batch processing results
        @rtype: Dict[str, Any]
        """
        await self.initialize()

        results = {
            "processed": 0,
            "failed": 0,
            "signal_ids": [],
            "preferences_updated": 0
        }

        for interaction in interactions:
            try:
                signal_id = await self.learn_from_interaction(
                    user_id=user_id,
                    interaction_type=interaction.get('type'),
                    data=interaction.get('data', {})
                )
                results["signal_ids"].append(signal_id)
                results["processed"] += 1
            except Exception as e:
                logger.warning(f"Failed to process interaction: {e}")
                results["failed"] += 1

        # Update preferences after batch
        await self._update_user_preferences(user_id)
        results["preferences_updated"] = len(self.preferences_cache[user_id])

        return results

    async def get_preferences(self, user_id: str, category: Optional[str] = None) -> Dict[str, LearnedPreference]:
        """
        Retrieve learned preferences.
        
        @param user_id: User ID
        @type user_id: str
        @param category: Optional category filter
        @type category: Optional[str]
        @return: Dictionary of preferences
        @rtype: Dict[str, LearnedPreference]
        """
        await self.initialize()

        # Get from cache or compute
        if user_id not in self.preferences_cache:
            await self._compute_preferences(user_id)

        preferences = self.preferences_cache[user_id]

        if category:
            preferences = {
                k: v for k, v in preferences.items()
                if v.category == category
            }

        # Filter by confidence threshold
        threshold = LEARNING_CONFIG['confidence_threshold']
        preferences = {
            k: v for k, v in preferences.items()
            if v.confidence >= threshold and v.active
        }

        return preferences

    async def get_preference_confidence(self, user_id: str, preference_key: str) -> float:
        """
        Get confidence score for specific preference.
        
        @param user_id: User ID
        @type user_id: str
        @param preference_key: Preference key
        @type preference_key: str
        @return: Confidence score (0.0 to 1.0)
        @rtype: float
        """
        preferences = await self.get_preferences(user_id)
        preference = preferences.get(preference_key)
        return preference.confidence if preference else 0.0

    async def decay_preferences(self, user_id: str) -> int:
        """
        Apply time decay to old preferences.
        
        @param user_id: User ID
        @type user_id: str
        @return: Number of preferences decayed
        @rtype: int
        """
        preferences = await self.get_preferences(user_id)
        decayed_count = 0

        for pref_id, preference in preferences.items():
            days_elapsed = (datetime.now() - preference.last_signal).days
            if days_elapsed > 0:
                new_confidence = self._apply_decay(preference.confidence, days_elapsed)
                
                if new_confidence < LEARNING_CONFIG['min_confidence']:
                    preference.active = False
                else:
                    preference.confidence = new_confidence
                
                decayed_count += 1

        # Update cache
        self.preferences_cache[user_id] = preferences

        return decayed_count

    async def reset_preferences(self, user_id: str, category: Optional[str] = None) -> bool:
        """
        Clear learned preferences.
        
        @param user_id: User ID
        @type user_id: str
        @param category: Optional category filter
        @type category: Optional[str]
        @return: Success status
        @rtype: bool
        """
        try:
            if category:
                # Remove specific category
                preferences = self.preferences_cache.get(user_id, {})
                self.preferences_cache[user_id] = {
                    k: v for k, v in preferences.items()
                    if v.category != category
                }
            else:
                # Clear all preferences
                self.preferences_cache[user_id] = {}
                self.signals_cache[user_id] = []

            logger.info(
                f"Reset preferences for user: {user_id}",
                extra={"user_id": user_id, "category": category}
            )
            return True

        except Exception as e:
            logger.error(f"Failed to reset preferences: {e}", exc_info=True)
            return False

    # ============================================================================
    # PRIVATE METHODS
    # ============================================================================

    async def _process_implicit_signal(self, signal: InteractionSignal) -> None:
        """Process implicit learning signal."""
        # Extract preferences based on interaction type
        if signal.interaction_type in ['event_click', 'event_save']:
            await self._extract_event_preferences(signal)
        elif signal.interaction_type in ['search_query', 'search_refinement']:
            await self._extract_search_preferences(signal)
        elif signal.interaction_type == 'filter_selection':
            await self._extract_filter_preferences(signal)

    async def _process_explicit_preference(self, signal: InteractionSignal, pref_data: Dict[str, Any]) -> Optional[str]:
        """Process explicit preference from statement."""
        user_id = signal.user_id
        
        # Create or update preference
        preference = LearnedPreference(
            preference_id=f"pref_{user_id}_{pref_data['category']}_{uuid.uuid4().hex[:8]}",
            user_id=user_id,
            category=pref_data['category'],
            key=pref_data['key'],
            value=pref_data['value'],
            preference_type=PreferenceType(pref_data.get('type', 'positive')),
            confidence=pref_data['confidence'] * LEARNING_CONFIG['explicit_confidence_multiplier'],
            signal_count=1,
            last_signal=signal.timestamp,
            learned_from=LearningSource.EXPLICIT,
            first_seen=signal.timestamp,
            update_count=1,
            context=pref_data.get('context', {})
        )

        # Store in cache
        self.preferences_cache[user_id][preference.preference_id] = preference

        return preference.preference_id

    def _extract_preferences_from_statement(self, statement: str, context: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Extract preferences from natural language statement."""
        statement_lower = statement.lower()
        preferences = []

        # Simple pattern matching (would use NLP in production)
        patterns = [
            # Positive preferences
            (r"i (?:like|love|prefer|enjoy) (.+)", "positive", 0.8),
            (r"i'm interested in (.+)", "positive", 0.7),
            (r"show me more (.+)", "positive", 0.6),

            # Negative preferences
            (r"i (?:don't|do not) (?:like|want) (.+)", "negative", 0.8),
            (r"no (?:more)? (.+) please", "negative", 0.7),
            (r"i'm not interested in (.+)", "negative", 0.9),
        ]

        import re
        for pattern, pref_type, confidence in patterns:
            matches = re.findall(pattern, statement_lower)
            for match in matches:
                # Infer category and value
                category, value = self._categorize_preference_value(match.strip())
                if category and value:
                    preferences.append({
                        'category': category,
                        'key': f"{category}_{pref_type}",
                        'value': value,
                        'type': pref_type,
                        'confidence': confidence,
                        'context': context
                    })

        return preferences

    def _categorize_preference_value(self, value: str) -> Tuple[Optional[str], Optional[str]]:
        """Categorize a preference value."""
        value_lower = value.lower()
        
        # Category keywords
        categories = {
            'genre': ['jazz', 'rock', 'pop', 'classical', 'electronic', 'hip hop', 'country'],
            'venue_type': ['club', 'bar', 'theater', 'concert hall', 'outdoor', 'festival'],
            'location': ['amsterdam', 'rotterdam', 'utrecht', 'den haag', 'eindhoven'],
            'time': ['evening', 'afternoon', 'weekend', 'weekday', 'morning', 'night'],
            'price': ['cheap', 'expensive', 'free', 'budget', 'premium'],
            'activity': ['concert', 'exhibition', 'workshop', 'conference', 'party']
        }

        for category, keywords in categories.items():
            if any(keyword in value_lower for keyword in keywords):
                return category, value

        # Default to activity if no specific category found
        return 'activity', value

    async def _extract_event_preferences(self, signal: InteractionSignal) -> None:
        """Extract preferences from event interactions."""
        data = signal.data
        
        # Extract event details for preference learning
        if 'categories' in data:
            for category in data['categories']:
                await self._update_preference(
                    signal.user_id, 'genre', category, 
                    signal.weight, signal.timestamp
                )

        if 'venue_type' in data:
            await self._update_preference(
                signal.user_id, 'venue_type', data['venue_type'],
                signal.weight, signal.timestamp
            )

        if 'price' in data:
            price_range = self._categorize_price(data['price'])
            await self._update_preference(
                signal.user_id, 'price_range', price_range,
                signal.weight, signal.timestamp
            )

    async def _extract_search_preferences(self, signal: InteractionSignal) -> None:
        """Extract preferences from search behavior."""
        query = signal.data.get('query', '')
        if not query:
            return

        # Simple keyword extraction
        categories = self._infer_categories_from_query(query)
        for category in categories:
            await self._update_preference(
                signal.user_id, 'genre', category,
                signal.weight * 0.5,  # Lower weight for inferred preferences
                signal.timestamp
            )

    async def _extract_filter_preferences(self, signal: InteractionSignal) -> None:
        """Extract preferences from filter usage."""
        filter_data = signal.data
        
        for filter_key, filter_value in filter_data.items():
            if filter_key in ['category', 'genre', 'venue_type', 'location']:
                await self._update_preference(
                    signal.user_id, filter_key, filter_value,
                    signal.weight, signal.timestamp
                )

    async def _update_preference(self, user_id: str, category: str, value: str, 
                               weight: float, timestamp: datetime) -> None:
        """Update or create a preference."""
        pref_key = f"{category}_{value}"
        preferences = self.preferences_cache[user_id]
        
        if pref_key in preferences:
            # Update existing preference
            pref = preferences[pref_key]
            pref.signal_count += 1
            pref.last_signal = timestamp
            pref.update_count += 1
            
            # Recalculate confidence
            pref.confidence = self._calculate_confidence([weight], pref.signal_count)
        else:
            # Create new preference
            preferences[pref_key] = LearnedPreference(
                preference_id=pref_key,
                user_id=user_id,
                category=category,
                key=pref_key,
                value=value,
                preference_type=PreferenceType.POSITIVE,
                confidence=self._calculate_confidence([weight], 1),
                signal_count=1,
                last_signal=timestamp,
                learned_from=LearningSource.IMPLICIT,
                first_seen=timestamp,
                update_count=1
            )

    def _calculate_confidence(self, signals: List[float], signal_count: int) -> float:
        """Calculate preference confidence from signals."""
        if not signals:
            return 0.0

        # Base confidence from count
        count_factor = min(signal_count / 10, 1.0)  # Max at 10 signals

        # Signal strength factor
        avg_strength = sum(abs(s) for s in signals) / len(signals)
        strength_factor = min(avg_strength, 1.0)

        # Consistency factor (all positive or all negative)
        consistency = 1.0 if all(s > 0 for s in signals) or all(s < 0 for s in signals) else 0.7

        return count_factor * strength_factor * consistency

    def _apply_decay(self, confidence: float, days_elapsed: int) -> float:
        """Apply time decay to preference confidence."""
        half_life = LEARNING_CONFIG['preference_half_life_days']
        decay_factor = 0.5 ** (days_elapsed / half_life)
        
        new_confidence = confidence * decay_factor
        return max(new_confidence, LEARNING_CONFIG['min_confidence'])

    def _infer_categories_from_query(self, query: str) -> List[str]:
        """Infer categories from search query."""
        query_lower = query.lower()
        categories = []
        
        category_keywords = {
            'music': ['music', 'concert', 'band', 'singer', 'jazz', 'rock', 'pop'],
            'arts': ['art', 'exhibition', 'gallery', 'painting', 'sculpture'],
            'theater': ['theater', 'play', 'drama', 'comedy', 'musical'],
            'sports': ['sports', 'football', 'basketball', 'tennis', 'match'],
            'food': ['food', 'restaurant', 'cuisine', 'dining', 'chef'],
            'workshop': ['workshop', 'class', 'course', 'training', 'learn']
        }
        
        for category, keywords in category_keywords.items():
            if any(keyword in query_lower for keyword in keywords):
                categories.append(category)
        
        return categories

    def _categorize_price(self, price: float) -> str:
        """Categorize price into ranges."""
        if price == 0:
            return "free"
        elif price < 20:
            return "budget"
        elif price < 50:
            return "moderate"
        elif price < 100:
            return "premium"
        else:
            return "luxury"

    async def _compute_preferences(self, user_id: str) -> None:
        """Compute preferences from signals."""
        signals = self.signals_cache.get(user_id, [])
        if not signals:
            return

        # Apply time decay to signals
        decayed_signals = self._apply_signal_decay(signals)
        
        # Group signals by category
        category_signals = defaultdict(list)
        for signal in decayed_signals:
            # Extract category from signal data
            categories = self._extract_signal_categories(signal)
            for category in categories:
                category_signals[category].append(signal)

        # Create preferences from grouped signals
        preferences = {}
        for category, cat_signals in category_signals.items():
            if len(cat_signals) >= LEARNING_CONFIG['min_signals_for_preference']:
                pref = self._create_preference_from_signals(user_id, category, cat_signals)
                if pref and pref.confidence >= LEARNING_CONFIG['confidence_threshold']:
                    preferences[pref.preference_id] = pref

        self.preferences_cache[user_id] = preferences

    def _apply_signal_decay(self, signals: List[InteractionSignal]) -> List[InteractionSignal]:
        """Apply time decay to signals."""
        now = datetime.now()
        half_life_days = LEARNING_CONFIG['preference_half_life_days']
        
        decayed_signals = []
        for signal in signals:
            days_ago = (now - signal.timestamp).days
            decay_factor = 0.5 ** (days_ago / half_life_days)
            
            if decay_factor >= 0.1:  # Keep signals with >10% strength
                signal.weight *= decay_factor
                decayed_signals.append(signal)

        return decayed_signals

    def _extract_signal_categories(self, signal: InteractionSignal) -> List[str]:
        """Extract categories from signal data."""
        categories = []
        data = signal.data

        if 'category' in data:
            categories.append(data['category'])
        if 'categories' in data:
            categories.extend(data['categories'])
        if 'venue_type' in data:
            categories.append(f"venue_{data['venue_type']}")
        if 'location' in data:
            categories.append(f"location_{data['location']}")

        return categories

    def _create_preference_from_signals(self, user_id: str, category: str, 
                                      signals: List[InteractionSignal]) -> Optional[LearnedPreference]:
        """Create preference from grouped signals."""
        if not signals:
            return None

        # Calculate aggregated values
        weights = [s.weight for s in signals]
        confidence = self._calculate_confidence(weights, len(signals))
        
        # Determine most common value
        values = []
        for signal in signals:
            if category.startswith('venue_'):
                values.append(signal.data.get('venue_type', ''))
            elif category.startswith('location_'):
                values.append(signal.data.get('location', ''))
            else:
                values.extend(signal.data.get('categories', []))

        if not values:
            return None

        # Get most frequent value
        from collections import Counter
        most_common = Counter(values).most_common(1)
        if not most_common:
            return None

        value = most_common[0][0]

        return LearnedPreference(
            preference_id=f"pref_{user_id}_{category}_{uuid.uuid4().hex[:8]}",
            user_id=user_id,
            category=category,
            key=f"{category}_{value}",
            value=value,
            preference_type=PreferenceType.POSITIVE,
            confidence=confidence,
            signal_count=len(signals),
            last_signal=max(s.timestamp for s in signals),
            learned_from=LearningSource.IMPLICIT,
            first_seen=min(s.timestamp for s in signals),
            update_count=1
        )

    async def _update_user_preferences(self, user_id: str) -> None:
        """Update user preferences in database."""
        try:
            preferences = await self.get_preferences(user_id)
            
            # Convert to user preferences format for compatibility
            user_preferences = {}
            
            # Extract top categories
            category_prefs = [p for p in preferences.values() if p.category == 'genre']
            if category_prefs:
                top_categories = sorted(category_prefs, key=lambda x: x.confidence, reverse=True)[:3]
                user_preferences['categories'] = [p.value for p in top_categories]

            # Extract location preferences
            location_prefs = [p for p in preferences.values() if p.category.startswith('location')]
            if location_prefs:
                top_location = max(location_prefs, key=lambda x: x.confidence)
                user_preferences['city'] = top_location.value

            # Update user if we have preferences
            if user_preferences:
                await self.users.update_preferences(user_id, user_preferences)
                
                logger.debug(
                    f"Updated user preferences: {user_id}",
                    extra={
                        "user_id": user_id,
                        "total_preferences": len(preferences),
                        "categories_updated": len(user_preferences)
                    }
                )

        except Exception as e:
            logger.error(f"Failed to update user preferences: {e}", exc_info=True)
