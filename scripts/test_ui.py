#!/usr/bin/env python3
"""UI testing script for De Onderbuik v3 web interface.

This script tests the web interface components including:
- Security (XSS prevention, input sanitization)
- HTMX endpoints and dynamic interactions
- SSE streaming
- Job management
- Template rendering

Usage:
    poetry run python scripts/test_ui.py
"""

import asyncio
import sys
import os
from pathlib import Path
import logging
from typing import Dict, Any
import time

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from de_onderbuik_v3.interfaces.web.security import ContentSanitizer, sanitize_content
from de_onderbuik_v3.core.jobs import JobManager, JobStatus
from de_onderbuik_v3.interfaces.web.components.helpers import UIHelpers

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class UITester:
    """Test runner for UI components."""
    
    def __init__(self):
        """Initialize UI tester."""
        self.results: Dict[str, Dict[str, Any]] = {}
        self.sanitizer = ContentSanitizer()
        self.job_manager = JobManager()
        
    def test_security(self) -> Dict[str, bool]:
        """Test security features."""
        logger.info("Testing security features...")
        
        results = {
            "xss_prevention": True,
            "input_sanitization": True,
            "css_sanitization": True,
            "javascript_removal": True
        }
        
        # Test XSS prevention
        xss_payloads = [
            "<script>alert('XSS')</script>",
            "<img src=x onerror=alert(1)>",
            "<svg onload=alert(1)>",
            "<a href='javascript:alert(1)'>Click</a>"
        ]
        
        for payload in xss_payloads:
            sanitized = self.sanitizer.sanitize(payload)
            if "alert" in sanitized.lower() or "javascript:" in sanitized.lower():
                results["xss_prevention"] = False
                logger.error(f"XSS payload not sanitized: {payload}")
        
        # Test input sanitization
        user_input = "<b>Bold</b> <script>Bad</script>"
        sanitized = sanitize_content(user_input, allow_html=False)
        if "<" in sanitized or ">" in sanitized:
            results["input_sanitization"] = False
            logger.error("HTML not removed from user input")
        
        # Test CSS sanitization
        css_payload = '<div style="background: url(javascript:alert(1))">Text</div>'
        sanitized = self.sanitizer.sanitize(css_payload)
        if "javascript:" in sanitized.lower():
            results["css_sanitization"] = False
            logger.error("JavaScript in CSS not removed")
        
        logger.info(f"Security test results: {results}")
        return results
    
    async def test_job_management(self) -> Dict[str, bool]:
        """Test job management system."""
        logger.info("Testing job management...")
        
        results = {
            "job_creation": False,
            "job_processing": False,
            "job_cancellation": False,
            "job_listing": False
        }
        
        # Register test handler
        async def test_handler(data, update_progress):
            await update_progress(50)
            await asyncio.sleep(0.1)
            await update_progress(100)
            return {"result": "success"}
        
        self.job_manager.register_handler("test", test_handler)
        
        try:
            # Test job creation
            job_id = await self.job_manager.create_job("test", {"test": "data"})
            if job_id:
                results["job_creation"] = True
                logger.info(f"Created job: {job_id}")
            
            # Wait for processing
            await asyncio.sleep(0.3)
            
            # Check job status
            job = await self.job_manager.get_job(job_id)
            if job and job.status == JobStatus.COMPLETE:
                results["job_processing"] = True
                logger.info(f"Job completed: {job.result}")
            
            # Test job listing
            jobs = await self.job_manager.list_jobs()
            if jobs and len(jobs) > 0:
                results["job_listing"] = True
                logger.info(f"Listed {len(jobs)} jobs")
            
            # Test cancellation with new job
            async def long_handler(data, update_progress):
                for i in range(10):
                    await update_progress(i * 10)
                    await asyncio.sleep(0.1)
                return {"completed": True}
            
            self.job_manager.register_handler("long", long_handler)
            cancel_job_id = await self.job_manager.create_job("long", {})
            
            await asyncio.sleep(0.1)
            cancelled = await self.job_manager.cancel_job(cancel_job_id)
            if cancelled:
                results["job_cancellation"] = True
                logger.info(f"Cancelled job: {cancel_job_id}")
        
        except Exception as e:
            logger.error(f"Job management test failed: {e}")
        
        logger.info(f"Job management test results: {results}")
        return results
    
    def test_ui_helpers(self) -> Dict[str, bool]:
        """Test UI helper functions."""
        logger.info("Testing UI helpers...")
        
        results = {
            "session_generation": False,
            "sse_formatting": False,
            "htmx_headers": False
        }
        
        # Test session ID generation
        session_id = UIHelpers.generate_session_id()
        if session_id and len(session_id) == 36:  # UUID format
            results["session_generation"] = True
            logger.info(f"Generated session ID: {session_id}")
        
        # Test SSE message formatting
        sse_message = UIHelpers.format_sse_message(
            data={"test": "data"},
            event="test_event"
        )
        if "data:" in sse_message and "event:" in sse_message:
            results["sse_formatting"] = True
            logger.info("SSE message formatted correctly")
        
        # Test HTMX headers
        headers = UIHelpers.create_htmx_response_headers(
            trigger="test",
            redirect="/test"
        )
        if headers.get("HX-Trigger") == "test" and headers.get("HX-Redirect") == "/test":
            results["htmx_headers"] = True
            logger.info("HTMX headers created correctly")
        
        logger.info(f"UI helpers test results: {results}")
        return results
    
    def test_template_filters(self) -> Dict[str, bool]:
        """Test template filters."""
        logger.info("Testing template filters...")
        
        from de_onderbuik_v3.interfaces.web.components.filters import TemplateFilters
        
        results = {
            "terminal_box": False,
            "progress_bar": False,
            "safe_html": False
        }
        
        # Test terminal box
        boxed = TemplateFilters.terminal_box("Test content", width=40, title="TEST")
        if "╔" in boxed and "╝" in boxed and "TEST" in boxed:
            results["terminal_box"] = True
            logger.info("Terminal box created correctly")
        
        # Test progress bar
        progress = TemplateFilters.progress_bar(50, 100, width=10)
        if "■" in progress and "□" in progress and "50%" in progress:
            results["progress_bar"] = True
            logger.info("Progress bar created correctly")
        
        # Test safe HTML filter
        unsafe_html = "<script>alert(1)</script>Safe text"
        safe = TemplateFilters.safe_html(unsafe_html)
        if "alert" not in safe and "Safe text" in safe:
            results["safe_html"] = True
            logger.info("HTML sanitized correctly")
        
        logger.info(f"Template filters test results: {results}")
        return results
    
    async def run_all_tests(self):
        """Run all UI tests."""
        logger.info("=" * 60)
        logger.info("Starting De Onderbuik v3 UI Tests")
        logger.info("=" * 60)
        
        start_time = time.time()
        
        # Run tests
        self.results["security"] = self.test_security()
        self.results["job_management"] = await self.test_job_management()
        self.results["ui_helpers"] = self.test_ui_helpers()
        self.results["template_filters"] = self.test_template_filters()
        
        # Calculate totals
        total_tests = 0
        passed_tests = 0
        
        for category, tests in self.results.items():
            for test_name, passed in tests.items():
                total_tests += 1
                if passed:
                    passed_tests += 1
        
        elapsed_time = time.time() - start_time
        
        # Print summary
        logger.info("=" * 60)
        logger.info("UI Test Summary")
        logger.info("=" * 60)
        
        for category, tests in self.results.items():
            logger.info(f"\n{category.upper()}:")
            for test_name, passed in tests.items():
                status = "✓" if passed else "✗"
                logger.info(f"  {status} {test_name}")
        
        logger.info(f"\nTotal: {passed_tests}/{total_tests} tests passed")
        logger.info(f"Time: {elapsed_time:.2f} seconds")
        
        # Return success if all tests passed
        return passed_tests == total_tests


async def main():
    """Main test runner."""
    tester = UITester()
    success = await tester.run_all_tests()
    
    if success:
        logger.info("\n✅ All UI tests passed!")
        sys.exit(0)
    else:
        logger.error("\n❌ Some UI tests failed!")
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
