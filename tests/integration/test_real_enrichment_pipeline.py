#!/usr/bin/env python3
"""
Real Enrichment Pipeline Test - No Cache, Real APIs Only

Purpose:
    Test enrichment pipeline with real API calls, bypassing all caches and mocks.
    Provides detailed logging of actual enrichment data from external services.

Critical Components:
    - Real Google Knowledge Graph API calls
    - Real Google Places API calls  
    - Real Tavily research API calls
    - Detailed entity detection and enrichment logging
    - Cost tracking for actual API usage

Navigation Guide:
    1. Raw extraction with real vision API (lines 50-100)
    2. Entity detection from real data (lines 101-150)
    3. Real enrichment API calls (lines 151-300)
    4. Enrichment quality analysis (lines 301-400)

Design Decisions:
    - No caching - always fresh API calls
    - Real external service integration
    - Maximum verbosity for debugging
    - Actual cost tracking

Dependencies:
    - Requires: OPENROUTER_API_KEY, TAVILY_API_KEY, GOOGLE_APPLICATION_CREDENTIALS
    - Uses: tests/example/example_image.JPG
    - External: Real Google APIs, Tavily API

Example Usage:
    poetry run python tests/integration/test_real_enrichment_pipeline.py
    
Performance Notes:
    - Real API calls: 2-10 seconds per entity
    - Actual costs: $0.00-0.05 per enrichment
    - Network dependent
"""

import os
import asyncio
import base64
import json
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, List, Optional

# Load environment variables
from dotenv import load_dotenv
load_dotenv()

# Import the modules we need
from de_onderbuik_v4.core.extraction.unified import UnifiedExtractor, ExtractionMode
from de_onderbuik_v4.core.services.service_config import ServiceConfiguration
from de_onderbuik_v4.core.services.providers.tavily_provider import TavilyProvider
from de_onderbuik_v4.core.services.providers.google_kg_provider import GoogleKGProvider
from de_onderbuik_v4.core.services.providers.google_places_provider import GooglePlacesProvider


class RealEnrichmentTest:
    """Test enrichment with real APIs only - no mocks, no fake cache."""
    
    def __init__(self):
        """Initialize real enrichment test."""
        self.start_time = datetime.now()
        self.total_costs = 0.0
        self.api_calls = []
        
        # Configuration
        self.example_image_path = Path(__file__).parent.parent / "example" / "example_image.JPG"
        
        # API keys
        self.openrouter_key = os.getenv('OPENROUTER_API_KEY')
        self.tavily_key = os.getenv('TAVILY_API_KEY')
        self.google_creds = os.getenv('GOOGLE_APPLICATION_CREDENTIALS')
        
        print(f"\n🔥 REAL ENRICHMENT PIPELINE TEST (NO MOCKS)")
        print(f"{'='*60}")
        print(f"📅 Started: {self.start_time.isoformat()}")
        print(f"🔑 OpenRouter: {'✅' if self.openrouter_key else '❌'}")
        print(f"🔑 Tavily: {'✅' if self.tavily_key else '❌'}")
        print(f"🔑 Google: {'✅' if self.google_creds else '❌'}")

    async def step_1_extract_real_data(self):
        """Step 1: Extract real data from poster using vision API."""
        print(f"\n📷 STEP 1: REAL POSTER EXTRACTION")
        print(f"{'─'*50}")
        
        with open(self.example_image_path, 'rb') as f:
            image_data = f.read()
        
        print(f"📁 Image loaded: {len(image_data)} bytes")
        
        # Real vision API call
        image_b64 = base64.b64encode(image_data).decode('utf-8')
        vision_result = await self._real_vision_api_call(image_b64)
        
        if not vision_result:
            return None
            
        # Extract structured data
        extractor = UnifiedExtractor()
        extraction_result = await extractor.extract(
            content=vision_result,
            mode=ExtractionMode.TEXT_SEMANTIC,
            correlation_id="real_extraction"
        )
        
        print(f"\n🎭 REAL EXTRACTED DATA:")
        if extraction_result.event_data:
            for key, value in extraction_result.event_data.items():
                print(f"   {key}: {value}")
            return extraction_result.event_data
        else:
            print(f"❌ No event data extracted")
            return None

    async def step_2_real_enrichment(self, event_data):
        """Step 2: Real enrichment using actual APIs."""
        print(f"\n🔍 STEP 2: REAL API ENRICHMENT")
        print(f"{'─'*50}")
        
        if not event_data:
            print(f"❌ No event data to enrich")
            return {}
        
        enrichment_results = {}
        
        # Load real service configuration
        config = ServiceConfiguration.load_from_env()
        
        # Test 1: Real Google Knowledge Graph for venue
        venue_name = event_data.get('venue_name')
        if venue_name and config.google_kg.enabled:
            print(f"\n🏢 REAL GOOGLE KG ENRICHMENT: {venue_name}")
            print(f"{'─'*30}")
            
            print(f"🔧 Google KG Config:")
            print(f"   API Key: {'✅' if config.google_kg.api_key else '❌'}")
            print(f"   Enabled: {config.google_kg.enabled}")
            print(f"   Rate limit: {config.google_kg.rate_limit}")
            
            kg_provider = GoogleKGProvider(config.google_kg)
            
            try:
                kg_start = time.time()
                print(f"📡 Calling Google Knowledge Graph API...")
                print(f"   Entity: {venue_name}")
                print(f"   Type: venue")
                
                kg_result = await kg_provider.enrich_entity(
                    entity_name=venue_name,
                    entity_type="venue",
                    language="en"
                )
                kg_time = time.time() - kg_start
                
                print(f"⏱️ Google KG time: {kg_time:.2f}s")
                print(f"📊 Google KG result type: {type(kg_result)}")
                
                # Convert result to dict if it's a dataclass
                if hasattr(kg_result, '__dict__'):
                    kg_dict = self._convert_dataclass_to_dict(kg_result)
                    print(f"📊 Google KG result (dataclass converted):")
                    print(f"{json.dumps(kg_dict, indent=2, default=str)}")
                else:
                    kg_dict = kg_result
                    print(f"📊 Google KG result (dict):")
                    print(f"{json.dumps(kg_dict, indent=2, default=str)}")
                
                enrichment_results[f"venue_kg_{venue_name}"] = kg_dict
                
                # Extract cost properly
                if hasattr(kg_result, 'cost_usd'):
                    self.total_costs += kg_result.cost_usd
                elif isinstance(kg_dict, dict):
                    self.total_costs += kg_dict.get('cost_usd', 0.0)
                
            except Exception as e:
                print(f"❌ Google KG failed: {e}")
                import traceback
                traceback.print_exc()
        
        # Test 2: Real Google Places for venue
        if venue_name and config.google_places.enabled:
            print(f"\n📍 REAL GOOGLE PLACES ENRICHMENT: {venue_name}")
            print(f"{'─'*30}")
            
            places_provider = GooglePlacesProvider(config.google_places)
            
            try:
                places_start = time.time()
                places_result = await places_provider.enrich_venue(
                    venue_name=venue_name,  # Don't duplicate location
                    location="Utrecht"
                )
                places_time = time.time() - places_start
                
                print(f"⏱️ Google Places time: {places_time:.2f}s")
                print(f"📊 Google Places result type: {type(places_result)}")
                
                # Convert dataclass to dict
                if hasattr(places_result, '__dict__'):
                    places_dict = self._convert_dataclass_to_dict(places_result)
                    print(f"📊 Google Places result (converted):")
                    print(f"{json.dumps(places_dict, indent=2, default=str)}")
                else:
                    places_dict = places_result
                    print(f"📊 Google Places result (dict):")
                    print(f"{json.dumps(places_dict, indent=2, default=str)}")
                
                enrichment_results[f"venue_places_{venue_name}"] = places_dict
                
                # Extract cost properly
                if hasattr(places_result, 'cost_usd'):
                    self.total_costs += places_result.cost_usd
                elif isinstance(places_dict, dict):
                    self.total_costs += places_dict.get('cost_usd', 0.0)
                
            except Exception as e:
                print(f"❌ Google Places failed: {e}")
        
        # Test 3: Real Tavily for event research
        event_name = event_data.get('event_name')
        if event_name and config.tavily.enabled:
            print(f"\n🔍 REAL TAVILY RESEARCH: {event_name}")
            print(f"{'─'*30}")
            
            tavily_provider = TavilyProvider(config.tavily)
            
            try:
                tavily_start = time.time()
                tavily_result = await tavily_provider.research_event(
                    event_title=event_name,
                    venue=venue_name,
                    date=event_data.get('date')
                )
                tavily_time = time.time() - tavily_start
                
                print(f"⏱️ Tavily research time: {tavily_time:.2f}s")
                print(f"📊 Tavily research result type: {type(tavily_result)}")
                
                # Convert dataclass to dict
                if hasattr(tavily_result, '__dict__'):
                    tavily_dict = self._convert_dataclass_to_dict(tavily_result)
                    print(f"📊 Tavily research result (converted):")
                    print(f"{json.dumps(tavily_dict, indent=2, default=str)}")
                else:
                    tavily_dict = tavily_result
                    print(f"📊 Tavily research result (dict):")
                    print(f"{json.dumps(tavily_dict, indent=2, default=str)}")
                
                enrichment_results[f"event_tavily_{event_name}"] = tavily_dict
                
                # Extract cost properly
                if hasattr(tavily_result, 'cost_usd'):
                    self.total_costs += tavily_result.cost_usd
                elif isinstance(tavily_dict, dict):
                    self.total_costs += tavily_dict.get('cost_usd', 0.0)
                
            except Exception as e:
                print(f"❌ Tavily research failed: {e}")
        
        # Test 4: Real entity enrichment
        artists = event_data.get('artists', [])
        if artists and len(artists) > 0:
            # Test with first entity only to save costs
            artist_name = artists[0]
            print(f"\n🎤 REAL ENTITY ENRICHMENT: {artist_name}")
            print(f"{'─'*30}")
            
            if config.google_kg.enabled:
                kg_provider = GoogleKGProvider(config.google_kg)
                
                try:
                    artist_start = time.time()
                    artist_result = await kg_provider.enrich_entity(
                        entity_name=artist_name,
                        entity_type="entity",
                        language="en"
                    )
                    artist_time = time.time() - artist_start
                    
                    print(f"⏱️ Entity KG time: {artist_time:.2f}s")
                    print(f"📊 Entity KG result type: {type(artist_result)}")
                    
                    # Convert dataclass to dict
                    if hasattr(artist_result, '__dict__'):
                        artist_dict = self._convert_dataclass_to_dict(artist_result)
                        print(f"📊 Entity KG result (converted):")
                        print(f"{json.dumps(artist_dict, indent=2, default=str)}")
                    else:
                        artist_dict = artist_result
                        print(f"📊 Entity KG result (dict):")
                        print(f"{json.dumps(artist_dict, indent=2, default=str)}")
                    
                    enrichment_results[f"artist_kg_{artist_name}"] = artist_dict
                    
                    # Extract cost properly
                    if hasattr(artist_result, 'cost_usd'):
                        self.total_costs += artist_result.cost_usd
                    elif isinstance(artist_dict, dict):
                        self.total_costs += artist_dict.get('cost_usd', 0.0)
                    
                except Exception as e:
                    print(f"❌ Entity KG failed: {e}")
        
        return enrichment_results

    def _convert_dataclass_to_dict(self, obj) -> Dict[str, Any]:
        """Convert dataclass object to dictionary for JSON serialization."""
        if hasattr(obj, '__dict__'):
            result = {}
            for key, value in obj.__dict__.items():
                if hasattr(value, '__dict__'):
                    # Nested dataclass
                    result[key] = self._convert_dataclass_to_dict(value)
                elif isinstance(value, list):
                    # List of potentially dataclass objects
                    result[key] = [
                        self._convert_dataclass_to_dict(item) if hasattr(item, '__dict__') else item
                        for item in value
                    ]
                else:
                    result[key] = value
            return result
        else:
            return obj

    async def _real_vision_api_call(self, image_b64: str) -> Optional[str]:
        """Make real vision API call."""
        import aiohttp
        
        headers = {
            "Authorization": f"Bearer {self.openrouter_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://local-pulse.ai",
            "X-Title": "Local Pulse Real Enrichment Test"
        }
        
        payload = {
            "model": os.getenv('MULTIMODAL_MODEL', 'google/gemini-2.5-flash-lite'),
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "text",
                            "text": "Analyze this event poster and extract ALL information. Be extremely detailed about: event name, venue name, exact location/city, date, time, all artists/performers, genre/style, price, description, and any other details you can see."
                        },
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:image/jpeg;base64,{image_b64}"
                            }
                        }
                    ]
                }
            ],
            "max_tokens": 2000,
            "temperature": 0.05
        }
        
        print(f"🌐 Real OpenRouter Vision API call...")
        
        async with aiohttp.ClientSession() as session:
            async with session.post(
                "https://openrouter.ai/api/v1/chat/completions",
                headers=headers,
                json=payload,
                timeout=30
            ) as response:
                
                if response.status == 200:
                    result = await response.json()
                    content = result['choices'][0]['message']['content']
                    print(f"✅ Vision API success - {len(content)} characters")
                    return content
                else:
                    error_text = await response.text()
                    print(f"❌ Vision API error: {response.status} - {error_text}")
                    return None

    async def step_3_enrichment_analysis(self, enrichment_results):
        """Step 3: Analyze real enrichment quality."""
        print(f"\n📊 STEP 3: REAL ENRICHMENT ANALYSIS")
        print(f"{'─'*50}")
        
        if not enrichment_results:
            print(f"❌ No enrichment results to analyze")
            return
        
        total_entities = len(enrichment_results)
        successful_enrichments = 0
        total_api_cost = 0.0
        
        for entity_name, result in enrichment_results.items():
            print(f"\n🔍 ENTITY: {entity_name}")
            print(f"{'─'*25}")
            
            if result and isinstance(result, dict):
                successful_enrichments += 1
                
                # Extract key information
                source = result.get('source', 'unknown')
                confidence = result.get('confidence', 0.0)
                cost = result.get('cost_usd', 0.0)
                
                print(f"✅ Enrichment successful")
                print(f"   Source: {source}")
                print(f"   Confidence: {confidence:.3f}")
                print(f"   Cost: ${cost:.4f}")
                
                total_api_cost += cost
                
                # Show actual enrichment data
                if 'description' in result:
                    print(f"   Description: {result['description']}")
                if 'place_details' in result:
                    details = result['place_details']
                    print(f"   Place details: {details}")
                if 'research_summary' in result:
                    print(f"   Research: {result['research_summary'][:200]}...")
                if 'ticket_links' in result:
                    print(f"   Tickets: {result['ticket_links']}")
                
                # Check for rich data vs minimal data
                data_richness = len([k for k in result.keys() if k not in ['source', 'confidence', 'cost_usd']])
                if data_richness >= 3:
                    print(f"✅ Rich enrichment data ({data_richness} fields)")
                else:
                    print(f"⚠️ Minimal enrichment data ({data_richness} fields)")
            else:
                print(f"❌ No enrichment data")
        
        print(f"\n🎯 ENRICHMENT SUMMARY:")
        print(f"   Total entities: {total_entities}")
        print(f"   Successful: {successful_enrichments}")
        print(f"   Success rate: {(successful_enrichments/total_entities)*100:.1f}%")
        print(f"   Total API cost: ${total_api_cost:.4f}")
        print(f"   Average cost per entity: ${total_api_cost/total_entities:.4f}")

    async def run_real_enrichment_test(self):
        """Run the complete real enrichment test."""
        try:
            print(f"🚀 Starting real enrichment test...")
            
            # Step 1: Real extraction
            event_data = await self.step_1_extract_real_data()
            
            # Step 2: Real enrichment
            enrichment_results = await self.step_2_real_enrichment(event_data)
            
            # Step 3: Analysis
            await self.step_3_enrichment_analysis(enrichment_results)
            
            print(f"\n🎉 REAL ENRICHMENT TEST COMPLETED!")
            print(f"   Total time: {(datetime.now() - self.start_time).total_seconds():.2f}s")
            print(f"   Total cost: ${self.total_costs:.4f}")
            print(f"{'='*60}")
            
        except Exception as e:
            print(f"\n💥 REAL ENRICHMENT TEST FAILED: {e}")
            import traceback
            traceback.print_exc()


async def main():
    """Main test execution."""
    # Validate environment
    required_keys = ['OPENROUTER_API_KEY']
    missing_keys = [key for key in required_keys if not os.getenv(key)]
    
    if missing_keys:
        print(f"❌ Missing required environment variables: {missing_keys}")
        return
    
    # Run the real enrichment test
    test = RealEnrichmentTest()
    await test.run_real_enrichment_test()


if __name__ == "__main__":
    asyncio.run(main())
