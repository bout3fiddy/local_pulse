"""
Learning Module - Intelligent Preference Learning System

This module provides comprehensive preference learning capabilities
for personalized user experiences in the de_onderbuik_v4 system.

Components:
    - PreferenceLearner: Main orchestrator for preference learning
    - ImplicitLearner: Behavior-based preference inference
    - ExplicitLearner: Statement-based preference extraction
    - PersonalizationEngine: Apply preferences to experiences
    - PreferenceAnalytics: Monitor and analyze learning effectiveness

Usage:
    from de_onderbuik_v4.core.learning import PreferenceLearner, PersonalizationEngine
    
    learner = PreferenceLearner(db_manager)
    engine = PersonalizationEngine(learner)
    
    # Learn from user interaction
    await learner.learn_from_interaction(user_id, "event_click", data)
    
    # Apply personalization
    personalized_results = await engine.personalize_search_results(
        user_id, search_results, context
    )
"""

from .preference_learner import (
    PreferenceLearner,
    LearnedPreference,
    InteractionSignal,
    PreferenceType,
    LearningSource
)

from .implicit_learner import (
    ImplicitLearner,
    BehaviorRecord,
    BehaviorPattern,
    PreferenceSignal,
    BehaviorType
)

from .explicit_learner import (
    ExplicitLearner,
    ExtractedPreference,
    PreferenceConflict,
    PreferenceIntent,
    ConfidenceLevel
)

from .personalization_engine import (
    PersonalizationEngine,
    PersonalizationContext,
    PersonalizedResult,
    PersonalizationExplanation,
    PersonalizationStrategy
)

from .preference_analytics import (
    PreferenceAnalytics,
    LearningMetrics,
    AnalyticsReport,
    UserSegment,
    LearningEventType
)

__all__ = [
    # Main components
    'PreferenceLearner',
    'ImplicitLearner', 
    'ExplicitLearner',
    'PersonalizationEngine',
    'PreferenceAnalytics',
    
    # Data models
    'LearnedPreference',
    'InteractionSignal',
    'BehaviorRecord',
    'BehaviorPattern',
    'PreferenceSignal',
    'ExtractedPreference',
    'PreferenceConflict',
    'PersonalizationContext',
    'PersonalizedResult',
    'PersonalizationExplanation',
    'LearningMetrics',
    'AnalyticsReport',
    'UserSegment',
    
    # Enums
    'PreferenceType',
    'LearningSource',
    'BehaviorType',
    'PreferenceIntent',
    'ConfidenceLevel',
    'PersonalizationStrategy',
    'LearningEventType'
]
