"""
Real Conversation Flow Integration Tests

Purpose:
    Test complete conversation flows with real mem0 API and services.
    Demonstrates the full collaborative conversation capabilities.

Critical Components:
    - Real mem0 memory persistence and retrieval
    - Multi-turn conversation with context preservation
    - Actual API integration for enrichment and discovery
    - Performance measurement with real services

Navigation Guide:
    1. Environment validation and setup
    2. Real conversation scenarios with mem0
    3. Memory persistence testing
    4. Performance benchmarking
    5. Collaborative flow demonstration

Design Decisions:
    - Use real APIs for authentic testing
    - Measure actual performance and costs
    - Test memory synthesis and retrieval
    - Validate conversation continuity

Dependencies:
    - Requires: MEM0_API_KEY, OPENROUTER_API_KEY
    - Uses: Real ConversationOrchestrator with all services
    - External: mem0 API, OpenRouter API, Tavily API

Example Usage:
    RUN_REAL_CONVERSATION_TESTS=1 poetry run pytest tests/integration/test_real_conversation_flow.py -v

Performance Notes:
    - Real conversation: 2-15 seconds per turn
    - mem0 operations: 100-500ms
    - Cost per full test: ~$0.05-0.20
"""

import os
import pytest
import asyncio
import uuid
import json
from datetime import datetime
from typing import Dict, Any, List
from pathlib import Path

# Load environment variables
from dotenv import load_dotenv
load_dotenv()

from de_onderbuik_v4.core.orchestration import ConversationOrchestrator
from de_onderbuik_v4.core.database.chromadb_manager import ChromaDBManager
from de_onderbuik_v4.core.observability.structured_logger import get_logger

logger = get_logger(__name__)

# Test configuration
RUN_REAL_TESTS = os.getenv('RUN_REAL_CONVERSATION_TESTS', '0') == '1'
HAS_MEM0_KEY = os.getenv('MEM0_API_KEY') is not None
HAS_OPENROUTER_KEY = os.getenv('OPENROUTER_API_KEY') is not None

pytestmark = pytest.mark.skipif(
    not RUN_REAL_TESTS or not HAS_MEM0_KEY,
    reason="Set RUN_REAL_CONVERSATION_TESTS=1 and MEM0_API_KEY to run real conversation tests"
)


@pytest.fixture
async def real_db_manager():
    """Create real ChromaDB manager for testing."""
    test_db_path = f"./test_real_conversation_db_{int(datetime.now().timestamp())}"
    
    try:
        db_manager = ChromaDBManager(persist_directory=test_db_path)
        await db_manager.initialize()
        
        # Initialize collections
        await db_manager.ensure_collections()
        
        yield db_manager
    finally:
        # Cleanup
        import shutil
        if Path(test_db_path).exists():
            shutil.rmtree(test_db_path)


@pytest.fixture
async def real_orchestrator(real_db_manager):
    """Create ConversationOrchestrator with real services."""
    checkpoint_db = f"test_real_conversations_{int(datetime.now().timestamp())}.db"
    
    try:
        orchestrator = ConversationOrchestrator(
            db_manager=real_db_manager,
            enable_persistence=True,
            checkpoint_db=checkpoint_db
        )
        
        yield orchestrator
    finally:
        # Cleanup checkpoint database
        if Path(checkpoint_db).exists():
            os.remove(checkpoint_db)


class TestRealConversationFlow:
    """Test conversation flow with real mem0 and services."""
    
    @pytest.mark.asyncio
    async def test_real_preference_learning_conversation(self, real_orchestrator):
        """Test real preference learning with mem0."""
        user_id = f"real_user_{uuid.uuid4()}"
        thread_id = f"thread_{user_id}"
        
        logger.info(f"🧠 Testing real mem0 preference learning")
        logger.info(f"User ID: {user_id}")
        logger.info(f"Thread ID: {thread_id}")
        
        # Conversation that builds up user preferences
        conversation_flow = [
            {
                "query": "Hello! I'm new to Amsterdam and looking for events",
                "purpose": "Introduction and location establishment"
            },
            {
                "query": "I absolutely love jazz music, especially modern jazz and fusion",
                "purpose": "Music preference establishment"
            },
            {
                "query": "I'm a student so budget is really important to me",
                "purpose": "Budget constraint establishment"
            },
            {
                "query": "I also need venues that are wheelchair accessible",
                "purpose": "Accessibility requirement establishment"
            },
            {
                "query": "What concerts would you recommend for this weekend?",
                "purpose": "Query that should use all learned preferences"
            }
        ]
        
        results = []
        total_start_time = datetime.now()
        
        for i, turn in enumerate(conversation_flow, 1):
            logger.info(f"\n💬 TURN {i}: {turn['purpose']}")
            logger.info(f"Query: {turn['query']}")
            
            turn_start = datetime.now()
            
            try:
                result = await real_orchestrator.invoke_with_history({
                    "query": turn["query"],
                    "user_id": user_id
                }, thread_id)
                
                turn_time = (datetime.now() - turn_start).total_seconds()
                
                results.append({
                    **result,
                    "turn_number": i,
                    "turn_time_seconds": turn_time,
                    "purpose": turn["purpose"]
                })
                
                logger.info(f"Response: {result['response'][:150]}...")
                logger.info(f"Intent: {result.get('detected_intent', 'unknown')}")
                logger.info(f"Confidence: {result.get('confidence_score', 0.0):.2f}")
                logger.info(f"Language: {result.get('language_used', 'en')}")
                logger.info(f"Turn time: {turn_time:.2f}s")
                
                # Brief pause between turns for realistic conversation
                await asyncio.sleep(1)
                
            except Exception as e:
                logger.error(f"Turn {i} failed: {e}", exc_info=True)
                # Continue with other turns
                results.append({
                    "turn_number": i,
                    "error": str(e),
                    "purpose": turn["purpose"]
                })
        
        total_time = (datetime.now() - total_start_time).total_seconds()
        
        # Analyze conversation results
        successful_turns = [r for r in results if "error" not in r]
        failed_turns = [r for r in results if "error" in r]
        
        logger.info(f"\n📊 CONVERSATION ANALYSIS:")
        logger.info(f"Total conversation time: {total_time:.2f}s")
        logger.info(f"Successful turns: {len(successful_turns)}/{len(results)}")
        logger.info(f"Failed turns: {len(failed_turns)}")
        
        if successful_turns:
            avg_turn_time = sum(r["turn_time_seconds"] for r in successful_turns) / len(successful_turns)
            logger.info(f"Average turn time: {avg_turn_time:.2f}s")
            
            # Check if final response shows preference awareness
            final_turn = successful_turns[-1] if successful_turns else None
            if final_turn and "response" in final_turn:
                final_response = final_turn["response"].lower()
                
                preference_indicators = {
                    "jazz_awareness": any(word in final_response for word in ["jazz", "fusion", "modern"]),
                    "budget_awareness": any(word in final_response for word in ["student", "budget", "discount", "affordable"]),
                    "location_awareness": any(word in final_response for word in ["amsterdam", "city"]),
                    "accessibility_awareness": any(word in final_response for word in ["accessible", "wheelchair"])
                }
                
                logger.info(f"🧠 Preference awareness in final response:")
                for pref, detected in preference_indicators.items():
                    logger.info(f"   {pref}: {'✅' if detected else '❌'}")
        
        # Verify basic conversation functionality
        assert len(successful_turns) >= 3  # At least 3 successful turns
        
        return results
    
    @pytest.mark.asyncio
    async def test_real_memory_synthesis(self, real_orchestrator):
        """Test mem0 memory synthesis with real API."""
        user_id = f"synthesis_user_{uuid.uuid4()}"
        thread_id = f"thread_{user_id}"
        
        logger.info(f"🔄 Testing real mem0 memory synthesis")
        
        # Provide rich information for mem0 to synthesize
        information_turns = [
            "I'm Sarah, a 25-year-old jazz enthusiast from Amsterdam",
            "I work as a software engineer and love attending live music events",
            "My favorite venues are small, intimate places like Café Central",
            "I usually go to events on Friday and Saturday nights",
            "I prefer events that start around 20:00 or later",
            "Budget-wise, I'm comfortable spending up to €40 for a good show"
        ]
        
        synthesis_results = []
        
        for i, info in enumerate(information_turns, 1):
            logger.info(f"Info Turn {i}: {info}")
            
            result = await real_orchestrator.invoke_with_history({
                "query": info,
                "user_id": user_id
            }, thread_id)
            
            synthesis_results.append(result)
            logger.info(f"Synthesis Response {i}: {result['response'][:100]}...")
            
            # Pause for mem0 processing
            await asyncio.sleep(1)
        
        # Now test if mem0 synthesized the information
        synthesis_test_result = await real_orchestrator.invoke_with_history({
            "query": "Based on everything I've told you, what would be the perfect event for me?",
            "user_id": user_id
        }, thread_id)
        
        logger.info(f"🎯 Synthesis test result: {synthesis_test_result['response']}")
        
        # Check if response incorporates multiple pieces of learned information
        response_text = synthesis_test_result["response"].lower()
        
        synthesis_indicators = {
            "name_recognition": "sarah" in response_text,
            "venue_preference": any(word in response_text for word in ["intimate", "small", "café"]),
            "timing_preference": any(word in response_text for word in ["friday", "saturday", "20:00", "evening"]),
            "budget_awareness": any(word in response_text for word in ["40", "budget", "price"]),
            "location_context": "amsterdam" in response_text
        }
        
        logger.info(f"🧠 Memory synthesis effectiveness:")
        for indicator, detected in synthesis_indicators.items():
            logger.info(f"   {indicator}: {'✅' if detected else '❌'}")
        
        synthesis_score = sum(synthesis_indicators.values()) / len(synthesis_indicators)
        logger.info(f"📊 Synthesis score: {synthesis_score:.1%}")
        
        return synthesis_results, synthesis_test_result
    
    @pytest.mark.asyncio
    async def test_cross_session_memory_retrieval(self, real_orchestrator):
        """Test memory retrieval across different conversation sessions."""
        user_id = f"memory_user_{uuid.uuid4()}"
        
        # Session 1: Establish preferences
        thread_id_1 = f"session_1_{user_id}"
        
        logger.info("🔄 Session 1: Establishing preferences")
        
        session1_result = await real_orchestrator.invoke_with_history({
            "query": "I'm Maria, I live in Utrecht and I love electronic music events, especially techno",
            "user_id": user_id
        }, thread_id_1)
        
        logger.info(f"Session 1 response: {session1_result['response'][:100]}...")
        
        # Wait for mem0 to process and store
        await asyncio.sleep(2)
        
        # Session 2: Different thread, should remember
        thread_id_2 = f"session_2_{user_id}"
        
        logger.info("🔄 Session 2: Testing memory retrieval")
        
        session2_result = await real_orchestrator.invoke_with_history({
            "query": "What events do you think I'd enjoy this weekend?",
            "user_id": user_id
        }, thread_id_2)
        
        logger.info(f"Session 2 response: {session2_result['response'][:150]}...")
        
        # Session 3: Explicit memory test
        thread_id_3 = f"session_3_{user_id}"
        
        logger.info("🔄 Session 3: Explicit memory query")
        
        session3_result = await real_orchestrator.invoke_with_history({
            "query": "What do you remember about my music preferences and location?",
            "user_id": user_id
        }, thread_id_3)
        
        logger.info(f"Session 3 response: {session3_result['response'][:150]}...")
        
        # Analyze memory retrieval effectiveness
        session2_response = session2_result["response"].lower()
        session3_response = session3_result["response"].lower()
        
        memory_indicators = {
            "name_memory": "maria" in session3_response,
            "location_memory": "utrecht" in session2_response or "utrecht" in session3_response,
            "music_memory": any(word in session2_response for word in ["electronic", "techno", "music"]),
            "preference_application": any(word in session2_response for word in ["electronic", "techno"])
        }
        
        logger.info(f"🧠 Cross-session memory analysis:")
        for indicator, detected in memory_indicators.items():
            logger.info(f"   {indicator}: {'✅' if detected else '❌'}")
        
        memory_score = sum(memory_indicators.values()) / len(memory_indicators)
        logger.info(f"📊 Memory retrieval score: {memory_score:.1%}")
        
        return [session1_result, session2_result, session3_result]


class TestRealCollaborativeFlow:
    """Test real collaborative conversation flow."""
    
    @pytest.mark.asyncio
    async def test_organizer_seeker_collaborative_scenario(self, real_orchestrator):
        """Test complete organizer-to-seeker collaborative scenario."""
        
        # Step 1: Organizer conversation
        organizer_id = f"organizer_{uuid.uuid4()}"
        organizer_thread = f"organizer_thread_{organizer_id}"
        
        logger.info("🎭 Phase 1: Organizer Enhancement Conversation")
        
        organizer_conversation = [
            "Hi! I'm organizing a jazz concert at Muziekgebouw aan 't IJ on December 15th",
            "The event features the Amsterdam Jazz Collective, starts at 20:30",
            "Tickets are €28 advance, €35 at door, with a €50 dinner package available",
            "The venue is fully accessible and we encourage smart casual attire",
            "We're targeting jazz enthusiasts and couples looking for date night experiences"
        ]
        
        organizer_results = []
        
        for i, query in enumerate(organizer_conversation, 1):
            logger.info(f"Organizer Turn {i}: {query}")
            
            result = await real_orchestrator.invoke_with_history({
                "query": query,
                "user_id": organizer_id,
                "organizer_id": organizer_id
            }, organizer_thread)
            
            organizer_results.append(result)
            logger.info(f"System Response {i}: {result['response'][:120]}...")
            
            await asyncio.sleep(1)  # Realistic conversation pace
        
        # Step 2: Event seeker conversations (different personas)
        logger.info("\n👥 Phase 2: Event Seeker Discovery")
        
        seeker_scenarios = [
            {
                "persona": "jazz_enthusiast",
                "user_id": f"seeker_jazz_{uuid.uuid4()}",
                "conversation": [
                    "Hi, I'm looking for jazz events in Amsterdam",
                    "I love modern jazz and live performances",
                    "What's happening in December around the 15th?"
                ]
            },
            {
                "persona": "date_night_couple",
                "user_id": f"seeker_couple_{uuid.uuid4()}",
                "conversation": [
                    "We're planning a special date night in Amsterdam",
                    "We love live music and would like dinner included",
                    "What romantic options are available in mid-December?"
                ]
            },
            {
                "persona": "accessibility_focused",
                "user_id": f"seeker_accessible_{uuid.uuid4()}",
                "conversation": [
                    "I'm looking for accessible venues for live music",
                    "Wheelchair accessibility is essential for me",
                    "Are there any jazz events at accessible venues?"
                ]
            }
        ]
        
        seeker_results = {}
        
        for scenario in seeker_scenarios:
            persona = scenario["persona"]
            user_id = scenario["user_id"]
            thread_id = f"thread_{user_id}"
            
            logger.info(f"\n🎭 Testing {persona} persona")
            
            persona_results = []
            
            for j, query in enumerate(scenario["conversation"], 1):
                logger.info(f"  {persona} Turn {j}: {query}")
                
                result = await real_orchestrator.invoke_with_history({
                    "query": query,
                    "user_id": user_id
                }, thread_id)
                
                persona_results.append(result)
                logger.info(f"  Response {j}: {result['response'][:100]}...")
                
                await asyncio.sleep(0.8)
            
            seeker_results[persona] = persona_results
        
        # Step 3: Analyze collaborative effectiveness
        logger.info(f"\n📊 COLLABORATIVE FLOW ANALYSIS")
        logger.info(f"{'='*50}")
        
        # Organizer conversation analysis
        organizer_success = len([r for r in organizer_results if r.get("response")])
        logger.info(f"Organizer conversation: {organizer_success}/{len(organizer_results)} successful turns")
        
        # Seeker conversation analysis
        for persona, results in seeker_results.items():
            successful_turns = len([r for r in results if r.get("response")])
            logger.info(f"{persona}: {successful_turns}/{len(results)} successful turns")
            
            # Check final response for persona-specific content
            if results:
                final_response = results[-1]["response"].lower()
                
                if persona == "jazz_enthusiast":
                    jazz_relevant = any(word in final_response for word in ["jazz", "music", "performance", "concert"])
                    logger.info(f"  Jazz relevance: {'✅' if jazz_relevant else '❌'}")
                
                elif persona == "date_night_couple":
                    romantic_relevant = any(word in final_response for word in ["dinner", "romantic", "date", "couple", "package"])
                    logger.info(f"  Romantic relevance: {'✅' if romantic_relevant else '❌'}")
                
                elif persona == "accessibility_focused":
                    accessibility_relevant = any(word in final_response for word in ["accessible", "wheelchair", "accommodate"])
                    logger.info(f"  Accessibility relevance: {'✅' if accessibility_relevant else '❌'}")
        
        return organizer_results, seeker_results


class TestRealStreamingConversations:
    """Test streaming conversations with real services."""
    
    @pytest.mark.asyncio
    async def test_real_streaming_conversation(self, real_orchestrator):
        """Test streaming conversation with real orchestrator."""
        user_id = f"stream_user_{uuid.uuid4()}"
        thread_id = f"thread_{user_id}"
        
        logger.info("🌊 Testing real streaming conversation")
        
        chunks = []
        start_time = datetime.now()
        
        try:
            async for chunk in real_orchestrator.stream_with_history({
                "query": "Find electronic music events happening this weekend in Amsterdam",
                "user_id": user_id
            }, thread_id):
                chunks.append(chunk)
                
                # Log chunk information
                chunk_info = {
                    "timestamp": datetime.now().isoformat(),
                    "chunk_keys": list(chunk.keys()),
                    "chunk_size": len(str(chunk))
                }
                
                logger.info(f"Stream chunk {len(chunks)}: {chunk_info}")
                
                # Show detailed chunk content for first few chunks
                if len(chunks) <= 3:
                    logger.info(f"  Chunk content: {chunk}")
                
                # Prevent infinite streaming in tests
                if len(chunks) >= 10:
                    logger.info("Stopping stream after 10 chunks for testing")
                    break
        
        except Exception as e:
            logger.error(f"Streaming failed: {e}", exc_info=True)
        
        total_stream_time = (datetime.now() - start_time).total_seconds()
        
        logger.info(f"📊 Streaming analysis:")
        logger.info(f"   Total chunks: {len(chunks)}")
        logger.info(f"   Stream duration: {total_stream_time:.2f}s")
        logger.info(f"   Average chunk time: {total_stream_time/max(len(chunks), 1):.3f}s")
        
        # Verify streaming worked
        assert len(chunks) > 0
        
        return chunks


@pytest.mark.asyncio
async def test_conversation_system_integration():
    """Test complete conversation system integration."""
    logger.info("🔧 Testing complete conversation system integration")
    
    # Test that we can import and initialize everything
    try:
        from de_onderbuik_v4.core.orchestration import ConversationOrchestrator
        from de_onderbuik_v4.core.database.chromadb_manager import ChromaDBManager
        
        logger.info("✅ All imports successful")
        
        # Test initialization
        test_db_path = f"./integration_test_db_{int(datetime.now().timestamp())}"
        
        try:
            db_manager = ChromaDBManager(persist_directory=test_db_path)
            await db_manager.initialize()
            
            orchestrator = ConversationOrchestrator(
                db_manager=db_manager,
                enable_persistence=True
            )
            
            logger.info("✅ Orchestrator initialization successful")
            
            # Test basic functionality
            result = await orchestrator.invoke({
                "query": "Integration test query",
                "user_id": "integration_test_user"
            })
            
            assert result is not None
            assert "response" in result
            
            logger.info("✅ Basic orchestration functionality working")
            
        finally:
            # Cleanup
            import shutil
            if Path(test_db_path).exists():
                shutil.rmtree(test_db_path)
        
    except Exception as e:
        logger.error(f"Integration test failed: {e}", exc_info=True)
        pytest.fail(f"System integration failed: {e}")


if __name__ == "__main__":
    import sys
    
    print("🔄 Real Conversation Flow Tests")
    print("=" * 40)
    
    # Check environment
    if not HAS_MEM0_KEY:
        print("❌ MEM0_API_KEY required for real conversation tests")
        print("   Set MEM0_API_KEY in your .env file")
        sys.exit(1)
    
    if not HAS_OPENROUTER_KEY:
        print("⚠️ OPENROUTER_API_KEY not found - some features may be limited")
    
    print("✅ Environment configured for real conversation tests")
    print("💡 Set RUN_REAL_CONVERSATION_TESTS=1 to enable")
    
    # Run tests
    pytest.main([__file__, "-v", "-s", "--tb=short"])
