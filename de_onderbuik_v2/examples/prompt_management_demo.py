#!/usr/bin/env python3
"""
Demonstration of the Advanced Prompt Management System.

This script shows how to use the new prompt management capabilities including:
- Hot-reloadable prompts
- A/B testing
- Validation
- Analytics
"""

import asyncio
import json
from pathlib import Path
from datetime import datetime

from prompts import initialize_prompt_system
from utils.logging_config import get_logger


async def main():
    """Demonstrate prompt management system capabilities."""
    logger = get_logger(__name__)
    
    print("🚀 De Onderbuik v2 - Prompt Management Demo")
    print("=" * 50)
    
    # Initialize the prompt system
    prompts_dir = Path("./prompts")
    prompt_manager, prompt_validator, ab_framework = initialize_prompt_system(
        prompts_dir=prompts_dir,
        logger=logger,
        enable_hot_reload=True,
        enable_ab_testing=True,
        strict_validation=False
    )
    
    print(f"✅ Prompt system initialized with {len(prompt_manager.prompts)} prompts")
    
    # Demo 1: List available prompts
    print("\n📋 Available Prompts:")
    prompts_list = prompt_manager.list_prompts()
    for prompt_name, info in prompts_list.items():
        print(f"  • {prompt_name} (versions: {', '.join(info['versions'])})")
    
    # Demo 2: Get and render a prompt
    print("\n🎯 Rendering Multimodal Analysis Prompt:")
    rendered_prompt = prompt_manager.get_prompt(
        name="multimodal_analysis",
        version="latest",
        variables={
            "language": "en",
            "focus_entities": ["PERSON", "ORGANIZATION"],
            "confidence_threshold": 0.8
        }
    )
    
    if rendered_prompt:
        print("System prompt preview:")
        print(rendered_prompt["system"][:200] + "...")
        print(f"Metadata: {rendered_prompt.get('_metadata', {})}")
    
    # Demo 3: Validate a prompt
    print("\n🔍 Validating Prompts:")
    
    # Validate existing prompt
    multimodal_prompt = prompt_manager.prompts["multimodal_analysis"]["1.0"].content
    validation_result = prompt_validator.validate_prompt(
        prompt_data=multimodal_prompt,
        prompt_name="multimodal_analysis",
        version="1.0"
    )
    
    print(f"Validation result: {'✅ VALID' if validation_result.is_valid else '❌ INVALID'}")
    print(f"Quality score: {validation_result.quality_score:.2f}")
    print(f"Issues found: {len(validation_result.issues)}")
    
    if validation_result.issues:
        for issue in validation_result.issues[:3]:  # Show first 3 issues
            print(f"  • {issue.level.value.upper()}: {issue.message}")
    
    # Demo 4: A/B Testing
    if ab_framework:
        print("\n🧪 A/B Testing Demo:")
        
        # Create a test (would normally have two different prompt versions)
        test_created = ab_framework.create_test(
            test_id="demo_test_001",
            name="Multimodal Analysis Optimization",
            description="Testing improved entity extraction accuracy",
            prompt_name="multimodal_analysis",
            variant_a_version="1.0",
            variant_b_version="1.0",  # Same version for demo
            traffic_split=0.5,
            max_duration_days=7,
            min_sample_size=50
        )
        
        print(f"Test created: {test_created.test_id}")
        
        # Start the test
        started = ab_framework.start_test("demo_test_001")
        print(f"Test started: {started}")
        
        # Simulate some results
        print("Simulating test results...")
        for i in range(10):
            variant = "A" if i % 2 == 0 else "B"
            success_rate = 0.85 if variant == "A" else 0.90  # B slightly better
            cost = 0.003 if variant == "A" else 0.0035  # A slightly cheaper
            latency = 1200 if variant == "A" else 1100  # B slightly faster
            
            ab_framework.record_result(
                test_id="demo_test_001",
                variant=variant,
                metrics={
                    "success_rate": 1.0 if i % 10 < success_rate * 10 else 0.0,
                    "cost_usd": cost,
                    "latency_ms": latency,
                    "user_satisfaction": 0.8 + (i % 3) * 0.1
                }
            )
        
        # Get test summary
        summary = ab_framework.get_test_summary("demo_test_001")
        if summary:
            print(f"Test summary: {summary['test_info']['winner'] or 'No winner yet'}")
            print(f"Sample sizes: A={summary['sample_sizes']['variant_a']}, B={summary['sample_sizes']['variant_b']}")
    
    # Demo 5: Analytics
    print("\n📊 Analytics Demo:")
    
    # Track some usage for analytics
    for i in range(5):
        prompt_manager.track_usage(
            prompt_name="multimodal_analysis",
            version="1.0",
            success=True,
            cost_usd=0.003,
            latency_ms=1200,
            input_tokens=150,
            output_tokens=80,
            request_id=f"demo_request_{i}"
        )
    
    analytics = prompt_manager.get_prompt_analytics(
        prompt_name="multimodal_analysis",
        days=1
    )
    
    if "error" not in analytics:
        print(f"Analytics for multimodal_analysis:")
        print(f"  • Total requests: {analytics['total_requests']}")
        print(f"  • Success rate: {analytics['success_rate']:.2%}")
        print(f"  • Average cost: ${analytics['avg_cost_usd']:.6f}")
        print(f"  • Average latency: {analytics['avg_latency_ms']:.0f}ms")
    
    # Demo 6: Hot-reload simulation
    print("\n🔥 Hot-reload Capability:")
    print("The system monitors prompt files for changes and reloads automatically.")
    print("Try editing a prompt file to see hot-reload in action!")
    
    print("\n🎉 Demo completed successfully!")
    print("\nNext steps:")
    print("• Edit prompt files in ./prompts/ to see hot-reload")
    print("• Use the API endpoints at /api/v2/prompts/* for integration")
    print("• Check validation reports for prompt quality")
    print("• Set up A/B tests for prompt optimization")


if __name__ == "__main__":
    asyncio.run(main())
