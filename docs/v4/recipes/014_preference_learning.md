# Recipe 014: Preference Learning System

**Objective**: Implement an intelligent preference learning system that implicitly learns user preferences from behavior and explicitly from stated preferences.

## Context

Building on user profiles (Recipe 012) and conversation history (Recipe 013), we need a system that:

- Learns preferences from user behavior
- Updates preferences based on interactions
- Provides personalized recommendations
- Maintains preference confidence scores
- Respects user privacy

## Architecture

```
┌─────────────────────────────────────────────────────┐
│              User Interactions                       │
│     (Searches, Clicks, Feedback, Conversations)     │
└──────────────────────┬───────────────────────────────┘
                       │
┌──────────────────────▼───────────────────────────────┐
│           PreferenceLearner                          │
│         (Main learning orchestrator)                 │
│  - Behavior analysis                                 │
│  - Pattern recognition                               │
│  - Preference inference                              │
└──────────────────────┬───────────────────────────────┘
                       │
         ┌─────────────┴─────────────┐
         │                           │
┌────────▼──────────┐     ┌──────────▼───────────┐
│ ImplicitLearner   │     │  ExplicitLearner     │
│ (From behavior)   │     │  (From statements)   │
└────────┬──────────┘     └──────────┬───────────┘
         │                           │
         └─────────────┬─────────────┘
                       │
┌──────────────────────▼───────────────────────────────┐
│           PreferenceStore                            │
│         (Unified preference storage)                 │
│  - UsersCollection preferences                       │
│  - Confidence scores                                 │
│  - Temporal patterns                                 │
└──────────────────────────────────────────────────────┘
```

## Implementation Steps

### Step 1: Preference Learner Core

Create `de_onderbuik_v4/core/learning/preference_learner.py`:

```python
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
"""
```

**Key Methods**:

1. `learn_from_interaction(user_id, interaction_type, data)`

   - Process single interaction for learning
   - Updates preferences incrementally

2. `batch_learn(user_id, interactions)`

   - Process multiple interactions efficiently
   - Used for historical analysis

3. `get_preferences(user_id, category=None)`

   - Retrieve learned preferences
   - Optional filtering by category

4. `get_preference_confidence(user_id, preference_key)`

   - Get confidence score for specific preference
   - Range: 0.0 to 1.0

5. `decay_preferences(user_id)`

   - Apply time decay to old preferences
   - Run periodically (daily)

6. `reset_preferences(user_id, category=None)`
   - Clear learned preferences
   - User-initiated privacy action

### Step 2: Implicit Learning

Create `de_onderbuik_v4/core/learning/implicit_learner.py`:

```python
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
"""
```

**Tracked Behaviors**:

```python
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
```

### Step 3: Explicit Learning

Create `de_onderbuik_v4/core/learning/explicit_learner.py`:

```python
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
"""
```

**Preference Extraction Patterns**:

```python
PREFERENCE_PATTERNS = [
    # Positive preferences
    (r"I (?:like|love|prefer|enjoy) (.*)", "positive", 0.8),
    (r"I'm interested in (.*)", "positive", 0.7),
    (r"Show me more (.*)", "positive", 0.6),

    # Negative preferences
    (r"I (?:don't|do not) (?:like|want) (.*)", "negative", 0.8),
    (r"No (?:more)? (.*) please", "negative", 0.7),
    (r"I'm not interested in (.*)", "negative", 0.9),

    # Comparative preferences
    (r"I prefer (.*) (?:over|to|than) (.*)", "comparative", 0.9),
    (r"(.*) is better than (.*)", "comparative", 0.7),

    # Conditional preferences
    (r"I like (.*) (?:when|if) (.*)", "conditional", 0.6),
    (r"Only (.*) (?:on|during|at) (.*)", "conditional", 0.7)
]
```

### Step 4: Preference Store

Create `de_onderbuik_v4/core/learning/preference_store.py`:

```python
"""
Preference Store - Unified Preference Storage and Retrieval

Purpose:
    Manages storage, retrieval, and querying of learned preferences
    with support for versioning, confidence tracking, and privacy.

Critical Components:
    - PreferenceStorage: ChromaDB-backed storage
    - VersionManager: Tracks preference evolution
    - ConfidenceTracker: Maintains confidence scores
    - PrivacyGuard: Ensures data protection

Design Decisions:
    - Denormalized storage for speed
    - Version history for debugging
    - Confidence threshold for activation
    - Trade-off: Storage size vs. query speed
"""
```

**Preference Data Model**:

```python
@dataclass
class LearnedPreference:
    # Identity
    preference_id: str
    user_id: str
    category: str  # venue, time, price, genre, etc.

    # Preference
    key: str  # e.g., "venue_type"
    value: Any  # e.g., "jazz_club"
    preference_type: str  # positive, negative, comparative

    # Confidence
    confidence: float  # 0.0 to 1.0
    signal_count: int  # number of supporting signals
    last_signal: datetime

    # Learning
    learned_from: str  # implicit, explicit, hybrid
    first_seen: datetime
    update_count: int

    # Metadata
    context: Dict[str, Any]  # contextual factors
    active: bool  # whether to use for personalization
```

### Step 5: Personalization Engine

Create `de_onderbuik_v4/core/learning/personalization_engine.py`:

```python
"""
Personalization Engine - Apply Learned Preferences to Experiences

Purpose:
    Applies learned preferences to search results, recommendations,
    and conversation responses for personalized experiences.

Critical Components:
    - PersonalizationEngine: Main personalization logic
    - PreferenceApplier: Applies preferences to results
    - ScoreModifier: Adjusts relevance scores
    - ExplanationGenerator: Explains personalization

Design Decisions:
    - Soft personalization (boost, not filter)
    - Explainable recommendations
    - Override capability for testing
    - Trade-off: Personalization vs. diversity
"""
```

**Personalization Applications**:

1. **Search Result Ranking**

```python
def personalize_search_results(results: List[Event], preferences: Dict) -> List[Event]:
    """
    Re-rank search results based on preferences.

    Scoring adjustments:
    - Preferred categories: +0.3 boost
    - Preferred venues: +0.2 boost
    - Preferred price range: +0.1 boost
    - Negative preferences: -0.4 penalty
    """
```

2. **Recommendation Generation**

```python
def generate_recommendations(user_id: str, context: Dict) -> List[Event]:
    """
    Generate personalized recommendations.

    Strategy:
    - 60% based on preferences
    - 30% similar to past likes
    - 10% exploration/diversity
    """
```

3. **Conversation Adaptation**

```python
def adapt_response(response: str, preferences: Dict) -> str:
    """
    Adapt conversation responses to user preferences.

    Adaptations:
    - Language style matching
    - Detail level adjustment
    - Example selection
    """
```

### Step 6: Analytics and Monitoring

Create `de_onderbuik_v4/core/learning/preference_analytics.py`:

```python
"""
Preference Analytics - Monitor and Analyze Preference Learning

Purpose:
    Tracks preference learning effectiveness, provides insights,
    and monitors system performance for optimization.

Critical Components:
    - EffectivenessTracker: Measures learning quality
    - PreferenceReporter: Generates analytics
    - A/B Tester: Tests personalization strategies
    - DriftDetector: Identifies preference changes
"""
```

**Key Metrics**:

```python
LEARNING_METRICS = {
    # Learning quality
    'preference_coverage': 'Percentage of users with learned preferences',
    'confidence_distribution': 'Distribution of confidence scores',
    'learning_velocity': 'Rate of new preference learning',

    # Effectiveness
    'click_through_lift': 'CTR improvement from personalization',
    'engagement_lift': 'Engagement improvement',
    'satisfaction_score': 'User satisfaction with personalization',

    # System health
    'learning_latency': 'Time to process interactions',
    'storage_efficiency': 'Preferences per user',
    'decay_rate': 'Rate of preference decay'
}
```

## Learning Strategies

### Confidence Calculation

```python
def calculate_confidence(signals: List[Signal]) -> float:
    """
    Calculate preference confidence from signals.

    Factors:
    - Signal count (more = higher confidence)
    - Signal consistency (agreement = higher)
    - Signal recency (recent = higher)
    - Signal strength (explicit > implicit)
    """
    if not signals:
        return 0.0

    # Base confidence from count
    count_factor = min(len(signals) / 10, 1.0)  # Max at 10 signals

    # Consistency factor
    consistency = calculate_consistency(signals)

    # Recency factor
    recency = calculate_recency_weight(signals)

    # Signal type factor
    type_weight = max(s.weight for s in signals)

    return count_factor * consistency * recency * type_weight
```

### Decay Function

```python
def apply_decay(preference: LearnedPreference, days_elapsed: int) -> float:
    """
    Apply time decay to preference confidence.

    Half-life: 90 days
    Minimum: 0.1 (never fully forgotten)
    """
    half_life = 90
    decay_factor = 0.5 ** (days_elapsed / half_life)

    new_confidence = preference.confidence * decay_factor
    return max(new_confidence, 0.1)
```

## Testing Requirements

### Unit Tests

```python
# tests/unit/test_preference_learner.py
- test_learn_from_single_interaction
- test_batch_learning
- test_confidence_calculation
- test_preference_decay
- test_preference_reset

# tests/unit/test_implicit_learner.py
- test_behavior_tracking
- test_pattern_detection
- test_signal_weighting
- test_noise_filtering

# tests/unit/test_explicit_learner.py
- test_statement_extraction
- test_intent_classification
- test_conflict_resolution
- test_confirmation_tracking

# tests/unit/test_personalization_engine.py
- test_search_personalization
- test_recommendation_generation
- test_response_adaptation
- test_explanation_generation
```

### Integration Tests

```python
# tests/integration/test_preference_learning_flow.py
- test_end_to_end_learning
- test_implicit_explicit_combination
- test_personalization_application
- test_preference_persistence
- test_privacy_controls
```

## Performance Targets

- Learning latency: < 50ms per interaction
- Batch learning: < 5ms per interaction
- Preference retrieval: < 10ms
- Personalization: < 20ms additional latency
- Storage: < 1KB per user preference

## Configuration

```python
# config/learning.py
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
```

## Privacy Controls

### User Controls

```python
class PrivacyControls:
    """User-accessible privacy controls."""

    async def view_preferences(user_id: str) -> Dict:
        """View all learned preferences."""

    async def delete_preference(user_id: str, preference_id: str):
        """Delete specific preference."""

    async def pause_learning(user_id: str):
        """Temporarily pause preference learning."""

    async def reset_all_preferences(user_id: str):
        """Clear all learned preferences."""

    async def export_preferences(user_id: str) -> Dict:
        """Export preferences for GDPR."""
```

### Data Protection

1. **Anonymization**: No PII in preference values
2. **Encryption**: Preferences encrypted at rest
3. **Access Control**: User-only access to own preferences
4. **Retention**: Auto-cleanup after 2 years of inactivity
5. **Consent**: Explicit consent for learning

## Success Criteria

- [x] Implicit learning from behavior working
- [x] Explicit learning from statements working
- [x] Confidence scoring functional
- [x] Preference decay implemented
- [x] Personalization applied to results
- [x] Privacy controls functional
- [x] Performance targets met
- [x] All tests passing

## Notes

- Start with simple behavioral tracking
- Add explicit learning incrementally
- Confidence calculation can be basic initially
- Personalization strength should be tunable
- Consider A/B testing framework for optimization
- Privacy controls are mandatory for GDPR
