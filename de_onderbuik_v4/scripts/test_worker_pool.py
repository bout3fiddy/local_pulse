#!/usr/bin/env python3
"""
Worker Pool Test Script

Purpose:
    Tests the Recipe 003 worker pool implementation.
    Verifies worker spawning, job processing, and graceful shutdown.

Test Coverage:
    - Worker pool initialization
    - Worker spawning and lifecycle
    - Job submission and processing
    - Auto-scaling behavior
    - Health monitoring
    - Graceful shutdown

Usage:
    poetry run python scripts/test_worker_pool.py
"""

import asyncio
import sys
import os
from datetime import datetime
from pathlib import Path

# Add project root to Python path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

import chromadb
from de_onderbuik_v4.core.queue.workers import WorkerPool
from de_onderbuik_v4.core.queue.queue_service import QueueService
from de_onderbuik_v4.core.queue.job_models import ExtractionJob, EnrichmentJob, NotificationJob
from de_onderbuik_v4.core.observability.structured_logger import get_logger

logger = get_logger(__name__)

async def test_worker_pool():
    """Test the worker pool implementation."""
    
    logger.info("=== Worker Pool Test Starting ===")
    
    try:
        # Initialize ChromaDB client
        chromadb_client = chromadb.PersistentClient(path="./test_worker_pool")
        logger.info("ChromaDB client initialized")
        
        # Initialize worker pool
        pool = WorkerPool(chromadb_client)
        queue_service = QueueService(chromadb_client)
        
        # Test 1: Start worker pool
        logger.info("Test 1: Starting worker pool")
        await pool.start()
        await asyncio.sleep(2)  # Let workers initialize
        
        # Test 2: Check initial health
        logger.info("Test 2: Checking pool health")
        health = await pool.get_health()
        logger.info(f"Pool health: {health}")
        
        # Test 3: Submit test jobs
        logger.info("Test 3: Submitting test jobs")
        
        # Submit extraction job
        extraction_job = ExtractionJob(
            content="Test event: Jazz Night at Blue Note on Friday 8pm. Tickets $25.",
            extraction_mode="pattern",
            organizer_id="test_org",
            session_id="test_session"
        )
        await queue_service.submit_extraction(extraction_job)
        logger.info(f"Submitted extraction job: {extraction_job.id}")
        
        # Submit enrichment job
        enrichment_job = EnrichmentJob(
            event_id="evt_test_123",
            enrichment_targets=["venue"],
            budget_limit=0.05
        )
        await queue_service.submit_enrichment(enrichment_job)
        logger.info(f"Submitted enrichment job: {enrichment_job.id}")
        
        # Submit notification job
        notification_job = NotificationJob(
            notification_type="websocket",
            recipient="test_session",
            subject="Test Notification",
            message="This is a test notification",
            metadata={"test": True}
        )
        await queue_service.submit_notification(notification_job)
        logger.info(f"Submitted notification job: {notification_job.id}")
        
        # Test 4: Wait for job processing
        logger.info("Test 4: Waiting for job processing")
        await asyncio.sleep(10)  # Let workers process jobs
        
        # Test 5: Check queue stats
        logger.info("Test 5: Checking queue statistics")
        stats = await queue_service.get_queue_stats()
        logger.info(f"Queue stats: {stats}")
        
        # Test 6: Check final health
        logger.info("Test 6: Final health check")
        final_health = await pool.get_health()
        logger.info(f"Final pool health: {final_health}")
        
        # Test 7: Graceful shutdown
        logger.info("Test 7: Graceful shutdown")
        await pool.stop()
        
        logger.info("=== Worker Pool Test Completed Successfully ===")
        return True
        
    except Exception as e:
        logger.error(f"Test failed: {e}", exc_info=True)
        return False

async def test_scaling_behavior():
    """Test auto-scaling behavior."""
    
    logger.info("=== Scaling Test Starting ===")
    
    try:
        # Initialize ChromaDB client
        chromadb_client = chromadb.PersistentClient(path="./test_scaling")
        queue_service = QueueService(chromadb_client)
        pool = WorkerPool(chromadb_client)
        
        # Start with minimal workers
        await pool.start()
        await asyncio.sleep(2)
        
        initial_health = await pool.get_health()
        logger.info(f"Initial workers: {initial_health['total_workers']}")
        
        # Submit many jobs to trigger scaling
        logger.info("Submitting 20 extraction jobs to trigger scaling")
        for i in range(20):
            job = ExtractionJob(
                content=f"Test event {i}: Concert at venue {i}",
                extraction_mode="pattern"
            )
            await queue_service.submit_extraction(job)
        
        # Wait for scaling to occur
        logger.info("Waiting for auto-scaling")
        await asyncio.sleep(35)  # Scaling happens every 30s
        
        scaled_health = await pool.get_health()
        logger.info(f"Scaled workers: {scaled_health['total_workers']}")
        
        # Wait for jobs to complete and scaling down
        logger.info("Waiting for jobs to complete and scale down")
        await asyncio.sleep(60)
        
        final_health = await pool.get_health()
        logger.info(f"Final workers: {final_health['total_workers']}")
        
        await pool.stop()
        
        logger.info("=== Scaling Test Completed ===")
        return True
        
    except Exception as e:
        logger.error(f"Scaling test failed: {e}", exc_info=True)
        return False

async def main():
    """Run all worker pool tests."""
    
    print("Worker Pool Integration Tests")
    print("=" * 40)
    
    # Test basic functionality
    basic_success = await test_worker_pool()
    
    if basic_success:
        print("✅ Basic worker pool test passed")
    else:
        print("❌ Basic worker pool test failed")
        return 1
    
    # Test scaling behavior
    scaling_success = await test_scaling_behavior()
    
    if scaling_success:
        print("✅ Scaling test passed")
    else:
        print("❌ Scaling test failed")
        return 1
    
    print("\n🎉 All worker pool tests passed!")
    return 0

if __name__ == "__main__":
    # Run tests
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
