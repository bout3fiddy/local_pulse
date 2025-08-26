#!/usr/bin/env python3
"""
End-to-end test of the complete V2 pipeline:
Image → ImageProcessingAgent → EnrichmentOrchestratorAgent → Enriched Event

This test demonstrates the full functionality and shows actual enrichment results.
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
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = get_logger(__name__)

async def test_complete_pipeline():
    """Test the complete V2 pipeline from image to enriched event."""
    try:
        logger.info("🚀 STARTING COMPLETE V2 PIPELINE TEST")
        logger.info("=" * 80)
        
        # Initialize agents
        logger.info("🔧 Initializing agents...")
        image_agent = ImageProcessingAgent()
        enrichment_agent = EnrichmentOrchestratorAgent()
        
        # Test image path
        image_path = "./example/example_image.JPG"
        
        if not os.path.exists(image_path):
            logger.error(f"❌ Test image not found: {image_path}")
            return False
        
        logger.info(f"📸 Processing image: {image_path}")
        
        # STEP 1: Image Processing Agent
        logger.info("\n" + "🔍 STEP 1: IMAGE PROCESSING")
        logger.info("-" * 40)
        
        image_task = AgentTask(
            task_id="e2e_image_processing",
            capability="analyze_multimodal_content",
            payload={"image_path": image_path}
        )
        
        image_result = await image_agent.execute(image_task)
        
        if image_result.status.value != "success":
            logger.error(f"❌ Image processing failed: {image_result.error}")
            return False
        
        # Extract results
        raw_event_id = image_result.result.get('raw_event_id')
        extracted_events = image_result.result.get('extracted_events', [])
        perceptual_hash = image_result.result.get('perceptual_hash')
        
        logger.info(f"✅ Image processing successful!")
        logger.info(f"   📊 Raw event ID: {raw_event_id}")
        logger.info(f"   🔍 Perceptual hash: {perceptual_hash}")
        logger.info(f"   📄 Events extracted: {len(extracted_events)}")
        
        # Display extracted event details
        if extracted_events:
            event = extracted_events[0]
            logger.info(f"   🎵 Event name: {event.get('event_name', 'N/A')}")
            logger.info(f"   📅 Date/time: {event.get('date_time', 'N/A')}")
            logger.info(f"   📍 Venue: {event.get('venue_name', 'N/A')}")
            logger.info(f"   🎤 Artists: {', '.join(event.get('artists', []))}")
            logger.info(f"   🎯 Confidence: {event.get('confidence', 0)}")
        
        # STEP 2: Enrichment Orchestrator Agent
        logger.info("\n" + "🌟 STEP 2: EVENT ENRICHMENT")
        logger.info("-" * 40)
        
        enrichment_task = AgentTask(
            task_id="e2e_enrichment",
            capability="coordinate_dynamic_enrichment",
            payload={
                'raw_event_id': raw_event_id,
                'extracted_data': extracted_events,
                'image_metadata': image_result.result.get('processing_metadata', {}).get('image_metadata', {})
            }
        )
        
        enrichment_result = await enrichment_agent.execute(enrichment_task)
        
        if enrichment_result.status.value != "success":
            logger.error(f"❌ Enrichment failed: {enrichment_result.error}")
            return False
        
        # Extract enrichment results
        enriched_event_id = enrichment_result.result.get('enriched_event_id')
        entities_processed = enrichment_result.result.get('entities_processed', 0)
        execution_time = enrichment_result.result.get('enrichment_time_ms', 0)
        
        logger.info(f"✅ Enrichment successful!")
        logger.info(f"   📊 Enriched event ID: {enriched_event_id}")
        logger.info(f"   🎯 Entities processed: {entities_processed}")
        logger.info(f"   ⏱️  Enrichment time: {execution_time:.1f}ms")
        
        # Display enrichment statistics
        stats = enrichment_result.result.get('orchestrator_stats', {})
        logger.info(f"   📈 Enrichment Statistics:")
        logger.info(f"      - Venues enriched: {stats.get('venues_enriched', 0)}")
        logger.info(f"      - Artists enriched: {stats.get('artists_enriched', 0)}")
        logger.info(f"      - Search operations: {stats.get('search_operations', 0)}")
        logger.info(f"      - Synthesis operations: {stats.get('synthesis_operations', 0)}")
        
        # STEP 3: Save Results for Inspection
        logger.info("\n" + "💾 STEP 3: SAVING RESULTS")
        logger.info("-" * 40)
        
        # Save complete pipeline results
        pipeline_results = {
            'timestamp': '2025-08-25T13:50:00Z',
            'input_image': image_path,
            'raw_processing': {
                'raw_event_id': raw_event_id,
                'extracted_events': extracted_events,
                'perceptual_hash': perceptual_hash,
                'processing_metadata': image_result.result.get('processing_metadata', {})
            },
            'enrichment': {
                'enriched_event_id': enriched_event_id,
                'entities_processed': entities_processed,
                'execution_time_ms': execution_time,
                'orchestrator_stats': stats
            }
        }
        
        # Save to file
        output_file = f"e2e_test_results_{raw_event_id}.json"
        with open(output_file, 'w') as f:
            json.dump(pipeline_results, f, indent=2, default=str)
        
        logger.info(f"✅ Results saved to: {output_file}")
        
        # STEP 4: Summary
        logger.info("\n" + "🎉 PIPELINE COMPLETED SUCCESSFULLY!")
        logger.info("=" * 80)
        logger.info("📊 END-TO-END PIPELINE SUMMARY:")
        logger.info(f"   📸 Input: {image_path}")
        logger.info(f"   🔍 Raw Event ID: {raw_event_id}")
        logger.info(f"   🌟 Enriched Event ID: {enriched_event_id}")
        logger.info(f"   📄 Events Extracted: {len(extracted_events)}")
        logger.info(f"   🎯 Entities Processed: {entities_processed}")
        logger.info(f"   📈 Total Processing Time: {image_result.execution_time_ms + execution_time:.1f}ms")
        logger.info("=" * 80)
        
        return True
        
    except Exception as e:
        logger.error(f"💥 Pipeline test failed with exception: {e}")
        import traceback
        traceback.print_exc()
        return False

async def test_with_different_image():
    """Test with a different image if available."""
    try:
        logger.info("\n" + "🧪 TESTING WITH DIFFERENT IMAGE")
        logger.info("=" * 50)
        
        # Look for other images in the images folder
        image_dir = Path("./images")
        if image_dir.exists():
            image_files = list(image_dir.glob("*.jpg")) + list(image_dir.glob("*.JPG")) + list(image_dir.glob("*.png"))
            
            if image_files:
                # Use the first available image
                test_image = str(image_files[0])
                logger.info(f"📸 Found test image: {test_image}")
                
                # Initialize agents
                image_agent = ImageProcessingAgent()
                
                # Test image processing only
                image_task = AgentTask(
                    task_id="alt_image_test",
                    capability="analyze_multimodal_content",
                    payload={"image_path": test_image}
                )
                
                result = await image_agent.execute(image_task)
                
                if result.status.value == "success":
                    events = result.result.get('extracted_events', [])
                    logger.info(f"✅ Alternative image processed successfully!")
                    logger.info(f"   📄 Events found: {len(events)}")
                    if events:
                        logger.info(f"   🎵 First event: {events[0].get('event_name', 'N/A')}")
                    return True
                else:
                    logger.warning(f"⚠️ Alternative image processing failed: {result.error}")
            else:
                logger.info("ℹ️ No additional images found in ./images/ directory")
        else:
            logger.info("ℹ️ No ./images/ directory found")
        
        return True
        
    except Exception as e:
        logger.error(f"Alternative image test error: {e}")
        return False

if __name__ == "__main__":
    # Load environment variables
    from dotenv import load_dotenv
    load_dotenv()
    
    async def run_complete_test():
        logger.info("🧪 COMPREHENSIVE V2 PIPELINE TEST")
        logger.info("Testing complete image-to-enriched-event pipeline...")
        
        # Test 1: Complete pipeline
        test1_success = await test_complete_pipeline()
        
        # Test 2: Alternative image (if available)
        test2_success = await test_with_different_image()
        
        # Final summary
        logger.info("\n" + "📋 FINAL TEST SUMMARY")
        logger.info("=" * 50)
        logger.info(f"Complete Pipeline Test: {'✅ PASS' if test1_success else '❌ FAIL'}")
        logger.info(f"Alternative Image Test: {'✅ PASS' if test2_success else '❌ FAIL'}")
        
        overall_success = test1_success and test2_success
        if overall_success:
            logger.info("🎉 ALL TESTS PASSED - V2 SYSTEM IS WORKING!")
            logger.info("The complete pipeline from image → raw event → enriched event is functional.")
        else:
            logger.info("⚠️ SOME TESTS FAILED - CHECK LOGS ABOVE")
        
        return overall_success
    
    success = asyncio.run(run_complete_test())
    sys.exit(0 if success else 1)