#!/usr/bin/env python3
"""
Enhanced coverage reporting for De Onderbuik v2.

Generates readable, organized coverage reports with better formatting
and component-specific analysis.
"""

import subprocess
import json
import sys
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Any
import xml.etree.ElementTree as ET


class CoverageReporter:
    """Enhanced coverage reporting with better organization."""
    
    def __init__(self, output_dir: Path = None):
        self.output_dir = output_dir or Path("tests/outputs")
        self.output_dir.mkdir(exist_ok=True)
        
        # Component organization
        self.components = {
            "Core Tools": [
                "tools/hash_ops.py",
                "tools/image_ops.py", 
                "tools/embeddings.py"
            ],
            "Database & Storage": [
                "tools/firestore_ops.py",
                "tools/storage_ops.py",
                "tools/enriched_query.py"
            ],
            "Query Processing": [
                "tools/query_builder.py",
                "tools/entity_recognition.py"
            ],
            "Prompt Management": [
                "prompts/loader.py",
                "prompts/validation.py",
                "prompts/ab_testing.py"
            ],
            "Utilities": [
                "utils/logging_config.py",
                "utils/cost_tracker.py",
                "utils/config_loader.py"
            ],
            "API": [
                "api/main.py",
                "api/settings.py",
                "api/routes/prompts.py"
            ]
        }
    
    def run_coverage_analysis(self, test_paths: List[str] = None) -> Dict[str, Any]:
        """Run coverage analysis with organized reporting."""
        if not test_paths:
            test_paths = ["tests/smoke/", "tests/unit/"]
        
        print("📊 Running Coverage Analysis...")
        
        # Run tests with coverage
        cmd = [
            "poetry", "run", "python", "-m", "pytest"
        ] + test_paths + [
            "--cov=.",
            "--cov-report=xml",
            "--cov-report=json",
            "--cov-report=term-missing",
            "--cov-config=.coveragerc",
            "-q"  # Quiet output
        ]
        
        result = subprocess.run(cmd, capture_output=True, text=True)
        
        if result.returncode != 0:
            print("❌ Coverage analysis failed")
            print(result.stderr)
            return {}
        
        # Parse coverage results
        coverage_data = self._parse_coverage_results()
        
        # Generate organized report
        report = self._generate_organized_report(coverage_data)
        
        # Save reports
        self._save_reports(report, coverage_data)
        
        return report
    
    def _parse_coverage_results(self) -> Dict[str, Any]:
        """Parse coverage results from JSON and XML."""
        coverage_data = {}
        
        # Parse JSON coverage data
        json_file = Path("coverage.json")
        if json_file.exists():
            with open(json_file) as f:
                coverage_data["json"] = json.load(f)
        
        # Parse XML coverage data
        xml_file = Path("coverage.xml")
        if xml_file.exists():
            tree = ET.parse(xml_file)
            coverage_data["xml"] = tree.getroot()
        
        return coverage_data
    
    def _generate_organized_report(self, coverage_data: Dict[str, Any]) -> Dict[str, Any]:
        """Generate organized coverage report by component."""
        if "json" not in coverage_data:
            return {"error": "No coverage data available"}
        
        json_data = coverage_data["json"]
        files = json_data.get("files", {})
        
        # Organize by component
        component_coverage = {}
        uncategorized_files = []
        
        for component_name, file_patterns in self.components.items():
            component_files = []
            total_statements = 0
            total_missing = 0
            
            for file_path, file_data in files.items():
                # Check if file matches any pattern in this component
                if any(pattern in file_path for pattern in file_patterns):
                    statements = file_data["summary"]["num_statements"]
                    missing = file_data["summary"]["missing_lines"]
                    covered = statements - missing
                    coverage_pct = (covered / statements * 100) if statements > 0 else 0
                    
                    component_files.append({
                        "file": file_path,
                        "statements": statements,
                        "missing": missing,
                        "covered": covered,
                        "coverage_percent": round(coverage_pct, 1),
                        "missing_lines": self._format_missing_lines(file_data["summary"]["missing_lines"])
                    })
                    
                    total_statements += statements
                    total_missing += missing
            
            if component_files:
                total_covered = total_statements - total_missing
                component_coverage_pct = (total_covered / total_statements * 100) if total_statements > 0 else 0
                
                component_coverage[component_name] = {
                    "files": component_files,
                    "summary": {
                        "total_statements": total_statements,
                        "total_missing": total_missing,
                        "total_covered": total_covered,
                        "coverage_percent": round(component_coverage_pct, 1)
                    }
                }
        
        # Find uncategorized files
        categorized_files = set()
        for file_patterns in self.components.values():
            for file_path in files.keys():
                if any(pattern in file_path for pattern in file_patterns):
                    categorized_files.add(file_path)
        
        for file_path in files.keys():
            if file_path not in categorized_files and not file_path.startswith("tests/"):
                uncategorized_files.append(file_path)
        
        # Overall summary
        total_statements = json_data["totals"]["num_statements"]
        total_missing = json_data["totals"]["missing_lines"]
        total_covered = total_statements - total_missing
        overall_coverage = (total_covered / total_statements * 100) if total_statements > 0 else 0
        
        return {
            "timestamp": datetime.now().isoformat(),
            "overall_summary": {
                "coverage_percent": round(overall_coverage, 1),
                "total_statements": total_statements,
                "total_covered": total_covered,
                "total_missing": total_missing
            },
            "components": component_coverage,
            "uncategorized_files": uncategorized_files
        }
    
    def _format_missing_lines(self, missing_lines: int) -> str:
        """Format missing lines count in a readable way."""
        if missing_lines == 0:
            return "✅ Fully covered"
        elif missing_lines < 10:
            return f"⚠️  {missing_lines} lines missing"
        elif missing_lines < 50:
            return f"🔶 {missing_lines} lines missing"
        else:
            return f"🔴 {missing_lines} lines missing"
    
    def _save_reports(self, report: Dict[str, Any], coverage_data: Dict[str, Any]):
        """Save coverage reports in multiple formats."""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        
        # Save organized JSON report
        json_file = self.output_dir / f"coverage_report_{timestamp}.json"
        with open(json_file, 'w') as f:
            json.dump(report, f, indent=2)
        
        # Generate readable text report
        text_report = self._generate_text_report(report)
        text_file = self.output_dir / f"coverage_summary_{timestamp}.txt"
        with open(text_file, 'w') as f:
            f.write(text_report)
        
        print(f"📄 Coverage reports saved:")
        print(f"   JSON: {json_file}")
        print(f"   Text: {text_file}")
        print(f"   HTML: {self.output_dir}/coverage_html/index.html")
    
    def _generate_text_report(self, report: Dict[str, Any]) -> str:
        """Generate human-readable text coverage report."""
        if "error" in report:
            return f"Error: {report['error']}"
        
        lines = []
        lines.append("=" * 70)
        lines.append("📊 DE ONDERBUIK V2 - COVERAGE REPORT")
        lines.append("=" * 70)
        lines.append(f"Generated: {report['timestamp']}")
        lines.append("")
        
        # Overall summary
        summary = report["overall_summary"]
        lines.append("🎯 OVERALL COVERAGE")
        lines.append("-" * 30)
        lines.append(f"Coverage:     {summary['coverage_percent']}%")
        lines.append(f"Statements:   {summary['total_statements']:,}")
        lines.append(f"Covered:      {summary['total_covered']:,}")
        lines.append(f"Missing:      {summary['total_missing']:,}")
        lines.append("")
        
        # Component breakdown
        lines.append("🔧 COMPONENT BREAKDOWN")
        lines.append("-" * 30)
        
        # Sort components by coverage percentage
        components = sorted(
            report["components"].items(),
            key=lambda x: x[1]["summary"]["coverage_percent"],
            reverse=True
        )
        
        for component_name, component_data in components:
            summary = component_data["summary"]
            coverage_pct = summary["coverage_percent"]
            
            # Add emoji based on coverage level
            if coverage_pct >= 80:
                emoji = "🟢"
            elif coverage_pct >= 60:
                emoji = "🟡"
            else:
                emoji = "🔴"
            
            lines.append(f"{emoji} {component_name}")
            lines.append(f"   Coverage: {coverage_pct}% ({summary['total_covered']}/{summary['total_statements']} lines)")
            
            # Show file details
            for file_info in component_data["files"]:
                file_coverage = file_info["coverage_percent"]
                missing_info = file_info["missing_lines"]
                lines.append(f"   📄 {file_info['file']}: {file_coverage}% - {missing_info}")
            
            lines.append("")
        
        # Recommendations
        lines.append("💡 RECOMMENDATIONS")
        lines.append("-" * 30)
        
        low_coverage_components = [
            (name, data["summary"]["coverage_percent"])
            for name, data in report["components"].items()
            if data["summary"]["coverage_percent"] < 50
        ]
        
        if low_coverage_components:
            lines.append("Priority areas for improvement:")
            for component, coverage in low_coverage_components:
                lines.append(f"   • {component}: {coverage}% coverage")
        else:
            lines.append("✅ All components have reasonable coverage (>50%)")
        
        lines.append("")
        lines.append("🎯 Next Steps:")
        lines.append("   1. Focus on components with <50% coverage")
        lines.append("   2. Add integration tests for workflow coverage")
        lines.append("   3. Include error scenario testing")
        lines.append("   4. Add performance test coverage")
        
        return "\n".join(lines)
    
    def print_summary(self, report: Dict[str, Any]):
        """Print a concise coverage summary to console."""
        if "error" in report:
            print(f"❌ {report['error']}")
            return
        
        summary = report["overall_summary"]
        print(f"\n📊 Coverage Summary: {summary['coverage_percent']}%")
        print(f"   Lines: {summary['total_covered']:,}/{summary['total_statements']:,}")
        
        print("\n🔧 Component Coverage:")
        for component_name, component_data in report["components"].items():
            coverage = component_data["summary"]["coverage_percent"]
            emoji = "🟢" if coverage >= 70 else "🟡" if coverage >= 40 else "🔴"
            print(f"   {emoji} {component_name}: {coverage}%")


def main():
    """Main coverage reporting entry point."""
    import argparse
    
    parser = argparse.ArgumentParser(description="Enhanced Coverage Reporting")
    parser.add_argument("--test-paths", nargs="+", default=["tests/smoke/", "tests/unit/"],
                       help="Test paths to include in coverage")
    parser.add_argument("--html", action="store_true", help="Generate HTML report")
    parser.add_argument("--summary-only", action="store_true", help="Show only summary")
    
    args = parser.parse_args()
    
    reporter = CoverageReporter()
    
    # Add HTML report if requested
    if args.html:
        args.test_paths.append("--cov-report=html")
    
    report = reporter.run_coverage_analysis(args.test_paths)
    
    if args.summary_only:
        reporter.print_summary(report)
    else:
        # Print full text report
        if "error" not in report:
            text_report = reporter._generate_text_report(report)
            print(text_report)
        else:
            print(f"❌ {report['error']}")


if __name__ == "__main__":
    main()
