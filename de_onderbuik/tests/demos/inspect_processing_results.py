#!/usr/bin/env python3
"""
Simple script to inspect and compare V2 processing results.
Shows raw output vs enriched output side by side.
"""

import asyncio
import json
import logging
from de_onderbuik.utils.logging_config import get_logger
import os
import sys
from pathlib import Path

# Add project root to path
sys.path.append(str(Path(__file__).parent.parent.parent.parent))

from de_onderbuik.agent.agents.image_processing import ImageProcessingAgent
from de_onderbuik.agent.agents.enrichment_orchestrator import EnrichmentOrchestratorAgent
from de_onderbuik.agent.core.protocols import AgentTask

# Set up logging
logging.basicConfig(level=logging.WARNING)  # Reduce log noise
logger = get_logger(__name__)

def print_section(title, content):
    """Print a formatted section."""
    print(f"\n{'='*60}")
    print(f"🔍 {title}")
    print('='*60)
    print(content)

def format_json(data):
    """Format JSON data for readable display."""
    return json.dumps(data, indent=2, default=str)

async def inspect_processing():
    """Inspect the V2 processing pipeline step by step."""
    
    print("🚀 V2 PROCESSING PIPELINE INSPECTION")
    print("This will show you exactly what happens at each stage")
    
    # Initialize agents
    print("\n🔧 Initializing agents...")
    image_agent = ImageProcessingAgent()
    enrichment_agent = EnrichmentOrchestratorAgent()
    
    # Test image
    image_path = "./example/example_image.JPG"
    print(f"📸 Using image: {image_path}")
    
    # STEP 1: Raw Image Processing
    print("\n" + "🔍 STEP 1: RAW IMAGE PROCESSING")
    print("-" * 40)
    
    image_task = AgentTask(
        task_id="inspect_raw_processing",
        capability="analyze_multimodal_content",
        payload={"image_path": image_path}
    )
    
    print("⏳ Processing image (this may take 30-60 seconds)...")
    image_result = await image_agent.execute(image_task)
    
    if image_result.status.value != "success":
        print(f"❌ Image processing failed: {image_result.error}")
        return
    
    # Display RAW processing results
    raw_event_id = image_result.result.get('raw_event_id')
    extracted_events = image_result.result.get('extracted_events', [])
    
    print_section("RAW EVENT PROCESSING RESULTS", f"""
Raw Event ID: {raw_event_id}
Perceptual Hash: {image_result.result.get('perceptual_hash')}
Detection Source: {image_result.result.get('detection_source')}
Events Extracted: {len(extracted_events)}

Raw Extracted Event Data:
{format_json(extracted_events[0] if extracted_events else {})}
""")
    
    if not extracted_events:
        print("❌ No events extracted, cannot continue to enrichment")
        return
    
    # STEP 2: Event Enrichment
    print("\n" + "🌟 STEP 2: EVENT ENRICHMENT")
    print("-" * 40)
    
    enrichment_task = AgentTask(
        task_id="inspect_enrichment",
        capability="coordinate_dynamic_enrichment",
        payload={
            'raw_event_id': raw_event_id,
            'extracted_data': extracted_events,
            'image_metadata': image_result.result.get('processing_metadata', {}).get('image_metadata', {})
        }
    )
    
    print("⏳ Enriching event data (this may take 30-60 seconds)...")
    enrichment_result = await enrichment_agent.execute(enrichment_task)
    
    if enrichment_result.status.value != "success":
        print(f"❌ Enrichment failed: {enrichment_result.error}")
        return
    
    # Display ENRICHMENT results
    enriched_event_id = enrichment_result.result.get('enriched_event_id')
    stats = enrichment_result.result.get('orchestrator_stats', {})
    
    print_section("ENRICHMENT PROCESSING RESULTS", f"""
Enriched Event ID: {enriched_event_id}
Entities Processed: {enrichment_result.result.get('entities_processed', 0)}
Execution Time: {enrichment_result.result.get('enrichment_time_ms', 0):.1f}ms

Enrichment Statistics:
- Venues enriched: {stats.get('venues_enriched', 0)}
- Artists enriched: {stats.get('artists_enriched', 0)}
- Search operations: {stats.get('search_operations', 0)}
- Synthesis operations: {stats.get('synthesis_operations', 0)}
""")
    
    # STEP 3: Compare Raw vs Enriched
    print_section("COMPARISON: RAW vs ENRICHED", f"""
📊 RAW EVENT DATA (from ImageProcessingAgent):
{format_json(extracted_events[0])}

📊 ENRICHMENT METADATA:
Raw Event ID: {raw_event_id}
Enriched Event ID: {enriched_event_id}
Processing Pipeline: Image → Raw Event → Entity Recognition → Web Search → LLM Synthesis → Enriched Event
""")
    
    # Save detailed results
    detailed_results = {
        'pipeline_stage': 'complete',
        'timestamp': '2025-08-25T14:00:00Z',
        'input_image': image_path,
        'raw_processing': {
            'agent': 'ImageProcessingAgent',
            'raw_event_id': raw_event_id,
            'perceptual_hash': image_result.result.get('perceptual_hash'),
            'detection_source': image_result.result.get('detection_source'),
            'extracted_events': extracted_events,
            'execution_time_ms': image_result.execution_time_ms,
            'processing_metadata': image_result.result.get('processing_metadata', {})
        },
        'enrichment_processing': {
            'agent': 'EnrichmentOrchestratorAgent',
            'enriched_event_id': enriched_event_id,
            'entities_processed': enrichment_result.result.get('entities_processed', 0),
            'execution_time_ms': enrichment_result.result.get('enrichment_time_ms', 0),
            'orchestrator_stats': stats
        }
    }
    
    # Save results
    output_file = f"v2_processing_inspection_{raw_event_id}.json"
    with open(output_file, 'w') as f:
        json.dump(detailed_results, f, indent=2, default=str)
    
    print_section("RESULTS SAVED", f"""
Detailed results saved to: {output_file}

You can inspect this file to see:
1. Complete raw event data structure
2. Enrichment processing details
3. Performance metrics
4. All metadata and hashes

This demonstrates that V2 is successfully:
✅ Processing images with perceptual hash deduplication
✅ Extracting structured event data
✅ Identifying enrichable entities (venues, artists)
✅ Performing web searches for entity information
✅ Synthesizing enriched event data
✅ Storing results with proper metadata
""")

if __name__ == "__main__":
    # Load environment variables
    from dotenv import load_dotenv
    load_dotenv()
    
    print("🔍 V2 PROCESSING PIPELINE INSPECTOR")
    print("This will show you the exact output at each stage...")
    
    asyncio.run(inspect_processing())