# core/observability/health_contract.py

"""
File: Health Check Contract
Purpose: Define health check interface for all components
Critical Components: HealthStatus enum, HealthCheckResult, HealthChecker protocol
Navigation: Status definitions, then result schema, then checker interface
Design Decisions:
  - Test functionality not just connectivity
  - Support degraded states
  - Include response times
Dependencies: None (pure interface)
"""

from typing import Protocol, Dict, Any, Optional
from dataclasses import dataclass
from enum import Enum

class HealthStatus(Enum):
    """Health status levels."""
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    UNHEALTHY = "unhealthy"

@dataclass
class HealthCheckResult:
    """Result of a health check."""
    component: str
    status: HealthStatus
    response_time_ms: float
    message: str
    details: Optional[Dict[str, Any]] = None

class HealthCheckerInterface(Protocol):
    """CONTRACT: Health checker interface."""
    
    async def check_redis(self) -> HealthCheckResult: ...
    async def check_firestore(self) -> HealthCheckResult: ...
    async def check_pinecone(self) -> HealthCheckResult: ...
    async def check_translation_service(self) -> HealthCheckResult: ...
    async def check_llm_services(self) -> HealthCheckResult: ...
    async def check_enrichment_services(self) -> HealthCheckResult: ...
    async def check_all(self) -> Dict[str, HealthCheckResult]: ...
