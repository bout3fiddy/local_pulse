#!/usr/bin/env python3
"""
Test runner for the de_onderbuik test suite.

Provides organized test execution for different test categories.
"""
import asyncio
import sys
import subprocess
from pathlib import Path
from typing import Optional, List
import argparse

# Add project root to path
sys.path.append(str(Path(__file__).parent.parent.parent))


class TestRunner:
    """Organized test runner for de_onderbuik test suite."""
    
    def __init__(self, tests_dir: Path):
        self.tests_dir = tests_dir
        
    def run_unit_tests(self, pattern: Optional[str] = None) -> int:
        """Run unit tests."""
        print("🧪 Running Unit Tests")
        print("=" * 50)
        
        unit_dir = self.tests_dir / "unit"
        return self._run_pytest(unit_dir, pattern)
    
    def run_integration_tests(self, pattern: Optional[str] = None) -> int:
        """Run integration tests."""
        print("🔗 Running Integration Tests")
        print("=" * 50)
        
        integration_dir = self.tests_dir / "integration"
        return self._run_pytest(integration_dir, pattern)
    
    def run_search_tests(self, pattern: Optional[str] = None) -> int:
        """Run search-specific integration tests."""
        print("🔍 Running Search Integration Tests")
        print("=" * 50)
        
        search_dir = self.tests_dir / "integration" / "search"
        return self._run_pytest(search_dir, pattern)
    
    def run_functional_tests(self, pattern: Optional[str] = None) -> int:
        """Run functional tests."""
        print("⚙️ Running Functional Tests")
        print("=" * 50)
        
        functional_dir = self.tests_dir / "functional"
        return self._run_pytest(functional_dir, pattern)
    
    def run_demos(self) -> int:
        """Run demonstration scripts."""
        print("🎭 Running Demo Scripts")
        print("=" * 50)
        
        demos_dir = self.tests_dir / "demos"
        demo_files = list(demos_dir.glob("*.py"))
        
        if not demo_files:
            print("No demo files found")
            return 0
            
        for demo_file in demo_files:
            print(f"\n>>> Running {demo_file.name}")
            try:
                result = subprocess.run([
                    sys.executable, str(demo_file)
                ], cwd=self.tests_dir.parent, capture_output=False)
                
                if result.returncode != 0:
                    print(f"❌ {demo_file.name} failed with exit code {result.returncode}")
                    return result.returncode
                else:
                    print(f"✅ {demo_file.name} completed successfully")
            except Exception as e:
                print(f"❌ Error running {demo_file.name}: {e}")
                return 1
        
        return 0
    
    def run_all_tests(self, pattern: Optional[str] = None) -> int:
        """Run all test categories."""
        print("🚀 Running All Tests")
        print("=" * 50)
        
        categories = [
            ("Unit", self.run_unit_tests),
            ("Integration", self.run_integration_tests),
            ("Functional", self.run_functional_tests)
        ]
        
        results = []
        for category_name, runner_func in categories:
            print(f"\n{'='*20} {category_name} Tests {'='*20}")
            result = runner_func(pattern)
            results.append((category_name, result))
        
        # Summary
        print(f"\n{'='*20} Test Summary {'='*20}")
        all_passed = True
        for category, result in results:
            status = "✅ PASSED" if result == 0 else "❌ FAILED"
            print(f"{category:15} {status}")
            if result != 0:
                all_passed = False
        
        return 0 if all_passed else 1
    
    def _run_pytest(self, test_dir: Path, pattern: Optional[str] = None) -> int:
        """Run pytest on a directory."""
        if not test_dir.exists():
            print(f"Test directory {test_dir} does not exist")
            return 0
        
        # Build pytest command
        cmd = ["poetry", "run", "pytest", str(test_dir), "-v"]
        
        if pattern:
            cmd.extend(["-k", pattern])
        
        # Add common pytest options
        cmd.extend([
            "--tb=short",  # Shorter traceback format
            "--disable-warnings",  # Reduce noise
        ])
        
        try:
            result = subprocess.run(cmd, cwd=self.tests_dir.parent)
            return result.returncode
        except Exception as e:
            print(f"Error running pytest: {e}")
            return 1


def main():
    parser = argparse.ArgumentParser(description="Run de_onderbuik tests")
    parser.add_argument(
        "category", 
        choices=["unit", "integration", "search", "functional", "demos", "all"],
        help="Test category to run"
    )
    parser.add_argument(
        "-k", "--pattern",
        help="Run tests matching pattern"
    )
    
    args = parser.parse_args()
    
    tests_dir = Path(__file__).parent
    runner = TestRunner(tests_dir)
    
    # Run the specified test category
    if args.category == "unit":
        exit_code = runner.run_unit_tests(args.pattern)
    elif args.category == "integration":
        exit_code = runner.run_integration_tests(args.pattern)
    elif args.category == "search":
        exit_code = runner.run_search_tests(args.pattern)
    elif args.category == "functional":
        exit_code = runner.run_functional_tests(args.pattern)
    elif args.category == "demos":
        exit_code = runner.run_demos()
    elif args.category == "all":
        exit_code = runner.run_all_tests(args.pattern)
    else:
        print(f"Unknown category: {args.category}")
        exit_code = 1
    
    sys.exit(exit_code)


if __name__ == "__main__":
    main()