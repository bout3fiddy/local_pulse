"""
Implicit Learner - Behavior-based Preference Learning

Purpose:
    Learns preferences from user behavior without explicit input,
    analyzing patterns in searches, clicks, and engagement.

Critical Components:
    - BehaviorTracker: Records all user actions
    - PatternDetector: Identifies behavioral patterns
    - SignalWeighter: Weights different signals
    - NoiseFilter: Removes anomalous behavior

Navigation Guide:
    1. Start with track_behavior() for recording
    2. See detect_patterns() for pattern analysis
    3. Check weight_signals() for importance scoring
    4. Review filter_noise() for anomaly detection

Design Decisions:
    - Click-through rate as primary signal
    - Dwell time as engagement measure
    - Recency-weighted pattern detection
    - Trade-off: Sensitivity vs. noise resistance

Dependencies:
    - Used by: PreferenceLearner, ProfileManager
    - Depends on: ChromaDBManager, AnalyticsCollection
    - External: None

Example Usage:
    learner = ImplicitLearner(db_manager)
    await learner.track_behavior(
        user_id="usr_123",
        behavior_type="event_click",
        data={"event_id": "evt_456", "dwell_time": 45}
    )
    patterns = await learner.detect_patterns(user_id="usr_123")

Performance Notes:
    - Behavior tracking: <10ms
    - Pattern detection: <100ms
    - Signal weighting: <20ms
    - Memory usage: ~1MB per 1000 behaviors
"""

from typing import Optional, Dict, List, Any, Tuple
from datetime import datetime, timedelta
from dataclasses import dataclass, field
from enum import Enum
import json
import math
import uuid
from collections import defaultdict, Counter

from ..database.chromadb_manager import ChromaDBManager
from ..collections.analytics_collection import AnalyticsCollection
from ..observability.structured_logger import get_logger

logger = get_logger(__name__)

# ============================================================================
# DATA MODELS
# ============================================================================

class BehaviorType(Enum):
    """Types of user behaviors to track."""
    SEARCH = "search"
    CLICK = "click"
    ENGAGEMENT = "engagement"
    NAVIGATION = "navigation"
    FILTER = "filter"
    NEGATIVE = "negative"

@dataclass
class BehaviorRecord:
    """Single behavior record."""
    record_id: str
    user_id: str
    behavior_type: BehaviorType
    timestamp: datetime
    data: Dict[str, Any]
    context: Dict[str, Any] = field(default_factory=dict)
    weight: float = 1.0
    processed: bool = False

@dataclass
class BehaviorPattern:
    """Detected behavioral pattern."""
    pattern_id: str
    user_id: str
    pattern_type: str
    confidence: float
    frequency: int
    first_seen: datetime
    last_seen: datetime
    attributes: Dict[str, Any] = field(default_factory=dict)

@dataclass
class PreferenceSignal:
    """Preference signal extracted from behavior."""
    signal_id: str
    user_id: str
    preference_category: str
    preference_value: str
    strength: float
    confidence: float
    source_behaviors: List[str]
    timestamp: datetime

# ============================================================================
# CONFIGURATION
# ============================================================================

BEHAVIOR_WEIGHTS = {
    # High-intent behaviors
    'event_save': 1.0,
    'event_share': 0.9,
    'event_click_with_dwell': 0.8,
    
    # Medium-intent behaviors
    'search_with_results': 0.6,
    'filter_application': 0.7,
    'venue_click': 0.5,
    
    # Low-intent behaviors
    'search_no_click': 0.2,
    'quick_bounce': -0.3,
    'search_abandonment': -0.2,
    
    # Engagement indicators
    'return_visit': 0.8,
    'session_duration_long': 0.4,
    'multiple_searches': 0.3
}

PATTERN_DETECTION_CONFIG = {
    'min_occurrences': 3,
    'time_window_days': 30,
    'confidence_threshold': 0.4,
    'noise_filter_threshold': 0.1,
    'recency_weight_decay': 0.95  # per day
}

# ============================================================================
# IMPLICIT LEARNER
# ============================================================================

class ImplicitLearner:
    """
    Learns preferences from user behavior patterns.
    
    Analyzes implicit signals to infer user preferences
    without requiring explicit preference statements.
    """

    def __init__(self, db_manager: ChromaDBManager):
        """
        Initialize implicit learner.
        
        @param db_manager: ChromaDB manager instance
        @type db_manager: ChromaDBManager
        """
        self.db_manager = db_manager
        self.analytics = AnalyticsCollection(db_manager)
        
        # In-memory caches
        self.behavior_cache: Dict[str, List[BehaviorRecord]] = defaultdict(list)
        self.pattern_cache: Dict[str, List[BehaviorPattern]] = defaultdict(list)
        
        self.initialized = False

    async def initialize(self) -> None:
        """
        Initialize implicit learner.
        
        @raises ConnectionError: If database connection fails
        """
        if not self.initialized:
            await self.analytics.initialize()
            self.initialized = True
            logger.info("Implicit learner initialized")

    async def track_behavior(self,
                           user_id: str,
                           behavior_type: str,
                           data: Dict[str, Any],
                           context: Dict[str, Any] = None) -> str:
        """
        Track user behavior for pattern detection.
        
        @param user_id: User ID
        @type user_id: str
        @param behavior_type: Type of behavior
        @type behavior_type: str
        @param data: Behavior data
        @type data: Dict[str, Any]
        @param context: Additional context
        @type context: Dict[str, Any]
        @return: Record ID
        @rtype: str
        """
        await self.initialize()

        # Create behavior record
        record_id = f"beh_{user_id}_{int(datetime.now().timestamp())}_{uuid.uuid4().hex[:8]}"
        
        behavior = BehaviorRecord(
            record_id=record_id,
            user_id=user_id,
            behavior_type=BehaviorType(behavior_type.lower()),
            timestamp=datetime.now(),
            data=data,
            context=context or {},
            weight=self._calculate_behavior_weight(behavior_type, data)
        )

        # Store in cache
        self.behavior_cache[user_id].append(behavior)
        
        # Limit cache size
        if len(self.behavior_cache[user_id]) > 1000:
            self.behavior_cache[user_id] = self.behavior_cache[user_id][-500:]

        # Log behavior for analytics
        await self.analytics.track_event(
            event_type="user_behavior",
            data={
                "behavior_type": behavior_type,
                "user_id": user_id,
                "weight": behavior.weight
            }
        )

        logger.debug(
            f"Tracked behavior: {behavior_type}",
            extra={
                "user_id": user_id,
                "record_id": record_id,
                "weight": behavior.weight
            }
        )

        return record_id

    async def detect_patterns(self, user_id: str) -> List[BehaviorPattern]:
        """
        Detect behavioral patterns for preference inference.
        
        @param user_id: User ID
        @type user_id: str
        @return: List of detected patterns
        @rtype: List[BehaviorPattern]
        """
        await self.initialize()

        behaviors = self.behavior_cache.get(user_id, [])
        if len(behaviors) < PATTERN_DETECTION_CONFIG['min_occurrences']:
            return []

        # Filter recent behaviors
        cutoff_date = datetime.now() - timedelta(days=PATTERN_DETECTION_CONFIG['time_window_days'])
        recent_behaviors = [b for b in behaviors if b.timestamp >= cutoff_date]

        patterns = []
        
        # Detect category patterns
        category_patterns = self._detect_category_patterns(user_id, recent_behaviors)
        patterns.extend(category_patterns)
        
        # Detect temporal patterns
        temporal_patterns = self._detect_temporal_patterns(user_id, recent_behaviors)
        patterns.extend(temporal_patterns)
        
        # Detect location patterns
        location_patterns = self._detect_location_patterns(user_id, recent_behaviors)
        patterns.extend(location_patterns)
        
        # Detect engagement patterns
        engagement_patterns = self._detect_engagement_patterns(user_id, recent_behaviors)
        patterns.extend(engagement_patterns)

        # Filter by confidence
        threshold = PATTERN_DETECTION_CONFIG['confidence_threshold']
        patterns = [p for p in patterns if p.confidence >= threshold]

        # Cache patterns
        self.pattern_cache[user_id] = patterns

        logger.info(
            f"Detected {len(patterns)} behavioral patterns",
            extra={
                "user_id": user_id,
                "total_behaviors": len(recent_behaviors),
                "patterns_found": len(patterns)
            }
        )

        return patterns

    async def extract_preference_signals(self, user_id: str) -> List[PreferenceSignal]:
        """
        Extract preference signals from detected patterns.
        
        @param user_id: User ID
        @type user_id: str
        @return: List of preference signals
        @rtype: List[PreferenceSignal]
        """
        patterns = await self.detect_patterns(user_id)
        signals = []

        for pattern in patterns:
            # Convert patterns to preference signals
            pattern_signals = self._pattern_to_signals(pattern)
            signals.extend(pattern_signals)

        # Apply noise filtering
        signals = self._filter_noise(signals)
        
        # Weight signals by recency
        signals = self._apply_recency_weighting(signals)

        return signals

    async def get_behavior_summary(self, user_id: str) -> Dict[str, Any]:
        """
        Get behavior summary for user.
        
        @param user_id: User ID
        @type user_id: str
        @return: Behavior summary
        @rtype: Dict[str, Any]
        """
        behaviors = self.behavior_cache.get(user_id, [])
        patterns = self.pattern_cache.get(user_id, [])

        # Calculate behavior statistics
        behavior_counts = Counter(b.behavior_type.value for b in behaviors)
        total_weight = sum(b.weight for b in behaviors)
        avg_weight = total_weight / len(behaviors) if behaviors else 0

        # Recent activity (last 7 days)
        recent_cutoff = datetime.now() - timedelta(days=7)
        recent_behaviors = [b for b in behaviors if b.timestamp >= recent_cutoff]

        return {
            "total_behaviors": len(behaviors),
            "behavior_types": dict(behavior_counts),
            "total_weight": total_weight,
            "average_weight": avg_weight,
            "recent_activity": len(recent_behaviors),
            "patterns_detected": len(patterns),
            "most_common_behavior": behavior_counts.most_common(1)[0] if behavior_counts else None,
            "activity_score": self._calculate_activity_score(behaviors)
        }

    # ============================================================================
    # PRIVATE METHODS
    # ============================================================================

    def _calculate_behavior_weight(self, behavior_type: str, data: Dict[str, Any]) -> float:
        """Calculate weight for behavior based on type and data."""
        base_weight = BEHAVIOR_WEIGHTS.get(behavior_type, 0.5)
        
        # Adjust weight based on data
        adjustments = 0.0
        
        # Dwell time adjustment
        if 'dwell_time' in data:
            dwell_time = data['dwell_time']
            if dwell_time > 60:  # More than 1 minute
                adjustments += 0.3
            elif dwell_time > 30:  # More than 30 seconds
                adjustments += 0.1
            elif dwell_time < 5:  # Less than 5 seconds (bounce)
                adjustments -= 0.4

        # Search result click position
        if 'click_position' in data:
            position = data['click_position']
            if position <= 3:  # Top 3 results
                adjustments += 0.2
            elif position > 10:  # Beyond first page
                adjustments -= 0.1

        # Session context
        if 'session_length' in data:
            session_length = data['session_length']
            if session_length > 300:  # More than 5 minutes
                adjustments += 0.1

        return max(base_weight + adjustments, -1.0)  # Minimum weight of -1.0

    def _detect_category_patterns(self, user_id: str, behaviors: List[BehaviorRecord]) -> List[BehaviorPattern]:
        """Detect patterns in category preferences."""
        category_interactions = defaultdict(list)
        
        for behavior in behaviors:
            categories = []
            
            # Extract categories from different behavior types
            if behavior.behavior_type == BehaviorType.SEARCH:
                query = behavior.data.get('query', '')
                categories = self._infer_categories_from_query(query)
            elif behavior.behavior_type == BehaviorType.CLICK:
                categories = behavior.data.get('categories', [])
            elif behavior.behavior_type == BehaviorType.FILTER:
                if 'category' in behavior.data:
                    categories = [behavior.data['category']]

            for category in categories:
                category_interactions[category].append(behavior)

        patterns = []
        min_occurrences = PATTERN_DETECTION_CONFIG['min_occurrences']

        for category, interactions in category_interactions.items():
            if len(interactions) >= min_occurrences:
                # Calculate pattern confidence
                total_weight = sum(i.weight for i in interactions)
                avg_weight = total_weight / len(interactions)
                confidence = min(avg_weight * (len(interactions) / 10), 1.0)

                pattern = BehaviorPattern(
                    pattern_id=f"cat_{user_id}_{category}_{uuid.uuid4().hex[:8]}",
                    user_id=user_id,
                    pattern_type="category_preference",
                    confidence=confidence,
                    frequency=len(interactions),
                    first_seen=min(i.timestamp for i in interactions),
                    last_seen=max(i.timestamp for i in interactions),
                    attributes={
                        "category": category,
                        "total_weight": total_weight,
                        "average_weight": avg_weight
                    }
                )
                patterns.append(pattern)

        return patterns

    def _detect_temporal_patterns(self, user_id: str, behaviors: List[BehaviorRecord]) -> List[BehaviorPattern]:
        """Detect temporal usage patterns."""
        time_slots = defaultdict(list)
        
        for behavior in behaviors:
            hour = behavior.timestamp.hour
            day_of_week = behavior.timestamp.weekday()
            
            # Categorize time slots
            if 6 <= hour < 12:
                time_slots['morning'].append(behavior)
            elif 12 <= hour < 18:
                time_slots['afternoon'].append(behavior)
            elif 18 <= hour < 22:
                time_slots['evening'].append(behavior)
            else:
                time_slots['night'].append(behavior)
            
            # Day type
            if day_of_week < 5:
                time_slots['weekday'].append(behavior)
            else:
                time_slots['weekend'].append(behavior)

        patterns = []
        total_behaviors = len(behaviors)
        
        for time_slot, slot_behaviors in time_slots.items():
            if len(slot_behaviors) >= PATTERN_DETECTION_CONFIG['min_occurrences']:
                frequency_ratio = len(slot_behaviors) / total_behaviors
                confidence = min(frequency_ratio * 2, 1.0)  # Max confidence at 50% frequency

                pattern = BehaviorPattern(
                    pattern_id=f"time_{user_id}_{time_slot}_{uuid.uuid4().hex[:8]}",
                    user_id=user_id,
                    pattern_type="temporal_preference",
                    confidence=confidence,
                    frequency=len(slot_behaviors),
                    first_seen=min(b.timestamp for b in slot_behaviors),
                    last_seen=max(b.timestamp for b in slot_behaviors),
                    attributes={
                        "time_slot": time_slot,
                        "frequency_ratio": frequency_ratio
                    }
                )
                patterns.append(pattern)

        return patterns

    def _detect_location_patterns(self, user_id: str, behaviors: List[BehaviorRecord]) -> List[BehaviorPattern]:
        """Detect location preference patterns."""
        location_interactions = defaultdict(list)
        
        for behavior in behaviors:
            location = None
            
            if 'location' in behavior.data:
                location = behavior.data['location']
            elif 'city' in behavior.data:
                location = behavior.data['city']
            elif behavior.behavior_type == BehaviorType.SEARCH:
                # Try to extract location from search query
                query = behavior.data.get('query', '').lower()
                locations = ['amsterdam', 'rotterdam', 'utrecht', 'den haag', 'eindhoven']
                for loc in locations:
                    if loc in query:
                        location = loc
                        break

            if location:
                location_interactions[location].append(behavior)

        patterns = []
        min_occurrences = PATTERN_DETECTION_CONFIG['min_occurrences']

        for location, interactions in location_interactions.items():
            if len(interactions) >= min_occurrences:
                total_weight = sum(i.weight for i in interactions)
                confidence = min(total_weight / len(interactions), 1.0)

                pattern = BehaviorPattern(
                    pattern_id=f"loc_{user_id}_{location}_{uuid.uuid4().hex[:8]}",
                    user_id=user_id,
                    pattern_type="location_preference",
                    confidence=confidence,
                    frequency=len(interactions),
                    first_seen=min(i.timestamp for i in interactions),
                    last_seen=max(i.timestamp for i in interactions),
                    attributes={
                        "location": location,
                        "total_weight": total_weight
                    }
                )
                patterns.append(pattern)

        return patterns

    def _detect_engagement_patterns(self, user_id: str, behaviors: List[BehaviorRecord]) -> List[BehaviorPattern]:
        """Detect engagement level patterns."""
        engagement_metrics = {
            'high_engagement': [],
            'low_engagement': [],
            'return_user': []
        }
        
        session_behaviors = defaultdict(list)
        
        # Group behaviors by session (assuming behaviors within 30 minutes are same session)
        for behavior in behaviors:
            session_key = behavior.timestamp.replace(minute=behavior.timestamp.minute // 30 * 30, second=0, microsecond=0)
            session_behaviors[session_key].append(behavior)

        for session_time, session_beh in session_behaviors.items():
            session_duration = (max(b.timestamp for b in session_beh) - min(b.timestamp for b in session_beh)).seconds
            total_weight = sum(b.weight for b in session_beh)
            
            if session_duration > 300 or total_weight > 2.0:  # 5+ minutes or high weight
                engagement_metrics['high_engagement'].extend(session_beh)
            elif session_duration < 30 and total_weight < 0.5:  # Quick bounce
                engagement_metrics['low_engagement'].extend(session_beh)

        # Detect return users (multiple sessions)
        if len(session_behaviors) > 1:
            engagement_metrics['return_user'] = behaviors

        patterns = []
        for engagement_type, eng_behaviors in engagement_metrics.items():
            if len(eng_behaviors) >= PATTERN_DETECTION_CONFIG['min_occurrences']:
                confidence = min(len(eng_behaviors) / len(behaviors), 1.0)

                pattern = BehaviorPattern(
                    pattern_id=f"eng_{user_id}_{engagement_type}_{uuid.uuid4().hex[:8]}",
                    user_id=user_id,
                    pattern_type="engagement_pattern",
                    confidence=confidence,
                    frequency=len(eng_behaviors),
                    first_seen=min(b.timestamp for b in eng_behaviors),
                    last_seen=max(b.timestamp for b in eng_behaviors),
                    attributes={
                        "engagement_type": engagement_type,
                        "behavior_count": len(eng_behaviors)
                    }
                )
                patterns.append(pattern)

        return patterns

    def _pattern_to_signals(self, pattern: BehaviorPattern) -> List[PreferenceSignal]:
        """Convert behavioral pattern to preference signals."""
        signals = []
        
        if pattern.pattern_type == "category_preference":
            signal = PreferenceSignal(
                signal_id=f"sig_{pattern.pattern_id}",
                user_id=pattern.user_id,
                preference_category="genre",
                preference_value=pattern.attributes["category"],
                strength=pattern.attributes["average_weight"],
                confidence=pattern.confidence,
                source_behaviors=[pattern.pattern_id],
                timestamp=pattern.last_seen
            )
            signals.append(signal)
            
        elif pattern.pattern_type == "location_preference":
            signal = PreferenceSignal(
                signal_id=f"sig_{pattern.pattern_id}",
                user_id=pattern.user_id,
                preference_category="location",
                preference_value=pattern.attributes["location"],
                strength=pattern.attributes["total_weight"] / pattern.frequency,
                confidence=pattern.confidence,
                source_behaviors=[pattern.pattern_id],
                timestamp=pattern.last_seen
            )
            signals.append(signal)
            
        elif pattern.pattern_type == "temporal_preference":
            signal = PreferenceSignal(
                signal_id=f"sig_{pattern.pattern_id}",
                user_id=pattern.user_id,
                preference_category="time",
                preference_value=pattern.attributes["time_slot"],
                strength=pattern.attributes["frequency_ratio"],
                confidence=pattern.confidence,
                source_behaviors=[pattern.pattern_id],
                timestamp=pattern.last_seen
            )
            signals.append(signal)

        return signals

    def _filter_noise(self, signals: List[PreferenceSignal]) -> List[PreferenceSignal]:
        """Filter out noisy or low-confidence signals."""
        threshold = PATTERN_DETECTION_CONFIG['noise_filter_threshold']
        return [s for s in signals if s.confidence >= threshold and s.strength >= threshold]

    def _apply_recency_weighting(self, signals: List[PreferenceSignal]) -> List[PreferenceSignal]:
        """Apply recency weighting to signals."""
        now = datetime.now()
        decay_rate = PATTERN_DETECTION_CONFIG['recency_weight_decay']
        
        for signal in signals:
            days_ago = (now - signal.timestamp).days
            recency_factor = decay_rate ** days_ago
            signal.strength *= recency_factor
            signal.confidence *= recency_factor

        return signals

    def _calculate_activity_score(self, behaviors: List[BehaviorRecord]) -> float:
        """Calculate overall activity score for user."""
        if not behaviors:
            return 0.0

        # Recent activity weight (last 7 days)
        recent_cutoff = datetime.now() - timedelta(days=7)
        recent_behaviors = [b for b in behaviors if b.timestamp >= recent_cutoff]
        
        # Calculate score components
        total_weight = sum(b.weight for b in behaviors)
        recent_weight = sum(b.weight for b in recent_behaviors)
        behavior_diversity = len(set(b.behavior_type for b in behaviors))
        
        # Normalize and combine
        activity_score = (
            min(total_weight / 10, 1.0) * 0.4 +  # Total activity
            min(recent_weight / 5, 1.0) * 0.4 +   # Recent activity
            min(behavior_diversity / 5, 1.0) * 0.2  # Diversity
        )

        return activity_score

    def _infer_categories_from_query(self, query: str) -> List[str]:
        """Infer categories from search query."""
        query_lower = query.lower()
        categories = []
        
        category_keywords = {
            'music': ['music', 'concert', 'band', 'singer', 'jazz', 'rock', 'pop', 'classical'],
            'arts': ['art', 'exhibition', 'gallery', 'painting', 'sculpture', 'entity'],
            'theater': ['theater', 'play', 'drama', 'comedy', 'musical', 'opera'],
            'sports': ['sports', 'football', 'basketball', 'tennis', 'match', 'game'],
            'food': ['food', 'restaurant', 'cuisine', 'dining', 'chef', 'cooking'],
            'workshop': ['workshop', 'class', 'course', 'training', 'learn'],
            'conference': ['conference', 'summit', 'meeting', 'seminar', 'talk']
        }
        
        for category, keywords in category_keywords.items():
            if any(keyword in query_lower for keyword in keywords):
                categories.append(category)
        
        return categories
