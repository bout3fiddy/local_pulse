"""
Test fixtures and utilities for De Onderbuik v2 testing.

This module provides reusable test fixtures, utilities, and mock objects
for comprehensive testing of the De Onderbuik v2 system.
"""

import pytest
import tempfile
import asyncio
from pathlib import Path
from PIL import Image, ImageDraw
from unittest.mock import Mock, AsyncMock
from datetime import datetime, timedelta
from typing import Dict, List, Any, Optional, Tuple

from .mock_database import MockEventGenerator, LocalTestDatabase
import sys
from pathlib import Path
sys.path.append(str(Path(__file__).parent.parent.parent))

from utils.logging_config import get_logger
from utils.cost_tracker import CostTracker


# Global test configuration
TEST_CONFIG = {
    "default_event_count": 50,
    "default_seed": 42,
    "test_image_size": (400, 300),
    "mock_api_latency": 0.1,  # seconds
    "mock_api_cost": 0.001    # USD
}


@pytest.fixture(scope="session")
def test_config():
    """Provide test configuration."""
    return TEST_CONFIG


@pytest.fixture(scope="session")
def event_loop():
    """Create event loop for async tests."""
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


# Database fixtures
@pytest.fixture
def mock_event_generator():
    """Provide MockEventGenerator with consistent seed."""
    return MockEventGenerator(seed=TEST_CONFIG["default_seed"])


@pytest.fixture
def empty_test_database():
    """Provide empty test database."""
    return LocalTestDatabase()


@pytest.fixture
def seeded_test_database():
    """Provide test database with seeded data."""
    db = LocalTestDatabase()
    db.seed_data(
        event_count=TEST_CONFIG["default_event_count"],
        seed=TEST_CONFIG["default_seed"]
    )
    return db


@pytest.fixture
def large_test_database():
    """Provide large test database for performance testing."""
    db = LocalTestDatabase()
    db.seed_data(event_count=500, seed=TEST_CONFIG["default_seed"])
    return db


# Image fixtures
@pytest.fixture
def test_image():
    """Create simple test image."""
    img = Image.new('RGB', TEST_CONFIG["test_image_size"], color='white')
    draw = ImageDraw.Draw(img)
    draw.rectangle([50, 50, 350, 250], outline='black', width=2)
    draw.text((100, 100), "TEST EVENT", fill='black')
    return img


@pytest.fixture
def poster_image():
    """Create realistic poster-like test image."""
    img = Image.new('RGB', (600, 800), color='white')
    draw = ImageDraw.Draw(img)
    
    # Draw poster elements
    draw.rectangle([25, 25, 575, 775], outline='black', width=5)
    draw.text((50, 100), "MARTIN GARRIX", fill='black')
    draw.text((50, 200), "LIVE AT PARADISO", fill='black')
    draw.text((50, 300), "MARCH 15, 2024 - 20:00", fill='black')
    draw.text((50, 400), "TICKETS FROM €45", fill='black')
    draw.text((50, 500), "AMSTERDAM", fill='black')
    
    return img


@pytest.fixture
def batch_test_images():
    """Create batch of test images for load testing."""
    images = []
    for i in range(10):
        img = Image.new('RGB', (300, 200), color=(i*25, 100, 150))
        draw = ImageDraw.Draw(img)
        draw.text((50, 50), f"Event {i+1}", fill='white')
        draw.text((50, 100), f"Venue {i+1}", fill='white')
        images.append(img)
    return images


@pytest.fixture
def temp_image_files(test_image, poster_image):
    """Create temporary image files."""
    with tempfile.TemporaryDirectory() as temp_dir:
        temp_path = Path(temp_dir)
        
        # Save test images
        test_path = temp_path / "test_image.jpg"
        poster_path = temp_path / "poster_image.jpg"
        
        test_image.save(test_path, format='JPEG', quality=90)
        poster_image.save(poster_path, format='JPEG', quality=90)
        
        yield {
            "test_image": test_path,
            "poster_image": poster_path,
            "temp_dir": temp_path
        }


# Service mocks
@pytest.fixture
def mock_logger():
    """Provide mock logger."""
    logger = Mock()
    logger.log_workflow_step = Mock()
    logger.log_error = Mock()
    logger.log_api_call = Mock()
    logger.log_llm_interaction = Mock()
    return logger


@pytest.fixture
def mock_cost_tracker():
    """Provide mock cost tracker."""
    tracker = Mock()
    tracker.track_openrouter_usage = Mock(return_value=0.001)
    tracker.track_search_api = Mock(return_value=0.005)
    tracker.track_firestore_operation = Mock(return_value=0.0001)
    tracker.get_request_cost = Mock(return_value={"total_cost_usd": 0.01})
    return tracker


@pytest.fixture
def mock_openrouter_client():
    """Provide mock OpenRouter client."""
    client = Mock()
    
    # Mock chat completion
    async def mock_chat_completion(*args, **kwargs):
        await asyncio.sleep(TEST_CONFIG["mock_api_latency"])
        return {
            "choices": [{
                "message": {
                    "content": json.dumps({
                        "entities": [
                            {"name": "Test Artist", "type": "PERSON", "role": "performer"},
                            {"name": "Test Venue", "type": "ORGANIZATION", "role": "venue"}
                        ]
                    })
                }
            }],
            "usage": {
                "prompt_tokens": 100,
                "completion_tokens": 50,
                "total_tokens": 150
            }
        }
    
    client.chat_completion = AsyncMock(side_effect=mock_chat_completion)
    return client


@pytest.fixture
def mock_tavily_client():
    """Provide mock Tavily search client."""
    client = Mock()
    
    async def mock_search(*args, **kwargs):
        await asyncio.sleep(TEST_CONFIG["mock_api_latency"])
        return {
            "results": [
                {
                    "title": "Mock Search Result 1",
                    "url": "https://example.com/result1",
                    "snippet": "This is a mock search result snippet",
                    "score": 0.95
                },
                {
                    "title": "Mock Search Result 2", 
                    "url": "https://example.com/result2",
                    "snippet": "Another mock search result",
                    "score": 0.85
                }
            ]
        }
    
    client.search = AsyncMock(side_effect=mock_search)
    return client


@pytest.fixture
def mock_replicate_client():
    """Provide mock Replicate client."""
    client = Mock()
    
    async def mock_run(*args, **kwargs):
        await asyncio.sleep(TEST_CONFIG["mock_api_latency"] * 2)  # Object detection is slower
        return [
            {
                "bbox": [100, 100, 300, 200],
                "confidence": 0.85,
                "label": "poster"
            },
            {
                "bbox": [150, 150, 250, 180],
                "confidence": 0.75,
                "label": "text"
            }
        ]
    
    client.run = AsyncMock(side_effect=mock_run)
    return client


# Test data fixtures
@pytest.fixture
def sample_entities():
    """Provide sample entity data for testing."""
    return [
        {
            "name": "Martin Garrix",
            "type": "PERSON",
            "role": "performer",
            "confidence": 0.95,
            "metadata": {
                "genre": "progressive_house",
                "spotify_id": "60d24wfXkVzDSfLS6hyCjZ"
            }
        },
        {
            "name": "Paradiso",
            "type": "ORGANIZATION", 
            "role": "venue",
            "confidence": 0.90,
            "metadata": {
                "capacity": 1500,
                "city": "Amsterdam"
            }
        },
        {
            "name": "Amsterdam",
            "type": "LOCATION",
            "role": "event_location",
            "confidence": 0.85,
            "metadata": {
                "country": "Netherlands",
                "region": "Noord-Holland"
            }
        }
    ]


@pytest.fixture
def sample_event_data():
    """Provide sample event data for testing."""
    return {
        "event_name": "Martin Garrix Live",
        "event_date": "2024-03-15T20:00:00Z",
        "event_description": "Electronic music event featuring Martin Garrix",
        "event_category": "music",
        "venue_name": "Paradiso",
        "venue_city": "Amsterdam",
        "venue_address": "Weteringschans 6-8, Amsterdam",
        "price_amount": 45.0,
        "price_currency": "EUR",
        "entities": [
            {"name": "Martin Garrix", "type": "PERSON", "role": "performer"},
            {"name": "Paradiso", "type": "ORGANIZATION", "role": "venue"}
        ]
    }


@pytest.fixture
def sample_query_test_cases():
    """Provide sample query test cases."""
    return [
        {
            "query": "Electronic music events in Amsterdam",
            "expected_intent": "semantic",
            "relevant_event_ids": ["event_001", "event_002", "event_003"],
            "expected_result_count": 3
        },
        {
            "query": "Events under €30 this weekend",
            "expected_intent": "structured",
            "filters": {"max_price": 30},
            "expected_result_count": 5
        },
        {
            "query": "What's Martin Garrix's Spotify ID?",
            "expected_intent": "entity_lookup",
            "entity_name": "Martin Garrix",
            "metadata_field": "spotify_id",
            "expected_value": "60d24wfXkVzDSfLS6hyCjZ"
        }
    ]


# Utility functions for tests
class TestUtils:
    """Utility functions for testing."""
    
    @staticmethod
    def create_test_prompt(
        name: str,
        version: str = "1.0",
        system_template: str = "You are a test assistant.",
        user_template: str = "{{ user_input }}",
        variables: Optional[List[Dict[str, Any]]] = None
    ) -> Dict[str, Any]:
        """Create a test prompt template."""
        return {
            "version": version,
            "description": f"Test prompt: {name}",
            "system": system_template,
            "user": user_template,
            "variables": variables or [
                {"name": "user_input", "type": "string", "default": ""}
            ],
            "examples": [
                {"input": "test", "output": "response"}
            ]
        }
    
    @staticmethod
    def assert_valid_event_structure(event_data: Dict[str, Any]):
        """Assert that event data has valid structure."""
        required_fields = [
            "event_name", "venue_name", "venue_city", 
            "price_amount", "entities"
        ]
        
        for field in required_fields:
            assert field in event_data, f"Missing required field: {field}"
        
        assert isinstance(event_data["entities"], list)
        assert len(event_data["entities"]) > 0
        
        for entity in event_data["entities"]:
            assert "name" in entity
            assert "type" in entity
            assert "role" in entity
    
    @staticmethod
    def assert_valid_metrics(metrics: Dict[str, float]):
        """Assert that metrics have valid values."""
        for metric_name, value in metrics.items():
            assert isinstance(value, (int, float)), f"Metric {metric_name} must be numeric"
            assert value >= 0, f"Metric {metric_name} must be non-negative"
            
            # Specific validations
            if "rate" in metric_name or "accuracy" in metric_name:
                assert 0 <= value <= 1, f"Rate/accuracy metric {metric_name} must be between 0 and 1"
            
            if "cost" in metric_name:
                assert value < 10, f"Cost metric {metric_name} seems too high: {value}"
    
    @staticmethod
    def generate_ground_truth_entities(event_text: str) -> List[Dict[str, Any]]:
        """Generate ground truth entities for testing (simplified)."""
        # This would normally be manually annotated data
        # For testing, we create deterministic ground truth
        
        ground_truth = []
        
        # Simple pattern matching for test purposes
        if "martin garrix" in event_text.lower():
            ground_truth.append({
                "name": "Martin Garrix",
                "type": "PERSON",
                "role": "performer"
            })
        
        if "paradiso" in event_text.lower():
            ground_truth.append({
                "name": "Paradiso",
                "type": "ORGANIZATION",
                "role": "venue"
            })
        
        if "amsterdam" in event_text.lower():
            ground_truth.append({
                "name": "Amsterdam",
                "type": "LOCATION",
                "role": "event_location"
            })
        
        return ground_truth
    
    @staticmethod
    def create_performance_test_data(
        operation_count: int = 100,
        latency_range: Tuple[float, float] = (50, 200),
        success_rate: float = 0.95
    ) -> List[Dict[str, Any]]:
        """Create performance test data."""
        import random
        
        test_data = []
        for i in range(operation_count):
            latency = random.uniform(latency_range[0], latency_range[1])
            success = random.random() < success_rate
            cost = random.uniform(0.001, 0.005)
            
            test_data.append({
                "operation_id": f"op_{i:04d}",
                "latency_ms": latency,
                "success": success,
                "cost_usd": cost,
                "timestamp": datetime.utcnow() - timedelta(minutes=i)
            })
        
        return test_data


@pytest.fixture
def test_utils():
    """Provide TestUtils class."""
    return TestUtils


# Mock service fixtures
@pytest.fixture
def mock_services():
    """Provide collection of mock services."""
    return {
        "openrouter": Mock(),
        "tavily": Mock(),
        "replicate": Mock(),
        "firestore": Mock()
    }


@pytest.fixture
async def mock_workflow_environment(
    seeded_test_database,
    mock_logger,
    mock_cost_tracker,
    mock_services
):
    """Provide complete mock environment for workflow testing."""
    return {
        "database": seeded_test_database,
        "logger": mock_logger,
        "cost_tracker": mock_cost_tracker,
        "services": mock_services,
        "config": TEST_CONFIG
    }


# Performance testing fixtures
@pytest.fixture
def performance_monitor():
    """Provide performance monitoring utilities."""
    
    class PerformanceMonitor:
        def __init__(self):
            self.start_time = None
            self.measurements = []
        
        def start(self):
            self.start_time = time.time()
        
        def record(self, operation: str, **kwargs):
            if self.start_time:
                duration = time.time() - self.start_time
                self.measurements.append({
                    "operation": operation,
                    "duration": duration,
                    "timestamp": datetime.utcnow().isoformat(),
                    **kwargs
                })
                self.start_time = time.time()  # Reset for next measurement
        
        def get_stats(self) -> Dict[str, Any]:
            if not self.measurements:
                return {}
            
            durations = [m["duration"] for m in self.measurements]
            return {
                "total_operations": len(self.measurements),
                "total_duration": sum(durations),
                "avg_duration": statistics.mean(durations),
                "min_duration": min(durations),
                "max_duration": max(durations),
                "measurements": self.measurements
            }
    
    return PerformanceMonitor()


# Test data validation fixtures
@pytest.fixture
def validation_schemas():
    """Provide validation schemas for test data."""
    return {
        "entity": {
            "type": "object",
            "required": ["name", "type", "role"],
            "properties": {
                "name": {"type": "string", "minLength": 1},
                "type": {"type": "string", "enum": ["PERSON", "ORGANIZATION", "LOCATION", "EVENT", "DATE", "GENRE"]},
                "role": {"type": "string"},
                "confidence": {"type": "number", "minimum": 0, "maximum": 1}
            }
        },
        "event": {
            "type": "object",
            "required": ["event_name", "venue_name", "entities"],
            "properties": {
                "event_name": {"type": "string", "minLength": 1},
                "venue_name": {"type": "string", "minLength": 1},
                "venue_city": {"type": "string"},
                "price_amount": {"type": "number", "minimum": 0},
                "entities": {
                    "type": "array",
                    "minItems": 1,
                    "items": {"$ref": "#/definitions/entity"}
                }
            }
        }
    }


# Benchmark fixtures
@pytest.fixture
def benchmark_config():
    """Provide benchmark configuration."""
    return {
        "image_processing": {
            "max_latency_ms": 5000,
            "max_cost_per_image": 0.01,
            "min_accuracy": 0.8
        },
        "entity_extraction": {
            "max_latency_ms": 2000,
            "max_cost_per_extraction": 0.005,
            "min_f1_score": 0.75
        },
        "query_processing": {
            "max_latency_ms": 1000,
            "max_cost_per_query": 0.002,
            "min_relevance_score": 0.7
        },
        "enrichment": {
            "max_latency_ms": 10000,
            "max_cost_per_enrichment": 0.02,
            "min_completeness": 0.8
        }
    }


# Error simulation fixtures
@pytest.fixture
def error_simulator():
    """Provide error simulation utilities."""
    
    class ErrorSimulator:
        def __init__(self):
            self.failure_rate = 0.0
            self.failure_types = ["timeout", "api_error", "parse_error", "network_error"]
        
        def set_failure_rate(self, rate: float):
            self.failure_rate = max(0.0, min(1.0, rate))
        
        def should_fail(self) -> bool:
            return random.random() < self.failure_rate
        
        def get_random_error(self) -> Exception:
            error_type = random.choice(self.failure_types)
            
            if error_type == "timeout":
                return TimeoutError("Simulated timeout error")
            elif error_type == "api_error":
                return Exception("Simulated API error")
            elif error_type == "parse_error":
                return ValueError("Simulated parse error")
            else:
                return ConnectionError("Simulated network error")
    
    import random
    return ErrorSimulator()


# Async test utilities
@pytest.fixture
def async_test_runner():
    """Provide async test runner utilities."""
    
    class AsyncTestRunner:
        @staticmethod
        async def run_with_timeout(coro, timeout_seconds: float = 30.0):
            """Run coroutine with timeout."""
            try:
                return await asyncio.wait_for(coro, timeout=timeout_seconds)
            except asyncio.TimeoutError:
                raise TimeoutError(f"Operation timed out after {timeout_seconds} seconds")
        
        @staticmethod
        async def run_concurrent(coros: List, max_concurrent: int = 10):
            """Run coroutines concurrently with concurrency limit."""
            semaphore = asyncio.Semaphore(max_concurrent)
            
            async def limited_coro(coro):
                async with semaphore:
                    return await coro
            
            return await asyncio.gather(*[limited_coro(coro) for coro in coros])
        
        @staticmethod
        async def measure_async_performance(coro, iterations: int = 10):
            """Measure performance of async operation."""
            latencies = []
            
            for _ in range(iterations):
                start_time = time.time()
                await coro
                end_time = time.time()
                latencies.append((end_time - start_time) * 1000)  # Convert to ms
            
            return {
                "mean_latency_ms": statistics.mean(latencies),
                "median_latency_ms": statistics.median(latencies),
                "min_latency_ms": min(latencies),
                "max_latency_ms": max(latencies),
                "std_latency_ms": statistics.stdev(latencies) if len(latencies) > 1 else 0.0
            }
    
    return AsyncTestRunner


# Test result collectors
@pytest.fixture
def test_result_collector():
    """Provide test result collection utilities."""
    
    class TestResultCollector:
        def __init__(self):
            self.results = []
            self.start_time = datetime.utcnow()
        
        def add_result(
            self,
            test_name: str,
            component: str,
            success: bool,
            metrics: Dict[str, float],
            metadata: Optional[Dict[str, Any]] = None
        ):
            self.results.append({
                "test_name": test_name,
                "component": component,
                "success": success,
                "metrics": metrics,
                "metadata": metadata or {},
                "timestamp": datetime.utcnow().isoformat()
            })
        
        def get_summary(self) -> Dict[str, Any]:
            if not self.results:
                return {"total_tests": 0}
            
            total_tests = len(self.results)
            successful_tests = sum(1 for r in self.results if r["success"])
            
            return {
                "total_tests": total_tests,
                "successful_tests": successful_tests,
                "success_rate": successful_tests / total_tests,
                "duration": (datetime.utcnow() - self.start_time).total_seconds(),
                "components_tested": list(set(r["component"] for r in self.results))
            }
        
        def export_results(self, output_path: Path):
            """Export results to JSON file."""
            with open(output_path, 'w') as f:
                json.dump({
                    "summary": self.get_summary(),
                    "results": self.results
                }, f, indent=2)
    
    return TestResultCollector()


__all__ = [
    "TEST_CONFIG",
    "mock_event_generator",
    "empty_test_database", 
    "seeded_test_database",
    "large_test_database",
    "test_image",
    "poster_image",
    "batch_test_images",
    "temp_image_files",
    "mock_logger",
    "mock_cost_tracker",
    "mock_openrouter_client",
    "mock_tavily_client",
    "mock_replicate_client",
    "sample_entities",
    "sample_event_data",
    "sample_query_test_cases",
    "test_utils",
    "mock_services",
    "mock_workflow_environment",
    "performance_monitor",
    "validation_schemas",
    "benchmark_config",
    "error_simulator",
    "async_test_runner",
    "test_result_collector",
    "TestUtils"
]
