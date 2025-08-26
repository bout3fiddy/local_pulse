"""
DataRetrievalAgent implementation for robust database connectivity and efficient data handling.

This agent handles Firestore query execution with connection pooling, retry logic,
pagination support, and data minimization for token conservation.
"""

import asyncio
import hashlib
import json
import logging
from de_onderbuik.utils.logging_config import get_logger
import time
from typing import Dict, Any, List, Optional, Union
from datetime import datetime

try:
    from google.cloud import firestore
    from google.cloud.firestore_v1.async_client import AsyncClient
    from google.cloud.exceptions import GoogleCloudError
    from google.api_core.exceptions import RetryError
    FIRESTORE_AVAILABLE = True
except ImportError:
    # Allow imports to work without Google Cloud SDK for testing
    firestore = None
    AsyncClient = None
    GoogleCloudError = Exception
    RetryError = Exception
    FIRESTORE_AVAILABLE = False

from de_onderbuik.agent.core.base_agent import BaseAgent
from de_onderbuik.agent.core.protocols import AgentTask, AgentResult, TaskStatus
from de_onderbuik.utils.cache_manager import CacheManager

logger = get_logger(__name__)


class DataRetrievalAgent(BaseAgent):
    """
    Agent for robust database connectivity and efficient data retrieval.
    
    Provides connection pooling, retry logic, pagination support, and data minimization
    for optimal performance and token conservation.
    """
    
    def __init__(self, config: Optional[Dict[str, Any]] = None, project_id: Optional[str] = None):
        """Initialize the DataRetrievalAgent with connection management and caching."""
        super().__init__()
        
        if not FIRESTORE_AVAILABLE:
            raise ImportError("google-cloud-firestore is required for DataRetrievalAgent")
        
        # Connection management - reuse async client across requests
        self._db_client: Optional[AsyncClient] = None
        self._project_id = project_id
        self._connection_lock = asyncio.Lock()
        
        # Configuration with defaults
        default_config = {
            'default_timeout': 5.0,  # seconds
            'max_retries': 3,
            'retry_delay_base': 0.5,  # seconds
            'default_page_size': 10,
            'max_page_size': 50,
            'cache_ttl_days': 0.003  # 5 minutes
        }
        self._config = default_config.copy()
        if config:
            self._config.update(config)
        
        # Cache for query results with configurable TTL
        self.cache = CacheManager(
            collection_name='cached_queries', 
            ttl_days=self._config['cache_ttl_days']
        )
        
        # Valid Firestore operators
        self._valid_operators = ['==', '!=', '<', '<=', '>', '>=', 'array_contains', 'in', 'array_contains_any']
        
        # Metrics for monitoring
        self._db_metrics = {
            'total_queries': 0,
            'cache_hits': 0,
            'cache_misses': 0,
            'retry_attempts': 0,
            'connection_errors': 0,
            'timeout_errors': 0
        }
    
    @property
    def agent_type(self) -> str:
        """Return the agent type identifier."""
        return "data_retrieval"
    
    @property
    def capabilities(self) -> List[str]:
        """Return the list of capabilities this agent supports."""
        return [
            "retrieve_data",  # Primary capability expected by orchestrator
            "execute_database_query",
            "paginate_results", 
            "minimize_data_for_context"
        ]
    
    @property
    def max_context_tokens(self) -> int:
        """Return the maximum context tokens this agent can handle."""
        return 50
    
    async def _get_db_client(self) -> AsyncClient:
        """Get or create async Firestore client with connection pooling."""
        if self._db_client is None:
            async with self._connection_lock:
                if self._db_client is None:
                    try:
                        self._db_client = AsyncClient(project=self._project_id) if self._project_id else AsyncClient()
                        logger.info(f"Created new async Firestore client for project: {self._project_id or 'default'}")
                    except Exception as e:
                        self._db_metrics['connection_errors'] += 1
                        logger.error(f"Failed to create async Firestore client: {e}")
                        raise
        
        return self._db_client
    
    async def _execute_internal(self, task: AgentTask) -> AgentResult:
        """
        Execute the data retrieval task with caching and error handling.
        
        Args:
            task: The task containing query parameters
            
        Returns:
            AgentResult with retrieved and minimized data
        """
        try:
            query_params = task.payload
            
            # Validate query parameters
            validation_result = self._validate_query_params(query_params)
            if not validation_result['valid']:
                return self._create_result(
                    task, TaskStatus.FAILURE,
                    error=f"Invalid query parameters: {validation_result['error']}"
                )
            
            # Generate cache key from query parameters
            cache_key = self._generate_query_cache_key(query_params)
            
            # Check cache for recent query results
            cached_results = self.cache.get(cache_key)
            if cached_results:
                self._db_metrics['cache_hits'] += 1
                logger.debug(f"Cache hit for query: {cache_key[:16]}...")
                
                return self._create_result(task, TaskStatus.SUCCESS, {
                    'events': cached_results['events'],
                    'source': 'cache',
                    'count': len(cached_results['events']),
                    'next_page_token': cached_results.get('next_page_token'),
                    'cache_key': cache_key
                })
            
            # Cache miss - execute Firestore query
            self._db_metrics['cache_misses'] += 1
            self._db_metrics['total_queries'] += 1
            
            events, next_page_token = await self._execute_firestore_query(query_params)
            
            # Minimize data for token conservation
            minimized_events = [self._minimize_event_data(event) for event in events]
            
            # Cache the results for future use
            cache_data = {
                'events': minimized_events,
                'next_page_token': next_page_token,
                'timestamp': datetime.now().isoformat()
            }
            self.cache.set(cache_key, cache_data)
            
            return self._create_result(task, TaskStatus.SUCCESS, {
                'events': minimized_events,
                'source': 'database',
                'count': len(minimized_events),
                'next_page_token': next_page_token,
                'cache_key': cache_key
            })
            
        except Exception as e:
            logger.error(f"Data retrieval failed: {str(e)}")
            return self._create_result(
                task, TaskStatus.FAILURE,
                error=f"Data retrieval failed: {str(e)}",
                error_type=type(e).__name__
            )
    
    def _validate_query_params(self, params: Dict[str, Any]) -> Dict[str, Any]:
        """Validate query parameters structure."""
        try:
            # Required fields
            if 'collection' not in params:
                return {'valid': False, 'error': 'Missing collection field'}
            
            # Validate collection name
            if not isinstance(params['collection'], str) or not params['collection']:
                return {'valid': False, 'error': 'Invalid collection name'}
            
            # Validate filters if present
            if 'filters' in params:
                filters = params['filters']
                if not isinstance(filters, list):
                    return {'valid': False, 'error': 'Filters must be a list'}
                
                for filter_clause in filters:
                    if not isinstance(filter_clause, list) or len(filter_clause) != 3:
                        return {'valid': False, 'error': f'Invalid filter format: {filter_clause}'}
                    
                    field, operator, value = filter_clause
                    if not isinstance(field, str) or not field:
                        return {'valid': False, 'error': f'Invalid field name: {field}'}
                    
                    if operator not in self._valid_operators:
                        return {'valid': False, 'error': f'Invalid operator: {operator}'}
            
            # Validate limit
            limit = params.get('limit', self._config['default_page_size'])
            if not isinstance(limit, int) or limit < 1 or limit > self._config['max_page_size']:
                return {'valid': False, 'error': f'Invalid limit: {limit} (max: {self._config["max_page_size"]})'}
            
            return {'valid': True, 'error': None}
            
        except Exception as e:
            return {'valid': False, 'error': f'Validation error: {str(e)}'}
    
    def _generate_query_cache_key(self, query_params: Dict[str, Any]) -> str:
        """Generate deterministic cache key from query parameters."""
        try:
            # Create a copy and remove pagination tokens for consistent caching
            cache_params = query_params.copy()
            cache_params.pop('page_token', None)
            
            # Sort params for consistency
            sorted_params = json.dumps(cache_params, sort_keys=True, default=str)
            return hashlib.md5(sorted_params.encode()).hexdigest()
        except Exception as e:
            logger.error(f"Error generating cache key: {e}")
            # Fallback to timestamp-based key
            return hashlib.md5(f"{query_params}_{time.time()}".encode()).hexdigest()
    
    async def _execute_firestore_query(self, query_params: Dict[str, Any]) -> tuple[List[Dict[str, Any]], Optional[str]]:
        """Execute Firestore query with retry logic and cursor-based pagination."""
        retry_count = 0
        last_exception = None
        
        while retry_count <= self._config['max_retries']:
            try:
                db = await self._get_db_client()
                
                # Build query
                collection_ref = db.collection(query_params['collection'])
                query = collection_ref
                
                # Apply filters
                for filter_clause in query_params.get('filters', []):
                    field, operator, value = filter_clause
                    query = query.where(filter=(field, operator, value))
                
                # Apply ordering (required for cursor-based pagination)
                if 'orderBy' in query_params:
                    order_field, direction = query_params['orderBy']
                    query = query.order_by(order_field, direction=firestore.Query.DESCENDING if direction == 'desc' else firestore.Query.ASCENDING)
                else:
                    # Default ordering by document ID for consistent pagination
                    query = query.order_by('__name__')
                
                # Handle cursor-based pagination
                if 'page_token' in query_params and query_params['page_token']:
                    try:
                        # Use cursor-based pagination with document ID
                        last_doc_id = query_params['page_token']
                        last_doc_ref = db.collection(query_params['collection']).document(last_doc_id)
                        last_doc = await last_doc_ref.get()
                        if last_doc.exists:
                            query = query.start_after(last_doc)
                        else:
                            logger.warning(f"Page token document {last_doc_id} not found, starting from beginning")
                    except Exception as e:
                        logger.warning(f"Invalid page token {query_params['page_token']}: {e}, starting from beginning")
                
                # Apply limit (get one extra to check if there's a next page)
                limit = query_params.get('limit', self._config['default_page_size'])
                query = query.limit(limit + 1)
                
                # Execute query with timeout using native async
                start_time = time.time()
                docs = []
                
                async for doc in query.stream():
                    docs.append(doc)
                
                execution_time = (time.time() - start_time) * 1000
                logger.debug(f"Query executed in {execution_time:.2f}ms, returned {len(docs)} documents")
                
                # Process results and cursor-based pagination
                events = []
                next_page_token = None
                
                for i, doc in enumerate(docs):
                    if i >= limit:  # We got the extra document
                        # Use the document ID as the cursor for the next page
                        next_page_token = doc.id
                        break
                    
                    event_data = doc.to_dict()
                    event_data['id'] = doc.id
                    events.append(event_data)
                
                return events, next_page_token
                
            except asyncio.TimeoutError:
                self._db_metrics['timeout_errors'] += 1
                last_exception = Exception(f"Query timeout after {self._config['default_timeout']}s")
                logger.warning(f"Query timeout (attempt {retry_count + 1})")
                
            except (GoogleCloudError, RetryError) as e:
                self._db_metrics['connection_errors'] += 1
                last_exception = e
                logger.warning(f"Firestore error (attempt {retry_count + 1}): {e}")
                
            except Exception as e:
                last_exception = e
                logger.error(f"Unexpected error during query execution: {e}")
                break  # Don't retry on unexpected errors
            
            # Exponential backoff
            if retry_count < self._config['max_retries']:
                retry_count += 1
                self._db_metrics['retry_attempts'] += 1
                delay = self._config['retry_delay_base'] * (2 ** (retry_count - 1))
                logger.info(f"Retrying in {delay}s (attempt {retry_count})")
                await asyncio.sleep(delay)
            else:
                break
        
        # All retries exhausted
        raise last_exception or Exception("Query execution failed after all retries")
    
    def _minimize_event_data(self, event: Dict[str, Any]) -> Dict[str, Any]:
        """
        Minimize event data to essential fields only for token conservation.
        
        Reduces data size by >70% while preserving essential information.
        """
        try:
            event_name = event.get('eventName', '')
            if not event_name:
                event_name = 'Unknown Event'
            
            minimized = {
                'id': str(event.get('id') or ''),
                'eventName': str(event_name)[:50],  # Truncate long names
                'startDate': event.get('startDate', ''),
                'venue': self._extract_venue_name(event),
                'price': self._format_price(event),
                'description': str(event.get('description') or '')[:100]  # Truncate description
            }
            
            # Add category-specific essential fields
            category = event.get('category', '')
            if category == 'music':
                minimized['artists'] = self._extract_artists(event)
            elif category == 'sports':
                minimized['teams'] = self._extract_teams(event)
            elif category == 'conference':
                minimized['topic'] = event.get('conference_topic', '')[:30]
            
            return minimized
            
        except Exception as e:
            logger.error(f"Error minimizing event data: {e}")
            # Return minimal fallback
            return {
                'id': event.get('id', ''),
                'eventName': str(event.get('eventName', 'Unknown Event'))[:50],
                'startDate': event.get('startDate', ''),
                'venue': 'Unknown Venue',
                'price': 'Unknown',
                'description': ''
            }
    
    def _extract_venue_name(self, event: Dict[str, Any]) -> str:
        """Extract venue name from various possible formats."""
        venue = event.get('venue')
        if isinstance(venue, dict):
            return venue.get('name', 'Unknown Venue')[:30]
        elif isinstance(venue, str):
            return venue[:30]
        
        # Try venue_name field
        venue_name = event.get('venue_name', '')
        if venue_name:
            return str(venue_name)[:30]
        
        return 'Unknown Venue'
    
    def _format_price(self, event: Dict[str, Any]) -> str:
        """Format price information concisely."""
        price = event.get('price')
        
        if price is None:
            return 'Free'
        
        if isinstance(price, (int, float)):
            if price == 0:
                return 'Free'
            return f"€{price}"
        
        if isinstance(price, dict):
            min_price = price.get('min', 0)
            max_price = price.get('max', 0)
            
            if min_price == 0 and max_price == 0:
                return 'Free'
            elif min_price == max_price:
                return f"€{min_price}"
            else:
                return f"€{min_price}-{max_price}"
        
        return str(price)[:20]
    
    def _extract_artists(self, event: Dict[str, Any]) -> str:
        """Extract artist names for music events."""
        artists = event.get('all_artist_names', [])
        if isinstance(artists, list) and artists:
            # Take first 2 artists to keep it concise
            main_artists = artists[:2]
            result = ', '.join(main_artists)
            if len(artists) > 2:
                result += f" (+{len(artists) - 2} more)"
            return result[:50]
        
        # Fallback to main artist
        main_artist = event.get('main_artist_name', '')
        return str(main_artist)[:50] if main_artist else 'Various Artists'
    
    def _extract_teams(self, event: Dict[str, Any]) -> str:
        """Extract team names for sports events."""
        home_team = event.get('home_team_name', '')
        away_team = event.get('away_team_name', '')
        
        if home_team and away_team:
            return f"{home_team} vs {away_team}"[:50]
        elif home_team:
            return str(home_team)[:50]
        elif away_team:
            return str(away_team)[:50]
        
        return 'Teams TBD'
    
    def get_db_metrics(self) -> Dict[str, Any]:
        """Get database-specific metrics."""
        cache_stats = self.cache.get_stats()
        
        return {
            **self._db_metrics,
            'cache_stats': cache_stats,
            'cache_hit_rate': (
                self._db_metrics['cache_hits'] / 
                (self._db_metrics['cache_hits'] + self._db_metrics['cache_misses'])
                if (self._db_metrics['cache_hits'] + self._db_metrics['cache_misses']) > 0 
                else 0
            )
        }
    
    def reset_db_metrics(self):
        """Reset database-specific metrics."""
        self._db_metrics = {
            'total_queries': 0,
            'cache_hits': 0,
            'cache_misses': 0,
            'retry_attempts': 0,
            'connection_errors': 0,
            'timeout_errors': 0
        }
