"""
Evaluation metrics for De Onderbuik v2 system.

Provides comprehensive metrics for accuracy, performance, and cost tracking
across all system components including image processing, entity extraction,
enrichment, and query processing.
"""

import time
import statistics
from datetime import datetime, timedelta
from typing import Dict, List, Any, Optional, Tuple, Union
from dataclasses import dataclass, field
from collections import defaultdict
from enum import Enum
import json
import numpy as np
from pathlib import Path

import sys
from pathlib import Path
sys.path.append(str(Path(__file__).parent.parent))

from utils.logging_config import get_logger, StructuredLogger


class MetricType(Enum):
    """Types of evaluation metrics."""
    ACCURACY = "accuracy"
    PERFORMANCE = "performance"
    COST = "cost"
    QUALITY = "quality"
    RELIABILITY = "reliability"


@dataclass
class MetricResult:
    """Represents a single metric measurement."""
    name: str
    value: float
    unit: str
    timestamp: datetime = field(default_factory=datetime.utcnow)
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "value": self.value,
            "unit": self.unit,
            "timestamp": self.timestamp.isoformat(),
            "metadata": self.metadata
        }


@dataclass
class EvaluationReport:
    """Comprehensive evaluation report."""
    component: str
    test_name: str
    start_time: datetime
    end_time: datetime
    metrics: List[MetricResult] = field(default_factory=list)
    summary: Dict[str, Any] = field(default_factory=dict)
    
    @property
    def duration(self) -> timedelta:
        return self.end_time - self.start_time
    
    def add_metric(self, metric: MetricResult):
        """Add a metric result to the report."""
        self.metrics.append(metric)
    
    def get_metric(self, name: str) -> Optional[MetricResult]:
        """Get a specific metric by name."""
        for metric in self.metrics:
            if metric.name == name:
                return metric
        return None
    
    def get_metrics_by_type(self, metric_type: MetricType) -> List[MetricResult]:
        """Get all metrics of a specific type."""
        return [
            metric for metric in self.metrics
            if metric.metadata.get("type") == metric_type.value
        ]
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "component": self.component,
            "test_name": self.test_name,
            "start_time": self.start_time.isoformat(),
            "end_time": self.end_time.isoformat(),
            "duration_seconds": self.duration.total_seconds(),
            "metrics": [metric.to_dict() for metric in self.metrics],
            "summary": self.summary
        }


class AccuracyMetrics:
    """Accuracy evaluation metrics for various system components."""
    
    @staticmethod
    def entity_extraction_accuracy(
        predicted_entities: List[Dict[str, Any]],
        ground_truth_entities: List[Dict[str, Any]]
    ) -> Dict[str, float]:
        """
        Calculate entity extraction accuracy metrics.
        
        Args:
            predicted_entities: Entities extracted by the system
            ground_truth_entities: Manually verified correct entities
            
        Returns:
            Dictionary with precision, recall, and F1 scores
        """
        if not ground_truth_entities:
            return {"precision": 0.0, "recall": 0.0, "f1": 0.0}
        
        # Convert to sets of (name, type) tuples for comparison
        predicted_set = {
            (entity["name"].lower(), entity["type"])
            for entity in predicted_entities
        }
        
        ground_truth_set = {
            (entity["name"].lower(), entity["type"])
            for entity in ground_truth_entities
        }
        
        # Calculate metrics
        true_positives = len(predicted_set.intersection(ground_truth_set))
        false_positives = len(predicted_set - ground_truth_set)
        false_negatives = len(ground_truth_set - predicted_set)
        
        precision = true_positives / (true_positives + false_positives) if (true_positives + false_positives) > 0 else 0.0
        recall = true_positives / (true_positives + false_negatives) if (true_positives + false_negatives) > 0 else 0.0
        f1 = 2 * (precision * recall) / (precision + recall) if (precision + recall) > 0 else 0.0
        
        return {
            "precision": precision,
            "recall": recall,
            "f1": f1,
            "true_positives": true_positives,
            "false_positives": false_positives,
            "false_negatives": false_negatives
        }
    
    @staticmethod
    def entity_extraction_accuracy_by_type(
        predicted_entities: List[Dict[str, Any]],
        ground_truth_entities: List[Dict[str, Any]]
    ) -> Dict[str, Dict[str, float]]:
        """Calculate entity extraction accuracy by entity type."""
        entity_types = set()
        for entity in predicted_entities + ground_truth_entities:
            entity_types.add(entity["type"])
        
        results = {}
        for entity_type in entity_types:
            predicted_type = [e for e in predicted_entities if e["type"] == entity_type]
            ground_truth_type = [e for e in ground_truth_entities if e["type"] == entity_type]
            
            results[entity_type] = AccuracyMetrics.entity_extraction_accuracy(
                predicted_type, ground_truth_type
            )
        
        return results
    
    @staticmethod
    def event_field_accuracy(
        predicted_event: Dict[str, Any],
        ground_truth_event: Dict[str, Any]
    ) -> Dict[str, float]:
        """
        Calculate accuracy for specific event fields.
        
        Args:
            predicted_event: Event extracted by the system
            ground_truth_event: Manually verified correct event
            
        Returns:
            Accuracy scores for each field
        """
        fields_to_check = [
            "event_name", "venue_name", "venue_city", "price_amount", "event_category"
        ]
        
        accuracy_scores = {}
        
        for field in fields_to_check:
            predicted_value = predicted_event.get(field)
            ground_truth_value = ground_truth_event.get(field)
            
            if predicted_value is None and ground_truth_value is None:
                accuracy_scores[field] = 1.0
            elif predicted_value is None or ground_truth_value is None:
                accuracy_scores[field] = 0.0
            elif isinstance(predicted_value, str) and isinstance(ground_truth_value, str):
                # String similarity for text fields
                accuracy_scores[field] = AccuracyMetrics._string_similarity(
                    predicted_value.lower(), ground_truth_value.lower()
                )
            elif isinstance(predicted_value, (int, float)) and isinstance(ground_truth_value, (int, float)):
                # Numerical accuracy (within 5% tolerance)
                if ground_truth_value == 0:
                    accuracy_scores[field] = 1.0 if predicted_value == 0 else 0.0
                else:
                    relative_error = abs(predicted_value - ground_truth_value) / abs(ground_truth_value)
                    accuracy_scores[field] = max(0.0, 1.0 - relative_error / 0.05)  # 5% tolerance
            else:
                # Exact match for other types
                accuracy_scores[field] = 1.0 if predicted_value == ground_truth_value else 0.0
        
        return accuracy_scores
    
    @staticmethod
    def query_relevance_score(
        query_results: List[Dict[str, Any]],
        relevant_event_ids: List[str],
        k: int = 10
    ) -> Dict[str, float]:
        """
        Calculate query relevance metrics (Precision@K, Recall@K, NDCG@K).
        
        Args:
            query_results: Results returned by the system (ordered by relevance)
            relevant_event_ids: List of actually relevant event IDs
            k: Number of top results to consider
            
        Returns:
            Relevance metrics
        """
        if not relevant_event_ids:
            return {"precision_at_k": 0.0, "recall_at_k": 0.0, "ndcg_at_k": 0.0}
        
        # Get top-k results
        top_k_results = query_results[:k]
        top_k_ids = [result.get("id", result.get("event_id", "")) for result in top_k_results]
        
        # Calculate precision@k
        relevant_in_top_k = len([id for id in top_k_ids if id in relevant_event_ids])
        precision_at_k = relevant_in_top_k / len(top_k_ids) if top_k_ids else 0.0
        
        # Calculate recall@k
        recall_at_k = relevant_in_top_k / len(relevant_event_ids)
        
        # Calculate NDCG@k
        ndcg_at_k = AccuracyMetrics._calculate_ndcg(top_k_ids, relevant_event_ids, k)
        
        return {
            "precision_at_k": precision_at_k,
            "recall_at_k": recall_at_k,
            "ndcg_at_k": ndcg_at_k,
            "relevant_found": relevant_in_top_k,
            "total_relevant": len(relevant_event_ids)
        }
    
    @staticmethod
    def _string_similarity(str1: str, str2: str) -> float:
        """Calculate string similarity using Levenshtein distance."""
        if str1 == str2:
            return 1.0
        
        len1, len2 = len(str1), len(str2)
        if len1 == 0:
            return 0.0 if len2 > 0 else 1.0
        if len2 == 0:
            return 0.0
        
        # Dynamic programming for Levenshtein distance
        dp = [[0] * (len2 + 1) for _ in range(len1 + 1)]
        
        for i in range(len1 + 1):
            dp[i][0] = i
        for j in range(len2 + 1):
            dp[0][j] = j
        
        for i in range(1, len1 + 1):
            for j in range(1, len2 + 1):
                cost = 0 if str1[i-1] == str2[j-1] else 1
                dp[i][j] = min(
                    dp[i-1][j] + 1,      # deletion
                    dp[i][j-1] + 1,      # insertion
                    dp[i-1][j-1] + cost  # substitution
                )
        
        max_len = max(len1, len2)
        return 1.0 - (dp[len1][len2] / max_len)
    
    @staticmethod
    def _calculate_ndcg(predicted_ids: List[str], relevant_ids: List[str], k: int) -> float:
        """Calculate Normalized Discounted Cumulative Gain."""
        if not relevant_ids:
            return 0.0
        
        # Calculate DCG
        dcg = 0.0
        for i, pred_id in enumerate(predicted_ids[:k]):
            if pred_id in relevant_ids:
                dcg += 1.0 / np.log2(i + 2)  # i+2 because log2(1) = 0
        
        # Calculate IDCG (ideal DCG)
        idcg = 0.0
        for i in range(min(len(relevant_ids), k)):
            idcg += 1.0 / np.log2(i + 2)
        
        return dcg / idcg if idcg > 0 else 0.0


class PerformanceMetrics:
    """Performance evaluation metrics."""
    
    @staticmethod
    def latency_metrics(latencies: List[float]) -> Dict[str, float]:
        """
        Calculate latency statistics.
        
        Args:
            latencies: List of latency measurements in milliseconds
            
        Returns:
            Latency statistics
        """
        if not latencies:
            return {"mean": 0.0, "median": 0.0, "p95": 0.0, "p99": 0.0, "std": 0.0}
        
        sorted_latencies = sorted(latencies)
        n = len(sorted_latencies)
        
        return {
            "mean": statistics.mean(latencies),
            "median": statistics.median(latencies),
            "p95": sorted_latencies[int(0.95 * n)] if n > 0 else 0.0,
            "p99": sorted_latencies[int(0.99 * n)] if n > 0 else 0.0,
            "std": statistics.stdev(latencies) if n > 1 else 0.0,
            "min": min(latencies),
            "max": max(latencies),
            "count": n
        }
    
    @staticmethod
    def throughput_metrics(
        request_count: int,
        duration_seconds: float
    ) -> Dict[str, float]:
        """
        Calculate throughput metrics.
        
        Args:
            request_count: Number of requests processed
            duration_seconds: Time duration in seconds
            
        Returns:
            Throughput statistics
        """
        if duration_seconds <= 0:
            return {"requests_per_second": 0.0, "requests_per_minute": 0.0}
        
        rps = request_count / duration_seconds
        rpm = rps * 60
        
        return {
            "requests_per_second": rps,
            "requests_per_minute": rpm,
            "total_requests": request_count,
            "duration_seconds": duration_seconds
        }
    
    @staticmethod
    def resource_utilization_metrics(
        cpu_percentages: List[float],
        memory_mb: List[float],
        disk_io_mb: List[float] = None
    ) -> Dict[str, Any]:
        """
        Calculate resource utilization metrics.
        
        Args:
            cpu_percentages: CPU usage percentages
            memory_mb: Memory usage in MB
            disk_io_mb: Disk I/O in MB (optional)
            
        Returns:
            Resource utilization statistics
        """
        metrics = {
            "cpu": PerformanceMetrics.latency_metrics(cpu_percentages),
            "memory": PerformanceMetrics.latency_metrics(memory_mb)
        }
        
        if disk_io_mb:
            metrics["disk_io"] = PerformanceMetrics.latency_metrics(disk_io_mb)
        
        return metrics
    
    @staticmethod
    def cache_metrics(
        cache_hits: int,
        cache_misses: int,
        cache_size: int,
        max_cache_size: int
    ) -> Dict[str, float]:
        """
        Calculate cache performance metrics.
        
        Args:
            cache_hits: Number of cache hits
            cache_misses: Number of cache misses
            cache_size: Current cache size
            max_cache_size: Maximum cache size
            
        Returns:
            Cache performance statistics
        """
        total_requests = cache_hits + cache_misses
        
        return {
            "hit_rate": cache_hits / total_requests if total_requests > 0 else 0.0,
            "miss_rate": cache_misses / total_requests if total_requests > 0 else 0.0,
            "utilization": cache_size / max_cache_size if max_cache_size > 0 else 0.0,
            "total_requests": total_requests,
            "cache_hits": cache_hits,
            "cache_misses": cache_misses,
            "cache_size": cache_size
        }


class CostMetrics:
    """Cost evaluation metrics."""
    
    @staticmethod
    def api_cost_breakdown(cost_entries: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Calculate API cost breakdown by service.
        
        Args:
            cost_entries: List of cost entries with service, operation, and cost
            
        Returns:
            Cost breakdown statistics
        """
        if not cost_entries:
            return {"total_cost": 0.0, "by_service": {}, "by_operation": {}}
        
        total_cost = sum(entry["cost_usd"] for entry in cost_entries)
        
        # Group by service
        by_service = defaultdict(list)
        for entry in cost_entries:
            by_service[entry["service"]].append(entry["cost_usd"])
        
        service_stats = {
            service: {
                "total": sum(costs),
                "mean": statistics.mean(costs),
                "count": len(costs),
                "percentage": sum(costs) / total_cost * 100 if total_cost > 0 else 0
            }
            for service, costs in by_service.items()
        }
        
        # Group by operation
        by_operation = defaultdict(list)
        for entry in cost_entries:
            operation_key = f"{entry['service']}.{entry['operation']}"
            by_operation[operation_key].append(entry["cost_usd"])
        
        operation_stats = {
            operation: {
                "total": sum(costs),
                "mean": statistics.mean(costs),
                "count": len(costs)
            }
            for operation, costs in by_operation.items()
        }
        
        return {
            "total_cost": total_cost,
            "by_service": service_stats,
            "by_operation": operation_stats,
            "cost_per_request": total_cost / len(cost_entries)
        }
    
    @staticmethod
    def cost_efficiency_metrics(
        cost_usd: float,
        success_count: int,
        total_count: int,
        processing_time_seconds: float
    ) -> Dict[str, float]:
        """
        Calculate cost efficiency metrics.
        
        Args:
            cost_usd: Total cost in USD
            success_count: Number of successful operations
            total_count: Total number of operations
            processing_time_seconds: Total processing time
            
        Returns:
            Cost efficiency statistics
        """
        success_rate = success_count / total_count if total_count > 0 else 0.0
        
        return {
            "cost_per_success": cost_usd / success_count if success_count > 0 else float('inf'),
            "cost_per_request": cost_usd / total_count if total_count > 0 else 0.0,
            "cost_per_second": cost_usd / processing_time_seconds if processing_time_seconds > 0 else 0.0,
            "success_rate": success_rate,
            "efficiency_score": success_rate / (cost_usd * 1000) if cost_usd > 0 else 0.0  # Success per $0.001
        }


class QualityMetrics:
    """Quality evaluation metrics."""
    
    @staticmethod
    def confidence_score_distribution(
        confidence_scores: List[float]
    ) -> Dict[str, Any]:
        """
        Analyze confidence score distribution.
        
        Args:
            confidence_scores: List of confidence scores (0-1)
            
        Returns:
            Confidence distribution statistics
        """
        if not confidence_scores:
            return {"mean": 0.0, "distribution": {}}
        
        # Calculate basic statistics
        stats = {
            "mean": statistics.mean(confidence_scores),
            "median": statistics.median(confidence_scores),
            "std": statistics.stdev(confidence_scores) if len(confidence_scores) > 1 else 0.0,
            "min": min(confidence_scores),
            "max": max(confidence_scores)
        }
        
        # Calculate distribution bins
        bins = {
            "very_low": sum(1 for score in confidence_scores if score < 0.3),
            "low": sum(1 for score in confidence_scores if 0.3 <= score < 0.5),
            "medium": sum(1 for score in confidence_scores if 0.5 <= score < 0.7),
            "high": sum(1 for score in confidence_scores if 0.7 <= score < 0.9),
            "very_high": sum(1 for score in confidence_scores if score >= 0.9)
        }
        
        total = len(confidence_scores)
        distribution = {
            bin_name: {"count": count, "percentage": count / total * 100}
            for bin_name, count in bins.items()
        }
        
        return {
            **stats,
            "distribution": distribution,
            "total_samples": total
        }
    
    @staticmethod
    def data_completeness_metrics(
        data_entries: List[Dict[str, Any]],
        required_fields: List[str]
    ) -> Dict[str, Any]:
        """
        Calculate data completeness metrics.
        
        Args:
            data_entries: List of data entries to analyze
            required_fields: List of required field names
            
        Returns:
            Data completeness statistics
        """
        if not data_entries:
            return {"overall_completeness": 0.0, "field_completeness": {}}
        
        field_completeness = {}
        
        for field in required_fields:
            complete_count = sum(
                1 for entry in data_entries
                if field in entry and entry[field] is not None and entry[field] != ""
            )
            field_completeness[field] = {
                "completeness": complete_count / len(data_entries),
                "complete_count": complete_count,
                "total_count": len(data_entries)
            }
        
        overall_completeness = statistics.mean([
            field_data["completeness"] for field_data in field_completeness.values()
        ])
        
        return {
            "overall_completeness": overall_completeness,
            "field_completeness": field_completeness,
            "total_entries": len(data_entries)
        }


class EvaluationRunner:
    """Main evaluation runner that coordinates all metrics."""
    
    def __init__(self, logger: Optional[StructuredLogger] = None):
        self.logger = logger or get_logger(__name__)
        self.reports: List[EvaluationReport] = []
    
    def create_report(self, component: str, test_name: str) -> EvaluationReport:
        """Create a new evaluation report."""
        report = EvaluationReport(
            component=component,
            test_name=test_name,
            start_time=datetime.utcnow(),
            end_time=datetime.utcnow()  # Will be updated when finalized
        )
        return report
    
    def finalize_report(self, report: EvaluationReport) -> EvaluationReport:
        """Finalize and store an evaluation report."""
        report.end_time = datetime.utcnow()
        
        # Generate summary statistics
        report.summary = self._generate_report_summary(report)
        
        self.reports.append(report)
        
        # Log report
        self.logger.log_workflow_step(
            workflow="evaluation",
            step="report_completed",
            input_data={
                "component": report.component,
                "test_name": report.test_name
            },
            output_data={
                "duration_seconds": report.duration.total_seconds(),
                "metric_count": len(report.metrics),
                "summary": report.summary
            },
            duration_ms=report.duration.total_seconds() * 1000
        )
        
        return report
    
    def _generate_report_summary(self, report: EvaluationReport) -> Dict[str, Any]:
        """Generate summary statistics for a report."""
        if not report.metrics:
            return {"status": "no_metrics"}
        
        # Group metrics by type
        metrics_by_type = defaultdict(list)
        for metric in report.metrics:
            metric_type = metric.metadata.get("type", "unknown")
            metrics_by_type[metric_type].append(metric.value)
        
        summary = {
            "total_metrics": len(report.metrics),
            "duration_seconds": report.duration.total_seconds(),
            "metric_types": list(metrics_by_type.keys())
        }
        
        # Calculate type-specific summaries
        for metric_type, values in metrics_by_type.items():
            if values:
                summary[f"{metric_type}_stats"] = {
                    "count": len(values),
                    "mean": statistics.mean(values),
                    "median": statistics.median(values),
                    "min": min(values),
                    "max": max(values)
                }
        
        return summary
    
    def evaluate_entity_extraction(
        self,
        test_cases: List[Dict[str, Any]]
    ) -> EvaluationReport:
        """
        Evaluate entity extraction accuracy.
        
        Args:
            test_cases: List of test cases with predicted and ground truth entities
            
        Returns:
            Evaluation report with accuracy metrics
        """
        report = self.create_report("entity_extraction", "accuracy_evaluation")
        
        all_accuracy_scores = []
        type_accuracy_scores = defaultdict(list)
        
        for i, test_case in enumerate(test_cases):
            predicted = test_case["predicted_entities"]
            ground_truth = test_case["ground_truth_entities"]
            
            # Overall accuracy
            accuracy = AccuracyMetrics.entity_extraction_accuracy(predicted, ground_truth)
            all_accuracy_scores.append(accuracy["f1"])
            
            # Add metrics to report
            for metric_name, value in accuracy.items():
                report.add_metric(MetricResult(
                    name=f"entity_extraction_{metric_name}",
                    value=value,
                    unit="score",
                    metadata={"type": MetricType.ACCURACY.value, "test_case": i}
                ))
            
            # Type-specific accuracy
            type_accuracy = AccuracyMetrics.entity_extraction_accuracy_by_type(predicted, ground_truth)
            for entity_type, type_scores in type_accuracy.items():
                type_accuracy_scores[entity_type].append(type_scores["f1"])
                
                for metric_name, value in type_scores.items():
                    report.add_metric(MetricResult(
                        name=f"entity_extraction_{entity_type}_{metric_name}",
                        value=value,
                        unit="score",
                        metadata={"type": MetricType.ACCURACY.value, "entity_type": entity_type}
                    ))
        
        # Add summary metrics
        if all_accuracy_scores:
            report.add_metric(MetricResult(
                name="overall_entity_extraction_f1",
                value=statistics.mean(all_accuracy_scores),
                unit="score",
                metadata={"type": MetricType.ACCURACY.value, "summary": True}
            ))
        
        return self.finalize_report(report)
    
    def evaluate_query_performance(
        self,
        query_test_cases: List[Dict[str, Any]]
    ) -> EvaluationReport:
        """
        Evaluate query processing performance and relevance.
        
        Args:
            query_test_cases: List of query test cases with results and ground truth
            
        Returns:
            Evaluation report with performance and relevance metrics
        """
        report = self.create_report("query_processing", "performance_evaluation")
        
        latencies = []
        relevance_scores = []
        
        for i, test_case in enumerate(test_cases):
            # Performance metrics
            latency = test_case.get("latency_ms", 0)
            latencies.append(latency)
            
            report.add_metric(MetricResult(
                name="query_latency",
                value=latency,
                unit="ms",
                metadata={"type": MetricType.PERFORMANCE.value, "test_case": i}
            ))
            
            # Relevance metrics
            if "relevant_event_ids" in test_case:
                relevance = AccuracyMetrics.query_relevance_score(
                    test_case["results"],
                    test_case["relevant_event_ids"],
                    k=10
                )
                
                relevance_scores.append(relevance["ndcg_at_k"])
                
                for metric_name, value in relevance.items():
                    report.add_metric(MetricResult(
                        name=f"query_{metric_name}",
                        value=value,
                        unit="score",
                        metadata={"type": MetricType.ACCURACY.value, "test_case": i}
                    ))
        
        # Add summary metrics
        if latencies:
            latency_stats = PerformanceMetrics.latency_metrics(latencies)
            for metric_name, value in latency_stats.items():
                report.add_metric(MetricResult(
                    name=f"query_latency_{metric_name}",
                    value=value,
                    unit="ms",
                    metadata={"type": MetricType.PERFORMANCE.value, "summary": True}
                ))
        
        if relevance_scores:
            report.add_metric(MetricResult(
                name="overall_query_relevance",
                value=statistics.mean(relevance_scores),
                unit="score",
                metadata={"type": MetricType.ACCURACY.value, "summary": True}
            ))
        
        return self.finalize_report(report)
    
    def evaluate_system_costs(
        self,
        cost_entries: List[Dict[str, Any]]
    ) -> EvaluationReport:
        """
        Evaluate system cost metrics.
        
        Args:
            cost_entries: List of cost entries from system operations
            
        Returns:
            Evaluation report with cost metrics
        """
        report = self.create_report("system", "cost_evaluation")
        
        # Calculate cost breakdown
        cost_breakdown = CostMetrics.api_cost_breakdown(cost_entries)
        
        # Add total cost metric
        report.add_metric(MetricResult(
            name="total_cost",
            value=cost_breakdown["total_cost"],
            unit="usd",
            metadata={"type": MetricType.COST.value}
        ))
        
        # Add per-service cost metrics
        for service, stats in cost_breakdown["by_service"].items():
            report.add_metric(MetricResult(
                name=f"cost_{service}_total",
                value=stats["total"],
                unit="usd",
                metadata={"type": MetricType.COST.value, "service": service}
            ))
            
            report.add_metric(MetricResult(
                name=f"cost_{service}_percentage",
                value=stats["percentage"],
                unit="percent",
                metadata={"type": MetricType.COST.value, "service": service}
            ))
        
        # Add cost per request
        report.add_metric(MetricResult(
            name="cost_per_request",
            value=cost_breakdown["cost_per_request"],
            unit="usd",
            metadata={"type": MetricType.COST.value}
        ))
        
        return self.finalize_report(report)
    
    def export_reports(
        self,
        output_path: Path,
        format: str = "json"
    ) -> bool:
        """
        Export all evaluation reports to file.
        
        Args:
            output_path: Path to save the reports
            format: Export format ("json" or "csv")
            
        Returns:
            True if export successful
        """
        try:
            if format == "json":
                report_data = {
                    "export_timestamp": datetime.utcnow().isoformat(),
                    "total_reports": len(self.reports),
                    "reports": [report.to_dict() for report in self.reports]
                }
                
                with open(output_path, 'w') as f:
                    json.dump(report_data, f, indent=2)
            
            elif format == "csv":
                import csv
                
                with open(output_path, 'w', newline='') as f:
                    writer = csv.writer(f)
                    
                    # Write header
                    writer.writerow([
                        "component", "test_name", "metric_name", "value", "unit", 
                        "timestamp", "type", "metadata"
                    ])
                    
                    # Write metrics
                    for report in self.reports:
                        for metric in report.metrics:
                            writer.writerow([
                                report.component,
                                report.test_name,
                                metric.name,
                                metric.value,
                                metric.unit,
                                metric.timestamp.isoformat(),
                                metric.metadata.get("type", ""),
                                json.dumps(metric.metadata)
                            ])
            
            self.logger.log_workflow_step(
                workflow="evaluation",
                step="reports_exported",
                input_data={"format": format, "report_count": len(self.reports)},
                output_data={"output_path": str(output_path)},
                duration_ms=0
            )
            
            return True
            
        except Exception as e:
            self.logger.log_error(
                error_type="evaluation_export_error",
                error_message=f"Failed to export evaluation reports: {str(e)}",
                context={"output_path": str(output_path), "format": format}
            )
            return False


# Global evaluation runner instance
evaluation_runner: Optional[EvaluationRunner] = None

def get_evaluation_runner(logger: Optional[StructuredLogger] = None) -> EvaluationRunner:
    """Get or create global evaluation runner."""
    global evaluation_runner
    if evaluation_runner is None:
        evaluation_runner = EvaluationRunner(logger)
    return evaluation_runner
