#!/usr/bin/env python3
"""
Comprehensive Logging Test - Verify Rich Logging System

Purpose:
    Test script to verify that the comprehensive rich logging system
    works correctly across all components with full request/response tracking.

Critical Components:
    - LoggerSetup verification
    - API call logging test
    - Database operation logging test
    - Enrichment process logging test
    - Queue operation logging test
    - Error handling logging test

Navigation Guide:
    1. Run this script to test logging system
    2. Check console output for rich formatting
    3. Check log files for JSON structured output
    4. Verify correlation ID propagation

Design Decisions:
    - Standalone test script for easy verification
    - Tests all major logging scenarios
    - Includes performance and cost tracking
    - Demonstrates comprehensive request/response logging

Example Usage:
    python de_onderbuik_v4/test_comprehensive_logging.py

Performance Notes:
    - Test execution: 5-10 seconds
    - Log file generation: ~1MB for full test
    - Console output: Rich formatted with colors
"""

import asyncio
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

# Add the project root to the path
sys.path.insert(0, str(Path(__file__).parent.parent))

# Import the rich logging system
from de_onderbuik_v4.core.observability.rich_logger import (
    LoggerSetup,
    get_rich_logger,
    set_correlation_id,
    set_session_id,
    set_user_id,
    ComprehensiveLogger,
    LoggingContextManager
)

async def test_basic_logging():
    """Test basic logging functionality."""
    logger = get_rich_logger("test.basic")
    
    logger.info("🧪 Testing basic logging functionality")
    logger.debug("Debug message with details", extra={"test_id": "basic_001"})
    logger.warning("Warning message", extra={"warning_type": "test"})
    
    try:
        raise ValueError("Test error for logging")
    except Exception as e:
        logger.error("Error handling test", exc_info=True)

async def test_context_management():
    """Test correlation ID and context management."""
    logger = get_rich_logger("test.context")
    
    with LoggingContextManager(
        correlation_id="test-123",
        session_id="session-456", 
        user_id="user-789",
        cost_usd=0.001
    ):
        logger.info("🔗 Testing context management")
        logger.info("Message with full context", 
                   extra={"operation": "context_test", "data": {"key": "value"}})

async def test_api_logging():
    """Test comprehensive API call logging."""
    logger = get_rich_logger("test.api")
    
    # Simulate API request
    request_data = {
        "model": "google/gemini-2.5-flash-lite",
        "messages": [
            {"role": "system", "content": "Extract event information"},
            {"role": "user", "content": "Jazz concert at Paradiso tonight"}
        ],
        "temperature": 0.1,
        "max_tokens": 2000
    }
    
    response_data = {
        "choices": [
            {
                "message": {
                    "content": '{"event_name": "Jazz Concert", "venue_name": "Paradiso", "date": "2025-09-15"}'
                }
            }
        ],
        "usage": {
            "prompt_tokens": 50,
            "completion_tokens": 30,
            "total_tokens": 80
        }
    }
    
    # Log API request and response
    ComprehensiveLogger.log_api_request(
        logger, "POST", "https://openrouter.ai/api/v1/chat/completions",
        headers={"Authorization": "Bearer sk-test123", "Content-Type": "application/json"},
        payload=request_data
    )
    
    ComprehensiveLogger.log_api_response(
        logger, "POST", "https://openrouter.ai/api/v1/chat/completions",
        status_code=200, response_data=response_data, duration_ms=1500, cost_usd=0.0008
    )

async def test_enrichment_logging():
    """Test enrichment process logging with before/after data."""
    logger = get_rich_logger("test.enrichment")
    
    before_data = {
        "event_name": "Jazz Concert",
        "venue_name": "Paradiso",
        "date": "2025-09-15"
    }
    
    after_data = {
        "event_name": "Jazz Concert",
        "venue_name": "Paradiso", 
        "date": "2025-09-15",
        "venue_rating": 4.5,
        "venue_address": "Weteringschans 6-8, Amsterdam",
        "venue_capacity": 1500,
        "venue_phone": "+31 20 626 4521",
        "venue_website": "https://paradiso.nl",
        "enrichment_source": "google_places",
        "enrichment_confidence": 0.95
    }
    
    ComprehensiveLogger.log_enrichment_process(
        logger, "Paradiso", "venue", before_data, after_data,
        "google_places", 0.95, 0.017
    )

async def test_database_logging():
    """Test database operation logging."""
    logger = get_rich_logger("test.database")
    
    # Simulate database query
    query = {
        "query_texts": ["jazz concert tonight"],
        "n_results": 5,
        "where": {"city": "Amsterdam"}
    }
    
    results = {
        "ids": [["evt_001", "evt_002", "evt_003"]],
        "metadatas": [[
            {"event_name": "Jazz Night", "venue": "Paradiso", "date": "2025-09-15"},
            {"event_name": "Blues Evening", "venue": "Concertgebouw", "date": "2025-09-16"},
            {"event_name": "Funk Session", "venue": "Melkweg", "date": "2025-09-17"}
        ]],
        "documents": [["Jazz night description", "Blues evening info", "Funk session details"]],
        "distances": [[0.2, 0.3, 0.4]]
    }
    
    ComprehensiveLogger.log_database_query(
        logger, "semantic_search", "events", query, results, 150, 3
    )

async def test_job_processing_logging():
    """Test job processing logging."""
    logger = get_rich_logger("test.jobs")
    
    job_payload = {
        "content": "Jazz concert at Paradiso tonight, doors 20:00, show 21:00. Tickets €25.",
        "content_type": "text",
        "extraction_mode": "auto",
        "session_id": "session_123",
        "organizer_id": "org_456"
    }
    
    job_result = {
        "event_id": "evt_789",
        "extracted": {
            "event_name": "Jazz Concert",
            "venue_name": "Paradiso",
            "date": "2025-09-15",
            "time": "21:00",
            "price": 25.0
        },
        "confidence": 0.92,
        "narrative": "Jazz concert at Paradiso tonight featuring live music"
    }
    
    ComprehensiveLogger.log_job_processing(
        logger, "job_789", "extraction", job_payload, job_result, 2500, True
    )

async def test_extraction_logging():
    """Test extraction process logging."""
    logger = get_rich_logger("test.extraction")
    
    content_preview = "Jazz concert at Paradiso tonight, doors 20:00, show 21:00. Tickets €25."
    extracted_data = {
        "event_name": "Jazz Concert",
        "venue_name": "Paradiso",
        "date": "2025-09-15",
        "time": "21:00",
        "price": 25.0,
        "description": "Live jazz performance",
        "genre": "jazz"
    }
    
    ComprehensiveLogger.log_extraction_process(
        logger, "text", content_preview, extracted_data, 0.92, "google/gemini-2.5-flash-lite", 0.001
    )

async def test_cache_logging():
    """Test cache operation logging."""
    logger = get_rich_logger("test.cache")
    
    cache_data = {
        "venue_name": "Paradiso",
        "rating": 4.5,
        "address": "Weteringschans 6-8, Amsterdam",
        "cached_at": datetime.now().isoformat()
    }
    
    # Test cache miss and set
    ComprehensiveLogger.log_cache_operation(
        logger, "get", "venue:paradiso:amsterdam", hit=False
    )
    
    ComprehensiveLogger.log_cache_operation(
        logger, "set", "venue:paradiso:amsterdam", data=cache_data, ttl_seconds=3600
    )
    
    # Test cache hit
    ComprehensiveLogger.log_cache_operation(
        logger, "get", "venue:paradiso:amsterdam", hit=True, data=cache_data
    )

async def test_performance_tracking():
    """Test performance tracking and cost logging."""
    logger = get_rich_logger("test.performance")
    
    # Test various performance scenarios
    logger.log_performance("fast_operation", 50)  # Fast operation
    logger.log_performance("normal_operation", 500)  # Normal operation  
    logger.log_performance("slow_operation", 2000)  # Slow operation
    
    # Test cost tracking
    logger.log_cost("free_operation", 0.0)  # Free operation
    logger.log_cost("cheap_operation", 0.005)  # Cheap operation
    logger.log_cost("expensive_operation", 0.025)  # Expensive operation

async def test_error_scenarios():
    """Test comprehensive error logging."""
    logger = get_rich_logger("test.errors")
    
    # Test different error types
    try:
        raise ConnectionError("Failed to connect to external API")
    except Exception as e:
        logger.error("Connection error test", exc_info=True)
    
    try:
        raise ValueError("Invalid input data format")
    except Exception as e:
        logger.error("Validation error test", exc_info=True)
    
    try:
        raise TimeoutError("Operation timed out after 30 seconds")
    except Exception as e:
        logger.error("Timeout error test", exc_info=True)

async def run_comprehensive_test():
    """Run all logging tests."""
    print("\n" + "="*80)
    print("🧪 COMPREHENSIVE LOGGING SYSTEM TEST")
    print("="*80)
    
    # Configure logging for testing
    config = LoggerSetup.configure(
        environment="development",
        log_level="DEBUG",
        enable_rich=True,
        log_file="./logs/test_comprehensive_logging.log"
    )
    
    test_logger = get_rich_logger("test.main")
    test_logger.info("🚀 Starting comprehensive logging test suite", 
                    extra={
                        "test_suite": "comprehensive_logging",
                        "config": {
                            "environment": config.environment,
                            "log_level": config.log_level,
                            "rich_console": config.enable_rich_console,
                            "json_file": config.enable_json_file
                        }
                    })
    
    test_start = time.time()
    
    # Run all tests
    tests = [
        ("Basic Logging", test_basic_logging),
        ("Context Management", test_context_management),
        ("API Logging", test_api_logging),
        ("Enrichment Logging", test_enrichment_logging),
        ("Database Logging", test_database_logging),
        ("Job Processing Logging", test_job_processing_logging),
        ("Extraction Logging", test_extraction_logging),
        ("Cache Logging", test_cache_logging),
        ("Performance Tracking", test_performance_tracking),
        ("Error Scenarios", test_error_scenarios)
    ]
    
    for test_name, test_func in tests:
        test_logger.info(f"🧪 Running test: {test_name}")
        try:
            await test_func()
            test_logger.info(f"✅ Test passed: {test_name}")
        except Exception as e:
            test_logger.error(f"❌ Test failed: {test_name}", 
                            extra={"error": str(e)}, exc_info=True)
    
    test_duration = time.time() - test_start
    test_logger.info("🎉 Comprehensive logging test completed", 
                    extra={
                        "total_duration_seconds": test_duration,
                        "tests_run": len(tests),
                        "log_file": config.log_file_path if config.enable_json_file else None
                    })
    
    print(f"\n✅ Test completed in {test_duration:.2f} seconds")
    if config.enable_json_file:
        print(f"📄 JSON logs written to: {config.log_file_path}")
    print("🎨 Rich console output displayed above")
    print("="*80)

if __name__ == "__main__":
    asyncio.run(run_comprehensive_test())
