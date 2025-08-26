"""
EnrichmentQualityAssessment agent for evaluating existing enrichment quality.

This agent analyzes previously enriched events to determine if they meet
quality thresholds and recommends whether to reuse, partially re-enrich,
or perform full re-enrichment.
"""

import asyncio
import json
import logging
from de_onderbuik.utils.logging_config import get_logger
import uuid
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional, Tuple

try:
    from google.cloud import firestore
except ImportError:
    firestore = None

from de_onderbuik.agent.core.base_agent import BaseAgent
from de_onderbuik.agent.core.protocols import AgentTask, AgentResult, TaskStatus
from de_onderbuik.config_manager import get_config

logger = get_logger(__name__)


class EnrichmentQualityLevel:
    """Enumeration of enrichment quality levels."""
    EXCELLENT = "excellent"      # >= 0.9 - Reuse without re-enrichment
    GOOD = "good"               # >= 0.7 - Reuse, consider selective updates
    ADEQUATE = "adequate"       # >= 0.5 - Partial re-enrichment needed
    POOR = "poor"              # < 0.5 - Full re-enrichment required


class EnrichmentQualityAssessment:
    """Data structure for quality assessment results."""
    
    def __init__(self, quality_score: float, quality_level: str, 
                 recommendations: List[str], detailed_scores: Dict[str, float],
                 entities_needing_update: List[str] = None):
        self.quality_score = quality_score
        self.quality_level = quality_level
        self.recommendations = recommendations
        self.detailed_scores = detailed_scores
        self.entities_needing_update = entities_needing_update or []
        
    def to_dict(self) -> Dict[str, Any]:
        return {
            'quality_score': self.quality_score,
            'quality_level': self.quality_level,
            'recommendations': self.recommendations,
            'detailed_scores': self.detailed_scores,
            'entities_needing_update': self.entities_needing_update
        }


class EnrichmentQualityAssessmentAgent(BaseAgent):
    """
    Agent for assessing the quality of existing enrichment data.
    
    Evaluates enrichment quality based on:
    - Data completeness (missing fields, empty values)
    - Data freshness (time since enrichment)
    - Entity coverage (all poster entities enriched)
    - Confidence levels from previous enrichment
    - External validation signals (user engagement, correction frequency)
    """
    
    def __init__(self, project_id: Optional[str] = None):
        """Initialize the enrichment quality assessment agent."""
        super().__init__()
        
        # Get configuration
        self.config = get_config()
        
        # Initialize Firestore client for checking enriched events
        self.db = firestore.Client(project=project_id) if firestore and project_id else None
        
        # Quality assessment configuration
        self.quality_config = {
            'freshness_threshold_days': 30,  # Consider stale after 30 days
            'minimum_confidence_threshold': 0.6,  # Below this is considered poor
            'completeness_weight': 0.4,  # Weight for data completeness score
            'freshness_weight': 0.3,     # Weight for data freshness score
            'confidence_weight': 0.3,    # Weight for confidence scores
            'critical_fields': {
                'venue': ['name', 'address', 'location'],
                'artist': ['name', 'genres', 'popularity'],
                'general': ['eventName', 'startDate', 'category']
            }
        }
        
        # Assessment statistics
        self._assessment_stats = {
            'total_assessments': 0,
            'excellent_quality': 0,
            'good_quality': 0,
            'adequate_quality': 0,
            'poor_quality': 0,
            'entities_flagged_for_update': 0,
            'avg_quality_score': 0.0
        }
    
    @property
    def agent_type(self) -> str:
        """Return the agent type identifier."""
        return 'enrichment_quality_assessment'
    
    @property
    def capabilities(self) -> List[str]:
        """Return the list of capabilities this agent supports."""
        return ['assess_enrichment_quality', 'evaluate_reuse_potential']
    
    @property
    def max_context_tokens(self) -> int:
        """Return the maximum context tokens this agent can handle."""
        return 4000  # Moderate limit for assessment tasks
    
    async def _execute_internal(self, task: AgentTask) -> AgentResult:
        """
        Execute enrichment quality assessment.
        
        Args:
            task: The assessment task containing enriched event data and criteria
            
        Returns:
            AgentResult with quality assessment and reuse recommendations
        """
        try:
            start_time = datetime.now()
            
            # Extract task data
            enriched_event_data = task.payload.get('enriched_event_data')
            original_entities = task.payload.get('original_entities', [])
            assessment_criteria = task.payload.get('assessment_criteria', {})
            
            if not enriched_event_data:
                return self._create_result(
                    task, TaskStatus.FAILURE,
                    error="No enriched event data provided for assessment"
                )
            
            # Perform comprehensive quality assessment
            assessment = await self._assess_enrichment_quality(
                enriched_event_data, original_entities, assessment_criteria
            )
            
            # Generate reuse strategy recommendations
            reuse_strategy = self._generate_reuse_strategy(assessment)
            
            # Update statistics
            self._assessment_stats['total_assessments'] += 1
            self._update_assessment_statistics(assessment)
            
            execution_time = (datetime.now() - start_time).total_seconds() * 1000
            
            logger.info(f"✅ Quality assessment complete: {assessment.quality_level} "
                       f"(score: {assessment.quality_score:.3f})")
            
            return self._create_result(
                task, TaskStatus.SUCCESS,
                result={
                    'quality_assessment': assessment.to_dict(),
                    'reuse_strategy': reuse_strategy,
                    'assessment_time_ms': execution_time,
                    'assessment_stats': self._assessment_stats.copy()
                }
            )
            
        except Exception as e:
            logger.error(f"Enrichment quality assessment failed: {e}")
            return self._create_result(
                task, TaskStatus.FAILURE,
                error=str(e), error_type=type(e).__name__
            )
    
    async def _assess_enrichment_quality(self, enriched_event_data: Dict[str, Any], 
                                       original_entities: List[Dict[str, Any]],
                                       assessment_criteria: Dict[str, Any]) -> EnrichmentQualityAssessment:
        """
        Perform comprehensive quality assessment of enriched event data.
        
        Args:
            enriched_event_data: Previously enriched event data
            original_entities: Original entities from poster recognition
            assessment_criteria: Custom assessment criteria
            
        Returns:
            EnrichmentQualityAssessment with detailed evaluation
        """
        # Calculate individual quality scores
        completeness_score = self._assess_data_completeness(enriched_event_data)
        freshness_score = self._assess_data_freshness(enriched_event_data)
        confidence_score = self._assess_confidence_levels(enriched_event_data)
        coverage_score = self._assess_entity_coverage(enriched_event_data, original_entities)
        
        detailed_scores = {
            'completeness': completeness_score,
            'freshness': freshness_score,
            'confidence': confidence_score,
            'entity_coverage': coverage_score
        }
        
        # Calculate weighted overall quality score
        overall_score = (
            completeness_score * self.quality_config['completeness_weight'] +
            freshness_score * self.quality_config['freshness_weight'] +
            confidence_score * self.quality_config['confidence_weight'] +
            coverage_score * 0.1  # Small weight for coverage
        )
        
        # Determine quality level
        quality_level = self._determine_quality_level(overall_score)
        
        # Generate recommendations
        recommendations = self._generate_quality_recommendations(
            detailed_scores, enriched_event_data, original_entities
        )
        
        # Identify specific entities needing updates
        entities_needing_update = self._identify_entities_for_update(
            enriched_event_data, original_entities, detailed_scores
        )
        
        return EnrichmentQualityAssessment(
            quality_score=overall_score,
            quality_level=quality_level,
            recommendations=recommendations,
            detailed_scores=detailed_scores,
            entities_needing_update=entities_needing_update
        )
    
    def _assess_data_completeness(self, enriched_event_data: Dict[str, Any]) -> float:
        """
        Assess completeness of enriched data.
        
        Args:
            enriched_event_data: Enriched event data to assess
            
        Returns:
            Completeness score between 0.0 and 1.0
        """
        total_fields = 0
        complete_fields = 0
        
        # Check general event fields
        for field in self.quality_config['critical_fields']['general']:
            total_fields += 1
            if enriched_event_data.get(field) and str(enriched_event_data[field]).strip():
                complete_fields += 1
        
        # Check venue fields
        venue_data = enriched_event_data.get('venue', {})
        for field in self.quality_config['critical_fields']['venue']:
            total_fields += 1
            if venue_data.get(field) and str(venue_data[field]).strip():
                complete_fields += 1
        
        # Check artist fields
        artists_data = enriched_event_data.get('artists', [])
        if artists_data:
            for artist in artists_data[:3]:  # Check up to 3 artists
                for field in self.quality_config['critical_fields']['artist']:
                    total_fields += 1
                    value = artist.get(field)
                    if value and (isinstance(value, list) and value or 
                                isinstance(value, str) and value.strip() or
                                isinstance(value, (int, float)) and value > 0):
                        complete_fields += 1
        
        return complete_fields / max(1, total_fields)
    
    def _assess_data_freshness(self, enriched_event_data: Dict[str, Any]) -> float:
        """
        Assess freshness of enriched data based on enrichment timestamp.
        
        Args:
            enriched_event_data: Enriched event data to assess
            
        Returns:
            Freshness score between 0.0 and 1.0
        """
        enrichment_metadata = enriched_event_data.get('enrichmentMetadata', {})
        enrichment_timestamp = enrichment_metadata.get('timestamp')
        
        if not enrichment_timestamp:
            # No timestamp means we can't assess freshness - assume stale
            return 0.3
        
        try:
            if isinstance(enrichment_timestamp, str):
                enrichment_time = datetime.fromisoformat(
                    enrichment_timestamp.replace('Z', '+00:00')
                )
            else:
                enrichment_time = enrichment_timestamp
            
            days_old = (datetime.now() - enrichment_time.replace(tzinfo=None)).days
            threshold_days = self.quality_config['freshness_threshold_days']
            
            if days_old <= 1:
                return 1.0  # Very fresh
            elif days_old <= 7:
                return 0.9  # Fresh
            elif days_old <= threshold_days:
                # Linear decay from 0.8 to 0.4 over threshold period
                return 0.8 - (0.4 * (days_old - 7) / (threshold_days - 7))
            else:
                # Stale data, but not completely worthless
                return max(0.2, 0.4 - (days_old - threshold_days) * 0.01)
                
        except (ValueError, TypeError) as e:
            logger.warning(f"Could not parse enrichment timestamp: {e}")
            return 0.3
    
    def _assess_confidence_levels(self, enriched_event_data: Dict[str, Any]) -> float:
        """
        Assess confidence levels in enriched data.
        
        Args:
            enriched_event_data: Enriched event data to assess
            
        Returns:
            Confidence score between 0.0 and 1.0
        """
        confidence_scores = []
        
        # Venue confidence
        venue_data = enriched_event_data.get('venue', {})
        venue_metadata = venue_data.get('enrichmentMetadata', {})
        if venue_metadata.get('confidence'):
            confidence_scores.append(venue_metadata['confidence'])
        
        # Artist confidences
        artists_data = enriched_event_data.get('artists', [])
        for artist in artists_data:
            artist_metadata = artist.get('enrichmentMetadata', {})
            if artist_metadata.get('confidence'):
                confidence_scores.append(artist_metadata['confidence'])
        
        # Overall enrichment confidence
        enrichment_metadata = enriched_event_data.get('enrichmentMetadata', {})
        if enrichment_metadata.get('confidence'):
            confidence_scores.append(enrichment_metadata['confidence'])
        
        if not confidence_scores:
            # No confidence data available
            return 0.5
        
        return sum(confidence_scores) / len(confidence_scores)
    
    def _assess_entity_coverage(self, enriched_event_data: Dict[str, Any], 
                              original_entities: List[Dict[str, Any]]) -> float:
        """
        Assess how well the enrichment covers original entities.
        
        Args:
            enriched_event_data: Enriched event data
            original_entities: Original entities from poster recognition
            
        Returns:
            Coverage score between 0.0 and 1.0
        """
        if not original_entities:
            # No original entities to compare against
            return 1.0
        
        # Count original entities by type
        original_venues = [e for e in original_entities if e.get('entity_type') == 'venue']
        original_artists = [e for e in original_entities if e.get('entity_type') == 'artist']
        
        # Count enriched entities
        enriched_venues = enriched_event_data.get('venue', {})
        enriched_artists = enriched_event_data.get('artists', [])
        
        coverage_scores = []
        
        # Venue coverage
        if original_venues:
            venue_covered = 1 if enriched_venues.get('name') else 0
            coverage_scores.append(venue_covered)
        
        # Artist coverage
        if original_artists:
            original_artist_names = {e.get('entity_name', '').lower() 
                                   for e in original_artists}
            enriched_artist_names = {a.get('name', '').lower() 
                                   for a in enriched_artists}
            
            # Calculate intersection
            covered_artists = len(original_artist_names & enriched_artist_names)
            artist_coverage = covered_artists / len(original_artists)
            coverage_scores.append(artist_coverage)
        
        return sum(coverage_scores) / max(1, len(coverage_scores))
    
    def _determine_quality_level(self, overall_score: float) -> str:
        """Determine quality level from overall score."""
        if overall_score >= 0.9:
            return EnrichmentQualityLevel.EXCELLENT
        elif overall_score >= 0.7:
            return EnrichmentQualityLevel.GOOD
        elif overall_score >= 0.5:
            return EnrichmentQualityLevel.ADEQUATE
        else:
            return EnrichmentQualityLevel.POOR
    
    def _generate_quality_recommendations(self, detailed_scores: Dict[str, float],
                                        enriched_event_data: Dict[str, Any],
                                        original_entities: List[Dict[str, Any]]) -> List[str]:
        """Generate specific recommendations based on quality scores."""
        recommendations = []
        
        # Completeness recommendations
        if detailed_scores['completeness'] < 0.7:
            recommendations.append("Improve data completeness - missing critical fields")
        
        # Freshness recommendations
        if detailed_scores['freshness'] < 0.5:
            recommendations.append("Data is stale - consider full re-enrichment")
        elif detailed_scores['freshness'] < 0.8:
            recommendations.append("Data is aging - selective updates recommended")
        
        # Confidence recommendations
        if detailed_scores['confidence'] < 0.6:
            recommendations.append("Low confidence scores - verify with additional sources")
        
        # Coverage recommendations
        if detailed_scores['entity_coverage'] < 0.8:
            recommendations.append("Incomplete entity coverage - enrich missing entities")
        
        # Specific field recommendations
        venue_data = enriched_event_data.get('venue', {})
        if not venue_data.get('address'):
            recommendations.append("Missing venue address - high priority for re-enrichment")
        
        artists_data = enriched_event_data.get('artists', [])
        if artists_data:
            artists_without_genres = [a for a in artists_data 
                                    if not a.get('genres') or not a['genres']]
            if artists_without_genres:
                recommendations.append(f"{len(artists_without_genres)} artists missing genre data")
        
        return recommendations if recommendations else ["Quality is acceptable for reuse"]
    
    def _identify_entities_for_update(self, enriched_event_data: Dict[str, Any],
                                    original_entities: List[Dict[str, Any]], 
                                    detailed_scores: Dict[str, float]) -> List[str]:
        """Identify specific entities that need updates."""
        entities_needing_update = []
        
        # If overall quality is poor, flag all entities
        if detailed_scores.get('completeness', 0) < 0.5:
            entities_needing_update.extend(['venue', 'all_artists'])
            return entities_needing_update
        
        # Check venue specifically
        venue_data = enriched_event_data.get('venue', {})
        if not venue_data.get('address') or not venue_data.get('location'):
            entities_needing_update.append('venue')
        
        # Check individual artists
        artists_data = enriched_event_data.get('artists', [])
        for i, artist in enumerate(artists_data):
            if (not artist.get('genres') or 
                not artist.get('popularity') or 
                artist.get('popularity', 0) == 0):
                entities_needing_update.append(f'artist_{i}_{artist.get("name", "unknown")}')
        
        return entities_needing_update
    
    def _generate_reuse_strategy(self, assessment: EnrichmentQualityAssessment) -> Dict[str, Any]:
        """
        Generate reuse strategy based on quality assessment.
        
        Args:
            assessment: Quality assessment results
            
        Returns:
            Reuse strategy with specific actions
        """
        strategy = {
            'action': '',
            'priority': '',
            'estimated_savings': 0.0,
            'selective_targets': [],
            'fallback_plan': ''
        }
        
        if assessment.quality_level == EnrichmentQualityLevel.EXCELLENT:
            strategy.update({
                'action': 'reuse_existing',
                'priority': 'low',
                'estimated_savings': 0.95,  # 95% cost savings
                'selective_targets': [],
                'fallback_plan': 'direct_serve_to_user'
            })
        
        elif assessment.quality_level == EnrichmentQualityLevel.GOOD:
            strategy.update({
                'action': 'reuse_with_selective_updates',
                'priority': 'medium',
                'estimated_savings': 0.75,  # 75% cost savings
                'selective_targets': assessment.entities_needing_update,
                'fallback_plan': 'serve_existing_if_selective_fails'
            })
        
        elif assessment.quality_level == EnrichmentQualityLevel.ADEQUATE:
            strategy.update({
                'action': 'partial_re_enrichment',
                'priority': 'high',
                'estimated_savings': 0.5,   # 50% cost savings
                'selective_targets': assessment.entities_needing_update,
                'fallback_plan': 'full_re_enrichment_if_partial_fails'
            })
        
        else:  # POOR quality
            strategy.update({
                'action': 'full_re_enrichment',
                'priority': 'immediate',
                'estimated_savings': 0.0,   # No cost savings
                'selective_targets': ['all'],
                'fallback_plan': 'serve_basic_extracted_data_if_enrichment_fails'
            })
        
        return strategy
    
    def _update_assessment_statistics(self, assessment: EnrichmentQualityAssessment) -> None:
        """Update internal assessment statistics."""
        # Update quality level counts
        quality_level = assessment.quality_level
        if quality_level == EnrichmentQualityLevel.EXCELLENT:
            self._assessment_stats['excellent_quality'] += 1
        elif quality_level == EnrichmentQualityLevel.GOOD:
            self._assessment_stats['good_quality'] += 1
        elif quality_level == EnrichmentQualityLevel.ADEQUATE:
            self._assessment_stats['adequate_quality'] += 1
        else:
            self._assessment_stats['poor_quality'] += 1
        
        # Update entity update count
        self._assessment_stats['entities_flagged_for_update'] += len(
            assessment.entities_needing_update
        )
        
        # Update average quality score (rolling average)
        current_avg = self._assessment_stats['avg_quality_score']
        total_assessments = self._assessment_stats['total_assessments']
        if total_assessments > 0:
            self._assessment_stats['avg_quality_score'] = (
                (current_avg * (total_assessments - 1) + assessment.quality_score) / total_assessments
            )
        else:
            self._assessment_stats['avg_quality_score'] = assessment.quality_score
    
    def get_assessment_statistics(self) -> Dict[str, Any]:
        """Get comprehensive assessment statistics."""
        total = self._assessment_stats['total_assessments']
        
        return {
            'assessment_stats': self._assessment_stats.copy(),
            'quality_distribution': {
                'excellent_rate': self._assessment_stats['excellent_quality'] / max(1, total),
                'good_rate': self._assessment_stats['good_quality'] / max(1, total),
                'adequate_rate': self._assessment_stats['adequate_quality'] / max(1, total),
                'poor_rate': self._assessment_stats['poor_quality'] / max(1, total)
            },
            'reuse_potential': {
                'high_reuse_rate': (self._assessment_stats['excellent_quality'] + 
                                  self._assessment_stats['good_quality']) / max(1, total),
                'avg_estimated_savings': self._calculate_avg_estimated_savings()
            }
        }
    
    def _calculate_avg_estimated_savings(self) -> float:
        """Calculate average estimated cost savings from assessments."""
        total = self._assessment_stats['total_assessments']
        if total == 0:
            return 0.0
        
        # Weighted average based on quality distribution
        excellent = self._assessment_stats['excellent_quality']
        good = self._assessment_stats['good_quality']
        adequate = self._assessment_stats['adequate_quality']
        poor = self._assessment_stats['poor_quality']
        
        weighted_savings = (
            excellent * 0.95 +  # 95% savings for excellent
            good * 0.75 +       # 75% savings for good
            adequate * 0.5 +    # 50% savings for adequate
            poor * 0.0          # 0% savings for poor
        )
        
        return weighted_savings / total
    
    def reset_assessment_statistics(self) -> None:
        """Reset assessment statistics."""
        self._assessment_stats = {
            'total_assessments': 0,
            'excellent_quality': 0,
            'good_quality': 0,
            'adequate_quality': 0,
            'poor_quality': 0,
            'entities_flagged_for_update': 0,
            'avg_quality_score': 0.0
        }