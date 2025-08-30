"""
Performance benchmarks and load testing for De Onderbuik v2.

Provides comprehensive performance testing including load testing, stress testing,
and benchmarking for all system components.
"""

import asyncio
import time
import statistics
import psutil
import gc
from datetime import datetime, timedelta
from typing import Dict, List, Any, Optional, Callable, Tuple
from dataclasses import dataclass, field
from concurrent.futures import ThreadPoolExecutor, ProcessPoolExecutor
from pathlib import Path
import json
import csv

from ..fixtures import (
    MockEventGenerator, LocalTestDatabase, TestUtils,
    TEST_CONFIG, performance_monitor
)
from ..evaluation.metrics import (
    PerformanceMetrics, EvaluationRunner, MetricResult, MetricType
)
from ...utils.logging_config import get_logger, StructuredLogger


@dataclass
class BenchmarkResult:
    """Results from a performance benchmark."""
    benchmark_name: str
    component: str
    start_time: datetime
    end_time: datetime
    total_operations: int
    successful_operations: int
    failed_operations: int
    metrics: Dict[str, Any] = field(default_factory=dict)
    resource_usage: Dict[str, Any] = field(default_factory=dict)
    
    @property
    def success_rate(self) -> float:
        return self.successful_operations / self.total_operations if self.total_operations > 0 else 0.0
    
    @property
    def duration_seconds(self) -> float:
        return (self.end_time - self.start_time).total_seconds()
    
    @property
    def throughput_ops_per_second(self) -> float:
        return self.total_operations / self.duration_seconds if self.duration_seconds > 0 else 0.0
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "benchmark_name": self.benchmark_name,
            "component": self.component,
            "start_time": self.start_time.isoformat(),
            "end_time": self.end_time.isoformat(),
            "duration_seconds": self.duration_seconds,
            "total_operations": self.total_operations,
            "successful_operations": self.successful_operations,
            "failed_operations": self.failed_operations,
            "success_rate": self.success_rate,
            "throughput_ops_per_second": self.throughput_ops_per_second,
            "metrics": self.metrics,
            "resource_usage": self.resource_usage
        }


class ResourceMonitor:
    """Monitor system resource usage during benchmarks."""
    
    def __init__(self, sample_interval: float = 0.1):
        self.sample_interval = sample_interval
        self.monitoring = False
        self.samples = []
        self._monitor_task = None
    
    def start(self):
        """Start resource monitoring."""
        self.monitoring = True
        self.samples = []
        self._monitor_task = asyncio.create_task(self._monitor_loop())
    
    async def stop(self) -> Dict[str, Any]:
        """Stop monitoring and return resource usage statistics."""
        self.monitoring = False
        if self._monitor_task:
            await self._monitor_task
        
        if not self.samples:
            return {}
        
        # Calculate statistics
        cpu_values = [sample["cpu_percent"] for sample in self.samples]
        memory_values = [sample["memory_mb"] for sample in self.samples]
        
        return {
            "cpu": PerformanceMetrics.latency_metrics(cpu_values),
            "memory": PerformanceMetrics.latency_metrics(memory_values),
            "sample_count": len(self.samples),
            "monitoring_duration": len(self.samples) * self.sample_interval
        }
    
    async def _monitor_loop(self):
        """Background monitoring loop."""
        process = psutil.Process()
        
        while self.monitoring:
            try:
                cpu_percent = process.cpu_percent()
                memory_mb = process.memory_info().rss / 1024 / 1024
                
                self.samples.append({
                    "timestamp": datetime.utcnow().isoformat(),
                    "cpu_percent": cpu_percent,
                    "memory_mb": memory_mb
                })
                
                await asyncio.sleep(self.sample_interval)
                
            except Exception:
                # Continue monitoring even if individual sample fails
                pass


class LoadTester:
    """Load testing utilities for system components."""
    
    def __init__(self, logger: Optional[StructuredLogger] = None):
        self.logger = logger or get_logger(__name__)
    
    async def run_load_test(
        self,
        operation_func: Callable,
        operation_args: List[Any],
        concurrent_users: int = 10,
        operations_per_user: int = 10,
        ramp_up_seconds: float = 5.0
    ) -> BenchmarkResult:
        """
        Run load test with specified concurrency.
        
        Args:
            operation_func: Async function to test
            operation_args: Arguments for each operation
            concurrent_users: Number of concurrent users to simulate
            operations_per_user: Operations per user
            ramp_up_seconds: Time to ramp up to full load
            
        Returns:
            BenchmarkResult with performance metrics
        """
        benchmark_name = f"load_test_{concurrent_users}users_{operations_per_user}ops"
        
        # Start resource monitoring
        resource_monitor = ResourceMonitor()
        resource_monitor.start()
        
        start_time = datetime.utcnow()
        
        # Track results
        successful_ops = 0
        failed_ops = 0
        latencies = []
        errors = []
        
        async def user_simulation(user_id: int):
            """Simulate a single user's operations."""
            nonlocal successful_ops, failed_ops
            
            # Stagger user start times for ramp-up
            await asyncio.sleep((user_id / concurrent_users) * ramp_up_seconds)
            
            for op_id in range(operations_per_user):
                try:
                    op_start = time.time()
                    
                    # Execute operation
                    if operation_args:
                        arg_index = (user_id * operations_per_user + op_id) % len(operation_args)
                        await operation_func(operation_args[arg_index])
                    else:
                        await operation_func()
                    
                    op_end = time.time()
                    latency = (op_end - op_start) * 1000  # Convert to ms
                    latencies.append(latency)
                    successful_ops += 1
                    
                except Exception as e:
                    failed_ops += 1
                    errors.append(str(e))
        
        # Run all user simulations concurrently
        user_tasks = [user_simulation(i) for i in range(concurrent_users)]
        await asyncio.gather(*user_tasks, return_exceptions=True)
        
        end_time = datetime.utcnow()
        
        # Stop resource monitoring
        resource_usage = await resource_monitor.stop()
        
        # Calculate metrics
        total_ops = successful_ops + failed_ops
        
        metrics = {}
        if latencies:
            metrics.update(PerformanceMetrics.latency_metrics(latencies))
        
        if total_ops > 0:
            duration = (end_time - start_time).total_seconds()
            throughput_metrics = PerformanceMetrics.throughput_metrics(total_ops, duration)
            metrics.update(throughput_metrics)
        
        return BenchmarkResult(
            benchmark_name=benchmark_name,
            component="load_test",
            start_time=start_time,
            end_time=end_time,
            total_operations=total_ops,
            successful_operations=successful_ops,
            failed_operations=failed_ops,
            metrics=metrics,
            resource_usage=resource_usage
        )
    
    async def run_stress_test(
        self,
        operation_func: Callable,
        max_concurrent: int = 100,
        duration_seconds: float = 60.0,
        ramp_up_rate: int = 10  # Users added per second
    ) -> BenchmarkResult:
        """
        Run stress test with gradually increasing load.
        
        Args:
            operation_func: Async function to stress test
            max_concurrent: Maximum concurrent operations
            duration_seconds: Total test duration
            ramp_up_rate: Rate of adding new operations
            
        Returns:
            BenchmarkResult with stress test metrics
        """
        benchmark_name = f"stress_test_{max_concurrent}max_{duration_seconds}s"
        
        resource_monitor = ResourceMonitor()
        resource_monitor.start()
        
        start_time = datetime.utcnow()
        
        successful_ops = 0
        failed_ops = 0
        latencies = []
        active_operations = set()
        
        async def single_operation(op_id: int):
            """Execute a single operation."""
            nonlocal successful_ops, failed_ops
            
            try:
                op_start = time.time()
                await operation_func()
                op_end = time.time()
                
                latency = (op_end - op_start) * 1000
                latencies.append(latency)
                successful_ops += 1
                
            except Exception:
                failed_ops += 1
            finally:
                active_operations.discard(op_id)
        
        # Gradually ramp up load
        operation_counter = 0
        test_start = time.time()
        
        while time.time() - test_start < duration_seconds:
            # Add new operations if under limit
            while len(active_operations) < max_concurrent:
                operation_counter += 1
                task = asyncio.create_task(single_operation(operation_counter))
                active_operations.add(operation_counter)
                
                # Control ramp-up rate
                await asyncio.sleep(1.0 / ramp_up_rate)
                
                # Check if test duration exceeded
                if time.time() - test_start >= duration_seconds:
                    break
        
        # Wait for remaining operations to complete
        while active_operations:
            await asyncio.sleep(0.1)
        
        end_time = datetime.utcnow()
        resource_usage = await resource_monitor.stop()
        
        # Calculate metrics
        total_ops = successful_ops + failed_ops
        metrics = {}
        
        if latencies:
            metrics.update(PerformanceMetrics.latency_metrics(latencies))
        
        if total_ops > 0:
            actual_duration = (end_time - start_time).total_seconds()
            throughput_metrics = PerformanceMetrics.throughput_metrics(total_ops, actual_duration)
            metrics.update(throughput_metrics)
        
        return BenchmarkResult(
            benchmark_name=benchmark_name,
            component="stress_test",
            start_time=start_time,
            end_time=end_time,
            total_operations=total_ops,
            successful_operations=successful_ops,
            failed_operations=failed_ops,
            metrics=metrics,
            resource_usage=resource_usage
        )


class ComponentBenchmarks:
    """Specific benchmarks for system components."""
    
    def __init__(self, logger: Optional[StructuredLogger] = None):
        self.logger = logger or get_logger(__name__)
        self.load_tester = LoadTester(logger)
    
    async def benchmark_image_processing(
        self,
        test_images: List[Any],
        concurrent_users: int = 5
    ) -> BenchmarkResult:
        """Benchmark image processing performance."""
        
        async def process_image_operation(image):
            """Mock image processing operation."""
            # Simulate image processing steps
            await asyncio.sleep(0.1)  # Validation
            await asyncio.sleep(0.05)  # Hash generation
            await asyncio.sleep(0.02)  # Duplicate check
            await asyncio.sleep(0.3)   # Multimodal analysis
            await asyncio.sleep(0.05)  # Storage
            
            return {"status": "success", "entities": 3}
        
        return await self.load_tester.run_load_test(
            operation_func=process_image_operation,
            operation_args=test_images,
            concurrent_users=concurrent_users,
            operations_per_user=10
        )
    
    async def benchmark_entity_enrichment(
        self,
        entity_batches: List[List[Dict[str, Any]]],
        concurrent_users: int = 3
    ) -> BenchmarkResult:
        """Benchmark entity enrichment performance."""
        
        async def enrich_entities_operation(entities):
            """Mock entity enrichment operation."""
            # Simulate enrichment steps
            await asyncio.sleep(0.05)  # Entity processing
            await asyncio.sleep(0.2 * len(entities))  # Search per entity
            await asyncio.sleep(0.1)   # LLM synthesis
            await asyncio.sleep(0.03)  # Storage
            
            return {"enriched_count": len(entities)}
        
        return await self.load_tester.run_load_test(
            operation_func=enrich_entities_operation,
            operation_args=entity_batches,
            concurrent_users=concurrent_users,
            operations_per_user=20
        )
    
    async def benchmark_query_processing(
        self,
        test_queries: List[str],
        concurrent_users: int = 20
    ) -> BenchmarkResult:
        """Benchmark query processing performance."""
        
        async def process_query_operation(query):
            """Mock query processing operation."""
            # Simulate query processing steps
            await asyncio.sleep(0.05)  # Intent parsing
            await asyncio.sleep(0.1)   # Database query
            await asyncio.sleep(0.02)  # Result formatting
            
            return {"results_count": 5}
        
        return await self.load_tester.run_load_test(
            operation_func=process_query_operation,
            operation_args=test_queries,
            concurrent_users=concurrent_users,
            operations_per_user=15
        )
    
    async def benchmark_database_operations(
        self,
        database: LocalTestDatabase,
        concurrent_users: int = 15
    ) -> BenchmarkResult:
        """Benchmark database operation performance."""
        
        async def database_operation(_):
            """Mock database operation."""
            # Mix of read and write operations
            operation_type = ["read", "write", "query"][time.time_ns() % 3]
            
            if operation_type == "read":
                await asyncio.sleep(0.01)  # Fast read
                results = await database.query("enriched_events", {}, limit=10)
                return {"type": "read", "count": len(results)}
            
            elif operation_type == "write":
                await asyncio.sleep(0.02)  # Slower write
                return {"type": "write", "success": True}
            
            else:  # query
                await asyncio.sleep(0.05)  # Complex query
                results = await database.query(
                    "enriched_events",
                    {"venue_city": "Amsterdam"},
                    limit=20
                )
                return {"type": "query", "count": len(results)}
        
        return await self.load_tester.run_load_test(
            operation_func=database_operation,
            operation_args=[None] * 100,  # Dummy args
            concurrent_users=concurrent_users,
            operations_per_user=25
        )


class SystemBenchmarks:
    """System-wide performance benchmarks."""
    
    def __init__(self, logger: Optional[StructuredLogger] = None):
        self.logger = logger or get_logger(__name__)
        self.component_benchmarks = ComponentBenchmarks(logger)
        self.results: List[BenchmarkResult] = []
    
    async def run_comprehensive_benchmark(
        self,
        test_database: LocalTestDatabase,
        test_images: List[Any],
        test_queries: List[str]
    ) -> Dict[str, BenchmarkResult]:
        """
        Run comprehensive system benchmark.
        
        Args:
            test_database: Database with test data
            test_images: Test images for processing
            test_queries: Test queries for processing
            
        Returns:
            Dictionary of benchmark results by component
        """
        self.logger.log_workflow_step(
            workflow="benchmarking",
            step="comprehensive_benchmark_started",
            input_data={
                "test_images": len(test_images),
                "test_queries": len(test_queries),
                "database_events": len(test_database.collections["enriched_events"])
            },
            output_data={},
            duration_ms=0
        )
        
        results = {}
        
        # 1. Image Processing Benchmark
        self.logger.log_workflow_step(
            workflow="benchmarking",
            step="image_processing_benchmark",
            input_data={"test_images": len(test_images)},
            output_data={},
            duration_ms=0
        )
        
        image_result = await self.component_benchmarks.benchmark_image_processing(
            test_images=test_images,
            concurrent_users=5
        )
        results["image_processing"] = image_result
        self.results.append(image_result)
        
        # 2. Database Operations Benchmark
        self.logger.log_workflow_step(
            workflow="benchmarking",
            step="database_benchmark",
            input_data={},
            output_data={},
            duration_ms=0
        )
        
        database_result = await self.component_benchmarks.benchmark_database_operations(
            database=test_database,
            concurrent_users=15
        )
        results["database_operations"] = database_result
        self.results.append(database_result)
        
        # 3. Query Processing Benchmark
        self.logger.log_workflow_step(
            workflow="benchmarking",
            step="query_processing_benchmark",
            input_data={"test_queries": len(test_queries)},
            output_data={},
            duration_ms=0
        )
        
        query_result = await self.component_benchmarks.benchmark_query_processing(
            test_queries=test_queries,
            concurrent_users=20
        )
        results["query_processing"] = query_result
        self.results.append(query_result)
        
        # 4. Entity Enrichment Benchmark
        entity_batches = [
            [{"name": "Test Artist", "type": "PERSON"}] * (i + 1)
            for i in range(10)
        ]
        
        enrichment_result = await self.component_benchmarks.benchmark_entity_enrichment(
            entity_batches=entity_batches,
            concurrent_users=3
        )
        results["entity_enrichment"] = enrichment_result
        self.results.append(enrichment_result)
        
        self.logger.log_workflow_step(
            workflow="benchmarking",
            step="comprehensive_benchmark_completed",
            input_data={},
            output_data={
                "components_tested": len(results),
                "total_operations": sum(r.total_operations for r in results.values())
            },
            duration_ms=0
        )
        
        return results
    
    async def run_stress_test(
        self,
        operation_func: Callable,
        max_load: int = 100,
        duration_minutes: int = 5
    ) -> BenchmarkResult:
        """
        Run stress test to find system breaking point.
        
        Args:
            operation_func: Function to stress test
            max_load: Maximum concurrent operations
            duration_minutes: Test duration in minutes
            
        Returns:
            BenchmarkResult with stress test results
        """
        return await LoadTester(self.logger).run_stress_test(
            operation_func=operation_func,
            max_concurrent=max_load,
            duration_seconds=duration_minutes * 60,
            ramp_up_rate=5
        )
    
    async def run_endurance_test(
        self,
        operation_func: Callable,
        duration_hours: int = 1,
        steady_load: int = 10
    ) -> BenchmarkResult:
        """
        Run endurance test for long-term stability.
        
        Args:
            operation_func: Function to test
            duration_hours: Test duration in hours
            steady_load: Steady concurrent load
            
        Returns:
            BenchmarkResult with endurance test results
        """
        benchmark_name = f"endurance_test_{duration_hours}h_{steady_load}load"
        
        resource_monitor = ResourceMonitor(sample_interval=1.0)  # Sample every second
        resource_monitor.start()
        
        start_time = datetime.utcnow()
        
        successful_ops = 0
        failed_ops = 0
        latencies = []
        
        async def continuous_operation():
            """Run operations continuously."""
            nonlocal successful_ops, failed_ops
            
            while (datetime.utcnow() - start_time).total_seconds() < duration_hours * 3600:
                try:
                    op_start = time.time()
                    await operation_func()
                    op_end = time.time()
                    
                    latency = (op_end - op_start) * 1000
                    latencies.append(latency)
                    successful_ops += 1
                    
                    # Small delay to maintain steady load
                    await asyncio.sleep(0.1)
                    
                except Exception:
                    failed_ops += 1
                    await asyncio.sleep(1.0)  # Back off on error
        
        # Run steady load
        tasks = [continuous_operation() for _ in range(steady_load)]
        await asyncio.gather(*tasks, return_exceptions=True)
        
        end_time = datetime.utcnow()
        resource_usage = await resource_monitor.stop()
        
        # Calculate metrics
        total_ops = successful_ops + failed_ops
        metrics = {}
        
        if latencies:
            metrics.update(PerformanceMetrics.latency_metrics(latencies))
        
        if total_ops > 0:
            duration = (end_time - start_time).total_seconds()
            throughput_metrics = PerformanceMetrics.throughput_metrics(total_ops, duration)
            metrics.update(throughput_metrics)
        
        return BenchmarkResult(
            benchmark_name=benchmark_name,
            component="endurance_test",
            start_time=start_time,
            end_time=end_time,
            total_operations=total_ops,
            successful_operations=successful_ops,
            failed_operations=failed_ops,
            metrics=metrics,
            resource_usage=resource_usage
        )
    
    def generate_benchmark_report(self) -> Dict[str, Any]:
        """Generate comprehensive benchmark report."""
        if not self.results:
            return {"error": "No benchmark results available"}
        
        # Overall statistics
        total_operations = sum(r.total_operations for r in self.results)
        total_successful = sum(r.successful_operations for r in self.results)
        overall_success_rate = total_successful / total_operations if total_operations > 0 else 0.0
        
        # Component performance summary
        component_summary = {}
        for result in self.results:
            component = result.component
            if component not in component_summary:
                component_summary[component] = {
                    "benchmarks": [],
                    "total_operations": 0,
                    "avg_throughput": 0.0,
                    "avg_success_rate": 0.0
                }
            
            component_summary[component]["benchmarks"].append(result.benchmark_name)
            component_summary[component]["total_operations"] += result.total_operations
            component_summary[component]["avg_throughput"] += result.throughput_ops_per_second
            component_summary[component]["avg_success_rate"] += result.success_rate
        
        # Average the metrics
        for component_data in component_summary.values():
            benchmark_count = len(component_data["benchmarks"])
            component_data["avg_throughput"] /= benchmark_count
            component_data["avg_success_rate"] /= benchmark_count
        
        return {
            "report_generated": datetime.utcnow().isoformat(),
            "overall_statistics": {
                "total_benchmarks": len(self.results),
                "total_operations": total_operations,
                "total_successful": total_successful,
                "overall_success_rate": overall_success_rate
            },
            "component_summary": component_summary,
            "detailed_results": [result.to_dict() for result in self.results]
        }
    
    def export_benchmark_results(
        self,
        output_dir: Path,
        formats: List[str] = ["json", "csv"]
    ):
        """Export benchmark results in multiple formats."""
        output_dir.mkdir(exist_ok=True)
        timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
        
        report = self.generate_benchmark_report()
        
        for format in formats:
            if format == "json":
                output_file = output_dir / f"benchmark_results_{timestamp}.json"
                with open(output_file, 'w') as f:
                    json.dump(report, f, indent=2)
            
            elif format == "csv":
                output_file = output_dir / f"benchmark_results_{timestamp}.csv"
                with open(output_file, 'w', newline='') as f:
                    writer = csv.writer(f)
                    
                    # Write header
                    writer.writerow([
                        "benchmark_name", "component", "duration_seconds",
                        "total_operations", "successful_operations", "success_rate",
                        "throughput_ops_per_second", "avg_latency_ms", "p95_latency_ms"
                    ])
                    
                    # Write results
                    for result in self.results:
                        writer.writerow([
                            result.benchmark_name,
                            result.component,
                            result.duration_seconds,
                            result.total_operations,
                            result.successful_operations,
                            result.success_rate,
                            result.throughput_ops_per_second,
                            result.metrics.get("mean", 0),
                            result.metrics.get("p95", 0)
                        ])
        
        self.logger.log_workflow_step(
            workflow="benchmarking",
            step="results_exported",
            input_data={"formats": formats},
            output_data={"output_dir": str(output_dir)},
            duration_ms=0
        )


class MemoryLeakDetector:
    """Detect memory leaks during long-running tests."""
    
    def __init__(self, sample_interval: float = 5.0):
        self.sample_interval = sample_interval
        self.memory_samples = []
        self.monitoring = False
        self._monitor_task = None
    
    def start(self):
        """Start memory monitoring."""
        self.monitoring = True
        self.memory_samples = []
        gc.collect()  # Clean up before starting
        self._monitor_task = asyncio.create_task(self._memory_monitor_loop())
    
    async def stop(self) -> Dict[str, Any]:
        """Stop monitoring and analyze for memory leaks."""
        self.monitoring = False
        if self._monitor_task:
            await self._monitor_task
        
        if len(self.memory_samples) < 2:
            return {"status": "insufficient_data"}
        
        # Analyze memory trend
        memory_values = [sample["memory_mb"] for sample in self.memory_samples]
        time_points = list(range(len(memory_values)))
        
        # Simple linear regression to detect trend
        n = len(memory_values)
        sum_x = sum(time_points)
        sum_y = sum(memory_values)
        sum_xy = sum(x * y for x, y in zip(time_points, memory_values))
        sum_x2 = sum(x * x for x in time_points)
        
        slope = (n * sum_xy - sum_x * sum_y) / (n * sum_x2 - sum_x * sum_x)
        
        # Memory leak indicators
        memory_increase = memory_values[-1] - memory_values[0]
        memory_increase_rate = slope  # MB per sample
        
        return {
            "status": "completed",
            "total_samples": len(self.memory_samples),
            "initial_memory_mb": memory_values[0],
            "final_memory_mb": memory_values[-1],
            "memory_increase_mb": memory_increase,
            "memory_increase_rate_mb_per_sample": memory_increase_rate,
            "potential_leak": memory_increase_rate > 0.1,  # >0.1MB per sample
            "samples": self.memory_samples
        }
    
    async def _memory_monitor_loop(self):
        """Background memory monitoring loop."""
        while self.monitoring:
            try:
                process = psutil.Process()
                memory_mb = process.memory_info().rss / 1024 / 1024
                
                self.memory_samples.append({
                    "timestamp": datetime.utcnow().isoformat(),
                    "memory_mb": memory_mb
                })
                
                await asyncio.sleep(self.sample_interval)
                
            except Exception:
                pass


# Performance test runner
class PerformanceTestRunner:
    """Main runner for performance tests and benchmarks."""
    
    def __init__(self, output_dir: Path, logger: Optional[StructuredLogger] = None):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(exist_ok=True)
        self.logger = logger or get_logger(__name__)
        self.system_benchmarks = SystemBenchmarks(logger)
    
    async def run_full_performance_suite(self):
        """Run complete performance test suite."""
        self.logger.log_workflow_step(
            workflow="performance_testing",
            step="full_suite_started",
            input_data={},
            output_data={},
            duration_ms=0
        )
        
        # Set up test data
        test_db = LocalTestDatabase()
        test_db.seed_data(event_count=200, seed=42)
        
        # Create test images
        test_images = []
        for i in range(20):
            img = Image.new('RGB', (400, 300), color=(i*10, 100, 150))
            test_images.append(img)
        
        # Create test queries
        test_queries = [
            "Electronic music events in Amsterdam",
            "Events under €30 this weekend",
            "Jazz concerts at Concertgebouw",
            "Martin Garrix upcoming shows",
            "Techno events tonight",
            "Free events in Utrecht",
            "House music at Paradiso",
            "Weekend festivals in Netherlands"
        ] * 10  # Repeat for more test data
        
        # Run comprehensive benchmarks
        benchmark_results = await self.system_benchmarks.run_comprehensive_benchmark(
            test_database=test_db,
            test_images=test_images,
            test_queries=test_queries
        )
        
        # Run stress tests
        async def mock_operation():
            await asyncio.sleep(0.01)
            return {"status": "success"}
        
        stress_result = await self.system_benchmarks.component_benchmarks.load_tester.run_stress_test(
            operation_func=mock_operation,
            max_concurrent=50,
            duration_seconds=30.0
        )
        benchmark_results["stress_test"] = stress_result
        
        # Memory leak test
        memory_detector = MemoryLeakDetector(sample_interval=1.0)
        memory_detector.start()
        
        # Run operations for memory leak detection
        for _ in range(100):
            await mock_operation()
            await asyncio.sleep(0.1)
        
        memory_analysis = await memory_detector.stop()
        
        # Generate and export reports
        self.system_benchmarks.export_benchmark_results(
            output_dir=self.output_dir,
            formats=["json", "csv"]
        )
        
        # Create summary report
        summary = {
            "test_suite_completed": datetime.utcnow().isoformat(),
            "benchmark_results": {
                name: result.to_dict() for name, result in benchmark_results.items()
            },
            "memory_analysis": memory_analysis,
            "performance_summary": self._generate_performance_summary(benchmark_results)
        }
        
        summary_file = self.output_dir / f"performance_summary_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}.json"
        with open(summary_file, 'w') as f:
            json.dump(summary, f, indent=2)
        
        self.logger.log_workflow_step(
            workflow="performance_testing",
            step="full_suite_completed",
            input_data={},
            output_data={
                "summary_file": str(summary_file),
                "components_tested": len(benchmark_results)
            },
            duration_ms=0
        )
        
        return summary
    
    def _generate_performance_summary(
        self,
        benchmark_results: Dict[str, BenchmarkResult]
    ) -> Dict[str, Any]:
        """Generate performance summary from benchmark results."""
        if not benchmark_results:
            return {}
        
        # Overall metrics
        total_operations = sum(r.total_operations for r in benchmark_results.values())
        total_successful = sum(r.successful_operations for r in benchmark_results.values())
        overall_success_rate = total_successful / total_operations if total_operations > 0 else 0.0
        
        # Throughput analysis
        throughputs = [r.throughput_ops_per_second for r in benchmark_results.values()]
        avg_throughput = statistics.mean(throughputs) if throughputs else 0.0
        
        # Latency analysis
        all_latencies = []
        for result in benchmark_results.values():
            if "mean" in result.metrics:
                all_latencies.append(result.metrics["mean"])
        
        avg_latency = statistics.mean(all_latencies) if all_latencies else 0.0
        
        # Performance grades
        performance_grades = {}
        for name, result in benchmark_results.items():
            grade = self._calculate_performance_grade(result)
            performance_grades[name] = grade
        
        return {
            "overall_success_rate": overall_success_rate,
            "avg_throughput_ops_per_second": avg_throughput,
            "avg_latency_ms": avg_latency,
            "performance_grades": performance_grades,
            "recommendations": self._generate_performance_recommendations(benchmark_results)
        }
    
    def _calculate_performance_grade(self, result: BenchmarkResult) -> str:
        """Calculate performance grade for a benchmark result."""
        score = 0
        
        # Success rate (40% of grade)
        score += result.success_rate * 40
        
        # Throughput (30% of grade)
        if result.throughput_ops_per_second > 100:
            score += 30
        elif result.throughput_ops_per_second > 50:
            score += 20
        elif result.throughput_ops_per_second > 10:
            score += 10
        
        # Latency (30% of grade)
        avg_latency = result.metrics.get("mean", float('inf'))
        if avg_latency < 100:  # <100ms
            score += 30
        elif avg_latency < 500:  # <500ms
            score += 20
        elif avg_latency < 1000:  # <1s
            score += 10
        
        # Convert to letter grade
        if score >= 90:
            return "A"
        elif score >= 80:
            return "B"
        elif score >= 70:
            return "C"
        elif score >= 60:
            return "D"
        else:
            return "F"
    
    def _generate_performance_recommendations(
        self,
        benchmark_results: Dict[str, BenchmarkResult]
    ) -> List[str]:
        """Generate performance improvement recommendations."""
        recommendations = []
        
        for name, result in benchmark_results.items():
            # High latency recommendations
            if result.metrics.get("mean", 0) > 1000:
                recommendations.append(f"Consider optimizing {name} - high latency detected ({result.metrics['mean']:.0f}ms)")
            
            # Low throughput recommendations
            if result.throughput_ops_per_second < 10:
                recommendations.append(f"Consider scaling {name} - low throughput ({result.throughput_ops_per_second:.1f} ops/sec)")
            
            # High failure rate recommendations
            if result.success_rate < 0.95:
                recommendations.append(f"Investigate {name} failures - success rate only {result.success_rate:.1%}")
            
            # Resource usage recommendations
            if "cpu" in result.resource_usage:
                avg_cpu = result.resource_usage["cpu"].get("mean", 0)
                if avg_cpu > 80:
                    recommendations.append(f"High CPU usage in {name} - consider optimization")
            
            if "memory" in result.resource_usage:
                max_memory = result.resource_usage["memory"].get("max", 0)
                if max_memory > 1000:  # >1GB
                    recommendations.append(f"High memory usage in {name} - check for memory leaks")
        
        return recommendations


if __name__ == "__main__":
    # Example usage
    async def example_benchmark():
        output_dir = Path("./benchmark_results")
        runner = PerformanceTestRunner(output_dir)
        
        summary = await runner.run_full_performance_suite()
        print(json.dumps(summary, indent=2))
    
    asyncio.run(example_benchmark())
