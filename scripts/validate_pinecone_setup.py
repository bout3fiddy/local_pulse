#!/usr/bin/env python3
"""
Pinecone Setup Validation Script for De Onderbuik v3

This script validates the complete Pinecone setup including:
- API key validation
- Index existence and configuration
- Connection testing
- Basic operations (upsert, query, delete)
- Performance benchmarking

Usage:
    poetry run python scripts/validate_pinecone_setup.py [--environment dev|staging|prod] [--benchmark]

@author: De Onderbuik v3 Team
@version: 1.0.0
"""

import argparse
import asyncio
import os
import sys
import time
from typing import List, Dict, Any

import numpy as np
from dotenv import load_dotenv
from pinecone import Pinecone
import structlog

# Add the de_onderbuik_v3 directory to the path to import our modules
project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(project_root, "de_onderbuik_v3"))

from core.config.settings import Settings
from core.config.logging import setup_logging, LoggingContext


logger = structlog.get_logger(__name__)


class PineconeValidator:
    """
    Comprehensive Pinecone setup validator.
    
    This class performs various tests to ensure Pinecone is properly
    configured and working as expected for Phase 1 requirements.
    """
    
    def __init__(self, settings: Settings):
        """
        Initialize the validator with settings.
        
        @param settings: Validated settings object
        @type settings: Settings
        """
        self.settings = settings
        self.pc = Pinecone(api_key=settings.pinecone_api_key.get_secret_value())
        self.index = None
        self.logger = logger.bind(
            service="pinecone_validator",
            environment=settings.pinecone_namespace
        )
    
    async def validate_api_key(self) -> bool:
        """
        Validate that the API key is working.
        
        @return: True if API key is valid
        @rtype: bool
        """
        try:
            with LoggingContext(operation="api_key_validation"):
                self.logger.info("Validating Pinecone API key")
                
                # Try to list indexes - this requires a valid API key
                indexes = self.pc.list_indexes()
                
                self.logger.info(
                    "API key validation successful",
                    total_indexes=len(indexes.indexes)
                )
                return True
                
        except Exception as e:
            self.logger.error(
                "API key validation failed",
                error=str(e),
                error_type=type(e).__name__
            )
            return False
    
    async def validate_index_exists(self) -> bool:
        """
        Validate that the specified index exists.
        
        @return: True if index exists
        @rtype: bool
        """
        try:
            with LoggingContext(operation="index_existence_check"):
                index_name = self.settings.pinecone_index_name
                self.logger.info("Checking if index exists", index_name=index_name)
                
                indexes = self.pc.list_indexes()
                index_names = [idx.name for idx in indexes.indexes]
                
                exists = index_name in index_names
                
                if exists:
                    self.logger.info("Index exists", index_name=index_name)
                else:
                    self.logger.error("Index does not exist", index_name=index_name)
                
                return exists
                
        except Exception as e:
            self.logger.error(
                "Index existence check failed",
                error=str(e),
                error_type=type(e).__name__
            )
            return False
    
    async def validate_index_configuration(self) -> bool:
        """
        Validate that the index has the correct configuration.
        
        @return: True if configuration is correct
        @rtype: bool
        """
        try:
            with LoggingContext(operation="index_config_validation"):
                index_name = self.settings.pinecone_index_name
                self.logger.info("Validating index configuration", index_name=index_name)
                
                # Get index description
                desc = self.pc.describe_index(index_name)
                
                # Check dimensions
                if desc.dimension != self.settings.vector_dimensions:
                    self.logger.error(
                        "Dimension mismatch",
                        expected=self.settings.vector_dimensions,
                        actual=desc.dimension
                    )
                    return False
                
                # Check metric
                if desc.metric != "cosine":
                    self.logger.error(
                        "Metric mismatch",
                        expected="cosine",
                        actual=desc.metric
                    )
                    return False
                
                self.logger.info(
                    "Index configuration is correct",
                    dimensions=desc.dimension,
                    metric=desc.metric,
                    status=desc.status.state
                )
                
                return True
                
        except Exception as e:
            self.logger.error(
                "Index configuration validation failed",
                error=str(e),
                error_type=type(e).__name__
            )
            return False
    
    async def validate_basic_operations(self) -> bool:
        """
        Test basic Pinecone operations (upsert, query, delete).
        
        @return: True if all operations work correctly
        @rtype: bool
        """
        try:
            with LoggingContext(operation="basic_operations_test"):
                index_name = self.settings.pinecone_index_name
                namespace = self.settings.pinecone_namespace
                
                self.logger.info("Testing basic operations", index_name=index_name, namespace=namespace)
                
                # Connect to index
                self.index = self.pc.Index(index_name)
                
                # Generate test vectors
                test_vectors = [
                    {
                        "id": "test-vector-1",
                        "values": np.random.rand(self.settings.vector_dimensions).tolist(),
                        "metadata": {"test": True, "content": "Test document 1"}
                    },
                    {
                        "id": "test-vector-2", 
                        "values": np.random.rand(self.settings.vector_dimensions).tolist(),
                        "metadata": {"test": True, "content": "Test document 2"}
                    }
                ]
                
                # Test upsert
                self.logger.info("Testing upsert operation")
                upsert_response = self.index.upsert(
                    vectors=test_vectors,
                    namespace=namespace
                )
                
                if upsert_response.upserted_count != 2:
                    self.logger.error(
                        "Upsert failed",
                        expected_count=2,
                        actual_count=upsert_response.upserted_count
                    )
                    return False
                
                # Wait for indexing
                await asyncio.sleep(1)
                
                # Test query
                self.logger.info("Testing query operation")
                query_response = self.index.query(
                    vector=test_vectors[0]["values"],
                    top_k=2,
                    namespace=namespace,
                    include_metadata=True
                )
                
                if len(query_response.matches) == 0:
                    self.logger.error("Query returned no results")
                    return False
                
                # Test delete
                self.logger.info("Testing delete operation")
                delete_response = self.index.delete(
                    ids=["test-vector-1", "test-vector-2"],
                    namespace=namespace
                )
                
                self.logger.info(
                    "Basic operations test completed successfully",
                    upserted=upsert_response.upserted_count,
                    query_matches=len(query_response.matches)
                )
                
                return True
                
        except Exception as e:
            self.logger.error(
                "Basic operations test failed",
                error=str(e),
                error_type=type(e).__name__
            )
            return False
    
    async def benchmark_performance(self) -> Dict[str, float]:
        """
        Run performance benchmarks on the Pinecone index.
        
        @return: Dictionary with benchmark results
        @rtype: Dict[str, float]
        """
        try:
            with LoggingContext(operation="performance_benchmark"):
                self.logger.info("Starting performance benchmarks")
                
                if not self.index:
                    self.index = self.pc.Index(self.settings.pinecone_index_name)
                
                namespace = f"{self.settings.pinecone_namespace}-benchmark"
                dimensions = self.settings.vector_dimensions
                
                # Benchmark 1: Single vector upsert
                start_time = time.time()
                test_vector = {
                    "id": "benchmark-single",
                    "values": np.random.rand(dimensions).tolist(),
                    "metadata": {"benchmark": True}
                }
                self.index.upsert(vectors=[test_vector], namespace=namespace)
                single_upsert_time = (time.time() - start_time) * 1000
                
                # Benchmark 2: Batch upsert
                batch_size = 10
                batch_vectors = [
                    {
                        "id": f"benchmark-batch-{i}",
                        "values": np.random.rand(dimensions).tolist(),
                        "metadata": {"benchmark": True, "batch_id": i}
                    }
                    for i in range(batch_size)
                ]
                
                start_time = time.time()
                self.index.upsert(vectors=batch_vectors, namespace=namespace)
                batch_upsert_time = (time.time() - start_time) * 1000
                
                # Wait for indexing
                await asyncio.sleep(2)
                
                # Benchmark 3: Query performance
                query_vector = np.random.rand(dimensions).tolist()
                start_time = time.time()
                query_response = self.index.query(
                    vector=query_vector,
                    top_k=10,
                    namespace=namespace,
                    include_metadata=True
                )
                query_time = (time.time() - start_time) * 1000
                
                # Cleanup
                all_ids = ["benchmark-single"] + [f"benchmark-batch-{i}" for i in range(batch_size)]
                self.index.delete(ids=all_ids, namespace=namespace)
                
                results = {
                    "single_upsert_ms": round(single_upsert_time, 2),
                    "batch_upsert_ms": round(batch_upsert_time, 2),
                    "batch_upsert_per_vector_ms": round(batch_upsert_time / batch_size, 2),
                    "query_ms": round(query_time, 2),
                    "query_results": len(query_response.matches)
                }
                
                self.logger.info("Performance benchmarks completed", **results)
                
                return results
                
        except Exception as e:
            self.logger.error(
                "Performance benchmark failed",
                error=str(e),
                error_type=type(e).__name__
            )
            return {}
    
    async def validate_all(self, run_benchmark: bool = False) -> Dict[str, Any]:
        """
        Run all validation tests.
        
        @param run_benchmark: Whether to run performance benchmarks
        @return: Dictionary with all validation results
        @rtype: Dict[str, Any]
        """
        results = {
            "api_key_valid": False,
            "index_exists": False,
            "config_correct": False,
            "operations_work": False,
            "overall_success": False
        }
        
        try:
            with LoggingContext(operation="full_validation"):
                self.logger.info("Starting comprehensive Pinecone validation")
                
                # Run validation tests
                results["api_key_valid"] = await self.validate_api_key()
                
                if results["api_key_valid"]:
                    results["index_exists"] = await self.validate_index_exists()
                    
                    if results["index_exists"]:
                        results["config_correct"] = await self.validate_index_configuration()
                        results["operations_work"] = await self.validate_basic_operations()
                
                # Run benchmarks if requested
                if run_benchmark and all([
                    results["api_key_valid"],
                    results["index_exists"], 
                    results["config_correct"],
                    results["operations_work"]
                ]):
                    results["benchmarks"] = await self.benchmark_performance()
                
                # Overall success
                results["overall_success"] = all([
                    results["api_key_valid"],
                    results["index_exists"],
                    results["config_correct"],
                    results["operations_work"]
                ])
                
                self.logger.info(
                    "Validation completed",
                    success=results["overall_success"],
                    **{k: v for k, v in results.items() if k != "benchmarks"}
                )
                
                return results
                
        except Exception as e:
            self.logger.error(
                "Validation failed with unexpected error",
                error=str(e),
                error_type=type(e).__name__
            )
            results["error"] = str(e)
            return results


async def main():
    """
    Main function to run Pinecone validation.
    """
    parser = argparse.ArgumentParser(
        description="Validate Pinecone setup for De Onderbuik v3",
        formatter_class=argparse.RawDescriptionHelpFormatter
    )
    
    parser.add_argument(
        "--environment",
        choices=["dev", "staging", "prod"],
        default="dev",
        help="Environment to validate"
    )
    
    parser.add_argument(
        "--benchmark",
        action="store_true",
        help="Run performance benchmarks"
    )
    
    args = parser.parse_args()
    
    # Load environment variables
    load_dotenv()
    
    # Override namespace
    os.environ["PINECONE_NAMESPACE"] = args.environment
    
    try:
        # Initialize settings and logging
        settings = Settings()
        setup_logging(settings)
        
        logger.info(
            "Starting Pinecone validation",
            environment=args.environment,
            benchmark=args.benchmark
        )
        
        # Run validation
        validator = PineconeValidator(settings)
        results = await validator.validate_all(run_benchmark=args.benchmark)
        
        # Print results
        print("\n" + "="*60)
        print("PINECONE VALIDATION RESULTS")
        print("="*60)
        
        status_icon = "✅" if results["overall_success"] else "❌"
        print(f"\nOverall Status: {status_icon} {'SUCCESS' if results['overall_success'] else 'FAILED'}")
        
        print(f"\nDetailed Results:")
        print(f"  API Key Valid:      {'✅' if results['api_key_valid'] else '❌'}")
        print(f"  Index Exists:       {'✅' if results['index_exists'] else '❌'}")
        print(f"  Config Correct:     {'✅' if results['config_correct'] else '❌'}")
        print(f"  Operations Work:    {'✅' if results['operations_work'] else '❌'}")
        
        if "benchmarks" in results:
            print(f"\nPerformance Benchmarks:")
            benchmarks = results["benchmarks"]
            print(f"  Single Upsert:      {benchmarks.get('single_upsert_ms', 'N/A')} ms")
            print(f"  Batch Upsert:       {benchmarks.get('batch_upsert_ms', 'N/A')} ms")
            print(f"  Per Vector:         {benchmarks.get('batch_upsert_per_vector_ms', 'N/A')} ms")
            print(f"  Query Time:         {benchmarks.get('query_ms', 'N/A')} ms")
        
        print("\n" + "="*60)
        
        return 0 if results["overall_success"] else 1
        
    except Exception as e:
        logger.error("Validation failed", error=str(e))
        print(f"\n❌ Validation failed: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
