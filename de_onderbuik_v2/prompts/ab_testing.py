"""
A/B Testing Framework for Prompt Performance Evaluation.

This module provides comprehensive A/B testing capabilities for prompt templates,
including statistical analysis, performance tracking, and automated decision making.
"""

import asyncio
import json
import math
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple, Any, TYPE_CHECKING
from dataclasses import dataclass, field
from enum import Enum
import statistics
from collections import defaultdict
import scipy.stats as stats
from pathlib import Path
import yaml

import sys
from pathlib import Path
sys.path.append(str(Path(__file__).parent.parent))

from utils.logging_config import get_logger, StructuredLogger


class ABTestStatus(Enum):
    """A/B test status enumeration."""
    DRAFT = "draft"
    ACTIVE = "active"
    PAUSED = "paused"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class Significance(Enum):
    """Statistical significance levels."""
    NOT_SIGNIFICANT = "not_significant"
    MARGINALLY_SIGNIFICANT = "marginally_significant"  # p < 0.1
    SIGNIFICANT = "significant"  # p < 0.05
    HIGHLY_SIGNIFICANT = "highly_significant"  # p < 0.01


@dataclass
class TestMetric:
    """Represents a single metric for A/B testing."""
    name: str
    variant_a_values: List[float] = field(default_factory=list)
    variant_b_values: List[float] = field(default_factory=list)
    metric_type: str = "continuous"  # continuous, binary, count
    higher_is_better: bool = True
    
    @property
    def variant_a_mean(self) -> float:
        return statistics.mean(self.variant_a_values) if self.variant_a_values else 0.0
    
    @property
    def variant_b_mean(self) -> float:
        return statistics.mean(self.variant_b_values) if self.variant_b_values else 0.0
    
    @property
    def relative_improvement(self) -> float:
        """Calculate relative improvement of B over A."""
        if self.variant_a_mean == 0:
            return 0.0
        return (self.variant_b_mean - self.variant_a_mean) / self.variant_a_mean


@dataclass
class StatisticalResult:
    """Results of statistical analysis."""
    metric_name: str
    p_value: float
    confidence_interval: Tuple[float, float]
    effect_size: float
    significance: Significance
    power: float
    sample_size_a: int
    sample_size_b: int
    recommended_action: str
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "metric_name": self.metric_name,
            "p_value": self.p_value,
            "confidence_interval": list(self.confidence_interval),
            "effect_size": self.effect_size,
            "significance": self.significance.value,
            "power": self.power,
            "sample_size_a": self.sample_size_a,
            "sample_size_b": self.sample_size_b,
            "recommended_action": self.recommended_action
        }


@dataclass
class ABTest:
    """Represents an A/B test configuration and results."""
    test_id: str
    name: str
    description: str
    prompt_name: str
    variant_a_version: str
    variant_b_version: str
    
    # Test configuration
    traffic_split: float = 0.5
    significance_level: float = 0.05
    minimum_detectable_effect: float = 0.1  # 10% improvement
    power: float = 0.8
    min_sample_size: int = 100
    max_duration_days: int = 30
    
    # Test state
    status: ABTestStatus = ABTestStatus.DRAFT
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    
    # Metrics tracking
    metrics: Dict[str, TestMetric] = field(default_factory=dict)
    
    # Results
    results: Dict[str, StatisticalResult] = field(default_factory=dict)
    winner: Optional[str] = None  # "A", "B", or "inconclusive"
    
    def __post_init__(self):
        """Initialize default metrics."""
        if not self.metrics:
            self.metrics = {
                "success_rate": TestMetric("success_rate", metric_type="binary", higher_is_better=True),
                "cost_usd": TestMetric("cost_usd", metric_type="continuous", higher_is_better=False),
                "latency_ms": TestMetric("latency_ms", metric_type="continuous", higher_is_better=False),
                "user_satisfaction": TestMetric("user_satisfaction", metric_type="continuous", higher_is_better=True)
            }


class ABTestingFramework:
    """
    Comprehensive A/B testing framework for prompt optimization.
    
    Features:
    - Statistical significance testing
    - Power analysis and sample size calculation
    - Multiple metric tracking
    - Automated test management
    - Performance monitoring
    - Export and reporting
    """
    
    def __init__(
        self,
        tests_dir: Path,
        logger: Optional[StructuredLogger] = None,
        auto_stop_tests: bool = True,
        significance_threshold: float = 0.05
    ):
        self.tests_dir = Path(tests_dir)
        self.tests_dir.mkdir(exist_ok=True)
        self.logger = logger or get_logger(__name__)
        self.auto_stop_tests = auto_stop_tests
        self.significance_threshold = significance_threshold
        
        # Active tests
        self.tests: Dict[str, ABTest] = {}
        
        # Load existing tests
        self._load_tests()
        
        # Start monitoring task
        if auto_stop_tests:
            asyncio.create_task(self._monitor_tests())
    
    def _load_tests(self) -> None:
        """Load existing tests from disk."""
        for test_file in self.tests_dir.glob("*.yaml"):
            try:
                with open(test_file, 'r') as f:
                    test_data = yaml.safe_load(f)
                
                test = self._deserialize_test(test_data)
                self.tests[test.test_id] = test
                
            except Exception as e:
                self.logger.log_error(
                    error_type="test_load_error",
                    error_message=f"Failed to load test: {test_file.name}",
                    context={"file": str(test_file), "error": str(e)}
                )
    
    def create_test(
        self,
        test_id: str,
        name: str,
        description: str,
        prompt_name: str,
        variant_a_version: str,
        variant_b_version: str,
        **kwargs
    ) -> ABTest:
        """
        Create a new A/B test.
        
        Args:
            test_id: Unique identifier for the test
            name: Human-readable test name
            description: Test description and hypothesis
            prompt_name: Name of the prompt being tested
            variant_a_version: Control version
            variant_b_version: Treatment version
            **kwargs: Additional test configuration
            
        Returns:
            Created ABTest instance
        """
        if test_id in self.tests:
            raise ValueError(f"Test with ID '{test_id}' already exists")
        
        test = ABTest(
            test_id=test_id,
            name=name,
            description=description,
            prompt_name=prompt_name,
            variant_a_version=variant_a_version,
            variant_b_version=variant_b_version,
            **kwargs
        )
        
        self.tests[test_id] = test
        self._save_test(test)
        
        self.logger.log_workflow_step(
            workflow="ab_testing",
            step="test_created",
            input_data={
                "test_id": test_id,
                "prompt_name": prompt_name,
                "variants": [variant_a_version, variant_b_version]
            },
            output_data={"test_created": True},
            duration_ms=0
        )
        
        return test
    
    def start_test(self, test_id: str) -> bool:
        """Start an A/B test."""
        if test_id not in self.tests:
            return False
        
        test = self.tests[test_id]
        if test.status != ABTestStatus.DRAFT:
            return False
        
        # Calculate required sample size
        required_sample_size = self._calculate_sample_size(
            effect_size=test.minimum_detectable_effect,
            power=test.power,
            significance_level=test.significance_level
        )
        
        test.min_sample_size = max(test.min_sample_size, required_sample_size)
        test.status = ABTestStatus.ACTIVE
        test.start_time = datetime.utcnow()
        test.end_time = test.start_time + timedelta(days=test.max_duration_days)
        
        self._save_test(test)
        
        self.logger.log_workflow_step(
            workflow="ab_testing",
            step="test_started",
            input_data={"test_id": test_id, "required_sample_size": required_sample_size},
            output_data={"started": True, "end_time": test.end_time.isoformat()},
            duration_ms=0
        )
        
        return True
    
    def record_result(
        self,
        test_id: str,
        variant: str,  # "A" or "B"
        metrics: Dict[str, float],
        request_id: str = ""
    ) -> None:
        """
        Record a result for an A/B test.
        
        Args:
            test_id: Test identifier
            variant: Which variant was used ("A" or "B")
            metrics: Dictionary of metric values
            request_id: Optional request identifier for tracking
        """
        if test_id not in self.tests:
            self.logger.log_error(
                error_type="test_not_found",
                error_message=f"Test {test_id} not found",
                context={"test_id": test_id}
            )
            return
        
        test = self.tests[test_id]
        if test.status != ABTestStatus.ACTIVE:
            return
        
        # Record metrics
        for metric_name, value in metrics.items():
            if metric_name not in test.metrics:
                # Create new metric
                test.metrics[metric_name] = TestMetric(
                    name=metric_name,
                    metric_type="continuous",
                    higher_is_better=True  # Default assumption
                )
            
            metric = test.metrics[metric_name]
            if variant.upper() == "A":
                metric.variant_a_values.append(value)
            elif variant.upper() == "B":
                metric.variant_b_values.append(value)
        
        # Save updated test
        self._save_test(test)
        
        # Check if we should analyze results
        total_samples = sum(
            len(metric.variant_a_values) + len(metric.variant_b_values)
            for metric in test.metrics.values()
        )
        
        if total_samples >= test.min_sample_size:
            self._analyze_test(test_id)
    
    def _analyze_test(self, test_id: str) -> None:
        """Perform statistical analysis on a test."""
        test = self.tests[test_id]
        
        for metric_name, metric in test.metrics.items():
            if len(metric.variant_a_values) < 10 or len(metric.variant_b_values) < 10:
                continue  # Not enough data
            
            result = self._perform_statistical_test(metric)
            test.results[metric_name] = result
        
        # Determine overall winner
        test.winner = self._determine_winner(test)
        
        # Auto-stop if significant
        if self.auto_stop_tests and self._should_stop_test(test):
            self.stop_test(test_id, reason="statistical_significance")
        
        self._save_test(test)
    
    def _perform_statistical_test(self, metric: TestMetric) -> StatisticalResult:
        """Perform statistical significance test for a metric."""
        a_values = metric.variant_a_values
        b_values = metric.variant_b_values
        
        if metric.metric_type == "binary":
            # Use proportions test
            a_successes = sum(a_values)
            b_successes = sum(b_values)
            a_trials = len(a_values)
            b_trials = len(b_values)
            
            # Two-proportion z-test
            p1 = a_successes / a_trials if a_trials > 0 else 0
            p2 = b_successes / b_trials if b_trials > 0 else 0
            
            pooled_p = (a_successes + b_successes) / (a_trials + b_trials)
            se = math.sqrt(pooled_p * (1 - pooled_p) * (1/a_trials + 1/b_trials))
            
            if se > 0:
                z_score = (p2 - p1) / se
                p_value = 2 * (1 - stats.norm.cdf(abs(z_score)))
            else:
                p_value = 1.0
                z_score = 0
            
            effect_size = p2 - p1
            
            # Confidence interval for difference in proportions
            se_diff = math.sqrt(p1*(1-p1)/a_trials + p2*(1-p2)/b_trials)
            margin = 1.96 * se_diff  # 95% CI
            ci = (effect_size - margin, effect_size + margin)
            
        else:
            # Use t-test for continuous metrics
            try:
                t_stat, p_value = stats.ttest_ind(b_values, a_values, equal_var=False)
                
                # Effect size (Cohen's d)
                pooled_std = math.sqrt(
                    ((len(a_values) - 1) * statistics.variance(a_values) +
                     (len(b_values) - 1) * statistics.variance(b_values)) /
                    (len(a_values) + len(b_values) - 2)
                )
                
                if pooled_std > 0:
                    effect_size = (statistics.mean(b_values) - statistics.mean(a_values)) / pooled_std
                else:
                    effect_size = 0
                
                # Confidence interval for difference in means
                se_diff = pooled_std * math.sqrt(1/len(a_values) + 1/len(b_values))
                df = len(a_values) + len(b_values) - 2
                t_critical = stats.t.ppf(0.975, df)  # 95% CI
                margin = t_critical * se_diff
                mean_diff = statistics.mean(b_values) - statistics.mean(a_values)
                ci = (mean_diff - margin, mean_diff + margin)
                
            except Exception:
                p_value = 1.0
                effect_size = 0
                ci = (0, 0)
        
        # Determine significance
        if p_value < 0.01:
            significance = Significance.HIGHLY_SIGNIFICANT
        elif p_value < 0.05:
            significance = Significance.SIGNIFICANT
        elif p_value < 0.1:
            significance = Significance.MARGINALLY_SIGNIFICANT
        else:
            significance = Significance.NOT_SIGNIFICANT
        
        # Calculate power (approximate)
        power = self._calculate_power(len(a_values), len(b_values), effect_size)
        
        # Recommendation
        if significance in [Significance.SIGNIFICANT, Significance.HIGHLY_SIGNIFICANT]:
            if (metric.higher_is_better and effect_size > 0) or \
               (not metric.higher_is_better and effect_size < 0):
                recommendation = "Choose Variant B"
            else:
                recommendation = "Choose Variant A"
        elif power < 0.8:
            recommendation = "Continue test - insufficient power"
        else:
            recommendation = "No significant difference - choose based on other factors"
        
        return StatisticalResult(
            metric_name=metric.name,
            p_value=p_value,
            confidence_interval=ci,
            effect_size=effect_size,
            significance=significance,
            power=power,
            sample_size_a=len(a_values),
            sample_size_b=len(b_values),
            recommended_action=recommendation
        )
    
    def _calculate_sample_size(
        self,
        effect_size: float,
        power: float = 0.8,
        significance_level: float = 0.05
    ) -> int:
        """Calculate required sample size for detecting an effect."""
        # Using simplified formula for two-sample t-test
        z_alpha = stats.norm.ppf(1 - significance_level/2)
        z_beta = stats.norm.ppf(power)
        
        n = 2 * ((z_alpha + z_beta) / effect_size) ** 2
        return max(int(math.ceil(n)), 50)  # Minimum 50 per variant
    
    def _calculate_power(
        self,
        n_a: int,
        n_b: int,
        effect_size: float,
        significance_level: float = 0.05
    ) -> float:
        """Calculate statistical power given sample sizes and effect size."""
        if n_a < 2 or n_b < 2 or effect_size == 0:
            return 0.0
        
        # Simplified power calculation
        z_alpha = stats.norm.ppf(1 - significance_level/2)
        se = math.sqrt(2/min(n_a, n_b))  # Conservative estimate
        
        if se > 0:
            z_beta = (abs(effect_size) / se) - z_alpha
            power = stats.norm.cdf(z_beta)
        else:
            power = 0.0
        
        return max(0.0, min(1.0, power))
    
    def _determine_winner(self, test: ABTest) -> Optional[str]:
        """Determine the overall winner of a test."""
        # Simple majority voting among significant metrics
        a_wins = 0
        b_wins = 0
        
        for result in test.results.values():
            if result.significance in [Significance.SIGNIFICANT, Significance.HIGHLY_SIGNIFICANT]:
                metric = test.metrics[result.metric_name]
                
                if (metric.higher_is_better and result.effect_size > 0) or \
                   (not metric.higher_is_better and result.effect_size < 0):
                    b_wins += 1
                else:
                    a_wins += 1
        
        if b_wins > a_wins:
            return "B"
        elif a_wins > b_wins:
            return "A"
        else:
            return "inconclusive"
    
    def _should_stop_test(self, test: ABTest) -> bool:
        """Determine if a test should be stopped."""
        # Stop if any primary metric shows significance
        primary_metrics = ["success_rate", "user_satisfaction"]
        
        for metric_name in primary_metrics:
            if metric_name in test.results:
                result = test.results[metric_name]
                if result.significance in [Significance.SIGNIFICANT, Significance.HIGHLY_SIGNIFICANT]:
                    return True
        
        # Stop if max duration reached
        if test.end_time and datetime.utcnow() >= test.end_time:
            return True
        
        return False
    
    def stop_test(self, test_id: str, reason: str = "manual") -> bool:
        """Stop an active test."""
        if test_id not in self.tests:
            return False
        
        test = self.tests[test_id]
        if test.status != ABTestStatus.ACTIVE:
            return False
        
        test.status = ABTestStatus.COMPLETED
        test.end_time = datetime.utcnow()
        
        # Final analysis
        self._analyze_test(test_id)
        
        self._save_test(test)
        
        self.logger.log_workflow_step(
            workflow="ab_testing",
            step="test_stopped",
            input_data={"test_id": test_id, "reason": reason},
            output_data={
                "winner": test.winner,
                "significant_results": len([
                    r for r in test.results.values()
                    if r.significance in [Significance.SIGNIFICANT, Significance.HIGHLY_SIGNIFICANT]
                ])
            },
            duration_ms=0
        )
        
        return True
    
    async def _monitor_tests(self) -> None:
        """Background task to monitor active tests."""
        while True:
            try:
                await asyncio.sleep(3600)  # Check every hour
                
                for test_id, test in self.tests.items():
                    if test.status == ABTestStatus.ACTIVE and self._should_stop_test(test):
                        self.stop_test(test_id, reason="auto_stop")
                        
            except Exception as e:
                self.logger.log_error(
                    error_type="test_monitoring_error",
                    error_message="Error in test monitoring",
                    context={"error": str(e)}
                )
    
    def get_test_summary(self, test_id: str) -> Optional[Dict[str, Any]]:
        """Get a comprehensive summary of a test."""
        if test_id not in self.tests:
            return None
        
        test = self.tests[test_id]
        
        # Calculate summary statistics
        total_samples_a = sum(len(metric.variant_a_values) for metric in test.metrics.values())
        total_samples_b = sum(len(metric.variant_b_values) for metric in test.metrics.values())
        
        # Metric summaries
        metric_summaries = {}
        for name, metric in test.metrics.items():
            metric_summaries[name] = {
                "variant_a_mean": metric.variant_a_mean,
                "variant_b_mean": metric.variant_b_mean,
                "relative_improvement": metric.relative_improvement,
                "sample_size_a": len(metric.variant_a_values),
                "sample_size_b": len(metric.variant_b_values)
            }
        
        # Statistical results
        statistical_results = {
            name: result.to_dict()
            for name, result in test.results.items()
        }
        
        return {
            "test_info": {
                "test_id": test.test_id,
                "name": test.name,
                "description": test.description,
                "status": test.status.value,
                "start_time": test.start_time.isoformat() if test.start_time else None,
                "end_time": test.end_time.isoformat() if test.end_time else None,
                "winner": test.winner
            },
            "variants": {
                "A": test.variant_a_version,
                "B": test.variant_b_version
            },
            "sample_sizes": {
                "variant_a": total_samples_a,
                "variant_b": total_samples_b,
                "total": total_samples_a + total_samples_b
            },
            "metrics": metric_summaries,
            "statistical_results": statistical_results,
            "recommendations": self._generate_recommendations(test)
        }
    
    def _generate_recommendations(self, test: ABTest) -> List[str]:
        """Generate actionable recommendations based on test results."""
        recommendations = []
        
        if test.winner == "B":
            recommendations.append("Deploy Variant B - shows significant improvement")
        elif test.winner == "A":
            recommendations.append("Keep Variant A - performs better than B")
        elif test.winner == "inconclusive":
            recommendations.append("No clear winner - consider running longer or with larger effect size")
        
        # Power recommendations
        low_power_metrics = [
            name for name, result in test.results.items()
            if result.power < 0.8
        ]
        
        if low_power_metrics:
            recommendations.append(
                f"Increase sample size for metrics: {', '.join(low_power_metrics)} (low statistical power)"
            )
        
        # Duration recommendations
        if test.status == ABTestStatus.ACTIVE:
            runtime = datetime.utcnow() - test.start_time if test.start_time else timedelta()
            if runtime.days < 7:
                recommendations.append("Consider running test for at least 7 days to account for weekly patterns")
        
        return recommendations
    
    def _save_test(self, test: ABTest) -> None:
        """Save test configuration and results to disk."""
        test_file = self.tests_dir / f"{test.test_id}.yaml"
        
        try:
            test_data = self._serialize_test(test)
            with open(test_file, 'w') as f:
                yaml.dump(test_data, f, default_flow_style=False)
                
        except Exception as e:
            self.logger.log_error(
                error_type="test_save_error",
                error_message=f"Failed to save test {test.test_id}",
                context={"test_id": test.test_id, "error": str(e)}
            )
    
    def _serialize_test(self, test: ABTest) -> Dict[str, Any]:
        """Serialize test to dictionary for saving."""
        return {
            "test_id": test.test_id,
            "name": test.name,
            "description": test.description,
            "prompt_name": test.prompt_name,
            "variant_a_version": test.variant_a_version,
            "variant_b_version": test.variant_b_version,
            "traffic_split": test.traffic_split,
            "significance_level": test.significance_level,
            "minimum_detectable_effect": test.minimum_detectable_effect,
            "power": test.power,
            "min_sample_size": test.min_sample_size,
            "max_duration_days": test.max_duration_days,
            "status": test.status.value,
            "start_time": test.start_time.isoformat() if test.start_time else None,
            "end_time": test.end_time.isoformat() if test.end_time else None,
            "winner": test.winner,
            "metrics": {
                name: {
                    "name": metric.name,
                    "variant_a_values": metric.variant_a_values,
                    "variant_b_values": metric.variant_b_values,
                    "metric_type": metric.metric_type,
                    "higher_is_better": metric.higher_is_better
                }
                for name, metric in test.metrics.items()
            },
            "results": {
                name: result.to_dict()
                for name, result in test.results.items()
            }
        }
    
    def _deserialize_test(self, test_data: Dict[str, Any]) -> ABTest:
        """Deserialize test from dictionary."""
        # Create metrics
        metrics = {}
        for name, metric_data in test_data.get("metrics", {}).items():
            metric = TestMetric(
                name=metric_data["name"],
                variant_a_values=metric_data.get("variant_a_values", []),
                variant_b_values=metric_data.get("variant_b_values", []),
                metric_type=metric_data.get("metric_type", "continuous"),
                higher_is_better=metric_data.get("higher_is_better", True)
            )
            metrics[name] = metric
        
        # Create results
        results = {}
        for name, result_data in test_data.get("results", {}).items():
            result = StatisticalResult(
                metric_name=result_data["metric_name"],
                p_value=result_data["p_value"],
                confidence_interval=tuple(result_data["confidence_interval"]),
                effect_size=result_data["effect_size"],
                significance=Significance(result_data["significance"]),
                power=result_data["power"],
                sample_size_a=result_data["sample_size_a"],
                sample_size_b=result_data["sample_size_b"],
                recommended_action=result_data["recommended_action"]
            )
            results[name] = result
        
        # Create test
        test = ABTest(
            test_id=test_data["test_id"],
            name=test_data["name"],
            description=test_data["description"],
            prompt_name=test_data["prompt_name"],
            variant_a_version=test_data["variant_a_version"],
            variant_b_version=test_data["variant_b_version"],
            traffic_split=test_data.get("traffic_split", 0.5),
            significance_level=test_data.get("significance_level", 0.05),
            minimum_detectable_effect=test_data.get("minimum_detectable_effect", 0.1),
            power=test_data.get("power", 0.8),
            min_sample_size=test_data.get("min_sample_size", 100),
            max_duration_days=test_data.get("max_duration_days", 30),
            status=ABTestStatus(test_data.get("status", "draft")),
            winner=test_data.get("winner"),
            metrics=metrics,
            results=results
        )
        
        # Parse timestamps
        if test_data.get("start_time"):
            test.start_time = datetime.fromisoformat(test_data["start_time"])
        if test_data.get("end_time"):
            test.end_time = datetime.fromisoformat(test_data["end_time"])
        
        return test
    
    def export_results(self, test_id: str, format: str = "json") -> Optional[str]:
        """Export test results in specified format."""
        summary = self.get_test_summary(test_id)
        if not summary:
            return None
        
        if format == "json":
            return json.dumps(summary, indent=2)
        elif format == "yaml":
            return yaml.dump(summary, default_flow_style=False)
        else:
            return None
    
    def list_tests(self, status_filter: Optional['ABTestStatus'] = None) -> List[Dict[str, Any]]:
        """List all tests with optional status filter."""
        tests = []
        
        for test in self.tests.values():
            if status_filter and test.status != status_filter:
                continue
            
            tests.append({
                "test_id": test.test_id,
                "name": test.name,
                "prompt_name": test.prompt_name,
                "status": test.status.value,
                "winner": test.winner,
                "start_time": test.start_time.isoformat() if test.start_time else None,
                "sample_size": sum(
                    len(metric.variant_a_values) + len(metric.variant_b_values)
                    for metric in test.metrics.values()
                )
            })
        
        return sorted(tests, key=lambda x: x["start_time"] or "", reverse=True)
