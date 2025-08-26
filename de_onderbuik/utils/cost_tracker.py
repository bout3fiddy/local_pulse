"""
Cost tracking utility for API calls and processing costs.
"""

import logging
from de_onderbuik.utils.logging_config import get_logger
from datetime import datetime
from typing import Dict, Any, List, Optional
from dataclasses import dataclass, field

logger = get_logger(__name__)


@dataclass
class APICost:
    """Represents a single API cost entry."""
    service: str  # 'tavily', 'openrouter', 'replicate'
    operation: str  # 'search', 'chat_completion', 'object_detection'
    cost_usd: float
    timestamp: datetime = field(default_factory=datetime.now)
    metadata: Dict[str, Any] = field(default_factory=dict)


class CostTracker:
    """
    Tracks costs for all API services used in the system.
    
    Pricing (as of current):
    - Tavily: $0.008 per search
    - SerpAPI: $0.015 per search ($75/month for 5000 searches)
    - Gemini 2.5 Flash Lite: $0.10/M input tokens, $0.40/M output tokens  
    - Replicate Grounding DINO: ~$0.00098 per run
    """
    
    # Current pricing constants
    PRICING = {
        'tavily': {
            'search': 0.008  # $0.008 per search
        },
        'serpapi': {
            'search': 0.015  # $75/month for 5000 searches = $0.015 per search
        },
        'openrouter': {
            'google/gemini-2.5-flash-lite': {
                'input_tokens_per_million': 0.10,   # $0.10 per 1M input tokens
                'output_tokens_per_million': 0.40   # $0.40 per 1M output tokens
            },
            'gemini-2.5-flash-lite': {  # Fallback alias
                'input_tokens_per_million': 0.10,
                'output_tokens_per_million': 0.40
            }
        },
        'replicate': {
            'grounding_dino': 0.00098  # ~$0.00098 per run
        }
    }
    
    def __init__(self):
        """Initialize cost tracker."""
        self.costs: List[APICost] = []
        self.session_start = datetime.now()
    
    def track_tavily_search(self, search_count: int = 1, metadata: Optional[Dict[str, Any]] = None) -> float:
        """
        Track Tavily search costs.
        
        Args:
            search_count: Number of searches performed
            metadata: Additional metadata about the search
            
        Returns:
            Cost in USD
        """
        cost = self.PRICING['tavily']['search'] * search_count
        
        self.costs.append(APICost(
            service='tavily',
            operation='search',
            cost_usd=cost,
            metadata={
                'search_count': search_count,
                **(metadata or {})
            }
        ))
        
        logger.info(f"💰 COST TRACKED: Tavily ${cost:.6f} for {search_count} searches - Total session cost now: ${self.get_total_cost():.6f}")
        return cost
    
    def track_serpapi_search(self, search_count: int = 1, metadata: Optional[Dict[str, Any]] = None) -> float:
        """
        Track SerpAPI search costs.
        
        Args:
            search_count: Number of searches performed
            metadata: Additional metadata about the search (entity_name, query, etc.)
            
        Returns:
            Cost in USD
        """
        cost = self.PRICING['serpapi']['search'] * search_count
        
        self.costs.append(APICost(
            service='serpapi',
            operation='search',
            cost_usd=cost,
            metadata={
                'search_count': search_count,
                **(metadata or {})
            }
        ))
        
        logger.debug(f"💰 SerpAPI cost: ${cost:.6f} for {search_count} searches")
        return cost
    
    def track_openrouter_usage(self, model: str, input_tokens: int, output_tokens: int, 
                             metadata: Optional[Dict[str, Any]] = None) -> float:
        """
        Track OpenRouter (Gemini) costs.
        
        Args:
            model: Model name (e.g., 'gemini-2.5-flash-lite')
            input_tokens: Number of input tokens
            output_tokens: Number of output tokens
            metadata: Additional metadata about the request
            
        Returns:
            Cost in USD
        """
        if model not in self.PRICING['openrouter']:
            # Try to find a matching model or use fallback
            if 'gemini' in model.lower() and 'flash' in model.lower():
                model = 'google/gemini-2.5-flash-lite'
            else:
                logger.warning(f"Unknown OpenRouter model: {model}, using default pricing")
                model = 'google/gemini-2.5-flash-lite'
        
        pricing = self.PRICING['openrouter'][model]
        
        input_cost = (input_tokens / 1_000_000) * pricing['input_tokens_per_million']
        output_cost = (output_tokens / 1_000_000) * pricing['output_tokens_per_million']
        total_cost = input_cost + output_cost
        
        self.costs.append(APICost(
            service='openrouter',
            operation='chat_completion',
            cost_usd=total_cost,
            metadata={
                'model': model,
                'input_tokens': input_tokens,
                'output_tokens': output_tokens,
                'input_cost': input_cost,
                'output_cost': output_cost,
                **(metadata or {})
            }
        ))
        
        logger.info(f"💰 COST TRACKED: OpenRouter ${total_cost:.6f} ({input_tokens} in + {output_tokens} out tokens) - Total session cost now: ${self.get_total_cost():.6f}")
        return total_cost
    
    def track_replicate_usage(self, operation: str = 'grounding_dino', run_count: int = 1,
                            metadata: Optional[Dict[str, Any]] = None) -> float:
        """
        Track Replicate costs.
        
        Args:
            operation: Operation type (e.g., 'grounding_dino')
            run_count: Number of runs
            metadata: Additional metadata about the request
            
        Returns:
            Cost in USD
        """
        cost_per_run = self.PRICING['replicate'].get(operation, 0.00098)  # Default fallback
        cost = cost_per_run * run_count
        
        self.costs.append(APICost(
            service='replicate',
            operation=operation,
            cost_usd=cost,
            metadata={
                'run_count': run_count,
                'cost_per_run': cost_per_run,
                **(metadata or {})
            }
        ))
        
        logger.info(f"💰 COST TRACKED: Replicate ${cost:.6f} for {run_count} {operation} runs - Total session cost now: ${self.get_total_cost():.6f}")
        return cost
    
    def get_total_cost(self) -> float:
        """Get total cost for current session."""
        return sum(cost.cost_usd for cost in self.costs)
    
    def get_cost_breakdown(self) -> Dict[str, Any]:
        """Get detailed cost breakdown."""
        breakdown = {
            'total_cost_usd': self.get_total_cost(),
            'session_duration': (datetime.now() - self.session_start).total_seconds(),
            'by_service': {},
            'by_operation': {},
            'timeline': []
        }
        
        # Group by service
        for cost in self.costs:
            if cost.service not in breakdown['by_service']:
                breakdown['by_service'][cost.service] = {
                    'cost_usd': 0.0,
                    'operation_count': 0
                }
            breakdown['by_service'][cost.service]['cost_usd'] += cost.cost_usd
            breakdown['by_service'][cost.service]['operation_count'] += 1
            
            # Group by operation
            op_key = f"{cost.service}_{cost.operation}"
            if op_key not in breakdown['by_operation']:
                breakdown['by_operation'][op_key] = {
                    'cost_usd': 0.0,
                    'count': 0
                }
            breakdown['by_operation'][op_key]['cost_usd'] += cost.cost_usd
            breakdown['by_operation'][op_key]['count'] += 1
            
            # Timeline entry
            breakdown['timeline'].append({
                'timestamp': cost.timestamp.isoformat(),
                'service': cost.service,
                'operation': cost.operation,
                'cost_usd': cost.cost_usd,
                'metadata': cost.metadata
            })
        
        return breakdown
    
    def format_cost_summary(self) -> str:
        """Format a human-readable cost summary."""
        breakdown = self.get_cost_breakdown()
        total_cost = breakdown['total_cost_usd']
        
        if total_cost == 0:
            return "💰 **Total Cost:** $0.00 (no API calls made)"
        
        lines = [
            f"💰 **Total Session Cost:** ${total_cost:.6f}",
            f"⏱️  **Session Duration:** {breakdown['session_duration']:.1f}s",
            ""
        ]
        
        # Service breakdown
        if breakdown['by_service']:
            lines.append("📊 **Cost by Service:**")
            for service, data in breakdown['by_service'].items():
                percentage = (data['cost_usd'] / total_cost) * 100 if total_cost > 0 else 0
                lines.append(f"   • {service.title()}: ${data['cost_usd']:.6f} ({percentage:.1f}%) - {data['operation_count']} calls")
            lines.append("")
        
        # Operation breakdown
        if breakdown['by_operation']:
            lines.append("🔧 **Cost by Operation:**")
            for operation, data in sorted(breakdown['by_operation'].items(), key=lambda x: x[1]['cost_usd'], reverse=True):
                service, op = operation.split('_', 1)
                lines.append(f"   • {service}/{op}: ${data['cost_usd']:.6f} ({data['count']} calls)")
        
        return "\n".join(lines)
    
    def reset(self):
        """Reset cost tracking for a new session."""
        self.costs.clear()
        self.session_start = datetime.now()
    
    def export_costs(self) -> List[Dict[str, Any]]:
        """Export costs as a list of dictionaries."""
        return [
            {
                'service': cost.service,
                'operation': cost.operation,
                'cost_usd': cost.cost_usd,
                'timestamp': cost.timestamp.isoformat(),
                'metadata': cost.metadata
            }
            for cost in self.costs
        ]


# Global cost tracker instance
cost_tracker = CostTracker()