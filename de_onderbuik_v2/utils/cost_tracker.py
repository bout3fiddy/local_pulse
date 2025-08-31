"""
Comprehensive cost tracking for all API services.
"""

import json
import uuid
from datetime import datetime
from typing import Dict, Any, List, Optional
from dataclasses import dataclass, field
import aiohttp

from utils.logging_config import StructuredLogger


@dataclass
class APICost:
    """Represents a single API cost entry."""
    service: str
    operation: str
    cost_usd: float
    timestamp: datetime = field(default_factory=datetime.utcnow)
    metadata: Dict[str, Any] = field(default_factory=dict)
    request_id: str = field(default_factory=lambda: str(uuid.uuid4()))


class CostTracker:
    """Comprehensive cost tracking for all API services."""
    
    # Real-time pricing fetched from APIs where possible
    PRICING = {
        'tavily': {'search': 0.008},
        'serpapi': {'search': 0.015},
        'google_search': {'search': 0.005},  # Google Custom Search API
        'openrouter': {},  # Dynamically fetched
        'replicate': {},   # Dynamically fetched
        'firestore': {
            'read': 0.06 / 100_000,   # per document
            'write': 0.18 / 100_000,  # per document
            'delete': 0.02 / 100_000  # per document
        },
        'vertex_ai': {
            'embedding_generation': 0.0001,  # per 1k characters
            'vector_search': 0.00002  # per query
        }
    }
    
    def __init__(self, logger: StructuredLogger):
        self.costs: List[APICost] = []
        self.session_start = datetime.utcnow()
        self.logger = logger
        self.request_costs: Dict[str, List[APICost]] = {}  # Group by request_id
        
    async def fetch_openrouter_pricing(self) -> Dict[str, Dict[str, float]]:
        """Fetch current OpenRouter model pricing."""
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get("https://openrouter.ai/api/v1/models") as resp:
                    models = await resp.json()
                    pricing = {}
                    for model in models.get('data', []):
                        model_id = model['id']
                        pricing[model_id] = {
                            'input_tokens_per_million': model.get('pricing', {}).get('prompt', 0) * 1000,
                            'output_tokens_per_million': model.get('pricing', {}).get('completion', 0) * 1000
                        }
                    self.PRICING['openrouter'] = pricing
                    return pricing
        except Exception as e:
            self.logger.log_error("openrouter_pricing_fetch_failed", str(e), {"service": "openrouter"})
            return {}
    
    def track_openrouter_usage(self, model: str, input_tokens: int, output_tokens: int,
                              prompt: str, response: str, request_id: str,
                              metadata: Optional[Dict[str, Any]] = None) -> float:
        """Track OpenRouter usage with full prompt/response logging."""
        # Get pricing
        if model not in self.PRICING['openrouter']:
            model_pricing = {'input_tokens_per_million': 0.10, 'output_tokens_per_million': 0.40}
        else:
            model_pricing = self.PRICING['openrouter'][model]
        
        # Calculate costs
        input_cost = (input_tokens / 1_000_000) * model_pricing['input_tokens_per_million']
        output_cost = (output_tokens / 1_000_000) * model_pricing['output_tokens_per_million']
        total_cost = input_cost + output_cost
        
        # Track cost
        cost_entry = APICost(
            service='openrouter',
            operation='chat_completion',
            cost_usd=total_cost,
            request_id=request_id,
            metadata={
                'model': model,
                'input_tokens': input_tokens,
                'output_tokens': output_tokens,
                'prompt': prompt,
                'response': response,
                **(metadata or {})
            }
        )
        
        self.costs.append(cost_entry)
        self._group_by_request(request_id, cost_entry)
        
        # Log the LLM interaction
        self.logger.log_llm_interaction(
            model=model,
            prompt=prompt,
            response=response,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cost_usd=total_cost
        )
        
        return total_cost
    
    def track_search_api(self, service: str, query: str, results: List[Dict],
                        request_id: str, metadata: Optional[Dict[str, Any]] = None) -> float:
        """Track search API usage (Tavily, SerpAPI, Google)."""
        cost = self.PRICING[service]['search']
        
        cost_entry = APICost(
            service=service,
            operation='search',
            cost_usd=cost,
            request_id=request_id,
            metadata={
                'query': query,
                'result_count': len(results),
                'results': results,
                **(metadata or {})
            }
        )
        
        self.costs.append(cost_entry)
        self._group_by_request(request_id, cost_entry)
        
        # Log the search
        self.logger.log_api_call(
            service=service,
            operation='search',
            request={'query': query},
            response={'results': results},
            duration_ms=0,
            cost_usd=cost
        )
        
        return cost
    
    def track_firestore_operation(self, operation: str, document_count: int,
                                 is_write: bool, collection: str, request_id: str,
                                 metadata: Optional[Dict[str, Any]] = None) -> float:
        """Track Firestore read/write costs."""
        if operation == 'delete':
            cost_per_doc = self.PRICING['firestore']['delete']
        elif is_write:
            cost_per_doc = self.PRICING['firestore']['write']
        else:
            cost_per_doc = self.PRICING['firestore']['read']
        
        total_cost = cost_per_doc * document_count
        
        cost_entry = APICost(
            service='firestore',
            operation=operation,
            cost_usd=total_cost,
            request_id=request_id,
            metadata={
                'collection': collection,
                'document_count': document_count,
                'is_write': is_write,
                **(metadata or {})
            }
        )
        
        self.costs.append(cost_entry)
        self._group_by_request(request_id, cost_entry)
        
        return total_cost
    
    def track_vertex_ai_operation(self, operation: str, request_id: str,
                                 metadata: Optional[Dict[str, Any]] = None) -> float:
        """Track Vertex AI operations (embeddings, vector search)."""
        if operation == 'embedding_generation':
            char_count = metadata.get('character_count', 1000)
            cost = (char_count / 1000) * self.PRICING['vertex_ai']['embedding_generation']
        elif operation == 'vector_search':
            cost = self.PRICING['vertex_ai']['vector_search']
        else:
            cost = 0.0
        
        cost_entry = APICost(
            service='vertex_ai',
            operation=operation,
            cost_usd=cost,
            request_id=request_id,
            metadata=metadata or {}
        )
        
        self.costs.append(cost_entry)
        self._group_by_request(request_id, cost_entry)
        
        return cost
    
    def track_replicate_usage(self, operation: str, run_count: int, request_id: str,
                            metadata: Optional[Dict[str, Any]] = None) -> float:
        """Track Replicate costs."""
        # Default cost for object detection
        cost_per_run = 0.00098  # Grounding DINO cost
        cost = cost_per_run * run_count
        
        cost_entry = APICost(
            service='replicate',
            operation=operation,
            cost_usd=cost,
            request_id=request_id,
            metadata={
                'run_count': run_count,
                'cost_per_run': cost_per_run,
                **(metadata or {})
            }
        )
        
        self.costs.append(cost_entry)
        self._group_by_request(request_id, cost_entry)
        
        return cost
    
    def _group_by_request(self, request_id: str, cost_entry: APICost):
        """Group costs by request ID for per-query tracking."""
        if request_id not in self.request_costs:
            self.request_costs[request_id] = []
        self.request_costs[request_id].append(cost_entry)
    
    def get_request_cost(self, request_id: str) -> Dict[str, Any]:
        """Get total cost for a specific request/query."""
        if request_id not in self.request_costs:
            return {'total_cost_usd': 0.0, 'breakdown': []}
        
        costs = self.request_costs[request_id]
        total = sum(c.cost_usd for c in costs)
        
        breakdown = [
            {
                'service': c.service,
                'operation': c.operation,
                'cost_usd': c.cost_usd,
                'timestamp': c.timestamp.isoformat(),
                'metadata': c.metadata
            }
            for c in costs
        ]
        
        return {
            'request_id': request_id,
            'total_cost_usd': total,
            'breakdown': breakdown,
            'service_summary': self._summarize_by_service(costs)
        }
    
    def _summarize_by_service(self, costs: List[APICost]) -> Dict[str, float]:
        """Summarize costs by service."""
        summary = {}
        for cost in costs:
            if cost.service not in summary:
                summary[cost.service] = 0.0
            summary[cost.service] += cost.cost_usd
        return summary
    
    def log_request_summary(self, request_id: str):
        """Log a cost summary for a request."""
        summary = self.get_request_cost(request_id)
        
        self.logger.logger.info(json.dumps({
            "timestamp": datetime.utcnow().isoformat(),
            "event": "request_cost_summary",
            "request_id": request_id,
            "total_cost_usd": summary.get('total_cost_usd', 0.0),
            "service_breakdown": summary.get('service_summary', {}),
            "operation_count": len(summary.get('breakdown', []))
        }))
    
    def get_total_cost(self) -> float:
        """Get total cost for current session."""
        return sum(cost.cost_usd for cost in self.costs)
    
    def export_request_costs_json(self, request_id: str) -> str:
        """Export request costs as JSON for logging."""
        return json.dumps(self.get_request_cost(request_id), indent=2)


# Global cost tracker instance
cost_tracker: Optional[CostTracker] = None


def initialize_cost_tracker(logger: StructuredLogger) -> CostTracker:
    """Initialize the global cost tracker."""
    global cost_tracker
    cost_tracker = CostTracker(logger)
    return cost_tracker


def get_cost_tracker() -> Optional[CostTracker]:
    """Get the global cost tracker instance."""
    return cost_tracker
