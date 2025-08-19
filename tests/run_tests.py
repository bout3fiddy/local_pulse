#!/usr/bin/env python3
"""
Test runner script for Local Pulse test suite.

This script provides convenient ways to run different categories of tests
with appropriate configurations and reporting.

Usage:
    python tests/run_tests.py [options]
    
Examples:
    python tests/run_tests.py --unit                    # Run only unit tests
    python tests/run_tests.py --integration             # Run only integration tests
    python tests/run_tests.py --fast                    # Run fast tests only
    python tests/run_tests.py --conversational          # Run conversational feature tests
    python tests/run_tests.py --coverage                # Run with coverage report
    python tests/run_tests.py --verbose                 # Verbose output

@author: Local Pulse Team
@version: 3.0.0
"""

import argparse
import os
import subprocess
import sys
from pathlib import Path


def run_pytest(args_list):
    """Run pytest with given arguments."""
    cmd = ["python", "-m", "pytest"] + args_list
    print(f"Running: {' '.join(cmd)}")
    return subprocess.run(cmd, cwd=Path(__file__).parent.parent)


def main():
    """Main test runner function."""
    parser = argparse.ArgumentParser(
        description="Local Pulse Test Runner",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s --unit                    Run only unit tests
  %(prog)s --integration             Run only integration tests  
  %(prog)s --fast                    Run fast tests only
  %(prog)s --conversational          Run conversational feature tests
  %(prog)s --coverage                Run with coverage report
  %(prog)s --verbose                 Verbose output
  %(prog)s --parallel                Run tests in parallel
        """
    )
    
    # Test selection options
    test_group = parser.add_mutually_exclusive_group()
    test_group.add_argument("--unit", action="store_true",
                           help="Run only unit tests")
    test_group.add_argument("--integration", action="store_true",
                           help="Run only integration tests")
    test_group.add_argument("--conversational", action="store_true",
                           help="Run only conversational feature tests")
    test_group.add_argument("--pipeline", action="store_true",
                           help="Run only pipeline tests")
    test_group.add_argument("--whatsapp", action="store_true",
                           help="Run only WhatsApp integration tests")
    
    # Test filtering options
    parser.add_argument("--fast", action="store_true",
                       help="Run only fast tests (exclude slow and API tests)")
    parser.add_argument("--no-api", action="store_true",
                       help="Skip tests that require API access")
    parser.add_argument("--no-db", action="store_true",
                       help="Skip tests that require database access")
    
    # Output options
    parser.add_argument("--verbose", "-v", action="store_true",
                       help="Verbose output")
    parser.add_argument("--quiet", "-q", action="store_true",
                       help="Quiet output")
    parser.add_argument("--coverage", action="store_true",
                       help="Run with coverage report")
    parser.add_argument("--html-report", action="store_true",
                       help="Generate HTML coverage report")
    
    # Performance options
    parser.add_argument("--parallel", "-n", type=int, metavar="N",
                       help="Run tests in parallel with N workers")
    parser.add_argument("--timeout", type=int, default=300,
                       help="Test timeout in seconds (default: 300)")
    
    # Additional pytest options
    parser.add_argument("--failfast", "-x", action="store_true",
                       help="Stop on first failure")
    parser.add_argument("--lf", "--last-failed", action="store_true",
                       help="Run only tests that failed in the last run")
    parser.add_argument("--ff", "--failed-first", action="store_true",
                       help="Run failed tests first")
    
    # File/pattern selection
    parser.add_argument("files", nargs="*",
                       help="Specific test files or patterns to run")
    
    args = parser.parse_args()
    
    # Build pytest arguments
    pytest_args = ["tests/"]
    
    # Test selection
    if args.unit:
        pytest_args = ["tests/unit/"]
        print("🧪 Running unit tests...")
    elif args.integration:
        pytest_args = ["tests/integration/"]
        print("🔗 Running integration tests...")
    elif args.conversational:
        pytest_args.extend(["-m", "conversational"])
        print("💬 Running conversational feature tests...")
    elif args.pipeline:
        pytest_args.extend(["-m", "pipeline"])
        print("🔄 Running pipeline tests...")
    elif args.whatsapp:
        pytest_args.extend(["-m", "whatsapp"])
        print("📱 Running WhatsApp integration tests...")
    elif args.files:
        pytest_args = args.files
        print(f"🎯 Running specific tests: {' '.join(args.files)}")
    else:
        print("🚀 Running all tests...")
    
    # Test filtering
    markers = []
    if args.fast:
        markers.append("not slow and not requires_api and not requires_db")
        print("⚡ Fast tests only (excluding slow, API, and DB tests)")
    else:
        if args.no_api:
            markers.append("not requires_api")
            print("🚫 Excluding API tests")
        if args.no_db:
            markers.append("not requires_db")
            print("🚫 Excluding database tests")
    
    if markers:
        pytest_args.extend(["-m", " and ".join(markers)])
    
    # Output options
    if args.verbose:
        pytest_args.extend(["-v", "--tb=long"])
    elif args.quiet:
        pytest_args.extend(["-q", "--tb=short"])
    
    # Coverage options
    if args.coverage:
        pytest_args.extend([
            "--cov=local_pulse",
            "--cov-report=term-missing"
        ])
        if args.html_report:
            pytest_args.extend(["--cov-report=html:tests/coverage_html"])
            print("📊 HTML coverage report will be generated in tests/coverage_html/")
    
    # Performance options
    if args.parallel:
        pytest_args.extend(["-n", str(args.parallel)])
        print(f"⚡ Running tests in parallel with {args.parallel} workers")
    
    # Note: timeout requires pytest-timeout plugin
    # pytest_args.extend(["--timeout", str(args.timeout)])
    
    # Additional options
    if args.failfast:
        pytest_args.append("-x")
    if args.lf:
        pytest_args.append("--lf")
    if args.ff:
        pytest_args.append("--ff")
    
    # Always add configuration
    pytest_args.extend([
        "--strict-markers",
        "--strict-config"
    ])
    
    # Run the tests
    print("=" * 60)
    result = run_pytest(pytest_args)
    print("=" * 60)
    
    if result.returncode == 0:
        print("✅ All tests passed!")
    else:
        print("❌ Some tests failed!")
        print(f"Exit code: {result.returncode}")
    
    return result.returncode


if __name__ == "__main__":
    sys.exit(main())
