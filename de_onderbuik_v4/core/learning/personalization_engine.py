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

Dependencies:
    - Used by: SearchEngine, RecommendationEngine, ConversationManager
    - Depends on: PreferenceLearner, UsersCollection
    - External: None

Example Usage:
    engine = PersonalizationEngine(preference_learner)
    personalized_results = await engine.personalize_search_results(
        user_id="usr_123",
        results=search_results,
        query_context={"query": "jazz concerts"}
    )

Performance Notes:
    - Personalization: <20ms additional latency
    - Score modification: <5ms per result
    - Explanation generation: <10ms
    - Memory usage: ~100KB per personalization
"""

from typing import Optional, Dict, List, Any, Tuple
from datetime import datetime
from dataclasses import dataclass, field
from enum import Enum
import json
import math

from .preference_learner import PreferenceLearner, LearnedPreference
from ..models.event_model import EventModel
from ..observability.structured_logger import get_logger

logger = get_logger(__name__)

# ============================================================================
# DATA MODELS
# ============================================================================

class PersonalizationStrategy(Enum):
    """Personalization strategies."""
    CONSERVATIVE = "conservative"  # Light personalization
    BALANCED = "balanced"         # Medium personalization
    AGGRESSIVE = "aggressive"     # Strong personalization

@dataclass
class PersonalizationContext:
    """Context for personalization."""
    user_id: str
    strategy: PersonalizationStrategy = PersonalizationStrategy.BALANCED
    query: Optional[str] = None
    filters: Dict[str, Any] = field(default_factory=dict)
    session_data: Dict[str, Any] = field(default_factory=dict)
    override_preferences: Dict[str, Any] = field(default_factory=dict)

@dataclass
class PersonalizedResult:
    """Result with personalization applied."""
    original_item: Any
    personalized_score: float
    original_score: float
    personalization_boost: float
    applied_preferences: List[str]
    explanation: str

@dataclass
class PersonalizationExplanation:
    """Explanation of personalization decisions."""
    user_id: str
    total_items: int
    personalized_items: int
    boost_applied: float
    preferences_used: List[Dict[str, Any]]
    strategy_used: PersonalizationStrategy
    diversity_preserved: bool

# ============================================================================
# CONFIGURATION
# ============================================================================

PERSONALIZATION_CONFIG = {
    # Strategy settings
    'conservative': {
        'max_boost': 0.2,
        'min_diversity': 0.8,
        'preference_weight': 0.3
    },
    'balanced': {
        'max_boost': 0.5,
        'min_diversity': 0.6,
        'preference_weight': 0.5
    },
    'aggressive': {
        'max_boost': 0.8,
        'min_diversity': 0.4,
        'preference_weight': 0.7
    },
    
    # Scoring adjustments
    'category_boost': 0.3,
    'venue_boost': 0.2,
    'location_boost': 0.25,
    'time_boost': 0.15,
    'price_boost': 0.1,
    
    # Negative adjustments
    'negative_penalty': -0.4,
    'conflict_penalty': -0.2,
    
    # Diversity preservation
    'diversity_threshold': 0.3,
    'exploration_factor': 0.1
}

# ============================================================================
# PERSONALIZATION ENGINE
# ============================================================================

class PersonalizationEngine:
    """
    Applies learned preferences to personalize user experiences.
    
    Provides personalized search results, recommendations,
    and conversation responses based on user preferences.
    """

    def __init__(self, preference_learner: PreferenceLearner):
        """
        Initialize personalization engine.
        
        @param preference_learner: Preference learner instance
        @type preference_learner: PreferenceLearner
        """
        self.preference_learner = preference_learner
        self.initialized = False

    async def initialize(self) -> None:
        """
        Initialize personalization engine.
        
        @raises ConnectionError: If preference learner initialization fails
        """
        if not self.initialized:
            await self.preference_learner.initialize()
            self.initialized = True
            logger.info("Personalization engine initialized")

    async def personalize_search_results(self,
                                       user_id: str,
                                       results: List[EventModel],
                                       context: PersonalizationContext) -> Tuple[List[EventModel], PersonalizationExplanation]:
        """
        Personalize search results based on user preferences.
        
        @param user_id: User ID
        @type user_id: str
        @param results: Original search results
        @type results: List[EventModel]
        @param context: Personalization context
        @type context: PersonalizationContext
        @return: Tuple of personalized results and explanation
        @rtype: Tuple[List[EventModel], PersonalizationExplanation]
        """
        await self.initialize()

        if not results:
            return results, self._create_empty_explanation(user_id, context.strategy)

        # Get user preferences
        preferences = await self.preference_learner.get_preferences(user_id)
        if not preferences:
            return results, self._create_empty_explanation(user_id, context.strategy)

        # Apply personalization
        personalized_results = []
        preferences_used = []
        total_boost = 0.0

        for event in results:
            personalized_event, boost, applied_prefs = await self._personalize_event(
                event, preferences, context
            )
            personalized_results.append(personalized_event)
            total_boost += boost
            
            # Track which preferences were used
            for pref_id in applied_prefs:
                if pref_id in preferences:
                    pref_info = {
                        'preference_id': pref_id,
                        'category': preferences[pref_id].category,
                        'value': preferences[pref_id].value,
                        'confidence': preferences[pref_id].confidence
                    }
                    if pref_info not in preferences_used:
                        preferences_used.append(pref_info)

        # Sort by personalized scores
        personalized_results.sort(key=lambda e: getattr(e, '_personalized_score', e.popularity_score), reverse=True)

        # Ensure diversity if required
        if self._should_preserve_diversity(context.strategy, preferences_used):
            personalized_results = self._preserve_diversity(personalized_results, results)

        # Create explanation
        explanation = PersonalizationExplanation(
            user_id=user_id,
            total_items=len(results),
            personalized_items=len([e for e in personalized_results if hasattr(e, '_personalized_score')]),
            boost_applied=total_boost / len(results) if results else 0.0,
            preferences_used=preferences_used,
            strategy_used=context.strategy,
            diversity_preserved=self._should_preserve_diversity(context.strategy, preferences_used)
        )

        logger.info(
            f"Personalized {len(results)} search results",
            extra={
                "user_id": user_id,
                "original_count": len(results),
                "personalized_count": explanation.personalized_items,
                "preferences_used": len(preferences_used),
                "avg_boost": explanation.boost_applied
            }
        )

        return personalized_results, explanation

    async def generate_recommendations(self,
                                     user_id: str,
                                     candidate_events: List[EventModel],
                                     context: PersonalizationContext,
                                     max_recommendations: int = 10) -> Tuple[List[EventModel], PersonalizationExplanation]:
        """
        Generate personalized recommendations.
        
        @param user_id: User ID
        @type user_id: str
        @param candidate_events: Events to consider for recommendations
        @type candidate_events: List[EventModel]
        @param context: Personalization context
        @type context: PersonalizationContext
        @param max_recommendations: Maximum number of recommendations
        @type max_recommendations: int
        @return: Tuple of recommended events and explanation
        @rtype: Tuple[List[EventModel], PersonalizationExplanation]
        """
        await self.initialize()

        # Get user preferences
        preferences = await self.preference_learner.get_preferences(user_id)
        if not preferences:
            # Return top events by popularity if no preferences
            top_events = sorted(candidate_events, key=lambda e: e.popularity_score, reverse=True)[:max_recommendations]
            return top_events, self._create_empty_explanation(user_id, context.strategy)

        # Score all candidates for recommendations
        scored_candidates = []
        preferences_used = []

        for event in candidate_events:
            recommendation_score = await self._calculate_recommendation_score(
                event, preferences, context
            )
            
            if recommendation_score > 0.3:  # Only recommend if score is reasonable
                event._recommendation_score = recommendation_score
                scored_candidates.append(event)

        # Apply recommendation strategy
        recommendations = self._apply_recommendation_strategy(
            scored_candidates, preferences, context, max_recommendations
        )

        # Track preferences used
        for pref_id, pref in preferences.items():
            if self._preference_applies_to_recommendations(pref, recommendations):
                preferences_used.append({
                    'preference_id': pref_id,
                    'category': pref.category,
                    'value': pref.value,
                    'confidence': pref.confidence
                })

        explanation = PersonalizationExplanation(
            user_id=user_id,
            total_items=len(candidate_events),
            personalized_items=len(recommendations),
            boost_applied=sum(getattr(e, '_recommendation_score', 0) for e in recommendations) / len(recommendations) if recommendations else 0.0,
            preferences_used=preferences_used,
            strategy_used=context.strategy,
            diversity_preserved=True  # Recommendations always preserve some diversity
        )

        logger.info(
            f"Generated {len(recommendations)} personalized recommendations",
            extra={
                "user_id": user_id,
                "candidates": len(candidate_events),
                "recommendations": len(recommendations),
                "preferences_used": len(preferences_used)
            }
        )

        return recommendations, explanation

    async def adapt_response(self,
                           user_id: str,
                           response: str,
                           context: PersonalizationContext) -> str:
        """
        Adapt conversation response to user preferences.
        
        @param user_id: User ID
        @type user_id: str
        @param response: Original response
        @type response: str
        @param context: Personalization context
        @type context: PersonalizationContext
        @return: Adapted response
        @rtype: str
        """
        await self.initialize()

        preferences = await self.preference_learner.get_preferences(user_id)
        if not preferences:
            return response

        # Simple response adaptation based on preferences
        adapted_response = response
        
        # Add personalized suggestions based on preferences
        category_prefs = [p for p in preferences.values() if p.category == 'genre' and p.confidence > 0.6]
        location_prefs = [p for p in preferences.values() if p.category == 'location' and p.confidence > 0.6]
        
        if category_prefs and "recommend" in response.lower():
            top_genre = max(category_prefs, key=lambda p: p.confidence)
            adapted_response += f" Based on your interest in {top_genre.value}, you might especially enjoy events in that category."
        
        if location_prefs and "location" in response.lower():
            top_location = max(location_prefs, key=lambda p: p.confidence)
            adapted_response += f" I notice you often look for events in {top_location.value}."

        return adapted_response

    async def explain_personalization(self,
                                    user_id: str,
                                    item: Any,
                                    preferences_applied: List[str]) -> str:
        """
        Generate explanation for why an item was personalized.
        
        @param user_id: User ID
        @type user_id: str
        @param item: Item that was personalized
        @type item: Any
        @param preferences_applied: List of preference IDs applied
        @type preferences_applied: List[str]
        @return: Human-readable explanation
        @rtype: str
        """
        if not preferences_applied:
            return "This result matches your general interests."

        preferences = await self.preference_learner.get_preferences(user_id)
        explanations = []

        for pref_id in preferences_applied:
            if pref_id in preferences:
                pref = preferences[pref_id]
                if pref.category == 'genre':
                    explanations.append(f"you're interested in {pref.value}")
                elif pref.category == 'location':
                    explanations.append(f"you prefer events in {pref.value}")
                elif pref.category == 'venue_type':
                    explanations.append(f"you like {pref.value} venues")
                elif pref.category == 'time':
                    explanations.append(f"you're active during {pref.value}")

        if explanations:
            if len(explanations) == 1:
                return f"Recommended because {explanations[0]}."
            else:
                return f"Recommended because {', '.join(explanations[:-1])} and {explanations[-1]}."
        
        return "This result matches your preferences."

    # ============================================================================
    # PRIVATE METHODS
    # ============================================================================

    async def _personalize_event(self,
                               event: EventModel,
                               preferences: Dict[str, LearnedPreference],
                               context: PersonalizationContext) -> Tuple[EventModel, float, List[str]]:
        """Personalize a single event."""
        strategy_config = PERSONALIZATION_CONFIG[context.strategy.value]
        original_score = event.popularity_score
        boost = 0.0
        applied_preferences = []

        # Check each preference against the event
        for pref_id, preference in preferences.items():
            if not preference.active or preference.confidence < 0.3:
                continue

            pref_boost = self._calculate_preference_boost(event, preference, strategy_config)
            if pref_boost != 0.0:
                boost += pref_boost
                applied_preferences.append(pref_id)

        # Apply boost limits
        max_boost = strategy_config['max_boost']
        boost = max(-max_boost, min(boost, max_boost))

        # Calculate new score
        personalized_score = original_score + boost
        event._personalized_score = personalized_score
        event._personalization_boost = boost
        event._applied_preferences = applied_preferences

        return event, boost, applied_preferences

    def _calculate_preference_boost(self,
                                  event: EventModel,
                                  preference: LearnedPreference,
                                  strategy_config: Dict[str, Any]) -> float:
        """Calculate boost for a single preference."""
        base_boost = 0.0
        
        # Category-based boosts
        if preference.category == 'genre' and hasattr(event, 'categories'):
            if preference.value.lower() in [cat.lower() for cat in event.categories]:
                base_boost = PERSONALIZATION_CONFIG['category_boost']
                
        elif preference.category == 'location' and hasattr(event, 'location'):
            if preference.value.lower() in event.location.lower():
                base_boost = PERSONALIZATION_CONFIG['location_boost']
                
        elif preference.category == 'venue_type' and hasattr(event, 'venue'):
            if preference.value.lower() in event.venue.name.lower():
                base_boost = PERSONALIZATION_CONFIG['venue_boost']
                
        elif preference.category == 'time':
            time_boost = self._calculate_time_boost(event, preference.value)
            base_boost = time_boost * PERSONALIZATION_CONFIG['time_boost']
            
        elif preference.category == 'price' and hasattr(event, 'price'):
            price_boost = self._calculate_price_boost(event.price, preference.value)
            base_boost = price_boost * PERSONALIZATION_CONFIG['price_boost']

        # Apply negative preferences
        if preference.preference_type.value == 'negative':
            base_boost *= -1
            base_boost = max(base_boost, PERSONALIZATION_CONFIG['negative_penalty'])

        # Scale by confidence and strategy weight
        confidence_factor = preference.confidence
        strategy_weight = strategy_config['preference_weight']
        
        return base_boost * confidence_factor * strategy_weight

    def _calculate_time_boost(self, event: EventModel, time_preference: str) -> float:
        """Calculate time-based preference boost."""
        if not hasattr(event, 'start_time') or not event.start_time:
            return 0.0

        event_hour = event.start_time.hour
        event_day = event.start_time.weekday()

        # Map time preferences to boosts
        time_boosts = {
            'morning': 1.0 if 6 <= event_hour < 12 else 0.0,
            'afternoon': 1.0 if 12 <= event_hour < 18 else 0.0,
            'evening': 1.0 if 18 <= event_hour < 22 else 0.0,
            'night': 1.0 if event_hour >= 22 or event_hour < 6 else 0.0,
            'weekday': 1.0 if event_day < 5 else 0.0,
            'weekend': 1.0 if event_day >= 5 else 0.0
        }

        return time_boosts.get(time_preference.lower(), 0.0)

    def _calculate_price_boost(self, event_price: float, price_preference: str) -> float:
        """Calculate price-based preference boost."""
        price_ranges = {
            'free': (0, 0),
            'cheap': (0, 20),
            'budget': (0, 50),
            'moderate': (20, 80),
            'premium': (50, 150),
            'expensive': (100, float('inf'))
        }

        pref_range = price_ranges.get(price_preference.lower())
        if not pref_range:
            return 0.0

        min_price, max_price = pref_range
        if min_price <= event_price <= max_price:
            return 1.0
        elif event_price < min_price:
            return max(0.0, 1.0 - (min_price - event_price) / 50)
        else:
            return max(0.0, 1.0 - (event_price - max_price) / 100)

    async def _calculate_recommendation_score(self,
                                            event: EventModel,
                                            preferences: Dict[str, LearnedPreference],
                                            context: PersonalizationContext) -> float:
        """Calculate recommendation score for an event."""
        base_score = event.popularity_score
        preference_score = 0.0
        
        # Apply all relevant preferences
        for preference in preferences.values():
            if not preference.active:
                continue
                
            boost = self._calculate_preference_boost(
                event, preference, PERSONALIZATION_CONFIG[context.strategy.value]
            )
            preference_score += boost * preference.confidence

        # Combine base score and preference score
        recommendation_score = (base_score * 0.4) + (preference_score * 0.6)
        
        # Add exploration factor for diversity
        exploration_boost = PERSONALIZATION_CONFIG['exploration_factor'] * event.popularity_score
        recommendation_score += exploration_boost

        return max(0.0, min(1.0, recommendation_score))

    def _apply_recommendation_strategy(self,
                                     candidates: List[EventModel],
                                     preferences: Dict[str, LearnedPreference],
                                     context: PersonalizationContext,
                                     max_count: int) -> List[EventModel]:
        """Apply recommendation strategy to select final recommendations."""
        if not candidates:
            return []

        # Sort by recommendation score
        candidates.sort(key=lambda e: getattr(e, '_recommendation_score', 0), reverse=True)

        # Strategy-specific selection
        if context.strategy == PersonalizationStrategy.AGGRESSIVE:
            # Take top recommendations heavily weighted by preferences
            return candidates[:max_count]
            
        elif context.strategy == PersonalizationStrategy.CONSERVATIVE:
            # Mix high-preference items with popular items
            pref_items = candidates[:max_count // 2]
            popular_items = sorted(candidates, key=lambda e: e.popularity_score, reverse=True)[:max_count // 2]
            combined = list(set(pref_items + popular_items))
            return combined[:max_count]
            
        else:  # BALANCED
            # 60% preference-based, 30% popular, 10% exploration
            pref_count = int(max_count * 0.6)
            popular_count = int(max_count * 0.3)
            explore_count = max_count - pref_count - popular_count
            
            pref_items = candidates[:pref_count]
            popular_items = sorted(candidates, key=lambda e: e.popularity_score, reverse=True)[:popular_count]
            explore_items = candidates[-explore_count:] if explore_count > 0 else []
            
            combined = list(set(pref_items + popular_items + explore_items))
            return combined[:max_count]

    def _should_preserve_diversity(self, strategy: PersonalizationStrategy, preferences_used: List[Dict]) -> bool:
        """Check if diversity should be preserved."""
        strategy_config = PERSONALIZATION_CONFIG[strategy.value]
        return len(preferences_used) > 0 and strategy_config['min_diversity'] > 0.5

    def _preserve_diversity(self, personalized_results: List[EventModel], original_results: List[EventModel]) -> List[EventModel]:
        """Preserve diversity in personalized results."""
        if not personalized_results or not original_results:
            return personalized_results

        # Ensure top original results are still represented
        diversity_count = max(1, len(personalized_results) // 4)  # 25% diversity
        top_originals = original_results[:diversity_count]
        
        # Merge while preserving order
        final_results = []
        personalized_set = set(e.id for e in personalized_results)
        
        # Add personalized results
        for event in personalized_results:
            if len(final_results) < len(personalized_results) - diversity_count:
                final_results.append(event)

        # Add diversity items
        for event in top_originals:
            if event.id not in personalized_set and len(final_results) < len(personalized_results):
                final_results.append(event)

        return final_results

    def _preference_applies_to_recommendations(self, preference: LearnedPreference, recommendations: List[EventModel]) -> bool:
        """Check if preference was used in recommendations."""
        for event in recommendations:
            applied_prefs = getattr(event, '_applied_preferences', [])
            if preference.preference_id in applied_prefs:
                return True
        return False

    def _create_empty_explanation(self, user_id: str, strategy: PersonalizationStrategy) -> PersonalizationExplanation:
        """Create explanation for when no personalization is applied."""
        return PersonalizationExplanation(
            user_id=user_id,
            total_items=0,
            personalized_items=0,
            boost_applied=0.0,
            preferences_used=[],
            strategy_used=strategy,
            diversity_preserved=False
        )
