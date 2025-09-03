"""
Firestore-Only Search Engine - Structured Queries with Graceful Degradation

Purpose:
    Implement structured search using Firestore with comprehensive error
    handling and graceful degradation for resilient operation.

Critical Components:
    - FirestoreSearchEngine: Main search implementation
    - Query building logic for various filter types
    - Document to SearchResult conversion
    - Relevance scoring for result ranking

Navigation Guide:
    1. search(): Main entry point with timeout handling
    2. _build_firestore_query(): Filter application logic
    3. _execute_query(): Async execution wrapper
    4. _doc_to_search_result(): Result conversion
    5. _calculate_relevance_score(): Scoring logic

Design Decisions:
    - Lazy client initialization to avoid startup failures
    - Timeouts enforced at multiple levels
    - Individual document conversion errors don't fail entire search
    - Always filter out past events automatically
    - Relevance scoring based on recency and completeness

Dependencies:
    - Used by: Critical path API
    - Depends on: Google Cloud Firestore, core.contracts.search

Example Usage:
    from datetime import datetime
    engine = FirestoreSearchEngine("my-project")
    today = datetime.now().strftime('%Y-%m-%d')
    query = SearchQuery(filters={'city': 'Utrecht', 'date': today})
    response = await engine.search(query)
    # response.status indicates success/partial/failure
"""

import asyncio
import logging
from typing import List, Dict, Any, Optional
from datetime import datetime, timedelta

from google.cloud import firestore
from google.cloud.exceptions import GoogleCloudError

from core.contracts.search import (
    SearchEngine, SearchQuery, SearchResult, SearchResponse, SearchStatus
)
from core.models.events import EventModel

# Structured logging with context
logger = logging.getLogger(__name__)


class FirestoreSearchEngine(SearchEngine):
    """
    Firestore-only search with graceful degradation.
    Handles structured queries like date, location, price filters.

    Resilience features:
    - Timeout enforcement
    - Graceful degradation on errors
    - Individual document error isolation
    - Automatic past event filtering
    """

    def __init__(self, project_id: str, timeout: float = 3.0):
        """
        Initialize Firestore search engine.

        Args:
            project_id: GCP project ID
            timeout: Default timeout in seconds
        """
        self.project_id = project_id
        self.timeout = timeout
        self.client = None  # Lazy initialization for resilience

        logger.info(f"Initialized FirestoreSearchEngine for project: {project_id}")

    async def search(self, query: SearchQuery) -> SearchResponse:
        """
        Execute structured search with graceful degradation.
        NEVER raises exceptions - always returns a response.

        Degradation strategy:
        1. Try search with timeout
        2. On timeout, return empty results with TIMEOUT status
        3. On error, return empty results with TOTAL_FAILURE status
        4. Individual doc errors don't fail entire search
        """

        start_time = asyncio.get_event_loop().time()
        correlation_id = query.correlation_id

        logger.info(
            f"Starting Firestore search",
            extra={"correlation_id": correlation_id, "filters": query.filters}
        )

        try:
            # Ensure client is initialized
            if not self.client:
                self.client = firestore.Client(project=self.project_id)
                logger.debug("Firestore client initialized")

            # Build Firestore query
            firestore_query = self._build_firestore_query(query.filters or {})

            # Execute with timeout
            docs = await asyncio.wait_for(
                self._execute_query(firestore_query, query.top_k),
                timeout=query.timeout_seconds
            )

            logger.debug(
                f"Retrieved {len(docs)} documents",
                extra={"correlation_id": correlation_id}
            )

            # Convert to SearchResults
            results = []
            conversion_errors = 0

            for doc in docs:
                try:
                    result = self._doc_to_search_result(doc)
                    if result:
                        results.append(result)
                except Exception as e:
                    conversion_errors += 1
                    logger.warning(
                        f"Document conversion error for {doc.id}: {e}",
                        extra={"correlation_id": correlation_id}
                    )
                    continue

            latency_ms = (asyncio.get_event_loop().time() - start_time) * 1000

            # Log metrics
            logger.info(
                f"Search completed successfully",
                extra={
                    "correlation_id": correlation_id,
                    "results_count": len(results),
                    "conversion_errors": conversion_errors,
                    "latency_ms": latency_ms
                }
            )

            return SearchResponse(
                results=results,
                status=SearchStatus.SUCCESS,
                sources_used=["firestore"],
                sources_failed=[],
                total_latency_ms=latency_ms,
                correlation_id=correlation_id
            )

        except asyncio.TimeoutError:
            latency_ms = (asyncio.get_event_loop().time() - start_time) * 1000
            logger.warning(
                f"Search timeout after {query.timeout_seconds}s",
                extra={"correlation_id": correlation_id}
            )

            return SearchResponse(
                results=[],
                status=SearchStatus.TIMEOUT,
                sources_used=[],
                sources_failed=["firestore"],
                total_latency_ms=latency_ms,
                correlation_id=correlation_id
            )

        except GoogleCloudError as e:
            latency_ms = (asyncio.get_event_loop().time() - start_time) * 1000
            logger.error(
                f"Firestore error: {e}",
                extra={"correlation_id": correlation_id}
            )

            return SearchResponse(
                results=[],
                status=SearchStatus.TOTAL_FAILURE,
                sources_used=[],
                sources_failed=["firestore"],
                total_latency_ms=latency_ms,
                correlation_id=correlation_id
            )

        except Exception as e:
            latency_ms = (asyncio.get_event_loop().time() - start_time) * 1000
            logger.error(
                f"Unexpected search error: {e}",
                extra={"correlation_id": correlation_id},
                exc_info=True
            )

            return SearchResponse(
                results=[],
                status=SearchStatus.TOTAL_FAILURE,
                sources_used=[],
                sources_failed=["firestore"],
                total_latency_ms=latency_ms,
                correlation_id=correlation_id
            )

    def _build_firestore_query(self, filters: Dict[str, Any]):
        """
        Build Firestore query from filters.

        Filter types:
        - date: Exact date match
        - city: Exact city match (case-sensitive)
        - max_price: Price less than or equal
        - price: Exact price (for free events)
        - venue: Exact venue name match

        Always filters out past events automatically.
        """

        query = self.client.collection('events')

        # Apply filters
        if 'date' in filters:
            query = query.where('date', '==', filters['date'])

        if 'city' in filters:
            query = query.where('venue.city', '==', filters['city'])

        if 'max_price' in filters:
            query = query.where('price.amount', '<=', filters['max_price'])

        if 'price' in filters and filters['price'] == 0:
            # Free events
            query = query.where('price.amount', '==', 0)

        if 'venue' in filters:
            query = query.where('venue.name', '==', filters['venue'])

        # Always filter out past events
        today = datetime.now().strftime('%Y-%m-%d')
        query = query.where('date', '>=', today)

        # Order by date for relevance
        query = query.order_by('date')

        return query

    async def _execute_query(self, query, limit: int) -> List:
        """
        Execute Firestore query asynchronously.

        Note: Firestore Python client is synchronous, so we use
        run_in_executor to avoid blocking the event loop.
        """

        loop = asyncio.get_event_loop()

        def _sync_query():
            return list(query.limit(limit).stream())

        return await loop.run_in_executor(None, _sync_query)

    def _doc_to_search_result(self, doc) -> Optional[SearchResult]:
        """
        Convert Firestore document to SearchResult.

        Returns None for invalid documents to allow graceful degradation.
        """

        try:
            data = doc.to_dict()

            # Validate required fields
            if not data.get('event_name'):
                logger.debug(f"Skipping document {doc.id}: missing event_name")
                return None

            # Calculate relevance score
            score = self._calculate_relevance_score(data)

            return SearchResult(
                id=doc.id,
                content=data.get('description', ''),
                score=score,
                metadata=data,
                source="firestore"
            )

        except Exception as e:
            logger.warning(f"Error converting document {doc.id}: {e}")
            return None

    def _calculate_relevance_score(self, event_data: Dict[str, Any]) -> float:
        """
        Calculate relevance score for Firestore results.

        Scoring factors:
        - Base score: 0.5
        - Recency boost: +0.3 for this weekend, +0.2 for this week, +0.1 for this month
        - Popular venue boost: +0.1
        - Complete information boost: +0.05 each for description and artists
        - Maximum score: 1.0
        """

        score = 0.5  # Base score

        # Boost recent events
        try:
            event_date = datetime.strptime(event_data.get('date', ''), '%Y-%m-%d')
            days_from_now = (event_date - datetime.now()).days

            if days_from_now <= 3:  # This weekend
                score += 0.3
            elif days_from_now <= 7:  # This week
                score += 0.2
            elif days_from_now <= 30:  # This month
                score += 0.1
        except:
            pass  # Ignore date parsing errors

        # Boost popular venues
        popular_venues = ['Paradiso', 'Melkweg', 'Concertgebouw', 'Ziggo Dome']
        venue_name = event_data.get('venue', {}).get('name', '')
        if venue_name in popular_venues:
            score += 0.1

        # Boost events with complete information
        if event_data.get('description'):
            score += 0.05
        if event_data.get('artists'):
            score += 0.05

        return min(score, 1.0)  # Cap at 1.0

    async def health_check(self) -> Dict[str, str]:
        """
        Check Firestore health with timeout.

        Returns:
            {"firestore": "healthy"} or {"firestore": "unhealthy"}
        """

        try:
            if not self.client:
                self.client = firestore.Client(project=self.project_id)

            # Try a simple query with timeout
            test_query = self.client.collection('events').limit(1)

            # Use asyncio timeout for health check
            await asyncio.wait_for(
                asyncio.get_event_loop().run_in_executor(
                    None,
                    lambda: list(test_query.stream())
                ),
                timeout=2.0
            )

            logger.debug("Firestore health check passed")
            return {"firestore": "healthy"}

        except Exception as e:
            logger.error(f"Firestore health check failed: {e}")
            return {"firestore": "unhealthy"}
