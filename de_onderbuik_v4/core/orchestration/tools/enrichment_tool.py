"""
Enrichment Tool - Entity Enrichment for LangGraph Orchestration

Purpose:
    Wraps the enrichment pipeline to provide comprehensive entity
    enrichment with external data sources including Tavily research.

Critical Components:
    - EnrichmentTool: Main tool wrapping EnrichmentOrchestrator
    - Tavily integration for deep research
    - Cost tracking and budget enforcement
    - Parallel enrichment support via async patterns

Navigation Guide:
    1. Start with run() for single entity enrichment
    2. See _select_services() for cost-aware selection
    3. Check _format_enrichment() for state updates
    4. Review budget management in _check_budget()

Design Decisions:
    - Progressive enhancement based on budget
    - Tavily as premium service for high-value enrichment
    - Cache-first approach to minimize costs
    - Budget enforcement for cost control

Dependencies:
    - Used by: ToolExecutor
    - Depends on: EnrichmentOrchestrator, ServiceRegistry
    - External: Tavily, Google KG, Google Places

Example Usage:
    tool = EnrichmentTool(orchestrator, registry, cost_manager)
    result = await tool.run(
        entity_type="venue",
        entity_data={"name": "Concertgebouw"},
        budget_usd=0.01
    )

Performance Notes:
    - Cache hit: <10ms
    - Google KG: 200-500ms
    - Tavily: 2-8 seconds
    - Memory usage: <10MB per enrichment
"""

from typing import Dict, Any, Optional, List
from datetime import datetime

from ...observability.structured_logger import get_logger


class EnrichmentTool:
    """Entity enrichment tool wrapping the enrichment pipeline."""

    name = "enrichment_tool"
    description = "Enrich entities with external data sources including Tavily research"

    # Tool metadata for LangGraph
    metadata = {
        "cost_per_call": 0.001,  # Base cost, actual varies by services used
        "avg_latency_ms": 2000,  # Tavily can take 2-8 seconds
        "requires_auth": True,
        "cacheable": True,
        "cache_ttl_seconds": 86400  # 24 hours
    }

    # Service costs for budget-aware selection
    SERVICE_COSTS = {
        "google_kg": 0.0,      # Free
        "musicbrainz": 0.0,    # Free
        "google_places": 0.017, # Paid
        "tavily": 0.008        # Paid (0.016 for advanced)
    }

    def __init__(self, enrichment_orchestrator=None, service_registry=None, cost_manager=None):
        """
        Initialize enrichment tool.

        @param enrichment_orchestrator: Main enrichment pipeline
        @type enrichment_orchestrator: Optional[EnrichmentOrchestrator]
        @param service_registry: External service management
        @type service_registry: Optional[ServiceRegistry]
        @param cost_manager: Cost tracking and budgets
        @type cost_manager: Optional[CostManager]
        """
        self.orchestrator = enrichment_orchestrator
        self.registry = service_registry
        self.cost_manager = cost_manager
        self.logger = get_logger(f"{__name__}.{self.__class__.__name__}")

    async def run(self, entity_type: str, entity_data: Dict,
                  budget_usd: float = 0.01,
                  use_tavily: bool = None,
                  search_query: Optional[str] = None,
                  **kwargs) -> Dict[str, Any]:
        """
        Execute entity enrichment - LangGraph compatible interface.

        @param entity_type: Type of entity (event/venue/artist)
        @type entity_type: str
        @param entity_data: Entity information to enrich
        @type entity_data: Dict
        @param budget_usd: Maximum budget for enrichment
        @type budget_usd: float
        @param use_tavily: Force Tavily usage (None=auto based on budget)
        @type use_tavily: Optional[bool]
        @param search_query: Optional override for Tavily search query
        @type search_query: Optional[str]
        @return: Enriched entity data for state update
        @rtype: Dict[str, Any]
        """
        start_time = datetime.now()

        try:
            # Check remaining budget
            if not await self._check_budget(budget_usd):
                return self._format_error("Budget exceeded", entity_data)

            # Select services based on budget and preferences
            services = self._select_services(budget_usd, use_tavily, entity_type)

            # Build enrichment request
            request = self._build_enrichment_request(
                entity_type, entity_data, services, budget_usd, search_query
            )

            # Execute enrichment
            result = await self._execute_enrichment(request)

            # Track costs
            await self._track_usage(result, entity_type, services)

            # Format for LangGraph state
            return self._format_enrichment(
                result,
                processing_time_ms=int((datetime.now() - start_time).total_seconds() * 1000)
            )

        except Exception as e:
            self.logger.error(f"Enrichment failed for {entity_type}: {e}", exc_info=True)
            return self._format_error(str(e), entity_data)

    async def _check_budget(self, budget_usd: float) -> bool:
        """Check if budget allows for enrichment."""
        if not self.cost_manager:
            return True  # No budget enforcement if no cost manager
            
        try:
            if hasattr(self.cost_manager, 'check_budget'):
                return await self.cost_manager.check_budget(budget_usd)
            return True
        except Exception as e:
            self.logger.warning(f"Budget check failed: {e}")
            return True  # Allow on error

    def _select_services(self, budget: float, use_tavily: Optional[bool],
                        entity_type: str) -> List[str]:
        """Select services based on budget and requirements."""
        services = []
        remaining_budget = budget

        # Always try free services first
        services.extend(["google_kg", "musicbrainz"])

        # Add Google Places if budget allows (venues/events)
        if remaining_budget >= self.SERVICE_COSTS["google_places"]:
            if entity_type in ["venue", "event"]:
                services.append("google_places")
                remaining_budget -= self.SERVICE_COSTS["google_places"]

        # Add Tavily if requested or if high budget
        if use_tavily is True or (use_tavily is None and remaining_budget >= self.SERVICE_COSTS["tavily"]):
            services.append("tavily")
            self.logger.info(f"Including Tavily for {entity_type} enrichment (budget: ${remaining_budget:.3f})")

        return services

    def _build_enrichment_request(self, entity_type: str, entity_data: Dict,
                                 services: List[str], budget_usd: float,
                                 search_query: Optional[str]) -> Dict:
        """Build enrichment request."""
        return {
            "entity_type": entity_type,
            "entity_name": entity_data.get("name", ""),
            "entity_data": entity_data,
            "services": services,
            "budget_usd": budget_usd,
            "search_query": search_query
        }

    async def _execute_enrichment(self, request: Dict) -> Dict:
        """Execute the enrichment request."""
        if not self.orchestrator:
            self.logger.warning("No enrichment orchestrator configured")
            return {
                "enriched_data": request["entity_data"],
                "sources": [],
                "confidence": 0.0,
                "total_cost": 0.0,
                "from_cache": False
            }

        try:
            if hasattr(self.orchestrator, 'enrich'):
                return await self.orchestrator.enrich(request)
            else:
                self.logger.warning("Orchestrator has no 'enrich' method")
                return {
                    "enriched_data": request["entity_data"],
                    "sources": [],
                    "confidence": 0.0,
                    "total_cost": 0.0,
                    "from_cache": False
                }
        except Exception as e:
            self.logger.error(f"Enrichment execution failed: {e}", exc_info=True)
            return {
                "enriched_data": request["entity_data"],
                "sources": [],
                "confidence": 0.0,
                "total_cost": 0.0,
                "from_cache": False,
                "error": str(e)
            }

    async def _track_usage(self, result: Dict, entity_type: str, services: List[str]) -> None:
        """Track enrichment usage and costs."""
        if not self.cost_manager:
            return

        try:
            if hasattr(self.cost_manager, 'track_usage'):
                await self.cost_manager.track_usage(
                    service="enrichment",
                    cost=result.get("total_cost", 0.0),
                    metadata={
                        "entity_type": entity_type,
                        "services_used": result.get("sources", []),
                        "tavily_used": "tavily" in services
                    }
                )
        except Exception as e:
            self.logger.warning(f"Usage tracking failed: {e}")

    def _format_enrichment(self, result: Dict, processing_time_ms: int = 0) -> Dict[str, Any]:
        """Format enrichment result for LangGraph state."""
        enriched_data = result.get("enriched_data", {})

        # Add Tavily-specific data if present
        sources = result.get("sources", [])
        if "tavily" in sources:
            tavily_data = enriched_data.get("tavily_research", {})
            if tavily_data:
                enriched_data["research_summary"] = tavily_data.get("research_summary", "")
                enriched_data["ticket_links"] = tavily_data.get("ticket_links", [])
                enriched_data["reviews"] = tavily_data.get("reviews", [])
                enriched_data["sources"] = tavily_data.get("sources", [])

        return {
            "success": True,
            "entity_type": result.get("entity_type", "unknown"),
            "enriched_data": enriched_data,
            "metadata": {
                "sources_used": sources,
                "confidence": result.get("confidence", 0.0),
                "cost_usd": result.get("total_cost", 0.0),
                "processing_time_ms": processing_time_ms,
                "cached": result.get("from_cache", False),
                "tavily_used": "tavily" in sources,
                "timestamp": datetime.now().isoformat(),
                "tool": self.name
            }
        }

    def _format_error(self, error: str, entity_data: Dict) -> Dict[str, Any]:
        """Format error response."""
        return {
            "success": False,
            "error": error,
            "entity_data": entity_data,
            "metadata": {
                "timestamp": datetime.now().isoformat(),
                "tool": self.name
            }
        }

    def is_healthy(self) -> bool:
        """Check if the tool is healthy and ready to use."""
        # Basic health check
        return self.orchestrator is not None
