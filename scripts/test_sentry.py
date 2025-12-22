#!/usr/bin/env python3
"""
Test script to verify Sentry is working.

Run this to test Sentry error capture without starting the full server.
"""

import logging

import sentry_sdk

from apps.shared.sentry_config import init_sentry

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Initialize Sentry
init_sentry("test-script")

logger.info("Testing Sentry error capture...")

# Test 1: Capture exception directly
try:
    raise ValueError("Test error from test_sentry.py script")
except Exception as e:
    sentry_sdk.capture_exception(e)
    logger.info("✅ Exception captured")

# Test 2: Capture message
sentry_sdk.capture_message("Test message from test_sentry.py", level="error")
logger.info("✅ Message captured")

# Test 3: Simulate FastAPI error
try:
    division_by_zero = 1 / 0
except ZeroDivisionError as e:
    sentry_sdk.capture_exception(e)
    logger.info("✅ ZeroDivisionError captured")

logger.info("✅ All tests complete. Check your Sentry dashboard!")
logger.info("Note: Sentry may take a few seconds to send events")
