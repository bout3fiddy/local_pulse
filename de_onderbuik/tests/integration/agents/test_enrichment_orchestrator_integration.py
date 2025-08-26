#!/usr/bin/env python3
"""
Test script for EnrichmentOrchestratorAgent functionality.
"""

import asyncio
import logging
from de_onderbuik.utils.logging_config import get_logger
import os
import sys
from pathlib import Path

# Add project root to path
sys.path.append(str(Path(__file__).parent.parent.parent.parent))

from de_onderbuik.agent.agents.enrichment_orchestrator import EnrichmentOrchestratorAgent
from de_onderbuik.agent.core.protocols import AgentTask

# Set up logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = get_logger(__name__)

async def test_enrichment_orchestrator():
    """Test the EnrichmentOrchestratorAgent with sample data."""
    try:
        # Initialize orchestrator
        logger.info("🔧 Initializing EnrichmentOrchestratorAgent")
        orchestrator = EnrichmentOrchestratorAgent()
        
        # Create sample raw event data (simulating ImageProcessingAgent output)
        sample_raw_event_data = {
            'id': 'test_raw_event_123',
            'extractedData': [
                {
                    'event_name': 'ELEKTRON LONGING RESILIENCE',
                    'date_time': '31 okt + 01 nov, 20:00 - 01:00',
                    'venue_name': 'VOGELFREI UTRECHT',
                    'location': 'UTRECHT',
                    'artists': [
                        'THE BUG CLUB',
                        'BOWL', 
                        'CROWS',
                        'DAUFØDT',
                        'FEMME FUGAZI'
                    ],
                    'price': 'Entry fee applies',
                    'description': 'Electronic music event with multiple artists',
                    'confidence': 0.85
                }
            ],
            'processingStatus': 'extracted',
            'createdAt': '2025-08-25T13:44:53Z',
            'imageMetadata': {
                'format': 'MPO',
                'dimensions': {'width': 2268, 'height': 4032}
            }
        }
        
        # Create enrichment task
        task = AgentTask(
            task_id="test_enrichment_orchestration",
            capability="coordinate_dynamic_enrichment",
            payload={
                'raw_event_id': 'test_raw_event_123',
                'extracted_data': sample_raw_event_data['extractedData'],
                'image_metadata': sample_raw_event_data['imageMetadata']
            }
        )
        
        # Execute enrichment orchestration
        logger.info("🚀 Executing enrichment orchestration")
        result = await orchestrator.execute(task)
        
        if result.status.value == "success":
            logger.info("✅ Enrichment orchestration completed successfully")
            logger.info(f"📊 Enriched event ID: {result.result.get('enriched_event_id', 'N/A')}")
            logger.info(f"⏱️ Execution time: {result.result.get('enrichment_time_ms', 0):.1f}ms")
            logger.info(f"🎯 Entities processed: {result.result.get('entities_processed', 0)}")
            
            # Display orchestrator statistics
            stats = result.result.get('orchestrator_stats', {})
            logger.info(f"📈 Statistics:")
            logger.info(f"  - Total enrichments: {stats.get('total_enrichments', 0)}")
            logger.info(f"  - Successful enrichments: {stats.get('successful_enrichments', 0)}")
            logger.info(f"  - Venues enriched: {stats.get('venues_enriched', 0)}")
            logger.info(f"  - Artists enriched: {stats.get('artists_enriched', 0)}")
            logger.info(f"  - Search operations: {stats.get('search_operations', 0)}")
            logger.info(f"  - Synthesis operations: {stats.get('synthesis_operations', 0)}")
            
            return True
        else:
            logger.error(f"❌ Enrichment orchestration failed: {result.error}")
            return False
            
    except Exception as e:
        logger.error(f"💥 Test failed with exception: {e}")
        import traceback
        traceback.print_exc()
        return False

async def test_enrichment_with_minimal_data():
    """Test with minimal data to see fallback behavior."""
    try:
        logger.info("\n" + "="*60)
        logger.info("🧪 Testing with minimal data (fallback scenario)")
        
        orchestrator = EnrichmentOrchestratorAgent()
        
        # Minimal raw event data
        minimal_data = {
            'id': 'test_minimal_event',
            'extractedData': [
                {
                    'event_name': 'Unknown Event',
                    'confidence': 0.3
                }
            ]
        }
        
        task = AgentTask(
            task_id="test_minimal_enrichment",
            capability="coordinate_dynamic_enrichment",
            payload={
                'raw_event_id': 'test_minimal_event',
                'extracted_data': minimal_data['extractedData']
            }
        )
        
        result = await orchestrator.execute(task)
        
        if result.status.value == "success":
            logger.info("✅ Minimal data enrichment completed (fallback working)")
            return True
        else:
            logger.error(f"❌ Minimal enrichment failed: {result.error}")
            return False
            
    except Exception as e:
        logger.error(f"💥 Minimal test failed: {e}")
        return False

if __name__ == "__main__":
    # Load environment variables
    from dotenv import load_dotenv
    load_dotenv()
    
    # Run comprehensive tests
    async def run_all_tests():
        logger.info("🧪 Starting EnrichmentOrchestratorAgent Tests")
        logger.info("="*60)
        
        # Test 1: Standard enrichment
        test1_success = await test_enrichment_orchestrator()
        
        # Test 2: Minimal data fallback
        test2_success = await test_enrichment_with_minimal_data()
        
        # Summary
        logger.info("\n" + "="*60)
        logger.info("📊 TEST SUMMARY")
        logger.info(f"Test 1 (Standard enrichment): {'✅ PASS' if test1_success else '❌ FAIL'}")
        logger.info(f"Test 2 (Minimal data fallback): {'✅ PASS' if test2_success else '❌ FAIL'}")
        
        overall_success = test1_success and test2_success
        logger.info(f"Overall: {'✅ ALL TESTS PASSED' if overall_success else '❌ SOME TESTS FAILED'}")
        
        return overall_success
    
    success = asyncio.run(run_all_tests())
    sys.exit(0 if success else 1)