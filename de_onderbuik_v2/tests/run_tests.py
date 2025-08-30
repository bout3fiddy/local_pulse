#!/usr/bin/env python3
"""
Comprehensive test runner for De Onderbuik v2.

Organized test execution with different test categories and reporting.
"""

import sys
import subprocess
import argparse
from pathlib import Path
from datetime import datetime
import json


class TestRunner:
    """Organized test runner with multiple test categories."""
    
    def __init__(self, verbose: bool = True):
        self.verbose = verbose
        self.results = {}
        self.start_time = datetime.now()
    
    def run_smoke_tests(self) -> bool:
        """Run smoke tests for quick validation."""
        print("🔥 Running Smoke Tests...")
        
        result = subprocess.run([
            "poetry", "run", "python", "-m", "pytest", 
            "tests/smoke/", 
            "-v" if self.verbose else "-q",
            "--tb=short"
        ], capture_output=True, text=True)
        
        self.results["smoke"] = {
            "success": result.returncode == 0,
            "output": result.stdout,
            "errors": result.stderr
        }
        
        if result.returncode == 0:
            print("✅ Smoke tests passed")
        else:
            print("❌ Smoke tests failed")
            if self.verbose:
                print(result.stdout)
                print(result.stderr)
        
        return result.returncode == 0
    
    def run_unit_tests(self) -> bool:
        """Run all unit tests."""
        print("🧪 Running Unit Tests...")
        
        result = subprocess.run([
            "poetry", "run", "python", "-m", "pytest", 
            "tests/unit/",
            "-v" if self.verbose else "-q",
            "--tb=short"
        ], capture_output=True, text=True)
        
        # Run separate clean coverage report
        if result.returncode == 0:
            print("\n📊 Generating Coverage Report...")
            coverage_result = subprocess.run([
                "poetry", "run", "python", "tests/simple_coverage.py"
            ], capture_output=True, text=True)
            
            if coverage_result.returncode == 0:
                print(coverage_result.stdout)
            else:
                print("⚠️  Coverage report failed")
        
        self.results["unit"] = {
            "success": result.returncode == 0,
            "output": result.stdout,
            "errors": result.stderr
        }
        
        if result.returncode == 0:
            print("✅ Unit tests passed")
        else:
            print("❌ Unit tests failed")
            if self.verbose:
                print(result.stdout)
                print(result.stderr)
        
        return result.returncode == 0
    
    def run_integration_tests(self) -> bool:
        """Run integration tests."""
        print("🔗 Running Integration Tests...")
        
        result = subprocess.run([
            "poetry", "run", "python", "-m", "pytest", 
            "tests/integration/",
            "-v" if self.verbose else "-q",
            "--tb=short",
            "--asyncio-mode=auto"
        ], capture_output=True, text=True)
        
        self.results["integration"] = {
            "success": result.returncode == 0,
            "output": result.stdout,
            "errors": result.stderr
        }
        
        if result.returncode == 0:
            print("✅ Integration tests passed")
        else:
            print("❌ Integration tests failed")
            if self.verbose:
                print(result.stdout)
                print(result.stderr)
        
        return result.returncode == 0
    
    def run_performance_tests(self) -> bool:
        """Run performance tests (optional)."""
        print("⚡ Running Performance Tests...")
        
        result = subprocess.run([
            "poetry", "run", "python", "-m", "pytest", 
            "tests/performance/",
            "-v" if self.verbose else "-q",
            "--tb=short",
            "-m", "not slow"  # Skip slow tests by default
        ], capture_output=True, text=True)
        
        self.results["performance"] = {
            "success": result.returncode == 0,
            "output": result.stdout,
            "errors": result.stderr
        }
        
        if result.returncode == 0:
            print("✅ Performance tests passed")
        else:
            print("❌ Performance tests failed")
            if self.verbose:
                print(result.stdout)
                print(result.stderr)
        
        return result.returncode == 0
    
    def run_all_tests(self, include_performance: bool = False) -> bool:
        """Run all test categories."""
        print("🚀 Running Complete Test Suite...")
        print("=" * 50)
        
        all_passed = True
        
        # Run in order of speed/importance
        if not self.run_smoke_tests():
            all_passed = False
            print("⚠️  Smoke tests failed - stopping early")
            return False
        
        if not self.run_unit_tests():
            all_passed = False
        
        if not self.run_integration_tests():
            all_passed = False
        
        if include_performance:
            if not self.run_performance_tests():
                all_passed = False
        
        # Generate summary
        self.generate_summary()
        
        return all_passed
    
    def generate_summary(self):
        """Generate test execution summary."""
        end_time = datetime.now()
        duration = end_time - self.start_time
        
        print("\n" + "=" * 50)
        print("📊 Test Execution Summary")
        print("=" * 50)
        
        total_categories = len(self.results)
        passed_categories = sum(1 for r in self.results.values() if r["success"])
        
        print(f"⏱️  Total Duration: {duration.total_seconds():.2f} seconds")
        print(f"📈 Categories: {passed_categories}/{total_categories} passed")
        
        for category, result in self.results.items():
            status = "✅ PASSED" if result["success"] else "❌ FAILED"
            print(f"   {category.title()}: {status}")
        
        if passed_categories == total_categories:
            print("\n🎉 All test categories passed!")
        else:
            print(f"\n⚠️  {total_categories - passed_categories} test categories failed")
        
        # Save detailed results
        self.save_results()
    
    def save_results(self):
        """Save detailed test results to file."""
        results_dir = Path("tests/outputs")
        results_dir.mkdir(exist_ok=True)
        
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        results_file = results_dir / f"test_results_{timestamp}.json"
        
        detailed_results = {
            "timestamp": self.start_time.isoformat(),
            "duration_seconds": (datetime.now() - self.start_time).total_seconds(),
            "summary": {
                "total_categories": len(self.results),
                "passed_categories": sum(1 for r in self.results.values() if r["success"]),
                "overall_success": all(r["success"] for r in self.results.values())
            },
            "results": self.results
        }
        
        with open(results_file, 'w') as f:
            json.dump(detailed_results, f, indent=2)
        
        print(f"📄 Detailed results saved to: {results_file}")


def main():
    """Main test runner entry point."""
    parser = argparse.ArgumentParser(description="De Onderbuik v2 Test Runner")
    parser.add_argument("--category", choices=["smoke", "unit", "integration", "performance", "all"], 
                       default="all", help="Test category to run")
    parser.add_argument("--verbose", "-v", action="store_true", help="Verbose output")
    parser.add_argument("--include-performance", action="store_true", help="Include performance tests")
    parser.add_argument("--quick", action="store_true", help="Run only smoke and unit tests")
    
    args = parser.parse_args()
    
    runner = TestRunner(verbose=args.verbose)
    
    success = False
    
    if args.quick:
        print("🏃‍♂️ Running Quick Test Suite (Smoke + Unit)...")
        success = runner.run_smoke_tests() and runner.run_unit_tests()
        runner.generate_summary()
    elif args.category == "smoke":
        success = runner.run_smoke_tests()
    elif args.category == "unit":
        success = runner.run_unit_tests()
    elif args.category == "integration":
        success = runner.run_integration_tests()
    elif args.category == "performance":
        success = runner.run_performance_tests()
    elif args.category == "all":
        success = runner.run_all_tests(include_performance=args.include_performance)
    
    # Exit with appropriate code
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
