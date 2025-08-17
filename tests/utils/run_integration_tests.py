#!/usr/bin/env python3
"""
Comprehensive Integration Test Runner

This script runs all integration tests in sequence with detailed logging
and debugging information to help identify API integration issues.

Usage:
    python tests/run_integration_tests.py
    python tests/run_integration_tests.py --replicate-only
    python tests/run_integration_tests.py --openrouter-only
    python tests/run_integration_tests.py --pipeline-only
    python tests/run_integration_tests.py --verbose

@author: AI Assistant
@version: 1.0.0
@since: 2024-12
"""

import asyncio
import logging
import sys
import argparse
import time
from pathlib import Path
from typing import List, Dict, Any, Optional

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from app.core.config import get_settings


class TestRunner:
    """
    Comprehensive test runner for integration tests.
    
    Runs tests in sequence with detailed logging and error reporting
    to help identify and debug API integration issues.
    """
    
    def __init__(self, verbose: bool = False):
        """Initialize test runner."""
        self.verbose = verbose
        self.setup_logging()
        self.results: Dict[str, Dict[str, Any]] = {}
    
    def setup_logging(self):
        """Set up comprehensive logging."""
        log_level = logging.DEBUG if self.verbose else logging.INFO
        
        logging.basicConfig(
            level=log_level,
            format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
            handlers=[
                logging.StreamHandler(sys.stdout),
                logging.FileHandler('integration_test_results.log', mode='w')
            ]
        )
        
        self.logger = logging.getLogger(__name__)
    
    def print_header(self, title: str):
        """Print formatted header."""
        border = "=" * 80
        print(f"\n{border}")
        print(f"  {title}")
        print(f"{border}\n")
    
    def print_section(self, title: str):
        """Print formatted section header."""
        border = "-" * 60
        print(f"\n{border}")
        print(f"  {title}")
        print(f"{border}")
    
    def check_prerequisites(self) -> bool:
        """Check if all prerequisites are met."""
        self.print_section("Checking Prerequisites")
        
        issues = []
        
        # Check test image
        test_image_path = Path("tests/images/Posters.png")
        if not test_image_path.exists():
            issues.append(f"Test image not found: {test_image_path}")
        else:
            print(f"✅ Test image found: {test_image_path}")
        
        # Check configuration
        settings = get_settings()
        
        if not settings.replicate_api_key:
            issues.append("REPLICATE_API_KEY not configured")
        else:
            token = settings.replicate_api_key
            print(f"✅ Replicate API key: {token[:8]}...{token[-4:]}")
        
        if not settings.openrouter_api_key:
            issues.append("OPENROUTER_API_KEY not configured")
        else:
            key = settings.openrouter_api_key
            print(f"✅ OpenRouter API key: {key[:8]}...{key[-4:]}")
        
        # Optional configurations
        if settings.portkey_config_id:
            print(f"✅ Portkey config ID: {settings.portkey_config_id}")
        else:
            print("ℹ️  Portkey config ID: Not set (optional)")
        
        if settings.portkey_base_url:
            print(f"✅ Portkey base URL: {settings.portkey_base_url}")
        else:
            print("ℹ️  Portkey base URL: Default (optional)")
        
        if issues:
            print(f"\n❌ Prerequisites not met:")
            for issue in issues:
                print(f"   - {issue}")
            return False
        
        print(f"\n✅ All prerequisites met!")
        return True
    
    async def run_replicate_tests(self) -> bool:
        """Run Replicate integration tests."""
        self.print_section("Replicate API Integration Tests")
        
        try:
            # Import and run the standalone test
            from tests.integration.test_replicate_simple import test_replicate_real_world_scenario
            
            print("🔍 Running Replicate API test...")
            start_time = time.time()
            
            success = await test_replicate_real_world_scenario()
            
            duration = time.time() - start_time
            
            self.results['replicate'] = {
                'success': success,
                'duration': duration,
                'error': None if success else "API test failed"
            }
            
            if success:
                print(f"✅ Replicate tests passed ({duration:.2f}s)")
            else:
                print(f"❌ Replicate tests failed ({duration:.2f}s)")
            
            return success
            
        except Exception as e:
            duration = time.time() - start_time if 'start_time' in locals() else 0
            error_msg = f"Exception in Hugging Face tests: {e}"
            
            self.results['huggingface'] = {
                'success': False,
                'duration': duration,
                'error': error_msg
            }
            
            print(f"❌ {error_msg}")
            self.logger.exception("Hugging Face test exception")
            return False
    
    async def run_openrouter_tests(self) -> bool:
        """Run OpenRouter integration tests."""
        self.print_section("OpenRouter API Integration Tests")
        
        try:
            # Import and run the standalone test
            from tests.integration.test_openrouter_simple import test_openrouter_real_world_scenario
            
            print("🔍 Running OpenRouter API test...")
            start_time = time.time()
            
            success = await test_openrouter_real_world_scenario()
            
            duration = time.time() - start_time
            
            self.results['openrouter'] = {
                'success': success,
                'duration': duration,
                'error': None if success else "API test failed"
            }
            
            if success:
                print(f"✅ OpenRouter tests passed ({duration:.2f}s)")
            else:
                print(f"❌ OpenRouter tests failed ({duration:.2f}s)")
            
            return success
            
        except Exception as e:
            duration = time.time() - start_time if 'start_time' in locals() else 0
            error_msg = f"Exception in Portkey tests: {e}"
            
            self.results['portkey'] = {
                'success': False,
                'duration': duration,
                'error': error_msg
            }
            
            print(f"❌ {error_msg}")
            self.logger.exception("Portkey test exception")
            return False
    
    async def run_pipeline_tests(self) -> bool:
        """Run end-to-end pipeline tests."""
        self.print_section("End-to-End Pipeline Integration Tests")
        
        try:
            # Import and run the standalone test
            from tests.integration.test_end_to_end_pipeline import test_complete_integration_standalone
            
            print("🔍 Running end-to-end pipeline test...")
            start_time = time.time()
            
            success = await test_complete_integration_standalone()
            
            duration = time.time() - start_time
            
            self.results['pipeline'] = {
                'success': success,
                'duration': duration,
                'error': None if success else "Pipeline test failed"
            }
            
            if success:
                print(f"✅ Pipeline tests passed ({duration:.2f}s)")
            else:
                print(f"❌ Pipeline tests failed ({duration:.2f}s)")
            
            return success
            
        except Exception as e:
            duration = time.time() - start_time if 'start_time' in locals() else 0
            error_msg = f"Exception in pipeline tests: {e}"
            
            self.results['pipeline'] = {
                'success': False,
                'duration': duration,
                'error': error_msg
            }
            
            print(f"❌ {error_msg}")
            self.logger.exception("Pipeline test exception")
            return False
    
    def print_summary(self):
        """Print comprehensive test results summary."""
        self.print_section("Test Results Summary")
        
        total_tests = len(self.results)
        passed_tests = sum(1 for result in self.results.values() if result['success'])
        
        print(f"Total tests run: {total_tests}")
        print(f"Tests passed: {passed_tests}")
        print(f"Tests failed: {total_tests - passed_tests}")
        print(f"Success rate: {(passed_tests/total_tests*100):.1f}%" if total_tests > 0 else "0%")
        
        print("\nDetailed Results:")
        for test_name, result in self.results.items():
            status = "✅ PASS" if result['success'] else "❌ FAIL"
            duration = result['duration']
            print(f"  {test_name:20} {status} ({duration:.2f}s)")
            
            if not result['success'] and result['error']:
                print(f"                       Error: {result['error']}")
        
        # Performance summary
        total_time = sum(result['duration'] for result in self.results.values())
        print(f"\nTotal execution time: {total_time:.2f}s")
        
        # Recommendations
        print("\n" + "="*80)
        print("RECOMMENDATIONS")
        print("="*80)
        
        if passed_tests == total_tests:
            print("🎉 All tests passed! Your integration is working correctly.")
            print("\nNext steps:")
            print("  - You can now run the full application")
            print("  - Try processing your own images")
            print("  - Monitor API usage and costs")
        else:
            print("💥 Some tests failed. Here's how to debug:")
            
            for test_name, result in self.results.items():
                if not result['success']:
                    print(f"\n{test_name.upper()} ISSUES:")
                    
                    if test_name == 'huggingface':
                        print("  - Check REPLICATE_API_TOKEN is valid")
                        print("  - Verify Hugging Face API quota")
                        print("  - Check model 'hustvl/yolos-tiny' availability")
                        print("  - Review logs for 429 (rate limit) or 503 (service unavailable) errors")
                    
                    elif test_name == 'portkey':
                        print("  - Check PORTKEY_API_KEY is valid")
                        print("  - Verify Portkey account has credits")
                        print("  - Check if Portkey routing is configured correctly")
                        print("  - Review logs for authentication errors")
                    
                    elif test_name == 'pipeline':
                        print("  - Ensure both Hugging Face and Portkey APIs are working")
                        print("  - Check if image processing components are functioning")
                        print("  - Review logs for component-specific errors")
                        print("  - Verify all dependencies are installed correctly")
    
    async def run_all_tests(self, test_selection: Optional[str] = None) -> bool:
        """Run all or selected integration tests."""
        self.print_header("Integration Test Runner")
        
        # Check prerequisites
        if not self.check_prerequisites():
            return False
        
        # Run selected tests
        all_passed = True
        
        if not test_selection or test_selection == 'replicate':
            rep_result = await self.run_replicate_tests()
            all_passed = all_passed and rep_result
            
            if test_selection == 'replicate':
                self.print_summary()
                return rep_result
        
        if not test_selection or test_selection == 'openrouter':
            or_result = await self.run_openrouter_tests()
            all_passed = all_passed and or_result
            
            if test_selection == 'openrouter':
                self.print_summary()
                return or_result
        
        if not test_selection or test_selection == 'pipeline':
            pipeline_result = await self.run_pipeline_tests()
            all_passed = all_passed and pipeline_result
            
            if test_selection == 'pipeline':
                self.print_summary()
                return pipeline_result
        
        # Print summary
        self.print_summary()
        
        return all_passed


def main():
    """Main entry point for test runner."""
    parser = argparse.ArgumentParser(
        description="Run comprehensive integration tests for the Event Poster Pipeline"
    )
    parser.add_argument(
        '--replicate-only',
        action='store_true',
        help='Run only Replicate API tests'
    )
    parser.add_argument(
        '--openrouter-only',
        action='store_true',
        help='Run only OpenRouter API tests'
    )
    parser.add_argument(
        '--pipeline-only',
        action='store_true',
        help='Run only end-to-end pipeline tests'
    )
    parser.add_argument(
        '--verbose',
        action='store_true',
        help='Enable verbose logging'
    )
    
    args = parser.parse_args()
    
    # Determine test selection
    test_selection = None
    if args.replicate_only:
        test_selection = 'replicate'
    elif args.openrouter_only:
        test_selection = 'openrouter'
    elif args.pipeline_only:
        test_selection = 'pipeline'
    
    # Run tests
    runner = TestRunner(verbose=args.verbose)
    
    try:
        success = asyncio.run(runner.run_all_tests(test_selection))
        
        print(f"\n{'='*80}")
        if success:
            print("🎉 All integration tests completed successfully!")
            print("Your Event Poster Pipeline is ready to use.")
            sys.exit(0)
        else:
            print("💥 Some integration tests failed.")
            print("Please review the output above and fix the issues.")
            print("Check 'integration_test_results.log' for detailed logs.")
            sys.exit(1)
    
    except KeyboardInterrupt:
        print("\n\n⚠️  Tests interrupted by user")
        sys.exit(1)
    except Exception as e:
        print(f"\n\n❌ Unexpected error running tests: {e}")
        logging.exception("Unexpected test runner error")
        sys.exit(1)


if __name__ == "__main__":
    main()
