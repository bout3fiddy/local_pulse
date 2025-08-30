#!/usr/bin/env python3
"""
Simple, readable coverage reporting for De Onderbuik v2.

Provides clean, organized coverage output without the long missing line strings.
"""

import subprocess
import sys
from pathlib import Path


def run_clean_coverage():
    """Run coverage with clean, readable output."""
    
    print("📊 Running Coverage Analysis...")
    print("=" * 60)
    
    # Run tests with coverage
    result = subprocess.run([
        "poetry", "run", "python", "-m", "pytest",
        "tests/smoke/",
        "tests/unit/tools/",
        "tests/unit/prompts/test_prompt_loading.py",
        "tests/unit/prompts/test_ab_testing.py",
        "--cov=tools",
        "--cov=prompts", 
        "--cov=utils",
        "--cov-report=term",  # Clean terminal report
        "--tb=no",  # No tracebacks
        "-q"  # Quiet
    ], capture_output=True, text=True)
    
    if result.returncode != 0:
        print("❌ Tests failed")
        print(result.stderr)
        return False
    
    # Parse and clean the coverage output
    lines = result.stdout.split('\n')
    
    # Find coverage section
    coverage_started = False
    coverage_lines = []
    
    for line in lines:
        if "coverage:" in line and "platform" in line:
            coverage_started = True
            continue
        elif coverage_started and line.strip():
            if line.startswith("Name") or line.startswith("-") or line.startswith("TOTAL"):
                coverage_lines.append(line)
            elif ".py" in line:
                # Clean up the missing column
                parts = line.split()
                if len(parts) >= 4:
                    name = parts[0]
                    stmts = parts[1]
                    miss = parts[2] 
                    cover = parts[3]
                    
                    # Format nicely
                    coverage_lines.append(f"{name:<40} {stmts:>6} {miss:>6} {cover:>6}")
        elif coverage_started and "passed" in line:
            break
    
    # Print organized coverage report
    print("\n🎯 COVERAGE SUMMARY")
    print("-" * 60)
    
    # Print header
    print(f"{'Component':<40} {'Stmts':>6} {'Miss':>6} {'Cover':>6}")
    print("-" * 60)
    
    # Organize by component
    components = {
        "🔧 Core Tools": ["tools/hash_ops.py", "tools/image_ops.py"],
        "🤖 Prompt System": ["prompts/loader.py", "prompts/ab_testing.py", "prompts/validation.py"],
        "⚙️  Utilities": ["utils/logging_config.py", "utils/cost_tracker.py", "utils/config_loader.py"]
    }
    
    for coverage_line in coverage_lines:
        if ".py" in coverage_line and not coverage_line.startswith("TOTAL"):
            parts = coverage_line.split()
            if len(parts) >= 4:
                file_path = parts[0]
                
                # Find component
                component_found = False
                for component_name, file_patterns in components.items():
                    if any(pattern in file_path for pattern in file_patterns):
                        if not component_found:
                            print(f"\n{component_name}")
                            component_found = True
                        
                        # Clean file name
                        clean_name = file_path.replace("tools/", "").replace("prompts/", "").replace("utils/", "")
                        print(f"  {clean_name:<36} {parts[1]:>6} {parts[2]:>6} {parts[3]:>6}")
                        break
                
                if not component_found:
                    print(f"  {file_path:<36} {parts[1]:>6} {parts[2]:>6} {parts[3]:>6}")
    
    # Print total
    for line in coverage_lines:
        if line.startswith("TOTAL"):
            print("-" * 60)
            parts = line.split()
            if len(parts) >= 4:
                print(f"{'TOTAL':<40} {parts[1]:>6} {parts[2]:>6} {parts[3]:>6}")
    
    print("\n🎯 COVERAGE GOALS")
    print("-" * 30)
    print("🟢 Excellent: 80%+")
    print("🟡 Good: 60-79%") 
    print("🔴 Needs Work: <60%")
    
    # Extract test count
    test_lines = [line for line in lines if "passed" in line and "warning" in line]
    if test_lines:
        test_info = test_lines[0]
        print(f"\n✅ Test Results: {test_info}")
    
    return True


if __name__ == "__main__":
    success = run_clean_coverage()
    sys.exit(0 if success else 1)
