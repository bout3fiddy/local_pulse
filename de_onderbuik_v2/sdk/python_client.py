"""
Python SDK for De Onderbuik v2 API.
Provides easy-to-use client for all API functionality.
"""

import asyncio
import aiohttp
import json
import base64
from typing import Optional, Dict, Any, List, Union
from pathlib import Path
from dataclasses import dataclass
from datetime import datetime

from utils.enhanced_logging import get_logger


@dataclass
class APIConfig:
    """API client configuration."""
    base_url: str = "http://localhost:8000"
    api_key: Optional[str] = None
    timeout: int = 30
    max_retries: int = 3
    retry_delay: float = 1.0


class DeOnderbuikAPIError(Exception):
    """Custom exception for API errors."""
    
    def __init__(self, message: str, status_code: Optional[int] = None, 
                 response_data: Optional[Dict] = None):
        super().__init__(message)
        self.status_code = status_code
        self.response_data = response_data


class DeOnderbuikClient:
    """Python SDK for De Onderbuik v2 API."""
    
    def __init__(self, config: Optional[APIConfig] = None):
        """Initialize the API client.
        
        Args:
            config: API configuration. If None, uses defaults.
        """
        self.config = config or APIConfig()
        self.session: Optional[aiohttp.ClientSession] = None
        self.logger = get_logger("de_onderbuik_client")
        
        # Request tracking
        self.total_requests = 0
        self.total_cost = 0.0
        self.request_history: List[Dict[str, Any]] = []
    
    async def __aenter__(self):
        """Async context manager entry."""
        await self._ensure_session()
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit."""
        await self.close()
    
    async def _ensure_session(self):
        """Ensure aiohttp session is created."""
        if self.session is None:
            headers = {}
            if self.config.api_key:
                headers["Authorization"] = f"Bearer {self.config.api_key}"
            
            timeout = aiohttp.ClientTimeout(total=self.config.timeout)
            self.session = aiohttp.ClientSession(
                headers=headers,
                timeout=timeout
            )
    
    async def close(self):
        """Close the client session."""
        if self.session:
            await self.session.close()
            self.session = None
    
    async def process_image(
        self,
        image_path: Optional[str] = None,
        image_url: Optional[str] = None,
        image_bytes: Optional[bytes] = None,
        enrichment_level: str = "standard",
        return_format: str = "full",
        skip_duplicates: bool = True
    ) -> Dict[str, Any]:
        """Process an image and extract event information.
        
        Args:
            image_path: Path to local image file
            image_url: URL of image to process
            image_bytes: Raw image bytes
            enrichment_level: Level of enrichment (basic, standard, comprehensive)
            return_format: Response format (full, summary, minimal)
            skip_duplicates: Skip processing if duplicate detected
            
        Returns:
            Processed event data with costs and metadata
            
        Raises:
            DeOnderbuikAPIError: If processing fails
        """
        await self._ensure_session()
        
        request_start = datetime.utcnow()
        
        try:
            if image_path:
                # Upload file
                image_path_obj = Path(image_path)
                if not image_path_obj.exists():
                    raise DeOnderbuikAPIError(f"Image file not found: {image_path}")
                
                with open(image_path_obj, "rb") as f:
                    image_data = f.read()
                
                # Create form data
                data = aiohttp.FormData()
                data.add_field("file", image_data, filename=image_path_obj.name)
                data.add_field("enrichment_level", enrichment_level)
                data.add_field("return_format", return_format)
                data.add_field("skip_duplicates", str(skip_duplicates).lower())
                
                response = await self._make_request(
                    "POST", 
                    "/api/v2/process",
                    data=data
                )
                
            elif image_url:
                # Process from URL
                payload = {
                    "image_url": image_url,
                    "enrichment_level": enrichment_level,
                    "return_format": return_format,
                    "skip_duplicates": skip_duplicates
                }
                
                response = await self._make_request(
                    "POST",
                    "/api/v2/process", 
                    json=payload
                )
                
            elif image_bytes:
                # Process from bytes
                image_b64 = base64.b64encode(image_bytes).decode('utf-8')
                payload = {
                    "image_base64": image_b64,
                    "enrichment_level": enrichment_level,
                    "return_format": return_format,
                    "skip_duplicates": skip_duplicates
                }
                
                response = await self._make_request(
                    "POST",
                    "/api/v2/process",
                    json=payload
                )
                
            else:
                raise DeOnderbuikAPIError("No image provided. Use image_path, image_url, or image_bytes")
            
            # Track request
            processing_time = (datetime.utcnow() - request_start).total_seconds() * 1000
            self._track_request("process_image", processing_time, response)
            
            return response
            
        except aiohttp.ClientError as e:
            raise DeOnderbuikAPIError(f"Network error: {str(e)}")
        except Exception as e:
            raise DeOnderbuikAPIError(f"Processing error: {str(e)}")
    
    async def query_events(
        self,
        query: str,
        limit: int = 10,
        include_metadata: bool = False,
        intent_hint: Optional[str] = None
    ) -> Dict[str, Any]:
        """Query events using natural language.
        
        Args:
            query: Natural language query
            limit: Maximum number of results (1-100)
            include_metadata: Include enrichment metadata
            intent_hint: Optional intent hint (structured, semantic, entity_lookup, hybrid)
            
        Returns:
            Query results with metadata and costs
            
        Raises:
            DeOnderbuikAPIError: If query fails
        """
        await self._ensure_session()
        
        request_start = datetime.utcnow()
        
        try:
            payload = {
                "query": query,
                "limit": max(1, min(limit, 100)),  # Clamp to valid range
                "include_metadata": include_metadata,
                "intent_hint": intent_hint
            }
            
            response = await self._make_request(
                "POST",
                "/api/v2/query",
                json=payload
            )
            
            # Track request
            processing_time = (datetime.utcnow() - request_start).total_seconds() * 1000
            self._track_request("query_events", processing_time, response)
            
            return response
            
        except aiohttp.ClientError as e:
            raise DeOnderbuikAPIError(f"Network error: {str(e)}")
        except Exception as e:
            raise DeOnderbuikAPIError(f"Query error: {str(e)}")
    
    async def get_event(
        self,
        event_id: str,
        include_enrichment: bool = True
    ) -> Dict[str, Any]:
        """Get specific event by ID.
        
        Args:
            event_id: Event identifier
            include_enrichment: Include enrichment metadata
            
        Returns:
            Event data with metadata
            
        Raises:
            DeOnderbuikAPIError: If event not found or retrieval fails
        """
        await self._ensure_session()
        
        request_start = datetime.utcnow()
        
        try:
            params = {"include_enrichment": str(include_enrichment).lower()}
            
            response = await self._make_request(
                "GET",
                f"/api/v2/event/{event_id}",
                params=params
            )
            
            # Track request
            processing_time = (datetime.utcnow() - request_start).total_seconds() * 1000
            self._track_request("get_event", processing_time, response)
            
            return response
            
        except aiohttp.ClientError as e:
            raise DeOnderbuikAPIError(f"Network error: {str(e)}")
        except Exception as e:
            raise DeOnderbuikAPIError(f"Retrieval error: {str(e)}")
    
    async def get_health(self) -> Dict[str, Any]:
        """Get API health status.
        
        Returns:
            Health check data including service status and monitoring info
        """
        await self._ensure_session()
        
        try:
            response = await self._make_request("GET", "/api/v2/health")
            return response
            
        except Exception as e:
            raise DeOnderbuikAPIError(f"Health check failed: {str(e)}")
    
    async def get_cost_analytics(self, hours: int = 24) -> Dict[str, Any]:
        """Get cost analytics and optimization recommendations.
        
        Args:
            hours: Number of hours to analyze
            
        Returns:
            Cost analytics with optimization recommendations
        """
        await self._ensure_session()
        
        try:
            params = {"hours": hours}
            response = await self._make_request(
                "GET",
                "/api/v2/cost-analytics",
                params=params
            )
            return response
            
        except Exception as e:
            raise DeOnderbuikAPIError(f"Cost analytics failed: {str(e)}")
    
    async def get_metrics(self) -> str:
        """Get Prometheus metrics.
        
        Returns:
            Prometheus metrics in text format
        """
        await self._ensure_session()
        
        try:
            async with self.session.get(f"{self.config.base_url}/api/v2/metrics") as response:
                if response.status == 200:
                    return await response.text()
                else:
                    raise DeOnderbuikAPIError(f"Metrics unavailable: HTTP {response.status}")
                    
        except Exception as e:
            raise DeOnderbuikAPIError(f"Metrics retrieval failed: {str(e)}")
    
    async def _make_request(
        self,
        method: str,
        endpoint: str,
        json: Optional[Dict] = None,
        data: Optional[aiohttp.FormData] = None,
        params: Optional[Dict] = None
    ) -> Dict[str, Any]:
        """Make HTTP request with error handling and retries."""
        url = f"{self.config.base_url}{endpoint}"
        
        for attempt in range(self.config.max_retries):
            try:
                async with self.session.request(
                    method,
                    url,
                    json=json,
                    data=data,
                    params=params
                ) as response:
                    
                    response_data = await response.json()
                    
                    if response.status == 200:
                        # Log successful request
                        self.logger.log_api_call(
                            service="de_onderbuik_api",
                            operation=f"{method} {endpoint}",
                            request={
                                "method": method,
                                "endpoint": endpoint,
                                "params": params,
                                "has_json": json is not None,
                                "has_data": data is not None
                            },
                            response={
                                "status": response.status,
                                "success": response_data.get('success'),
                                "request_id": response_data.get('request_id')
                            },
                            duration_ms=0,  # Would calculate actual duration
                            cost_usd=response_data.get('cost_breakdown', {}).get('total', 0.0)
                        )
                        
                        return response_data
                    
                    elif response.status == 404:
                        raise DeOnderbuikAPIError(
                            f"Endpoint not found: {endpoint}",
                            status_code=404,
                            response_data=response_data
                        )
                    
                    elif response.status == 422:
                        raise DeOnderbuikAPIError(
                            f"Invalid request data: {response_data.get('error', 'Validation error')}",
                            status_code=422,
                            response_data=response_data
                        )
                    
                    else:
                        # Server error - might retry
                        if attempt < self.config.max_retries - 1:
                            await asyncio.sleep(self.config.retry_delay * (attempt + 1))
                            continue
                        
                        raise DeOnderbuikAPIError(
                            f"API error: {response_data.get('error', 'Unknown error')}",
                            status_code=response.status,
                            response_data=response_data
                        )
                        
            except aiohttp.ClientError as e:
                if attempt < self.config.max_retries - 1:
                    await asyncio.sleep(self.config.retry_delay * (attempt + 1))
                    continue
                raise DeOnderbuikAPIError(f"Network error after {self.config.max_retries} attempts: {str(e)}")
        
        raise DeOnderbuikAPIError("Max retries exceeded")
    
    def _track_request(self, operation: str, duration_ms: float, response: Dict[str, Any]):
        """Track request for client-side analytics."""
        self.total_requests += 1
        
        # Extract cost information
        cost_breakdown = response.get('cost_breakdown', {})
        request_cost = sum(cost_breakdown.values()) if isinstance(cost_breakdown, dict) else 0.0
        self.total_cost += request_cost
        
        # Store request history (limited)
        self.request_history.append({
            "operation": operation,
            "timestamp": datetime.utcnow().isoformat(),
            "duration_ms": duration_ms,
            "cost_usd": request_cost,
            "success": response.get('success', False),
            "request_id": response.get('request_id')
        })
        
        # Keep only last 100 requests
        if len(self.request_history) > 100:
            self.request_history.pop(0)
    
    def get_client_stats(self) -> Dict[str, Any]:
        """Get client-side usage statistics."""
        if not self.request_history:
            return {
                "total_requests": 0,
                "total_cost_usd": 0.0,
                "average_cost_per_request": 0.0,
                "average_duration_ms": 0.0,
                "success_rate": 0.0
            }
        
        successful_requests = [r for r in self.request_history if r['success']]
        total_duration = sum(r['duration_ms'] for r in self.request_history)
        
        return {
            "total_requests": self.total_requests,
            "total_cost_usd": self.total_cost,
            "average_cost_per_request": self.total_cost / self.total_requests if self.total_requests > 0 else 0,
            "average_duration_ms": total_duration / len(self.request_history) if self.request_history else 0,
            "success_rate": len(successful_requests) / len(self.request_history) if self.request_history else 0,
            "recent_requests": len(self.request_history),
            "operations_breakdown": self._get_operations_breakdown()
        }
    
    def _get_operations_breakdown(self) -> Dict[str, Dict[str, Any]]:
        """Get breakdown of operations from request history."""
        operations = {}
        
        for request in self.request_history:
            op = request['operation']
            if op not in operations:
                operations[op] = {
                    "count": 0,
                    "total_cost": 0.0,
                    "total_duration": 0.0,
                    "success_count": 0
                }
            
            operations[op]["count"] += 1
            operations[op]["total_cost"] += request['cost_usd']
            operations[op]["total_duration"] += request['duration_ms']
            if request['success']:
                operations[op]["success_count"] += 1
        
        # Calculate averages
        for op_data in operations.values():
            if op_data["count"] > 0:
                op_data["avg_cost"] = op_data["total_cost"] / op_data["count"]
                op_data["avg_duration"] = op_data["total_duration"] / op_data["count"]
                op_data["success_rate"] = op_data["success_count"] / op_data["count"]
        
        return operations


# Convenience functions for common use cases
async def process_image_file(
    image_path: str,
    api_url: str = "http://localhost:8000",
    api_key: Optional[str] = None,
    enrichment_level: str = "standard"
) -> Dict[str, Any]:
    """Process a single image file.
    
    Convenience function for quick image processing.
    """
    config = APIConfig(base_url=api_url, api_key=api_key)
    
    async with DeOnderbuikClient(config) as client:
        return await client.process_image(
            image_path=image_path,
            enrichment_level=enrichment_level
        )


async def query_events_simple(
    query: str,
    api_url: str = "http://localhost:8000",
    api_key: Optional[str] = None,
    limit: int = 10
) -> List[Dict[str, Any]]:
    """Simple event query.
    
    Convenience function for quick queries.
    """
    config = APIConfig(base_url=api_url, api_key=api_key)
    
    async with DeOnderbuikClient(config) as client:
        response = await client.query_events(query=query, limit=limit)
        return response.get('data', {}).get('results', [])


async def check_api_health(
    api_url: str = "http://localhost:8000",
    api_key: Optional[str] = None
) -> Dict[str, Any]:
    """Check API health.
    
    Convenience function for health checks.
    """
    config = APIConfig(base_url=api_url, api_key=api_key)
    
    async with DeOnderbuikClient(config) as client:
        response = await client.get_health()
        return response.get('data', {})


# Batch processing utilities
class BatchProcessor:
    """Batch process multiple images efficiently."""
    
    def __init__(self, client: DeOnderbuikClient, max_concurrent: int = 5):
        self.client = client
        self.max_concurrent = max_concurrent
        self.semaphore = asyncio.Semaphore(max_concurrent)
    
    async def process_images_batch(
        self,
        image_paths: List[str],
        enrichment_level: str = "standard",
        return_format: str = "summary"
    ) -> List[Dict[str, Any]]:
        """Process multiple images concurrently.
        
        Args:
            image_paths: List of image file paths
            enrichment_level: Enrichment level for all images
            return_format: Response format for all images
            
        Returns:
            List of processing results
        """
        async def process_single(image_path: str) -> Dict[str, Any]:
            async with self.semaphore:
                try:
                    result = await self.client.process_image(
                        image_path=image_path,
                        enrichment_level=enrichment_level,
                        return_format=return_format
                    )
                    return {
                        "image_path": image_path,
                        "success": True,
                        "result": result
                    }
                except Exception as e:
                    return {
                        "image_path": image_path,
                        "success": False,
                        "error": str(e)
                    }
        
        # Process all images concurrently
        tasks = [process_single(path) for path in image_paths]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Handle any exceptions in gather
        processed_results = []
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                processed_results.append({
                    "image_path": image_paths[i],
                    "success": False,
                    "error": str(result)
                })
            else:
                processed_results.append(result)
        
        return processed_results
    
    async def query_events_batch(
        self,
        queries: List[str],
        limit: int = 10
    ) -> List[Dict[str, Any]]:
        """Process multiple queries concurrently."""
        async def process_single_query(query: str) -> Dict[str, Any]:
            async with self.semaphore:
                try:
                    result = await self.client.query_events(query=query, limit=limit)
                    return {
                        "query": query,
                        "success": True,
                        "result": result
                    }
                except Exception as e:
                    return {
                        "query": query,
                        "success": False,
                        "error": str(e)
                    }
        
        tasks = [process_single_query(query) for query in queries]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        processed_results = []
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                processed_results.append({
                    "query": queries[i],
                    "success": False,
                    "error": str(result)
                })
            else:
                processed_results.append(result)
        
        return processed_results


# Factory functions
def create_client(
    api_url: str = "http://localhost:8000",
    api_key: Optional[str] = None,
    timeout: int = 30
) -> DeOnderbuikClient:
    """Create API client with configuration."""
    config = APIConfig(
        base_url=api_url,
        api_key=api_key,
        timeout=timeout
    )
    return DeOnderbuikClient(config)


def create_batch_processor(
    api_url: str = "http://localhost:8000",
    api_key: Optional[str] = None,
    max_concurrent: int = 5
) -> BatchProcessor:
    """Create batch processor for multiple operations."""
    client = create_client(api_url, api_key)
    return BatchProcessor(client, max_concurrent)
