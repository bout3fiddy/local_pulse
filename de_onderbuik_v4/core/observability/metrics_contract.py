# core/observability/metrics_contract.py

"""
File: Metrics Collection Contract
Purpose: Define metrics interface for all components
Critical Components: MetricsCollector protocol, metric types
Navigation: Start with metric types, then collector interface
Design Decisions:
  - Prometheus format for standard tooling
  - Separate collection from export
  - Support for business and technical metrics
Dependencies: None (pure interface)
"""

from typing import Protocol, Dict, Optional
from dataclasses import dataclass
from enum import Enum

class MetricType(Enum):
    COUNTER = "counter"
    HISTOGRAM = "histogram"
    GAUGE = "gauge"

@dataclass
class MetricDefinition:
    """Definition of a metric to be collected."""
    name: str
    type: MetricType
    description: str
    labels: list[str]

class MetricsCollectorInterface(Protocol):
    """CONTRACT: Metrics collector interface."""
    
    def record_request(self, method: str, endpoint: str, status_code: int,
                      duration_seconds: float, correlation_id: str = ""): ...
    
    def record_database_query(self, database: str, operation: str,
                             duration_seconds: float, success: bool,
                             correlation_id: str = ""): ...
    
    def record_ai_request(self, service: str, model: str, tokens_used: int,
                         cost_usd: float, success: bool, 
                         correlation_id: str = ""): ...
    
    def record_cache_operation(self, operation: str, hit: bool,
                              correlation_id: str = ""): ...
    
    def record_translation(self, source_lang: str, target_lang: str,
                          duration_ms: float, success: bool,
                          correlation_id: str = ""): ...
    
    def record_enrichment(self, service: str, entity_type: str,
                         cost_usd: float, duration_ms: float,
                         success: bool, correlation_id: str = ""): ...
    
    def record_ingestion(self, source: str, event_count: int,
                        duration_ms: float, success: bool,
                        correlation_id: str = ""): ...
