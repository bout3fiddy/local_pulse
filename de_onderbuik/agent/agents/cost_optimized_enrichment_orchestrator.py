"""
Cost-Optimized Enrichment Orchestrator with comprehensive budget management.

This orchestrator extends the base EnrichmentOrchestratorAgent with sophisticated
cost optimization strategies, intelligent caching, and progressive enrichment
capabilities to minimize API costs while maintaining data quality.
"""

import asyncio
import logging
import os
import uuid
from datetime import datetime
from typing import Dict, Any, List, Optional

from de_onderbuik.agent.agents.enrichment_orchestrator import EnrichmentOrchestratorAgent
from de_onderbuik.agent.agents.cached_entity_recognition import CachedEntityRecognitionAgent
from de_onderbuik.agent.core.protocols import AgentTask, AgentResult, TaskStatus
from de_onderbuik.search.core.budget_manager import (
    EnrichmentBudgetManager, BudgetLevel, EntityBudgetTracker, BudgetConstraintViolationError
)
from de_onderbuik.search.services.batched_search_service import BatchedSearchService
from de_onderbuik.utils.cache_manager import ProgressiveEntityCache

logger = logging.getLogger(__name__)


class CostOptimizedEnrichmentOrchestrator(EnrichmentOrchestratorAgent):
    """
    Cost-optimized enrichment orchestrator with budget management and progressive caching.
    
    Features:
    - Intelligent budget allocation based on event priority
    - Progressive caching with multi-level data storage
    - Batched search operations for cost efficiency
    - Smart entity recognition with pattern caching
    - Comprehensive cost tracking and optimization
    """
    
    def __init__(self, project_id: Optional[str] = None):
        """Initialize the cost-optimized enrichment orchestrator."""
        super().__init__(project_id)
        
        # Replace components with optimized versions
        self.budget_manager = EnrichmentBudgetManager()
        self.entity_cache = ProgressiveEntityCache()
        self.cached_entity_agent = CachedEntityRecognitionAgent()
        
        # Enhanced search service with batching
        self.batched_search_service = BatchedSearchService(
            os.getenv('TAVILY_API_KEY'),
            self.synthesis_strategy.llm_client if hasattr(self, 'synthesis_strategy') else None
        )
        
        # Cost optimization configuration
        self.optimization_config = {
            'max_budget_per_event': 50,  # Maximum API calls per event
            'cache_preference_threshold': 0.8,  # Prefer cache if confidence > 0.8
            'batch_size_limit': 5,  # Maximum entities per batch
            'progressive_upgrade_threshold': 0.9,  # Upgrade cache if user engagement > 0.9
            'emergency_budget_reserve': 0.1  # Reserve 10% of budget for critical entities
        }
        
        # Enhanced orchestrator statistics
        self._cost_optimization_stats = {
            'total_events_processed': 0,
            'total_api_budget_allocated': 0,
            'total_api_calls_used': 0,
            'total_cost_savings': 0.0,
            'cache_hit_rate': 0.0,
            'budget_efficiency': 0.0,
            'progressive_upgrades': 0,
            'batch_operations': 0
        }
    
    @property
    def agent_type(self) -> str:
        """Return the agent type identifier."""
        return 'cost_optimized_enrichment_orchestrator'
    
    async def _execute_internal(self, task: AgentTask) -> AgentResult:
        """
        Execute cost-optimized enrichment orchestration.
        
        Args:
            task: The enrichment task containing raw event data
            
        Returns:
            AgentResult with enrichment completion status and cost metrics
        """
        try:
            start_time = datetime.now()
            
            # Initialize cost tracking
            execution_context = self._initialize_cost_tracking(task)
            
            # Perform optimized enrichment
            enriched_event = await self._perform_cost_optimized_enrichment(task, execution_context)
            
            # Store enriched event
            storage_result = await self._store_enriched_event(
                task.payload.get('raw_event_id'), enriched_event
            )
            
            if not storage_result['success']:
                return self._handle_storage_failure(task, storage_result)
            
            # Finalize with cost optimization updates
            await self._finalize_cost_optimized_enrichment(task, storage_result, execution_context)
            
            return self._create_cost_optimized_result(task, storage_result, execution_context)
            
        except Exception as e:
            return self._handle_cost_optimization_failure(task, e)
    
    def _initialize_cost_tracking(self, task: AgentTask) -> Dict[str, Any]:
        """Initialize cost tracking and optimization context."""
        start_time = datetime.now()
        self._start_time = start_time
        
        # Update global stats
        self._cost_optimization_stats['total_events_processed'] += 1
        
        return {
            'start_time': start_time,
            'entities_processed': 0,
            'cache_hits': 0,
            'api_calls_used': 0,
            'cost_savings': 0.0,
            'budget_level': None,
            'optimization_applied': []
        }
    
    async def _perform_cost_optimized_enrichment(self, task: AgentTask, 
                                               context: Dict[str, Any]) -> Dict[str, Any]:
        """Perform enrichment with comprehensive cost optimization."""
        
        # Load raw event data
        raw_event_data = await self._load_raw_event(task)
        if not raw_event_data:
            raise ValueError("Failed to load raw event data")
        
        self._current_raw_data = raw_event_data
        
        # Determine optimal budget level
        budget_level = self.budget_manager.determine_budget_level(raw_event_data)
        context['budget_level'] = budget_level
        
        logger.info(f"💰 Determined budget level: {budget_level.value}")
        
        # Get entities with cached recognition
        entity_result = await self._identify_entities_with_caching(raw_event_data)
        entities = entity_result.get('entities', [])
        context['entities_processed'] = len(entities)
        
        if not entities:
            logger.warning("No entities identified for enrichment")
            return await self._create_basic_enriched_event(raw_event_data)
        
        # Perform cost-optimized batch enrichment
        batch_result = await self._perform_batch_enrichment_with_budget(
            raw_event_data, entities, budget_level, context
        )
        
        # Create enriched event from batch results
        enriched_event = await self._create_enriched_event(raw_event_data, batch_result['enriched_entities'])
        
        # Update context with batch results
        context['api_calls_used'] = batch_result['budget_used']
        context['cache_hits'] = batch_result['cache_hits']
        context['cost_savings'] = batch_result['cost_savings']
        
        return enriched_event
    
    async def _identify_entities_with_caching(self, raw_event_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Identify entities using cached recognition agent.
        
        Args:
            raw_event_data: Raw event data
            
        Returns:
            Dictionary containing identified entities with caching metadata
        """
        try:
            # Create task for cached entity recognition
            entity_task = AgentTask(
                task_id=f"cached_entity_recognition_{uuid.uuid4().hex[:8]}",
                capability="identify_enrichable_entities",
                payload={'raw_event_data': raw_event_data}
            )
            
            # Execute cached entity recognition
            entity_result = await self.cached_entity_agent.execute(entity_task)
            
            if entity_result.status.value == "success":
                entities = entity_result.result.get('entities', [])
                self._orchestrator_stats['entities_processed'] += len(entities)
                
                # Track caching benefits
                caching_metadata = entity_result.result.get('caching_metadata', {})
                if caching_metadata.get('cache_strategy') in ['exact_cache_hit', 'similarity_match']:
                    self._cost_optimization_stats['cache_hit_rate'] = (
                        self._cost_optimization_stats['cache_hit_rate'] * 0.9 + 0.1  # Rolling average
                    )
                
                logger.info(f"🔍 Identified {len(entities)} entities with caching strategy: {caching_metadata.get('cache_strategy', 'new')}")
                
                return entity_result.result
            else:
                logger.warning(f"Cached entity recognition failed: {entity_result.error}")
                return {'entities': []}
                
        except Exception as e:
            logger.error(f"Error in cached entity identification: {e}")
            return {'entities': []}
    
    async def _perform_batch_enrichment_with_budget(self, raw_event_data: Dict[str, Any],
                                                   entities: List[Dict[str, Any]], 
                                                   budget_level: BudgetLevel,
                                                   context: Dict[str, Any]) -> Dict[str, Any]:
        """
        Perform enrichment with batch optimization and budget constraints.
        
        Args:
            raw_event_data: Raw event data
            entities: Entities to enrich
            budget_level: Determined budget level
            context: Execution context for tracking
            
        Returns:
            Dictionary with batch enrichment results
        """
        logger.info(f"🚀 Starting batch enrichment for {len(entities)} entities at {budget_level.value} level")
        
        # Prepare event data for batched service
        event_data_for_batch = {
            **raw_event_data,
            'entities': entities,
            'budget_level': budget_level,
            'optimization_config': self.optimization_config
        }
        
        try:
            # Execute batched enrichment
            batch_result = await self.batched_search_service.enrich_event_batch(event_data_for_batch)
            
            # Update tracking statistics
            self._cost_optimization_stats['total_api_budget_allocated'] += (
                self.budget_manager.BUDGET_LEVELS[budget_level].max_searches
            )
            self._cost_optimization_stats['total_api_calls_used'] += batch_result.budget_used
            self._cost_optimization_stats['total_cost_savings'] += batch_result.cost_savings
            self._cost_optimization_stats['batch_operations'] += 1
            
            # Update context
            context['optimization_applied'].extend(['batch_processing', 'progressive_caching'])
            
            logger.info(f"✅ Batch enrichment complete: {batch_result.budget_used} API calls, "
                       f"${batch_result.cost_savings:.4f} saved")
            
            return {
                'enriched_entities': self._convert_batch_result_format(batch_result.enriched_entities),
                'budget_used': batch_result.budget_used,
                'cache_hits': batch_result.cache_hits,
                'cost_savings': batch_result.cost_savings,
                'batch_metadata': {
                    'batch_id': batch_result.batch_id,
                    'execution_time': batch_result.execution_time,
                    'entities_processed': len(entities),
                    'optimization_efficiency': batch_result.cost_savings / max(0.001, batch_result.budget_used)
                }
            }
            
        except Exception as e:
            logger.error(f"Batch enrichment failed: {e}")
            
            # Fallback to individual enrichment with strict budget
            return await self._fallback_individual_enrichment(entities, budget_level, context)
    
    def _convert_batch_result_format(self, batch_entities: Dict[str, Any]) -> Dict[str, Any]:
        """Convert batched search service format to orchestrator format."""
        converted_entities = {
            'venues': [],
            'artists': [],
            'speakers': [],
            'organizations': []
        }
        
        for entity_name, entity_data in batch_entities.items():
            entity_type = entity_data.get('original_data', {}).get('entity_type', 'unknown')
            
            if entity_type == 'venue':
                converted_entities['venues'].append(entity_data)
            elif entity_type == 'artist':
                converted_entities['artists'].append(entity_data)
            elif entity_type == 'speaker':
                converted_entities['speakers'].append(entity_data)
            else:
                converted_entities['organizations'].append(entity_data)
        
        return converted_entities
    
    async def _fallback_individual_enrichment(self, entities: List[Dict[str, Any]], 
                                             budget_level: BudgetLevel,
                                             context: Dict[str, Any]) -> Dict[str, Any]:
        """Fallback to individual enrichment with strict budget limits."""
        logger.warning("🔄 Falling back to individual enrichment with budget constraints")
        
        # Allocate minimal budget
        budget_config = self.budget_manager.BUDGET_LEVELS[budget_level]
        max_budget = max(5, budget_config.max_searches // 2)  # Use half budget for fallback
        
        entity_budgets = self.budget_manager.allocate_entity_budgets(entities, budget_level)
        budget_tracker = EntityBudgetTracker(entity_budgets)
        
        enriched_entities = {
            'venues': [],
            'artists': [],
            'speakers': [],
            'organizations': []
        }
        
        budget_used = 0
        
        # Process only highest priority entities within budget
        sorted_entities = sorted(entities, key=lambda e: e.get('lineup_position', 999))
        
        for entity in sorted_entities[:5]:  # Limit to top 5 entities
            if budget_used >= max_budget:
                break
                
            entity_name = entity.get('entity_name', '')
            entity_type = entity.get('entity_type', 'unknown')
            
            if budget_tracker.can_spend(entity_name, 1):
                try:
                    # Minimal enrichment with single search
                    minimal_enrichment = await self._minimal_entity_enrichment(entity)
                    
                    # Categorize result
                    if entity_type == 'venue':
                        enriched_entities['venues'].append(minimal_enrichment)
                    elif entity_type == 'artist':
                        enriched_entities['artists'].append(minimal_enrichment)
                    elif entity_type == 'speaker':
                        enriched_entities['speakers'].append(minimal_enrichment)
                    else:
                        enriched_entities['organizations'].append(minimal_enrichment)
                    
                    budget_tracker.spend_budget(entity_name, 1)
                    budget_used += 1
                    
                except Exception as e:
                    logger.error(f"Fallback enrichment failed for {entity_name}: {e}")
        
        context['optimization_applied'].append('fallback_individual_enrichment')
        
        return {
            'enriched_entities': enriched_entities,
            'budget_used': budget_used,
            'cache_hits': 0,
            'cost_savings': 0.0,
            'fallback_metadata': {
                'reason': 'batch_enrichment_failed',
                'entities_processed': len([e for category in enriched_entities.values() for e in category]),
                'entities_skipped': len(entities) - len([e for category in enriched_entities.values() for e in category])
            }
        }
    
    async def _minimal_entity_enrichment(self, entity: Dict[str, Any]) -> Dict[str, Any]:
        """Perform minimal enrichment for budget-constrained scenarios."""
        entity_name = entity.get('entity_name', '')
        
        # Check progressive cache first
        cached_data = self.entity_cache.get_progressive_data(
            entity_name, entity.get('entity_type', ''), 'basic'
        )
        
        if cached_data:
            return {
                'name': entity_name,
                'original_data': entity,
                'enriched_data': {'synthesized_data': cached_data},
                'confidence': cached_data.get('confidence', 0.5),
                'enrichment_timestamp': datetime.now().isoformat(),
                'enrichment_method': 'minimal_cache'
            }
        else:
            # Create basic enrichment from recognition data only
            return {
                'name': entity_name,
                'original_data': entity,
                'enriched_data': {'synthesized_data': {
                    'name': entity_name,
                    'entity_type': entity.get('entity_type', ''),
                    'confidence': entity.get('confidence', 0.3)
                }},
                'confidence': entity.get('confidence', 0.3),
                'enrichment_timestamp': datetime.now().isoformat(),
                'enrichment_method': 'minimal_recognition_only'
            }
    
    async def _finalize_cost_optimized_enrichment(self, task: AgentTask, 
                                                 storage_result: Dict[str, Any], 
                                                 context: Dict[str, Any]) -> None:
        """Finalize enrichment with cost optimization updates."""
        
        # Update raw event status
        await self._update_raw_status(
            task.payload.get('raw_event_id'), 'completed', storage_result['enriched_id']
        )
        
        # Update optimization statistics
        self._orchestrator_stats['successful_enrichments'] += 1
        
        # Calculate and update efficiency metrics
        api_calls_used = context['api_calls_used']
        entities_processed = context['entities_processed']
        
        if api_calls_used > 0:
            efficiency = entities_processed / api_calls_used
            self._cost_optimization_stats['budget_efficiency'] = (
                self._cost_optimization_stats['budget_efficiency'] * 0.9 + efficiency * 0.1
            )
        
        # Track budget usage for the budget manager
        for i in range(api_calls_used):
            self.budget_manager.track_budget_usage(f"entity_{i}", 1)
        
        logger.info(f"📊 Cost optimization complete: {api_calls_used} API calls, "
                   f"{entities_processed} entities, efficiency: {efficiency:.2f}")
    
    def _create_cost_optimized_result(self, task: AgentTask, storage_result: Dict[str, Any], 
                                     context: Dict[str, Any]) -> AgentResult:
        """Create enrichment result with cost optimization metadata."""
        execution_time = (datetime.now() - context['start_time']).total_seconds() * 1000
        
        return self._create_result(
            task, TaskStatus.SUCCESS,
            result={
                'enriched_event_id': storage_result['enriched_id'],
                'enrichment_time_ms': execution_time,
                'entities_processed': context['entities_processed'],
                'cost_optimization': {
                    'budget_level': context['budget_level'].value,
                    'api_calls_used': context['api_calls_used'],
                    'cache_hits': context['cache_hits'],
                    'cost_savings': context['cost_savings'],
                    'optimization_methods': context['optimization_applied'],
                    'efficiency_score': (
                        context['entities_processed'] / max(1, context['api_calls_used'])
                    )
                },
                'orchestrator_stats': self._cost_optimization_stats.copy()
            }
        )
    
    def _handle_cost_optimization_failure(self, task: AgentTask, error: Exception) -> AgentResult:
        """Handle cost optimization failure with detailed error tracking."""
        logger.error(f"Cost-optimized enrichment orchestration failed: {error}")
        
        self._orchestrator_stats['failed_enrichments'] += 1
        self._cost_optimization_stats['total_events_processed'] += 1  # Count failed attempts
        
        return self._create_result(
            task, TaskStatus.FAILURE,
            error=str(error), 
            error_type=type(error).__name__,
            result={
                'cost_optimization_failure': True,
                'error_context': {
                    'optimization_stats': self._cost_optimization_stats,
                    'fallback_available': True
                }
            }
        )
    
    def get_cost_optimization_report(self) -> Dict[str, Any]:
        """Generate comprehensive cost optimization report."""
        base_stats = self.get_orchestrator_stats()
        budget_stats = self.budget_manager.get_budget_stats()
        cache_stats = self.entity_cache.get_cache_efficiency_report()
        batch_stats = getattr(self.batched_search_service, 'get_batch_statistics', lambda: {})()
        recognition_stats = self.cached_entity_agent.get_recognition_statistics()
        
        # Calculate overall ROI
        total_budget = self._cost_optimization_stats['total_api_budget_allocated']
        total_used = self._cost_optimization_stats['total_api_calls_used']
        total_savings = self._cost_optimization_stats['total_cost_savings']
        
        roi_percentage = (total_savings / max(0.01, total_used * 0.001)) * 100 if total_used > 0 else 0
        
        return {
            'cost_optimization_summary': {
                'events_processed': self._cost_optimization_stats['total_events_processed'],
                'total_api_budget_allocated': total_budget,
                'total_api_calls_used': total_used,
                'budget_utilization_rate': total_used / max(1, total_budget),
                'total_cost_savings_usd': total_savings,
                'roi_percentage': roi_percentage,
                'average_calls_per_event': total_used / max(1, self._cost_optimization_stats['total_events_processed']),
                'optimization_efficiency': self._cost_optimization_stats['budget_efficiency']
            },
            'detailed_stats': {
                'orchestrator': base_stats,
                'budget_management': budget_stats,
                'progressive_caching': cache_stats,
                'batch_operations': batch_stats,
                'entity_recognition': recognition_stats
            },
            'optimization_config': self.optimization_config,
            'recommendations': self._generate_optimization_recommendations()
        }
    
    def _generate_optimization_recommendations(self) -> List[str]:
        """Generate recommendations for further cost optimization."""
        recommendations = []
        
        # Budget utilization analysis
        total_budget = self._cost_optimization_stats['total_api_budget_allocated']
        total_used = self._cost_optimization_stats['total_api_calls_used']
        utilization = total_used / max(1, total_budget)
        
        if utilization > 0.9:
            recommendations.append("Consider increasing cache TTL to reduce API calls")
        elif utilization < 0.5:
            recommendations.append("Budget allocation could be reduced for similar events")
        
        # Cache hit rate analysis
        cache_hit_rate = self._cost_optimization_stats['cache_hit_rate']
        if cache_hit_rate < 0.6:
            recommendations.append("Improve entity recognition patterns to increase cache hits")
        
        # Efficiency analysis
        efficiency = self._cost_optimization_stats['budget_efficiency']
        if efficiency < 1.5:
            recommendations.append("Consider more aggressive batching strategies")
        
        # Batch operation analysis
        batch_ops = self._cost_optimization_stats['batch_operations']
        events = self._cost_optimization_stats['total_events_processed']
        if batch_ops / max(1, events) < 0.8:
            recommendations.append("Increase batch processing for better cost efficiency")
        
        return recommendations or ["Cost optimization is performing well"]
    
    def reset_cost_optimization_stats(self) -> None:
        """Reset cost optimization statistics."""
        self._cost_optimization_stats = {
            'total_events_processed': 0,
            'total_api_budget_allocated': 0,
            'total_api_calls_used': 0,
            'total_cost_savings': 0.0,
            'cache_hit_rate': 0.0,
            'budget_efficiency': 0.0,
            'progressive_upgrades': 0,
            'batch_operations': 0
        }
        
        # Reset component stats
        self.budget_manager.reset_stats()
        self.entity_cache.reset_progressive_stats()
        self.cached_entity_agent.reset_statistics()
        
        # Reset base orchestrator stats
        self.reset_orchestrator_stats()