"""
Batch query executor for efficient API usage.

This module handles execution of search queries with rate limiting and error handling.
"""

import asyncio
import logging
from de_onderbuik.utils.logging_config import get_logger
from typing import Dict, Any, List
from de_onderbuik.search.core.budget_manager import EntityBudgetTracker

logger = get_logger(__name__)


class BatchQueryExecutor:
    """Executes search queries with rate limiting and budget constraints."""
    
    def __init__(self, search_service):
        """Initialize with a reference to the search service."""
        self.search_service = search_service
    
    def filter_queries_by_budget(self, queries: List[Dict[str, Any]], entities: List[Dict], 
                                budget_tracker: EntityBudgetTracker) -> List[Dict[str, Any]]:
        """Filter queries based on available budget."""
        filtered_queries = []
        
        for query in queries:
            # Estimate cost for this query
            if 'batch_entities' in query:
                # Batch query - check if all entities have budget
                batch_entities = query['batch_entities']
                if all(budget_tracker.can_spend(name, 1) for name in batch_entities):
                    filtered_queries.append(query)
            elif 'target_entity' in query:
                # Individual query - check specific entity budget
                entity_name = query['target_entity']
                if budget_tracker.can_spend(entity_name, 1):
                    filtered_queries.append(query)
            else:
                # Generic query - add if any entity has budget
                entity_names = [e['entity_name'] for e in entities]
                if any(budget_tracker.can_spend(name, 1) for name in entity_names):
                    filtered_queries.append(query)
        
        logger.debug(f"📊 Budget filtering: {len(queries)} -> {len(filtered_queries)} queries")
        return filtered_queries
    
    async def execute_batch_queries(self, queries: List[Dict[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
        """Execute batch queries with rate limiting."""
        if not queries:
            return {}
        
        search_results = {}
        
        # Group queries by priority for execution order
        high_priority = [q for q in queries if q.get('priority') == 'high']
        medium_priority = [q for q in queries if q.get('priority') == 'medium']
        low_priority = [q for q in queries if q.get('priority') == 'low']
        
        # Execute in priority order
        for query_group in [high_priority, medium_priority, low_priority]:
            if query_group:
                group_results = await self._execute_query_group(query_group)
                search_results.update(group_results)
        
        return search_results
    
    async def _execute_query_group(self, query_group: List[Dict[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
        """Execute a group of queries with rate limiting."""
        results = {}
        
        # Execute queries with controlled concurrency
        batch_tasks = []
        for query_info in query_group:
            task = self._execute_single_search(query_info)
            batch_tasks.append(task)
            await asyncio.sleep(0.3)  # Rate limiting
        
        # Gather results
        batch_results = await asyncio.gather(*batch_tasks, return_exceptions=True)
        
        for query_info, result in zip(query_group, batch_results):
            if isinstance(result, Exception):
                logger.warning(f"Query failed: {query_info['goal']} - [query_execution_error]")
                results[query_info['goal']] = []
            else:
                results[query_info['goal']] = result or []
        
        return results
    
    async def _execute_single_search(self, query_info: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Execute a single search query."""
        try:
            query_text = query_info.get('query', '')
            if not query_text:
                return []
            
            # Use the enhanced search service to execute the query
            results = await self.search_service.search(query_text)
            return results if isinstance(results, list) else []
            
        except Exception as e:
            logger.warning(f"Search execution failed: [search_error]")
            return []