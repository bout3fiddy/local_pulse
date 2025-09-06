"""
Result Ranker - Multi-factor Relevance Scoring

Purpose:
    Ranks search results using multiple factors including
    semantic similarity, user preferences, and popularity.

Critical Components:
    - ResultRanker: Main ranking logic
    - RelevanceCalculator: Score computation
    - PersonalizationEngine: User-specific ranking

Navigation Guide:
    1. Relevance calculation (lines 40-120)
    2. Personalization logic (lines 121-200)
    3. Popularity scoring (lines 201-250)

Design Decisions:
    - Multi-factor scoring with weights
    - User history influences ranking
    - Recency boost for upcoming events
    - Trade-off: Personalization vs discovery

Dependencies:
    - Used by: Unified search engine
    - Depends on: User preferences
    - External: None

Example Usage:
    ranker = ResultRanker()

    score = ranker.calculate_relevance(
        result,
        request
    )

    personalized = await ranker.personalize_results(
        results,
        user_id
    )

Performance Notes:
    - Score calculation: <1ms per result
    - Personalization: <10ms for 20 results
    - Sorting: <5ms for 100 results
"""

from typing import List, Dict, Any, Optional
from datetime import datetime, timedelta
from dataclasses import dataclass
import math

from .models import SearchResult, SearchRequest
from ..collections.users_collection import UsersCollection
from ..database.chromadb_manager import ChromaDBManager
from ..observability.structured_logger import get_logger

logger = get_logger(__name__)

# ============================================================================
# SCORING WEIGHTS
# ============================================================================

@dataclass
class ScoringWeights:
    """Weights for relevance factors."""
    semantic_similarity: float = 0.35
    price_match: float = 0.15
    date_proximity: float = 0.15
    venue_rating: float = 0.10
    category_match: float = 0.10
    popularity: float = 0.10
    personalization: float = 0.05

    def normalize(self):
        """Ensure weights sum to 1.0."""
        total = (
            self.semantic_similarity + self.price_match +
            self.date_proximity + self.venue_rating +
            self.category_match + self.popularity +
            self.personalization
        )
        if total > 0:
            scale = 1.0 / total
            self.semantic_similarity *= scale
            self.price_match *= scale
            self.date_proximity *= scale
            self.venue_rating *= scale
            self.category_match *= scale
            self.popularity *= scale
            self.personalization *= scale

# ============================================================================
# RESULT RANKER
# ============================================================================

class ResultRanker:
    """
    Multi-factor result ranking engine.

    Combines semantic scores with user preferences,
    popularity, and contextual factors for optimal ranking.
    """

    def __init__(self, weights: Optional[ScoringWeights] = None):
        """
        Initialize ranker with scoring weights.

        @param weights: Custom scoring weights
        """
        self.weights = weights or ScoringWeights()
        self.weights.normalize()
        self.users_collection = None

    def calculate_relevance(self,
                          result: SearchResult,
                          request: SearchRequest) -> float:
        """
        Calculate multi-factor relevance score.

        @param result: Search result
        @param request: Search request
        @return: Relevance score (0-1)
        """
        score = 0.0

        # Semantic similarity (if available)
        if result.semantic_score:
            score += result.semantic_score * self.weights.semantic_similarity

        # Price match
        price_score = self._calculate_price_score(result, request.filters)
        score += price_score * self.weights.price_match

        # Date proximity
        date_score = self._calculate_date_score(result.date)
        score += date_score * self.weights.date_proximity

        # Venue rating
        if result.venue_rating:
            rating_score = result.venue_rating / 5.0  # Normalize to 0-1
            score += rating_score * self.weights.venue_rating

        # Category match (if filters specified)
        if request.filters.categories and result.category:
            if result.category in request.filters.categories:
                score += 1.0 * self.weights.category_match

        # Popularity (simplified - could use real metrics)
        if result.tickets_available:
            popularity = 1.0 - (result.tickets_available / 100.0)
            score += min(popularity, 1.0) * self.weights.popularity

        return min(score, 1.0)  # Cap at 1.0

    async def personalize_results(self,
                                 results: List[SearchResult],
                                 user_id: str,
                                 db_manager: Optional[ChromaDBManager] = None) -> List[SearchResult]:
        """
        Apply user-specific personalization to results.

        @param results: Search results to personalize
        @param user_id: User identifier
        @param db_manager: Database manager
        @return: Personalized results
        """
        if not db_manager:
            return results

        if not self.users_collection:
            self.users_collection = UsersCollection(db_manager)
            await self.users_collection.initialize()

        # Get user preferences
        user = await self.users_collection.get_user(user_id)
        if not user:
            return results

        # Apply personalization
        for result in results:
            personal_score = 0.0

            # Category preference
            if result.category in user.preferences.categories:
                personal_score += 0.5

            # Price range preference
            if (user.preferences.price_range_min <= result.price <=
                user.preferences.price_range_max):
                personal_score += 0.3

            # Favorite venues
            if any(venue in result.venue for venue in user.favorite_venues):
                personal_score += 0.2

            # Add personalization to overall score
            result.relevance_score += personal_score * self.weights.personalization

        # Re-sort by updated scores
        results.sort(key=lambda x: x.relevance_score, reverse=True)

        logger.debug(
            f"Personalized results for user {user_id}",
            extra={"user_id": user_id, "count": len(results)}
        )

        return results

    def _calculate_price_score(self,
                              result: SearchResult,
                              filters: Any) -> float:
        """
        Calculate price match score.

        @param result: Search result
        @param filters: Search filters
        @return: Price score (0-1)
        """
        if not filters.price_max:
            return 0.5  # Neutral if no price filter

        if result.price <= filters.price_max:
            # Better score for lower prices within budget
            if filters.price_max > 0:
                return 1.0 - (result.price / filters.price_max) * 0.5
            return 1.0
        else:
            # Penalty for over budget
            overage = (result.price - filters.price_max) / filters.price_max
            return max(0, 1.0 - overage)

    def _calculate_date_score(self, event_date: datetime) -> float:
        """
        Calculate date proximity score.

        @param event_date: Event date
        @return: Date score (0-1)
        """
        now = datetime.now()
        days_until = (event_date - now).days

        if days_until < 0:
            # Past event
            return 0.0
        elif days_until == 0:
            # Today - highest priority
            return 1.0
        elif days_until <= 3:
            # Next 3 days - high priority
            return 0.9 - (days_until * 0.1)
        elif days_until <= 7:
            # This week
            return 0.7 - ((days_until - 3) * 0.05)
        elif days_until <= 30:
            # This month
            return 0.5 - ((days_until - 7) * 0.01)
        else:
            # Far future
            return 0.2

    def boost_diverse_results(self,
                             results: List[SearchResult],
                             diversity_factor: float = 0.2) -> List[SearchResult]:
        """
        Boost diversity in top results.

        @param results: Search results
        @param diversity_factor: How much to boost diversity
        @return: Diversified results
        """
        if len(results) < 3:
            return results

        # Track seen categories and venues
        seen_categories = set()
        seen_venues = set()

        diversified = []

        for result in results:
            # Apply penalty if category/venue already seen in top results
            diversity_penalty = 0.0

            if result.category in seen_categories:
                diversity_penalty += diversity_factor * 0.5

            if result.venue in seen_venues:
                diversity_penalty += diversity_factor * 0.5

            # Adjust score
            result.relevance_score *= (1.0 - diversity_penalty)

            diversified.append(result)

            # Track for next iterations (only top 5)
            if len(diversified) < 5:
                seen_categories.add(result.category)
                seen_venues.add(result.venue)

        # Re-sort
        diversified.sort(key=lambda x: x.relevance_score, reverse=True)

        return diversified
