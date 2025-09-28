#!/usr/bin/env python3
"""
Gemini 2.5 Flash Lite Model Comparison Script

Purpose:
    Compare three variants of Gemini 2.5 Flash Lite for vision OCR:
    1. Current google/gemini-2.5-flash-lite model
    2. New google/gemini-2.5-flash-lite-preview-09-2025 model
    3. New preview model with reasoning enabled

Critical Components:
    - Uses temporary model configuration without permanent changes
    - Tests vision OCR pipeline only (no enrichment)
    - Runs on multiple images for comprehensive comparison
    - Tracks costs, performance, and quality metrics
    - Generates detailed comparison report

Navigation Guide:
    1. ModelTestConfig: Configuration for each model variant
    2. VisionOCRTester: Handles vision OCR testing with different models
    3. ComparisonRunner: Orchestrates the comparison tests
    4. ResultAnalyzer: Analyzes and compares results
    5. main(): Runs comparison on selected images

Design Decisions:
    - No permanent codebase changes - uses temporary configuration
    - Focused on vision OCR only, no enrichment pipeline
    - Comprehensive metrics: cost, speed, quality, reasoning depth
    - Multiple image testing for statistical relevance
    - Detailed logging for analysis

Dependencies:
    - Uses existing ImageIngestor and OpenRouterClient
    - Leverages cost tracking for accurate cost comparison
    - Integrates with current logging infrastructure

Example Usage:
    poetry run python scripts/gemini_flash_lite_comparison.py

Performance Notes:
    - Each test run processes 5 images with 3 model variants = 15 total API calls
    - Expected runtime: 2-3 minutes depending on model response times
    - Cost estimate: $0.01-0.05 total for all tests
"""

import json
import logging
import os
import time
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any, Dict, List, Optional
from datetime import datetime

# Import the existing components
from de_onderbuik.core.openrouter import OpenRouterClient
from de_onderbuik.scrapers.ingest_image import ImageIngestor
from de_onderbuik.utils.cost_calculator import get_global_cost_tracker

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

@dataclass
class ModelTestConfig:
    """Configuration for each model variant test."""
    name: str
    model_id: str
    reasoning_enabled: bool = False
    description: str = ""

@dataclass
class VisionTestResult:
    """Result from a single vision OCR test."""
    model_config: ModelTestConfig
    image_path: str
    extracted_text: str
    processing_time: float
    token_usage: Dict[str, int]
    cost: float
    error: Optional[str] = None
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for JSON serialization."""
        result = asdict(self)
        result['model_config'] = asdict(self.model_config)
        return result

class VisionOCRTester:
    """Handles vision OCR testing with different model configurations."""
    
    def __init__(self):
        """Initialize the vision OCR tester."""
        self.cost_tracker = get_global_cost_tracker()
        self.logger = logging.getLogger(f"{__name__}.VisionOCRTester")
        
    def test_model_on_image(self, model_config: ModelTestConfig, image_path: str) -> VisionTestResult:
        """
        Test a specific model configuration on a single image.
        
        @param model_config: Model configuration to test
        @param image_path: Path to the image to process
        @return: Test result with metrics and extracted text
        """
        self.logger.info(f"Testing {model_config.name} on {Path(image_path).name}")
        
        start_time = time.time()
        
        try:
            # Create ImageIngestor with the specific model
            # ImageIngestor creates its own OpenRouterClient internally
            ingestor = ImageIngestor(model=model_config.model_id)
            
            # Track initial cost
            initial_cost = self.cost_tracker.get_total_cost()
            
            # Extract text with or without reasoning
            if model_config.reasoning_enabled:
                # Use reasoning-enabled extraction
                extracted_text = self._extract_with_reasoning(ingestor, image_path)
            else:
                # Standard extraction
                extracted_text = ingestor.ingest_and_extract(image_path)
            
            processing_time = time.time() - start_time
            
            # Calculate cost for this operation
            final_cost = self.cost_tracker.get_total_cost()
            operation_cost = final_cost - initial_cost
            
            # Get token usage (estimated from cost)
            token_usage = self._estimate_token_usage(operation_cost, model_config.model_id)
            
            return VisionTestResult(
                model_config=model_config,
                image_path=image_path,
                extracted_text=extracted_text,
                processing_time=processing_time,
                token_usage=token_usage,
                cost=operation_cost
            )
            
        except Exception as e:
            processing_time = time.time() - start_time
            self.logger.error(f"Error testing {model_config.name} on {image_path}: {e}")
            
            return VisionTestResult(
                model_config=model_config,
                image_path=image_path,
                extracted_text="",
                processing_time=processing_time,
                token_usage={"input": 0, "output": 0},
                cost=0.0,
                error=str(e)
            )
    
    def _extract_with_reasoning(self, ingestor: ImageIngestor, image_path: str) -> str:
        """
        Extract text with reasoning enabled.
        
        @param ingestor: ImageIngestor instance
        @param image_path: Path to the image
        @return: Extracted text
        """
        # For reasoning, we'll modify the prompt to explicitly request step-by-step analysis
        reasoning_prompt = """Analyze this poster image step by step:

1. First, identify what type of event or content this poster is advertising
2. Then, carefully read and extract all text visible in the image
3. Finally, organize the extracted text in a clear, structured format

Please provide your reasoning process and then the final extracted text."""
        
        return ingestor.extract_text_from_image(image_path, custom_prompt=reasoning_prompt)
    
    def _estimate_token_usage(self, cost: float, model_id: str) -> Dict[str, int]:
        """
        Estimate token usage based on cost and model pricing.
        
        @param cost: Operation cost in USD
        @param model_id: Model identifier
        @return: Estimated input and output tokens
        """
        # Pricing from OpenRouter (per 1M tokens)
        if "flash-lite-preview" in model_id:
            input_price = 0.10  # $0.10/M input tokens
            output_price = 0.40  # $0.40/M output tokens
        else:
            # Assume similar pricing for regular flash-lite
            input_price = 0.10
            output_price = 0.40
        
        # Estimate tokens (rough approximation assuming 70% input, 30% output)
        total_tokens = (cost * 1_000_000) / ((input_price * 0.7) + (output_price * 0.3))
        
        return {
            "input": int(total_tokens * 0.7),
            "output": int(total_tokens * 0.3),
            "total": int(total_tokens)
        }

class ComparisonRunner:
    """Orchestrates the model comparison tests."""
    
    def __init__(self):
        """Initialize the comparison runner."""
        self.tester = VisionOCRTester()
        self.logger = logging.getLogger(f"{__name__}.ComparisonRunner")
        
        # Define model configurations
        self.model_configs = [
            ModelTestConfig(
                name="Current Flash Lite",
                model_id="google/gemini-2.5-flash-lite",
                reasoning_enabled=False,
                description="Current production Gemini 2.5 Flash Lite model"
            ),
            ModelTestConfig(
                name="Preview Flash Lite",
                model_id="google/gemini-2.5-flash-lite-preview-09-2025",
                reasoning_enabled=False,
                description="New Gemini 2.5 Flash Lite Preview (Sept 2025) - optimized for speed and cost"
            ),
            ModelTestConfig(
                name="Preview with Reasoning",
                model_id="google/gemini-2.5-flash-lite-preview-09-2025",
                reasoning_enabled=True,
                description="New Preview model with reasoning enabled for deeper analysis"
            )
        ]
    
    def run_comparison(self, image_paths: List[str]) -> List[VisionTestResult]:
        """
        Run comparison tests on multiple images with all model configurations.
        
        @param image_paths: List of image paths to test
        @return: List of all test results
        """
        all_results = []
        total_tests = len(self.model_configs) * len(image_paths)
        
        self.logger.info(f"Starting comparison tests: {len(self.model_configs)} models × {len(image_paths)} images = {total_tests} tests")
        
        for i, image_path in enumerate(image_paths):
            self.logger.info(f"Processing image {i+1}/{len(image_paths)}: {Path(image_path).name}")
            
            for j, model_config in enumerate(self.model_configs):
                test_num = i * len(self.model_configs) + j + 1
                self.logger.info(f"Test {test_num}/{total_tests}: {model_config.name}")
                
                result = self.tester.test_model_on_image(model_config, image_path)
                all_results.append(result)
                
                # Log immediate result
                if result.error:
                    self.logger.error(f"❌ {model_config.name} failed: {result.error}")
                else:
                    self.logger.info(f"✅ {model_config.name}: {len(result.extracted_text)} chars, {result.processing_time:.2f}s, ${result.cost:.6f}")
        
        self.logger.info(f"Comparison tests completed: {len(all_results)} results")
        return all_results

class ResultAnalyzer:
    """Analyzes and compares test results."""
    
    def __init__(self):
        """Initialize the result analyzer."""
        self.logger = logging.getLogger(f"{__name__}.ResultAnalyzer")
    
    def analyze_results(self, results: List[VisionTestResult]) -> Dict[str, Any]:
        """
        Analyze test results and generate comparison metrics.
        
        @param results: List of test results
        @return: Analysis summary
        """
        self.logger.info("Analyzing test results...")
        
        # Group results by model
        results_by_model = {}
        for result in results:
            model_name = result.model_config.name
            if model_name not in results_by_model:
                results_by_model[model_name] = []
            results_by_model[model_name].append(result)
        
        # Calculate metrics for each model
        model_metrics = {}
        for model_name, model_results in results_by_model.items():
            successful_results = [r for r in model_results if not r.error]
            
            if successful_results:
                model_metrics[model_name] = {
                    "success_rate": len(successful_results) / len(model_results),
                    "avg_processing_time": sum(r.processing_time for r in successful_results) / len(successful_results),
                    "total_cost": sum(r.cost for r in successful_results),
                    "avg_cost_per_image": sum(r.cost for r in successful_results) / len(successful_results),
                    "avg_text_length": sum(len(r.extracted_text) for r in successful_results) / len(successful_results),
                    "total_tokens": sum(r.token_usage.get("total", 0) for r in successful_results),
                    "avg_tokens_per_image": sum(r.token_usage.get("total", 0) for r in successful_results) / len(successful_results),
                    "errors": [r.error for r in model_results if r.error]
                }
            else:
                model_metrics[model_name] = {
                    "success_rate": 0.0,
                    "errors": [r.error for r in model_results]
                }
        
        # Generate comparison summary
        analysis = {
            "test_summary": {
                "total_tests": len(results),
                "total_images": len(set(r.image_path for r in results)),
                "total_models": len(set(r.model_config.name for r in results)),
                "test_timestamp": datetime.now().isoformat()
            },
            "model_metrics": model_metrics,
            "cost_comparison": self._generate_cost_comparison(model_metrics),
            "performance_comparison": self._generate_performance_comparison(model_metrics),
            "quality_comparison": self._generate_quality_comparison(results_by_model)
        }
        
        return analysis
    
    def _generate_cost_comparison(self, model_metrics: Dict[str, Any]) -> Dict[str, Any]:
        """Generate cost comparison analysis."""
        cost_data = {}
        for model_name, metrics in model_metrics.items():
            if "avg_cost_per_image" in metrics:
                cost_data[model_name] = {
                    "avg_cost_per_image": metrics["avg_cost_per_image"],
                    "total_cost": metrics["total_cost"],
                    "cost_efficiency": metrics["avg_text_length"] / metrics["avg_cost_per_image"] if metrics["avg_cost_per_image"] > 0 else 0
                }
        
        # Find most cost-effective model
        if cost_data:
            most_efficient = min(cost_data.keys(), key=lambda k: cost_data[k]["avg_cost_per_image"])
            cost_savings = {}
            base_cost = cost_data[most_efficient]["avg_cost_per_image"]
            
            for model_name, data in cost_data.items():
                if model_name != most_efficient:
                    savings_pct = ((data["avg_cost_per_image"] - base_cost) / base_cost) * 100
                    cost_savings[model_name] = f"{savings_pct:.1f}% more expensive than {most_efficient}"
        
        return {
            "cost_data": cost_data,
            "most_cost_effective": most_efficient if cost_data else None,
            "cost_savings_analysis": cost_savings if cost_data else {}
        }
    
    def _generate_performance_comparison(self, model_metrics: Dict[str, Any]) -> Dict[str, Any]:
        """Generate performance comparison analysis."""
        performance_data = {}
        for model_name, metrics in model_metrics.items():
            if "avg_processing_time" in metrics:
                performance_data[model_name] = {
                    "avg_processing_time": metrics["avg_processing_time"],
                    "success_rate": metrics["success_rate"],
                    "throughput": 1 / metrics["avg_processing_time"] if metrics["avg_processing_time"] > 0 else 0
                }
        
        # Find fastest model
        if performance_data:
            fastest = min(performance_data.keys(), key=lambda k: performance_data[k]["avg_processing_time"])
        
        return {
            "performance_data": performance_data,
            "fastest_model": fastest if performance_data else None
        }
    
    def _generate_quality_comparison(self, results_by_model: Dict[str, List[VisionTestResult]]) -> Dict[str, Any]:
        """Generate quality comparison analysis."""
        quality_data = {}
        
        for model_name, model_results in results_by_model.items():
            successful_results = [r for r in model_results if not r.error and r.extracted_text.strip()]
            
            if successful_results:
                # Basic quality metrics
                text_lengths = [len(r.extracted_text) for r in successful_results]
                quality_data[model_name] = {
                    "avg_text_length": sum(text_lengths) / len(text_lengths),
                    "min_text_length": min(text_lengths),
                    "max_text_length": max(text_lengths),
                    "extraction_success_rate": len(successful_results) / len(model_results),
                    "sample_extractions": [
                        {
                            "image": Path(r.image_path).name,
                            "text_preview": r.extracted_text[:200] + "..." if len(r.extracted_text) > 200 else r.extracted_text
                        }
                        for r in successful_results[:2]  # First 2 samples
                    ]
                }
        
        return quality_data
    
    def print_summary(self, analysis: Dict[str, Any]):
        """Print a formatted summary of the analysis."""
        print("\n" + "="*80)
        print("GEMINI 2.5 FLASH LITE MODEL COMPARISON RESULTS")
        print("="*80)
        
        # Test summary
        summary = analysis["test_summary"]
        print(f"\n📊 Test Summary:")
        print(f"   Total Tests: {summary['total_tests']}")
        print(f"   Images Tested: {summary['total_images']}")
        print(f"   Models Compared: {summary['total_models']}")
        print(f"   Test Time: {summary['test_timestamp']}")
        
        # Cost comparison
        cost_comp = analysis["cost_comparison"]
        print(f"\n💰 Cost Analysis:")
        if cost_comp.get("most_cost_effective"):
            print(f"   Most Cost-Effective: {cost_comp['most_cost_effective']}")
        
        for model_name, cost_data in cost_comp.get("cost_data", {}).items():
            print(f"   {model_name}:")
            print(f"     - Avg Cost per Image: ${cost_data['avg_cost_per_image']:.6f}")
            print(f"     - Total Cost: ${cost_data['total_cost']:.6f}")
            print(f"     - Cost Efficiency: {cost_data['cost_efficiency']:.1f} chars/$")
        
        # Performance comparison
        perf_comp = analysis["performance_comparison"]
        print(f"\n⚡ Performance Analysis:")
        if perf_comp.get("fastest_model"):
            print(f"   Fastest Model: {perf_comp['fastest_model']}")
        
        for model_name, perf_data in perf_comp.get("performance_data", {}).items():
            print(f"   {model_name}:")
            print(f"     - Avg Processing Time: {perf_data['avg_processing_time']:.2f}s")
            print(f"     - Success Rate: {perf_data['success_rate']:.1%}")
            print(f"     - Throughput: {perf_data['throughput']:.2f} images/sec")
        
        # Quality comparison
        quality_comp = analysis["quality_comparison"]
        print(f"\n📝 Quality Analysis:")
        for model_name, quality_data in quality_comp.items():
            print(f"   {model_name}:")
            print(f"     - Avg Text Length: {quality_data['avg_text_length']:.1f} chars")
            print(f"     - Extraction Success Rate: {quality_data['extraction_success_rate']:.1%}")
            print(f"     - Text Range: {quality_data['min_text_length']}-{quality_data['max_text_length']} chars")
        
        print("\n" + "="*80)

def select_test_images(images_dir: str, count: int = 5) -> List[str]:
    """
    Select a diverse set of test images.
    
    @param images_dir: Directory containing images
    @param count: Number of images to select
    @return: List of selected image paths
    """
    images_path = Path(images_dir)
    
    # Get all image files
    image_extensions = {'.jpg', '.jpeg', '.png', '.JPG', '.JPEG', '.PNG'}
    all_images = [
        str(img) for img in images_path.iterdir()
        if img.suffix in image_extensions and img.is_file()
    ]
    
    if len(all_images) <= count:
        return all_images
    
    # Select diverse images (try to get different types/sizes)
    selected = []
    
    # Priority images for testing (if they exist)
    priority_patterns = [
        "IMG_8257.jpg",  # Simple filename
        "village_coffee_poster",  # Known poster
        "F2A34B40",  # UUID-style filename
        "346DF1D1",  # Another UUID-style
        "2E05B00C"   # Another UUID-style
    ]
    
    for pattern in priority_patterns:
        if len(selected) >= count:
            break
        
        matching = [img for img in all_images if pattern in img and img not in selected]
        if matching:
            selected.append(matching[0])
    
    # Fill remaining slots with other images
    remaining = [img for img in all_images if img not in selected]
    selected.extend(remaining[:count - len(selected)])
    
    return selected[:count]

def main():
    """Main function to run the Gemini Flash Lite comparison."""
    logger.info("Starting Gemini 2.5 Flash Lite Model Comparison")
    
    # Select test images
    images_dir = "/Users/swadhinnanda/Projects/git/local_pulse/images"
    test_images = select_test_images(images_dir, count=5)
    
    logger.info(f"Selected {len(test_images)} test images:")
    for img in test_images:
        logger.info(f"  - {Path(img).name}")
    
    # Run comparison
    runner = ComparisonRunner()
    results = runner.run_comparison(test_images)
    
    # Analyze results
    analyzer = ResultAnalyzer()
    analysis = analyzer.analyze_results(results)
    
    # Save detailed results
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    results_file = f"/Users/swadhinnanda/Projects/git/local_pulse/outputs/gemini_flash_lite_comparison_{timestamp}.json"
    
    # Ensure outputs directory exists
    Path(results_file).parent.mkdir(exist_ok=True)
    
    # Prepare data for JSON serialization
    json_data = {
        "analysis": analysis,
        "detailed_results": [result.to_dict() for result in results]
    }
    
    with open(results_file, 'w') as f:
        json.dump(json_data, f, indent=2, default=str)
    
    logger.info(f"Detailed results saved to: {results_file}")
    
    # Print summary
    analyzer.print_summary(analysis)
    
    # Print final recommendation
    cost_data = analysis["cost_comparison"].get("cost_data", {})
    perf_data = analysis["performance_comparison"].get("performance_data", {})
    
    if cost_data and perf_data:
        print(f"\n🎯 RECOMMENDATION:")
        
        # Find best overall model based on cost and performance
        model_scores = {}
        for model_name in cost_data.keys():
            if model_name in perf_data:
                # Normalize and combine cost efficiency and speed (lower cost, higher speed is better)
                cost_score = 1 / cost_data[model_name]["avg_cost_per_image"]  # Higher is better
                speed_score = 1 / perf_data[model_name]["avg_processing_time"]  # Higher is better
                success_score = perf_data[model_name]["success_rate"]  # Higher is better
                
                # Weighted combined score (cost 40%, speed 30%, reliability 30%)
                combined_score = (cost_score * 0.4) + (speed_score * 0.3) + (success_score * 0.3)
                model_scores[model_name] = combined_score
        
        if model_scores:
            best_model = max(model_scores.keys(), key=lambda k: model_scores[k])
            print(f"   Best Overall Model: {best_model}")
            print(f"   Reason: Optimal balance of cost, speed, and reliability")
            
            # Cost savings analysis
            current_cost = cost_data.get("Current Flash Lite", {}).get("avg_cost_per_image", 0)
            best_cost = cost_data.get(best_model, {}).get("avg_cost_per_image", 0)
            
            if current_cost > 0 and best_cost > 0 and best_model != "Current Flash Lite":
                savings_pct = ((current_cost - best_cost) / current_cost) * 100
                print(f"   Potential Savings: {savings_pct:.1f}% cost reduction vs current model")
    
    logger.info("Gemini Flash Lite comparison completed successfully!")

if __name__ == "__main__":
    main()
