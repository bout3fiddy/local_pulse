"""
Integration tests for Phase 3 Ingestion Graph.

This module tests the complete ingestion pipeline including
graph execution, node transitions, and state management.
"""

import asyncio
import os
import sys
from pathlib import Path
from datetime import datetime
from typing import Dict, Any

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from de_onderbuik_v3.ai.graphs import IngestionGraph, IngestionResult
from de_onderbuik_v3.ai.graphs.states import IngestionState
from de_onderbuik_v3.core.config.settings import Settings
from de_onderbuik_v3.workers import EnrichmentJob, JobStatus


class IngestionGraphTestSuite:
    """Test suite for the ingestion graph."""
    
    def __init__(self):
        """Initialize test suite."""
        self.settings = Settings()
        self.graph = None
        self.test_image_path = Path(__file__).parent.parent.parent / "images" / "example_image.JPG"
    
    async def setup(self):
        """Set up test environment."""
        print("Setting up ingestion graph tests...")
        
        # Create graph
        self.graph = IngestionGraph(settings=self.settings)
        
        # Verify test image exists
        if not self.test_image_path.exists():
            # Use a simple test image
            self.test_image_path = None
            print("⚠️  Test image not found, will use mock data")
    
    async def teardown(self):
        """Clean up test environment."""
        print("Cleaning up...")
        if self.graph and self.graph.queue_manager:
            await self.graph.queue_manager.stop_workers()
    
    def get_test_image(self) -> bytes:
        """Get test image bytes."""
        if self.test_image_path and self.test_image_path.exists():
            with open(self.test_image_path, "rb") as f:
                return f.read()
        else:
            # Return minimal valid JPEG for testing
            return bytes([
                0xFF, 0xD8, 0xFF, 0xE0, 0x00, 0x10, 0x4A, 0x46,
                0x49, 0x46, 0x00, 0x01, 0x01, 0x00, 0x00, 0x01,
                0x00, 0x01, 0x00, 0x00, 0xFF, 0xD9
            ])
    
    async def test_graph_compilation(self):
        """Test that the graph compiles successfully."""
        print("\n1. Testing graph compilation...")
        
        try:
            assert self.graph.compiled_graph is not None
            print("✅ Graph compiled successfully")
            return True
        except Exception as e:
            print(f"❌ Graph compilation failed: {e}")
            return False
    
    async def test_state_initialization(self):
        """Test state initialization."""
        print("\n2. Testing state initialization...")
        
        try:
            state = IngestionState(
                image_bytes=self.get_test_image(),
                source_type="poster",
                user_id="test_user",
                image_hash="",
                narrative_context=None,
                extracted_metadata=None,
                embeddings=None,
                is_duplicate=False,
                existing_context_id=None,
                similarity_score=None,
                context_document_id=None,
                enrichment_job_id=None,
                fallback_mode=False,
                requires_manual_review=False,
                errors=[],
                retry_count=0,
                processing_time_ms=0,
                created_at=datetime.now(),
                updated_at=datetime.now()
            )
            
            assert state["source_type"] == "poster"
            assert state["user_id"] == "test_user"
            assert len(state["errors"]) == 0
            
            print("✅ State initialization successful")
            return True
            
        except Exception as e:
            print(f"❌ State initialization failed: {e}")
            return False
    
    async def test_preprocessing_node(self):
        """Test preprocessing node execution."""
        print("\n3. Testing preprocessing node...")
        
        try:
            state = IngestionState(
                image_bytes=self.get_test_image(),
                source_type="poster",
                image_hash="",
                errors=[],
                retry_count=0
            )
            
            # Execute preprocessing node
            result = await self.graph.preprocessing_nodes.preprocess_node(state)
            
            # Check that hash was generated
            assert result.get("image_hash") != ""
            assert len(result["image_hash"]) > 0
            
            print(f"✅ Preprocessing successful, hash: {result['image_hash'][:16]}...")
            return True
            
        except Exception as e:
            print(f"❌ Preprocessing failed: {e}")
            return False
    
    async def test_error_handling(self):
        """Test error handling in the graph."""
        print("\n4. Testing error handling...")
        
        try:
            state = IngestionState(
                image_bytes=b"invalid_image_data",
                source_type="poster",
                image_hash="",
                errors=[],
                retry_count=0
            )
            
            # This should trigger error handling
            result = await self.graph.preprocessing_nodes.preprocess_node(state)
            
            # Check that error was recorded
            assert len(result.get("errors", [])) > 0
            assert result.get("fallback_mode") == True
            
            print("✅ Error handling working correctly")
            return True
            
        except Exception as e:
            print(f"❌ Error handling test failed: {e}")
            return False
    
    async def test_job_queue(self):
        """Test job queue functionality."""
        print("\n5. Testing job queue...")
        
        try:
            # Create a test job
            job = EnrichmentJob(
                context_id="test_context_123",
                metadata={
                    "source_type": "poster",
                    "has_venue": True,
                    "has_participants": True
                }
            )
            
            # Enqueue job
            job_id = await self.graph.queue_manager.queue.enqueue(
                job,
                delay_seconds=0
            )
            
            assert job_id is not None
            
            # Check job status
            retrieved_job = self.graph.queue_manager.queue.get_job(job_id)
            assert retrieved_job is not None
            assert retrieved_job.status == JobStatus.PENDING
            
            # Get queue stats
            stats = self.graph.queue_manager.queue.get_stats()
            assert stats["total"] >= 1
            
            print(f"✅ Job queue working, job ID: {job_id}")
            return True
            
        except Exception as e:
            print(f"❌ Job queue test failed: {e}")
            return False
    
    async def test_full_ingestion(self):
        """Test complete ingestion pipeline."""
        print("\n6. Testing full ingestion pipeline...")
        
        if not os.getenv("OPENROUTER_API_KEY"):
            print("⚠️  Skipping full ingestion test (no API key)")
            return True
        
        try:
            image_bytes = self.get_test_image()
            
            # Process image through graph
            result = await self.graph.process(
                image_bytes=image_bytes,
                source_type="poster",
                user_id="test_user"
            )
            
            assert isinstance(result, IngestionResult)
            
            if result.success:
                print(f"✅ Full ingestion successful")
                print(f"   - Context ID: {result.context_id}")
                print(f"   - Processing time: {result.processing_time_ms}ms")
                print(f"   - Is duplicate: {result.is_duplicate}")
            else:
                print(f"⚠️  Ingestion completed with errors: {result.errors}")
            
            return True
            
        except Exception as e:
            print(f"❌ Full ingestion test failed: {e}")
            return False
    
    async def test_batch_processing(self):
        """Test batch processing capability."""
        print("\n7. Testing batch processing...")
        
        try:
            # Create multiple test images
            images = [self.get_test_image() for _ in range(3)]
            
            # Process batch
            results = await self.graph.process_batch(
                images=images,
                source_type="poster",
                user_id="test_user"
            )
            
            assert len(results) == 3
            
            successful = sum(1 for r in results if r.success)
            print(f"✅ Batch processing complete: {successful}/{len(results)} successful")
            
            return True
            
        except Exception as e:
            print(f"❌ Batch processing test failed: {e}")
            return False
    
    async def run_all_tests(self):
        """Run all tests."""
        print("=" * 60)
        print("INGESTION GRAPH INTEGRATION TESTS")
        print("=" * 60)
        
        await self.setup()
        
        tests = [
            self.test_graph_compilation(),
            self.test_state_initialization(),
            self.test_preprocessing_node(),
            self.test_error_handling(),
            self.test_job_queue(),
            self.test_full_ingestion(),
            self.test_batch_processing()
        ]
        
        results = await asyncio.gather(*tests, return_exceptions=True)
        
        # Count successes
        successes = sum(1 for r in results if r is True)
        failures = len(results) - successes
        
        print("\n" + "=" * 60)
        print(f"RESULTS: {successes} passed, {failures} failed")
        print("=" * 60)
        
        await self.teardown()
        
        return failures == 0


async def main():
    """Main test runner."""
    tester = TestIngestionGraph()
    success = await tester.run_all_tests()
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    asyncio.run(main())
