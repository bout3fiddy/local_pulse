#!/usr/bin/env python3
"""
Multimodal AI Test Manager

This module manages test images for multimodal AI testing by:
1. Collecting segmented poster images from debug output
2. Organizing them for systematic multimodal testing
3. Running batch tests on the multimodal AI pipeline
4. Generating comprehensive test reports

Usage:
    python tests/multimodal_test_manager.py --collect
    python tests/multimodal_test_manager.py --test
    python tests/multimodal_test_manager.py --report
"""

import os
import json
import shutil
import asyncio
import sys
from pathlib import Path
from typing import List, Dict, Any, Optional
from datetime import datetime
import logging

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class MultimodalTestManager:
    """
    Manages multimodal AI testing workflow using segmented poster images.
    """
    
    def __init__(self, debug_dir: str = "debug/segmented_posters", test_dir: str = "tests/multimodal_images"):
        """
        Initialize the test manager.
        
        Args:
            debug_dir: Directory containing debug poster images
            test_dir: Directory for organized test images
        """
        self.debug_dir = Path(debug_dir)
        self.test_dir = Path(test_dir)
        self.results_dir = Path("tests/multimodal_results")
        
        # Create directories
        self.test_dir.mkdir(parents=True, exist_ok=True)
        self.results_dir.mkdir(parents=True, exist_ok=True)
        
        self.test_manifest = self.test_dir / "test_manifest.json"
        
    def collect_debug_images(self) -> Dict[str, Any]:
        """
        Collect segmented poster images from debug directory.
        
        Returns:
            Collection statistics and manifest
        """
        if not self.debug_dir.exists():
            logger.warning(f"Debug directory {self.debug_dir} does not exist")
            return {"collected": 0, "images": []}
        
        collected_images = []
        
        # Find all poster images in debug directory
        for image_file in self.debug_dir.glob("*.jpg"):
            # Parse filename: source_poster_XX_timestamp.jpg
            filename = image_file.name
            parts = filename.replace('.jpg', '').split('_')
            
            if len(parts) >= 4 and parts[-3] == 'poster':
                source_name = '_'.join(parts[:-3])
                poster_index = parts[-2]
                timestamp = parts[-1]
                
                # Copy to test directory with organized naming
                test_filename = f"test_{len(collected_images):04d}_{source_name}_poster_{poster_index}.jpg"
                test_path = self.test_dir / test_filename
                
                shutil.copy2(image_file, test_path)
                
                collected_images.append({
                    "test_id": f"test_{len(collected_images):04d}",
                    "source_image": source_name,
                    "poster_index": int(poster_index),
                    "original_file": str(image_file),
                    "test_file": str(test_path),
                    "timestamp": timestamp,
                    "collected_at": datetime.now().isoformat(),
                    "tested": False,
                    "test_results": None
                })
        
        # Save manifest
        manifest = {
            "collected_at": datetime.now().isoformat(),
            "total_images": len(collected_images),
            "debug_dir": str(self.debug_dir),
            "test_dir": str(self.test_dir),
            "images": collected_images
        }
        
        with open(self.test_manifest, 'w') as f:
            json.dump(manifest, f, indent=2)
        
        logger.info(f"Collected {len(collected_images)} poster images for testing")
        return manifest
    
    async def run_multimodal_tests(self) -> Dict[str, Any]:
        """
        Run multimodal AI tests on collected images.
        
        Returns:
            Test results summary
        """
        if not self.test_manifest.exists():
            logger.error("No test manifest found. Run collect_debug_images() first.")
            return {"error": "No test manifest found"}
        
        # Load manifest
        with open(self.test_manifest, 'r') as f:
            manifest = json.load(f)
        
        # Import pipeline for testing
        try:
            from app.pipeline import EventPosterPipeline
            from app.processors.multimodal_processor import MultiModalProcessor
            from app.core.config import get_settings
        except ImportError as e:
            logger.error(f"Failed to import pipeline components: {e}")
            return {"error": f"Import failed: {e}"}
        
        # Initialize components
        settings = get_settings()
        multimodal_processor = MultiModalProcessor()
        
        test_results = []
        successful_tests = 0
        failed_tests = 0
        
        for i, image_info in enumerate(manifest["images"]):
            test_id = image_info["test_id"]
            test_file = image_info["test_file"]
            
            logger.info(f"Testing {test_id} ({i+1}/{len(manifest['images'])})")
            
            try:
                # Test multimodal AI processing on segmented poster
                start_time = datetime.now()
                
                # Read image for multimodal processing
                with open(test_file, 'rb') as f:
                    image_bytes = f.read()
                
                # Call multimodal AI
                ai_response = await multimodal_processor.extract_event_info(
                    image_bytes, 
                    user_id=f"test_{test_id}"
                )
                
                end_time = datetime.now()
                processing_time = (end_time - start_time).total_seconds()
                
                # Parse and validate results
                test_result = {
                    "test_id": test_id,
                    "success": ai_response.success,
                    "processing_time": processing_time,
                    "timestamp": end_time.isoformat(),
                    "ai_response": {
                        "content": ai_response.content,
                        "success": ai_response.success,
                        "error_message": ai_response.error_message,
                        "usage": {
                            "model_name": ai_response.usage.model_name if ai_response.usage else None,
                            "provider": ai_response.usage.provider if ai_response.usage else None,
                            "inference_time": ai_response.usage.inference_time_seconds if ai_response.usage else None
                        }
                    }
                }
                
                if ai_response.success:
                    successful_tests += 1
                    # Try to parse event data
                    try:
                        event_data = json.loads(ai_response.content)
                        test_result["event_data"] = event_data
                        test_result["has_event_name"] = bool(event_data.get("eventName"))
                        test_result["has_venue"] = bool(event_data.get("venue", {}).get("name"))
                        test_result["has_date"] = bool(event_data.get("date", {}).get("iso_startDate"))
                    except json.JSONDecodeError:
                        test_result["parse_error"] = "Could not parse AI response as JSON"
                else:
                    failed_tests += 1
                    test_result["error"] = ai_response.error_message
                
                test_results.append(test_result)
                
                # Update manifest
                image_info["tested"] = True
                image_info["test_results"] = test_result
                
            except Exception as e:
                logger.error(f"Error testing {test_id}: {e}")
                failed_tests += 1
                test_results.append({
                    "test_id": test_id,
                    "success": False,
                    "error": str(e),
                    "timestamp": datetime.now().isoformat()
                })
        
        # Save updated manifest
        manifest["last_tested"] = datetime.now().isoformat()
        with open(self.test_manifest, 'w') as f:
            json.dump(manifest, f, indent=2)
        
        # Generate test summary
        summary = {
            "test_run_id": f"run_{datetime.now().strftime('%Y%m%d_%H%M%S')}",
            "timestamp": datetime.now().isoformat(),
            "total_tests": len(test_results),
            "successful_tests": successful_tests,
            "failed_tests": failed_tests,
            "success_rate": successful_tests / len(test_results) if test_results else 0,
            "test_results": test_results
        }
        
        # Save detailed results
        results_file = self.results_dir / f"multimodal_test_results_{summary['test_run_id']}.json"
        with open(results_file, 'w') as f:
            json.dump(summary, f, indent=2)
        
        logger.info(f"Multimodal testing complete: {successful_tests}/{len(test_results)} successful")
        return summary
    
    def generate_test_report(self) -> str:
        """
        Generate a comprehensive test report.
        
        Returns:
            HTML report content
        """
        # Find latest test results
        latest_results = None
        for results_file in self.results_dir.glob("multimodal_test_results_*.json"):
            with open(results_file, 'r') as f:
                results = json.load(f)
                if latest_results is None or results["timestamp"] > latest_results["timestamp"]:
                    latest_results = results
        
        if not latest_results:
            return "<h1>No test results found</h1>"
        
        # Generate HTML report
        html = f"""
        <!DOCTYPE html>
        <html>
        <head>
            <title>Multimodal AI Test Report</title>
            <style>
                body {{ font-family: Arial, sans-serif; margin: 20px; }}
                .summary {{ background: #f0f8ff; padding: 15px; border-radius: 5px; margin-bottom: 20px; }}
                .success {{ color: green; }}
                .error {{ color: red; }}
                .test-item {{ border: 1px solid #ddd; margin: 10px 0; padding: 10px; border-radius: 5px; }}
                .test-success {{ border-left: 5px solid green; }}
                .test-failure {{ border-left: 5px solid red; }}
                .json-view {{ background: #f5f5f5; padding: 10px; border-radius: 3px; font-family: monospace; font-size: 12px; }}
            </style>
        </head>
        <body>
            <h1>🧪 Multimodal AI Test Report</h1>
            
            <div class="summary">
                <h2>Test Summary</h2>
                <p><strong>Test Run ID:</strong> {latest_results['test_run_id']}</p>
                <p><strong>Timestamp:</strong> {latest_results['timestamp']}</p>
                <p><strong>Total Tests:</strong> {latest_results['total_tests']}</p>
                <p><strong>Successful Tests:</strong> <span class="success">{latest_results['successful_tests']}</span></p>
                <p><strong>Failed Tests:</strong> <span class="error">{latest_results['failed_tests']}</span></p>
                <p><strong>Success Rate:</strong> {latest_results['success_rate']:.1%}</p>
            </div>
            
            <h2>Individual Test Results</h2>
        """
        
        for test in latest_results['test_results']:
            success_class = "test-success" if test.get('success', False) else "test-failure"
            status = "✅ PASS" if test.get('success', False) else "❌ FAIL"
            
            html += f"""
            <div class="test-item {success_class}">
                <h3>{test['test_id']} - {status}</h3>
                <p><strong>Processing Time:</strong> {test.get('processing_time', 'N/A')}s</p>
            """
            
            if test.get('success', False):
                event_data = test.get('event_data', {})
                html += f"""
                <p><strong>Event Name:</strong> {event_data.get('eventName', 'N/A')}</p>
                <p><strong>Venue:</strong> {event_data.get('venue', {}).get('name', 'N/A')}</p>
                <p><strong>Date:</strong> {event_data.get('date', {}).get('iso_startDate', 'N/A')}</p>
                <details>
                    <summary>Full AI Response</summary>
                    <div class="json-view">{json.dumps(event_data, indent=2)}</div>
                </details>
                """
            else:
                error_msg = test.get('error', test.get('ai_response', {}).get('error_message', 'Unknown error'))
                html += f"<p><strong>Error:</strong> <span class='error'>{error_msg}</span></p>"
            
            html += "</div>"
        
        html += """
        </body>
        </html>
        """
        
        # Save report
        report_file = self.results_dir / f"test_report_{latest_results['test_run_id']}.html"
        with open(report_file, 'w') as f:
            f.write(html)
        
        logger.info(f"Test report generated: {report_file}")
        return html

async def main():
    """Main CLI interface for test manager."""
    import argparse
    
    parser = argparse.ArgumentParser(description="Multimodal AI Test Manager")
    parser.add_argument("--collect", action="store_true", help="Collect debug images for testing")
    parser.add_argument("--test", action="store_true", help="Run multimodal AI tests")
    parser.add_argument("--report", action="store_true", help="Generate test report")
    parser.add_argument("--all", action="store_true", help="Run full workflow: collect, test, report")
    
    args = parser.parse_args()
    
    manager = MultimodalTestManager()
    
    if args.collect or args.all:
        logger.info("Collecting debug images...")
        manifest = manager.collect_debug_images()
        print(f"✅ Collected {manifest['total_images']} images")
    
    if args.test or args.all:
        logger.info("Running multimodal AI tests...")
        results = await manager.run_multimodal_tests()
        if "error" not in results:
            print(f"✅ Tests complete: {results['successful_tests']}/{results['total_tests']} successful")
        else:
            print(f"❌ Test error: {results['error']}")
    
    if args.report or args.all:
        logger.info("Generating test report...")
        report = manager.generate_test_report()
        print("✅ Test report generated")

if __name__ == "__main__":
    asyncio.run(main())
