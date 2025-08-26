"""
Budget management system for controlling API costs in enrichment operations.

This module provides intelligent budget allocation and cost control for enrichment
operations, ensuring optimal use of API resources while maintaining data quality.
"""

import logging
from de_onderbuik.utils.logging_config import get_logger
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional, Tuple
from dataclasses import dataclass
from enum import Enum

logger = get_logger(__name__)


class BudgetLevel(Enum):
    """Enumeration of available budget levels."""
    BASIC = "basic"
    STANDARD = "standard"  
    PREMIUM = "premium"


@dataclass
class BudgetConfig:
    """Configuration for a specific budget level."""
    max_searches: int
    max_per_entity: int
    priority_weight: float
    cache_preference: float


class EnrichmentBudgetManager:
    """Manages API call budgets per event based on priority levels."""
    
    BUDGET_LEVELS = {
        BudgetLevel.BASIC: BudgetConfig(
            max_searches=5,
            max_per_entity=1,
            priority_weight=0.3,
            cache_preference=0.9
        ),
        BudgetLevel.STANDARD: BudgetConfig(
            max_searches=15,
            max_per_entity=3,
            priority_weight=0.6,
            cache_preference=0.7
        ),
        BudgetLevel.PREMIUM: BudgetConfig(
            max_searches=30,
            max_per_entity=6,
            priority_weight=1.0,
            cache_preference=0.5
        )
    }
    
    def __init__(self):
        """Initialize the budget manager."""
        self.budget_stats = {
            'events_processed': 0,
            'total_searches_allocated': 0,
            'total_searches_used': 0,
            'budget_levels_used': {level.value: 0 for level in BudgetLevel},
            'cost_savings_estimated': 0.0
        }
    
    def determine_budget_level(self, event_data: Dict[str, Any]) -> BudgetLevel:
        """
        Determine appropriate budget level based on event characteristics.
        
        Args:
            event_data: Event data containing metadata for analysis
            
        Returns:
            Appropriate budget level for the event
        """
        try:
            # Start with standard level baseline
            score = 1
            
            # Extract event details
            extracted_data = event_data.get('extractedData', [])
            event_info = extracted_data[0] if extracted_data else {}
            
            # High priority indicators (score += points)
            if self._is_imminent_event(event_info):
                score += 3
                logger.debug("Event is imminent (+3 points)")
            
            if self._has_high_profile_artists(event_info):
                score += 2
                logger.debug("Event has high-profile artists (+2 points)")
            
            if event_data.get('user_priority') == 'high':
                score += 2
                logger.debug("User marked as high priority (+2 points)")
            
            if self._is_popular_venue(event_info):
                score += 1
                logger.debug("Popular venue detected (+1 point)")
            
            # Low priority indicators (score -= points)
            if self._is_far_future_event(event_info):
                score -= 3  # Stronger penalty for far future events
                logger.debug("Event is far in future (-3 points)")
            
            confidence = event_data.get('confidence_score', 1.0)
            if confidence < 0.7:
                score -= 3  # Stronger penalty for low confidence
                logger.debug(f"Low confidence score {confidence} (-3 points)")
            
            artist_count = len(event_info.get('artists', []))
            if artist_count > 10:
                score -= 3  # Stronger penalty for many artists
                logger.debug(f"Many artists ({artist_count}) reduces per-artist budget (-3 points)")
            elif artist_count > 5:
                score -= 1
                logger.debug(f"Several artists ({artist_count}) (-1 point)")
            
            # Apply overrides for specific negative conditions
            # These conditions force BASIC level regardless of other bonuses
            confidence = event_data.get('confidence_score', 1.0)
            artist_count = len(event_info.get('artists', []))
            
            if (self._is_far_future_event(event_info) or 
                confidence < 0.7 or 
                artist_count > 10):
                level = BudgetLevel.BASIC
            elif score >= 3:
                level = BudgetLevel.PREMIUM
            elif score >= 0:
                level = BudgetLevel.STANDARD
            else:
                level = BudgetLevel.BASIC
            
            logger.info(f"Budget level determined: {level.value} (score: {score})")
            self.budget_stats['budget_levels_used'][level.value] += 1
            
            return level
            
        except Exception as e:
            logger.error(f"Error determining budget level: {e}")
            return BudgetLevel.STANDARD  # Safe fallback
    
    def allocate_entity_budgets(self, entities: List[Dict], budget_level: BudgetLevel) -> Dict[str, int]:
        """
        Smart budget allocation prioritizing important entities.
        
        Args:
            entities: List of entities to allocate budget for
            budget_level: Budget level configuration to use
            
        Returns:
            Dictionary mapping entity names to their allocated search budgets
        """
        if not entities:
            return {}
        
        budget_config = self.BUDGET_LEVELS[budget_level]
        total_budget = budget_config.max_searches
        max_per_entity = budget_config.max_per_entity
        
        budgets = {}
        remaining_budget = total_budget
        
        # Sort entities by importance (headliners first)
        sorted_entities = sorted(
            entities,
            key=lambda e: self._calculate_entity_importance(e, budget_config.priority_weight),
            reverse=True
        )
        
        logger.debug(f"Allocating {total_budget} searches across {len(entities)} entities")
        
        # Allocate budget with tiered approach
        for i, entity in enumerate(sorted_entities):
            if remaining_budget <= 0:
                budgets[entity['entity_name']] = 0
                continue
            
            # Calculate allocation based on position and importance
            if i == 0:  # Headliner gets largest share
                allocated = min(int(total_budget * 0.4), max_per_entity)
            elif i < 3:  # Next 2 entities get moderate share
                allocated = min(int(total_budget * 0.2), max_per_entity)
            else:  # Others split remaining budget
                remaining_entities = len(sorted_entities) - i
                allocated = min(
                    remaining_budget // max(1, remaining_entities),
                    max_per_entity
                )
            
            # Don't exceed remaining budget
            allocated = min(allocated, remaining_budget)
            
            budgets[entity['entity_name']] = allocated
            remaining_budget -= allocated
            
            logger.debug(f"Entity {entity['entity_name']}: {allocated} searches")
        
        self.budget_stats['total_searches_allocated'] += sum(budgets.values())
        logger.info(f"Budget allocation complete: {sum(budgets.values())}/{total_budget} searches")
        
        return budgets
    
    def track_budget_usage(self, entity_name: str, searches_used: int) -> None:
        """Track actual budget usage for statistics."""
        self.budget_stats['total_searches_used'] += searches_used
        
        # Estimate cost savings (approximate $0.001 per search)
        cost_per_search = 0.001
        self.budget_stats['cost_savings_estimated'] += searches_used * cost_per_search
    
    def get_budget_stats(self) -> Dict[str, Any]:
        """Get budget management statistics."""
        total_allocated = self.budget_stats['total_searches_allocated']
        total_used = self.budget_stats['total_searches_used']
        
        return {
            **self.budget_stats,
            'efficiency_rate': (
                total_used / total_allocated if total_allocated > 0 else 0.0
            ),
            'average_searches_per_event': (
                total_allocated / max(1, self.budget_stats['events_processed'])
            )
        }
    
    def _is_imminent_event(self, event_info: Dict[str, Any]) -> bool:
        """Check if event is happening soon (within 1 week)."""
        try:
            event_date_str = event_info.get('date_time', '')
            if not event_date_str:
                return False
            
            # Parse date (handle various formats)
            try:
                event_date = datetime.fromisoformat(event_date_str.replace('Z', '+00:00'))
            except (ValueError, TypeError) as e:
                # Fallback parsing
                try:
                    from dateutil.parser import parse
                    event_date = parse(event_date_str)
                except (ValueError, ImportError) as parse_error:
                    logger.debug(f"Failed to parse event date '{event_date_str}': {parse_error}")
                    return False
            
            # Handle timezone-naive vs timezone-aware datetime comparison
            if event_date.tzinfo is not None:
                now = datetime.now(event_date.tzinfo)
            else:
                now = datetime.now()
            
            days_until_event = (event_date - now).days
            logger.debug(f"Days until event: {days_until_event}, is imminent: {days_until_event <= 7}")
            return days_until_event <= 7
            
        except Exception as e:
            logger.debug(f"Error parsing event date: {e}")
            return False
    
    def _is_far_future_event(self, event_info: Dict[str, Any]) -> bool:
        """Check if event is far in the future (>3 months)."""
        try:
            event_date_str = event_info.get('date_time', '')
            if not event_date_str:
                return False
            
            try:
                event_date = datetime.fromisoformat(event_date_str.replace('Z', '+00:00'))
            except (ValueError, TypeError) as e:
                try:
                    from dateutil.parser import parse
                    event_date = parse(event_date_str)
                except (ValueError, ImportError) as parse_error:
                    logger.debug(f"Failed to parse future event date '{event_date_str}': {parse_error}")
                    return False
            
            # Handle timezone-naive vs timezone-aware datetime comparison
            if event_date.tzinfo is not None:
                now = datetime.now(event_date.tzinfo)
            else:
                now = datetime.now()
            
            days_until_event = (event_date - now).days
            logger.debug(f"Days until event: {days_until_event}, is far future: {days_until_event > 90}")
            return days_until_event > 90  # 3 months
            
        except Exception as e:
            logger.debug(f"Error parsing event date for future check: {e}")
            return False
    
    def _has_high_profile_artists(self, event_info: Dict[str, Any]) -> bool:
        """Detect if event has potentially high-profile artists."""
        artists = event_info.get('artists', [])
        
        # Simple heuristics for high-profile detection
        high_profile_indicators = [
            'festival',  # Often indicates bigger names
            'tour',
            'headline',
            'special',
            'exclusive'
        ]
        
        event_name = event_info.get('event_name', '').lower()
        description = event_info.get('description', '').lower()
        
        # Check for indicators in event name or description
        for indicator in high_profile_indicators:
            if indicator in event_name or indicator in description:
                return True
        
        # Check if venue name suggests major venue
        venue = event_info.get('venue', '').lower()
        major_venue_indicators = ['arena', 'stadium', 'center', 'hall', 'theater']
        
        for indicator in major_venue_indicators:
            if indicator in venue:
                return True
        
        return False
    
    def _is_popular_venue(self, event_info: Dict[str, Any]) -> bool:
        """Check if venue is likely to be popular/well-known."""
        venue = event_info.get('venue', '').lower()
        
        # Common indicators of popular venues
        popular_indicators = [
            'arena', 'stadium', 'center', 'hall', 'theater', 
            'club', 'palace', 'garden', 'dome', 'academy'
        ]
        
        return any(indicator in venue for indicator in popular_indicators)
    
    def _calculate_entity_importance(self, entity: Dict[str, Any], priority_weight: float) -> float:
        """
        Calculate importance score for entity to determine budget priority.
        
        Args:
            entity: Entity information
            priority_weight: Weight factor for this budget level
            
        Returns:
            Importance score (higher = more important)
        """
        score = 0.0
        
        # Entity type priority
        entity_type = entity.get('entity_type', '')
        if entity_type == 'venue':
            score += 1.0  # Venues often critical for location info
        elif entity_type == 'artist':
            score += 0.8
        
        # Position in lineup (if available)
        position = entity.get('lineup_position', 999)
        if position <= 2:  # Top 2 in lineup
            score += 1.0
        elif position <= 5:  # Top 5
            score += 0.5
        
        # Confidence in entity recognition
        confidence = entity.get('confidence', 0.5)
        score += confidence * 0.5
        
        # Apply priority weight
        score *= priority_weight
        
        return score
    
    def reset_stats(self) -> None:
        """Reset budget statistics."""
        self.budget_stats = {
            'events_processed': 0,
            'total_searches_allocated': 0,
            'total_searches_used': 0,
            'budget_levels_used': {level.value: 0 for level in BudgetLevel},
            'cost_savings_estimated': 0.0
        }


class BudgetConstraintViolationError(Exception):
    """Raised when budget constraints are violated."""
    pass


class EntityBudgetTracker:
    """Tracks budget usage for individual entities during enrichment."""
    
    def __init__(self, budgets: Dict[str, int]):
        """
        Initialize with allocated budgets.
        
        Args:
            budgets: Dictionary mapping entity names to allocated search counts
        """
        self.allocated_budgets = budgets.copy()
        self.used_budgets = {name: 0 for name in budgets.keys()}
        self.start_time = datetime.now()
    
    def can_spend(self, entity_name: str, searches_needed: int) -> bool:
        """Check if entity has budget available for searches."""
        allocated = self.allocated_budgets.get(entity_name, 0)
        used = self.used_budgets.get(entity_name, 0)
        return (used + searches_needed) <= allocated
    
    def spend_budget(self, entity_name: str, searches_used: int) -> bool:
        """
        Record budget usage for an entity.
        
        Args:
            entity_name: Name of the entity
            searches_used: Number of searches performed
            
        Returns:
            True if within budget, False if exceeded
            
        Raises:
            BudgetConstraintViolationError: If spending exceeds allocated budget
        """
        if entity_name not in self.allocated_budgets:
            raise BudgetConstraintViolationError(f"Entity {entity_name} not in budget allocation")
        
        current_used = self.used_budgets.get(entity_name, 0)
        new_total = current_used + searches_used
        allocated = self.allocated_budgets[entity_name]
        
        if new_total > allocated:
            raise BudgetConstraintViolationError(
                f"Entity {entity_name} budget exceeded: {new_total} > {allocated}"
            )
        
        self.used_budgets[entity_name] = new_total
        return True
    
    def get_remaining_budget(self, entity_name: str) -> int:
        """Get remaining budget for an entity."""
        allocated = self.allocated_budgets.get(entity_name, 0)
        used = self.used_budgets.get(entity_name, 0)
        return max(0, allocated - used)
    
    def get_usage_summary(self) -> Dict[str, Any]:
        """Get summary of budget usage."""
        total_allocated = sum(self.allocated_budgets.values())
        total_used = sum(self.used_budgets.values())
        
        return {
            'total_allocated': total_allocated,
            'total_used': total_used,
            'remaining': total_allocated - total_used,
            'efficiency': total_used / total_allocated if total_allocated > 0 else 0,
            'execution_time': (datetime.now() - self.start_time).total_seconds(),
            'entity_usage': dict(self.used_budgets),
            'entity_remaining': {
                name: self.get_remaining_budget(name) 
                for name in self.allocated_budgets.keys()
            }
        }