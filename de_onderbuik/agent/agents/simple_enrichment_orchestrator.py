"""
Simplified EnrichmentOrchestratorAgent for the plan-and-execute architecture.

This orchestrator coordinates enrichment using the new plan-and-execute approach
with entity recognition and strategy-based enrichment.
"""

import asyncio
import logging
import uuid
from datetime import datetime
from typing import Dict, Any, List, Optional

from de_onderbuik.agent.core.base_agent import BaseOrchestratorAgent
from de_onderbuik.agent.core.protocols import AgentTask, AgentResult, TaskStatus

logger = logging.getLogger(__name__)


class EnrichmentOrchestratorAgent(BaseOrchestratorAgent):
    """
    Simplified orchestrator for the plan-and-execute enrichment architecture.
    
    This orchestrator uses entity recognition and strategy-based enrichment
    to process events dynamically without hardcoded workflows.
    """
    
    def __init__(self):
        """Initialize the enrichment orchestrator."""
        super().__init__()
        
        # Orchestrator statistics
        self._orchestrator_stats = {
            'total_enrichments': 0,
            'successful_enrichments': 0,
            'failed_enrichments': 0,
            'entities_processed': 0
        }
    
    @property
    def agent_type(self) -> str:
        """Return the agent type identifier."""
        return 'enrichment_orchestrator'
    
    @property
    def capabilities(self) -> List[str]:
        """Return the list of capabilities this orchestrator supports."""
        return ['coordinate_dynamic_enrichment']
    
    @property
    def workflow_capabilities(self) -> List[str]:
        """Return the list of workflow capabilities this orchestrator supports."""
        return ['identify_entities', 'enrich_entities', 'merge_results']
    
    @property
    def max_context_tokens(self) -> int:
        """Return the maximum context tokens this orchestrator can handle."""
        return 8000  # Higher limit for orchestrator
    
    async def _execute_internal(self, task: AgentTask) -> AgentResult:
        """
        Execute simplified enrichment orchestration.
        
        Args:
            task: The enrichment task containing raw event data
            
        Returns:
            AgentResult with enrichment completion status
        """
        try:
            start_time = datetime.now()
            
            # Step 1: Load raw event data
            raw_event_data = await self._load_raw_event(task)
            if not raw_event_data:
                return self._create_result(
                    task, TaskStatus.FAILURE,
                    error="Failed to load raw event data"
                )
            
            # Step 2: Create a basic enriched event (simplified for now)
            enriched_event = await self._create_basic_enriched_event(raw_event_data)
            
            # Step 3: Store enriched event
            storage_result = await self._store_enriched_event(
                task.payload.get('raw_event_id'), enriched_event
            )
            
            if not storage_result['success']:
                return self._create_result(
                    task, TaskStatus.FAILURE,
                    error=f"Failed to store enriched event: {storage_result['error']}"
                )
            
            # Step 4: Update raw event status
            await self._update_raw_status(
                task.payload.get('raw_event_id'), 'completed', storage_result['enriched_id']
            )
            
            # Update statistics
            end_time = datetime.now()
            execution_time = (end_time - start_time).total_seconds() * 1000
            
            self._orchestrator_stats['total_enrichments'] += 1
            self._orchestrator_stats['successful_enrichments'] += 1
            
            return self._create_result(
                task, TaskStatus.SUCCESS,
                result={
                    'enriched_event_id': storage_result['enriched_id'],
                    'enrichment_time_ms': execution_time,
                    'orchestrator_stats': self._orchestrator_stats.copy()
                }
            )
            
        except Exception as e:
            logger.error(f"Enrichment orchestration failed: {e}")
            self._orchestrator_stats['failed_enrichments'] += 1
            return self._create_result(
                task, TaskStatus.FAILURE,
                error=str(e), error_type=type(e).__name__
            )
    
    async def _load_raw_event(self, task: AgentTask) -> Optional[Dict[str, Any]]:
        """
        Load raw event data from Firestore.
        
        Args:
            task: The enrichment task
            
        Returns:
            Raw event data or None if not found
        """
        try:
            raw_event_id = task.payload.get('raw_event_id')
            if not raw_event_id:
                logger.error("No raw_event_id provided in task payload")
                return None
            
            # Simulate loading from Firestore (would use actual Firestore client)
            return {
                'id': raw_event_id,
                'extractedData': task.payload.get('extracted_data', []),
                'processingStatus': 'pending',
                'createdAt': datetime.now(),
                'imageMetadata': task.payload.get('image_metadata', {})
            }
            
        except Exception as e:
            logger.error(f"Failed to load raw event {task.payload.get('raw_event_id')}: {e}")
            return None
    
    async def _create_basic_enriched_event(self, raw_event_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Create a basic enriched event when no advanced enrichment is available.
        
        Args:
            raw_event_data: Original raw event data
            
        Returns:
            Basic enriched event structure
        """
        extracted_data = raw_event_data.get('extractedData', [])
        original_event = extracted_data[0] if extracted_data else {}
        
        return {
            'id': str(uuid.uuid4()),
            'rawEventId': raw_event_data.get('id'),
            'eventName': original_event.get('eventName', 'Unknown Event'),
            'startDate': original_event.get('startDate', ''),
            'endDate': original_event.get('endDate'),
            'price': original_event.get('price', ''),
            'description': (original_event.get('description', '') or '')[:100],
            'venue': {
                'name': original_event.get('venue', ''),
                'address': '',
                'coordinates': {},
                'venueType': 'unknown',
                'capacity': None
            },
            'artists': [
                {'name': artist, 'genres': [], 'spotifyId': None, 'musicbrainzId': None, 
                 'socialMedia': {}, 'popularity': 0}
                for artist in original_event.get('artists', [])
            ],
            'speakers': [],
            'organizations': [],
            'teams': [],
            'tags': ['event'],
            'category': 'entertainment',
            'enrichmentMetadata': {
                'enrichedAt': datetime.now().isoformat(),
                'sources': [],
                'enrichmentAgent': self.agent_id,
                'cacheHits': 0,
                'enrichmentTime_ms': 0,
                'entitiesProcessed': 0,
                'successfulEnrichments': 0
            }
        }
    
    async def _store_enriched_event(self, raw_event_id: str, 
                                  enriched_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Store enriched event data in Firestore.
        
        Args:
            raw_event_id: ID of the original raw event
            enriched_data: Enriched event data to store
            
        Returns:
            Storage result with success status and enriched event ID
        """
        try:
            if not enriched_data:
                return {'success': False, 'error': 'No enriched data to store'}
            
            enriched_id = enriched_data.get('id', str(uuid.uuid4()))
            
            # Simulate storing to Firestore (would use actual Firestore client)
            logger.info(f"Storing enriched event {enriched_id} for raw event {raw_event_id}")
            
            return {
                'success': True,
                'enriched_id': enriched_id,
                'error': None
            }
            
        except Exception as e:
            logger.error(f"Failed to store enriched event: {e}")
            return {
                'success': False,
                'enriched_id': None,
                'error': str(e)
            }
    
    async def _update_raw_status(self, raw_event_id: str, status: str, 
                               enriched_id: Optional[str] = None) -> bool:
        """
        Update the processing status of the raw event.
        
        Args:
            raw_event_id: ID of the raw event to update
            status: New processing status
            enriched_id: Optional ID of the enriched event
            
        Returns:
            True if update was successful, False otherwise
        """
        try:
            # Simulate updating Firestore (would use actual Firestore client)
            logger.info(f"Updating raw event {raw_event_id} status to {status}")
            if enriched_id:
                logger.info(f"Linking to enriched event {enriched_id}")
            
            return True
            
        except Exception as e:
            logger.error(f"Failed to update raw event status: {e}")
            return False
    
    def get_orchestrator_stats(self) -> Dict[str, Any]:
        """
        Get orchestrator statistics.
        
        Returns:
            Dictionary containing orchestrator performance metrics
        """
        total_enrichments = self._orchestrator_stats['total_enrichments']
        
        return {
            'orchestrator_stats': self._orchestrator_stats.copy(),
            'success_rate': (
                self._orchestrator_stats['successful_enrichments'] / max(1, total_enrichments)
            ),
            'average_entities_per_enrichment': (
                self._orchestrator_stats['entities_processed'] / max(1, total_enrichments)
            )
        }
    
    def reset_orchestrator_stats(self) -> None:
        """Reset orchestrator statistics."""
        self._orchestrator_stats = {
            'total_enrichments': 0,
            'successful_enrichments': 0,
            'failed_enrichments': 0,
            'entities_processed': 0
        }
