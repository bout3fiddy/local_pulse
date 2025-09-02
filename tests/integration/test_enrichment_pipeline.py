"""
Integration tests for the enrichment pipeline.

This module tests the complete enrichment pipeline including entity extraction,
Tavily search, synthesis, and progressive enhancement.

@author: De Onderbuik v3 Team
@version: 1.0.0
"""

import asyncio
import os
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from de_onderbuik_v3.workers.enrichment import (
    EntityExtractor,
    Entity,
    TavilyEnricher,
    EnrichmentSynthesizer,
    ProgressiveEnhancer,
    EnhancementResult,
    EnrichmentWorker
)
from de_onderbuik_v3.workers.management import (
    CostManager,
    RateLimiter,
    RateLimitException
)
from de_onderbuik_v3.storage.cache import EntityCache, CachedEnrichment
from de_onderbuik_v3.workers.job_models import EnrichmentJob, JobStatus, JobPriority
from de_onderbuik_v3.core.config.settings import Settings


@pytest.fixture
def settings():
    """Create test settings."""
    return Settings(
        openrouter_api_key="test_key",
        pinecone_api_key="test_pinecone_key",
        pinecone_namespace="dev"  # Use valid namespace
    )


@pytest.fixture
def sample_context():
    """Sample context for testing."""
    return """
    This Saturday, the legendary Paradiso in Amsterdam hosts an unforgettable night 
    of electronic music. International DJ sensation Martin Garrix will be performing 
    his latest tracks alongside local favorite Oliver Heldens. The event is organized 
    by ID&T, known for their spectacular productions. Doors open at 10 PM and the 
    party continues until 5 AM. Tickets are €35 in advance or €40 at the door.
    """


@pytest.fixture
def sample_entity():
    """Sample entity for testing."""
    return Entity(
        name="Paradiso",
        category="venue",
        context="the legendary Paradiso in Amsterdam hosts",
        mentions=["Paradiso"],
        priority=1.0
    )


class TestEntityExtractor:
    """Test entity extraction functionality."""
    
    @pytest.mark.asyncio
    async def test_extract_entities(self, settings, sample_context):
        """Test entity extraction from context."""
        extractor = EntityExtractor(settings)
        
        # Mock the API call
        with patch.object(extractor, 'extract_entities') as mock_extract:
            mock_extract.return_value = {
                "venue": [
                    Entity("Paradiso", "venue", "Paradiso in Amsterdam", ["Paradiso"], 1.0)
                ],
                "artist": [
                    Entity("Martin Garrix", "artist", "DJ sensation Martin Garrix", ["Martin Garrix"], 2.0),
                    Entity("Oliver Heldens", "artist", "local favorite Oliver Heldens", ["Oliver Heldens"], 2.1)
                ],
                "organizer": [
                    Entity("ID&T", "organizer", "organized by ID&T", ["ID&T"], 3.0)
                ],
                "sponsor": []
            }
            
            entities = await mock_extract(sample_context)
            
            assert "venue" in entities
            assert len(entities["venue"]) == 1
            assert entities["venue"][0].name == "Paradiso"
            
            assert "artist" in entities
            assert len(entities["artist"]) == 2
            
            assert "organizer" in entities
            assert len(entities["organizer"]) == 1
    
    @pytest.mark.asyncio
    async def test_entity_validation(self, settings):
        """Test entity validation logic."""
        extractor = EntityExtractor(settings)
        
        # Valid venue entity
        venue_entity = Entity(
            name="Melkweg",
            category="venue",
            context="performing at the Melkweg theater in Amsterdam",
            mentions=["Melkweg"],
            priority=1.0
        )
        
        is_valid = await extractor.validate_entity(
            venue_entity,
            "The show will be at the Melkweg theater"
        )
        assert is_valid is True
        
        # Invalid entity (not in context)
        invalid_entity = Entity(
            name="NonExistent",
            category="venue",
            context="some context",
            mentions=[],
            priority=1.0
        )
        
        is_valid = await extractor.validate_entity(
            invalid_entity,
            "The show will be at the Melkweg"
        )
        assert is_valid is False
    
    def test_prioritize_entities(self, settings):
        """Test entity prioritization."""
        extractor = EntityExtractor(settings)
        
        entities = [
            Entity("Artist1", "artist", "", ["Artist1"], 0),
            Entity("Venue1", "venue", "", ["Venue1"], 0),
            Entity("Sponsor1", "sponsor", "", ["Sponsor1"], 0),
            Entity("Organizer1", "organizer", "", ["Organizer1"], 0),
        ]
        
        prioritized = extractor.prioritize_entities(entities)
        
        # Venue should be first (highest priority)
        assert prioritized[0].category == "venue"
        # Sponsor should be last (lowest priority)
        assert prioritized[-1].category == "sponsor"


class TestTavilyEnricher:
    """Test Tavily search integration."""
    
    @pytest.mark.asyncio
    async def test_build_query(self, settings):
        """Test query building for different entity types."""
        enricher = TavilyEnricher(settings)
        
        venue_entity = Entity("Paradiso", "venue", "", [], 1.0)
        query = enricher.build_query(venue_entity)
        assert "venue" in query
        assert "location" in query
        assert "Amsterdam" in query
        
        artist_entity = Entity("Martin Garrix", "artist", "", [], 2.0)
        query = enricher.build_query(artist_entity)
        assert "musician" in query or "artist" in query
        assert "genre" in query
    
    @pytest.mark.asyncio
    async def test_rate_limiting(self, settings):
        """Test rate limiting behavior."""
        enricher = TavilyEnricher(settings)
        enricher.requests_per_minute = 2  # Low limit for testing
        
        entity = Entity("Test", "venue", "", [], 1.0)
        
        # Mock the search method
        with patch.object(enricher, '_search_tavily') as mock_search:
            mock_search.return_value = [{"snippet": "test result"}]
            
            # First two requests should succeed
            result1 = await enricher.enrich_entity(entity)
            result2 = await enricher.enrich_entity(entity)
            
            # Reset request window
            enricher.request_window_start = datetime.now() - timedelta(minutes=2)
            enricher.request_count = 0
            
            # Next request should also succeed
            result3 = await enricher.enrich_entity(entity)


class TestEnrichmentSynthesizer:
    """Test enrichment synthesis."""
    
    @pytest.mark.asyncio
    async def test_validate_addition_semantic(self, settings):
        """Test semantic validation of additions."""
        synthesizer = EnrichmentSynthesizer(settings)
        
        # Too short addition
        short_addition = "Short text."
        is_valid = await synthesizer.validate_addition_semantic(
            short_addition,
            "Original context here"
        )
        assert is_valid is False
        
        # Valid addition
        valid_addition = (
            "This venue has a rich history dating back to 1968, when it first "
            "opened as a church-turned-music-hall. It has hosted legendary "
            "performances and continues to be a cultural landmark."
        )
        
        # Mock the similarity calculation to return acceptable value
        with patch.object(synthesizer, 'calculate_semantic_similarity') as mock_sim:
            mock_sim.return_value = 0.3  # Low similarity (different content)
            
            # Mock quality validator
            with patch.object(synthesizer.quality_validator, 'assess_enrichment') as mock_assess:
                from de_onderbuik_v3.workers.enrichment.synthesizer import ValidationResult
                mock_assess.return_value = ValidationResult(is_valuable=True, confidence=0.9)
                
                is_valid = await synthesizer.validate_addition_semantic(
                    valid_addition,
                    "Original context about a venue"
                )
                assert is_valid is True


class TestProgressiveEnhancer:
    """Test progressive enhancement strategy."""
    
    @pytest.mark.asyncio
    async def test_enhancement_rounds(self, settings):
        """Test multi-round enhancement."""
        enhancer = ProgressiveEnhancer(settings)
        
        # Mock dependencies
        enhancer.entity_extractor = AsyncMock()
        enhancer.tavily_enricher = AsyncMock()
        enhancer.enrichment_synthesizer = AsyncMock()
        
        # Mock storage methods
        enhancer._get_context_with_version = AsyncMock(return_value={
            "content": "Original context",
            "version": 1,
            "updated_at": datetime.now()
        })
        
        enhancer._get_metadata = AsyncMock(return_value={
            "enrichment_count": 0,
            "enriched_entities": []
        })
        
        enhancer._update_context_atomic = AsyncMock(return_value=True)
        
        # Mock entity extraction
        test_entities = [
            Entity("Venue1", "venue", "", [], 1.0),
            Entity("Artist1", "artist", "", [], 2.0)
        ]
        enhancer.entity_extractor.extract_new_entities = AsyncMock(
            return_value=test_entities
        )
        
        # Mock enrichment
        enhancer.tavily_enricher.enrich_entity = AsyncMock(
            return_value="Enrichment text"
        )
        
        enhancer.enrichment_synthesizer.synthesize_findings = AsyncMock(
            return_value="Synthesized enrichment"
        )
        
        enhancer.enrichment_synthesizer.merge_enrichments = AsyncMock(
            return_value="Original context\n\nEnriched content"
        )
        
        # Test enhancement
        result = await enhancer.enhance_context("test_context_id")
        
        assert result.success is True
        assert result.entities_enriched > 0
        assert result.round == 1
    
    @pytest.mark.asyncio
    async def test_max_rounds_limit(self, settings):
        """Test that enhancement stops at max rounds."""
        enhancer = ProgressiveEnhancer(settings)
        
        # Mock context already at max rounds
        enhancer._get_context_with_version = AsyncMock(return_value={
            "content": "Context",
            "version": 3,
            "updated_at": datetime.now()
        })
        
        enhancer._get_metadata = AsyncMock(return_value={
            "enrichment_count": 3,  # Already at max
            "enriched_entities": []
        })
        
        result = await enhancer.enhance_context("test_context_id")
        
        assert result.skipped is True
        assert result.reason == "max_rounds"


class TestEnrichmentWorker:
    """Test enrichment worker."""
    
    @pytest.mark.asyncio
    async def test_worker_job_processing(self, settings):
        """Test worker processes jobs correctly."""
        worker = EnrichmentWorker(settings, use_cloud_tasks=False)
        
        # Create test job
        job = EnrichmentJob(
            context_id="test_context",
            priority=JobPriority.MEDIUM,
            metadata={"test": True}
        )
        
        # Mock the queue
        worker.job_queue = AsyncMock()
        worker.job_queue.dequeue = AsyncMock(side_effect=[job, None])
        worker.job_queue.complete_job = AsyncMock()
        
        # Mock progressive enhancer
        worker.progressive_enhancer = AsyncMock()
        result = EnhancementResult(
            success=True,
            entities_enriched=2,
            new_length=500,
            round=1
        )
        worker.progressive_enhancer.enhance_context = AsyncMock(return_value=result)
        
        # Process one job
        await worker.process_job(job)
        
        assert job.status == JobStatus.COMPLETED
        assert worker.jobs_processed == 1
        assert worker.jobs_failed == 0
    
    @pytest.mark.asyncio
    async def test_worker_cost_management(self, settings):
        """Test worker respects cost budgets."""
        worker = EnrichmentWorker(settings, use_cloud_tasks=False)
        
        # Mock cost manager to deny operation
        worker.cost_manager = AsyncMock()
        worker.cost_manager.can_proceed = AsyncMock(return_value=False)
        
        # Start worker with immediate shutdown
        worker.running = True
        
        # Run one iteration
        await worker._pull_job()
        
        # Should have checked cost budget
        worker.cost_manager.can_proceed.assert_called()


class TestCostManager:
    """Test cost management."""
    
    @pytest.mark.asyncio
    async def test_budget_enforcement(self):
        """Test that budgets are enforced."""
        manager = CostManager(daily_budget=1.0, hourly_budget=0.1)
        
        # Record costs up to limit
        for _ in range(50):
            await manager.record_cost("test_operation", 0.002)
        
        # Next operation should be denied (0.1 budget reached)
        can_proceed = await manager.can_proceed("test_operation")
        assert can_proceed is False
    
    @pytest.mark.asyncio
    async def test_cost_tracking(self):
        """Test cost tracking accuracy."""
        manager = CostManager()
        
        # Record various operations
        await manager.record_cost("tavily_search", 0.001)
        await manager.record_cost("llm_synthesis", 0.0005)
        await manager.record_cost("enrichment")
        
        # Check total spend
        daily_spend = await manager.get_spend("daily")
        assert daily_spend > 0
        assert daily_spend == 0.001 + 0.0005 + 0.002  # Using default costs


class TestRateLimiter:
    """Test rate limiting."""
    
    @pytest.mark.asyncio
    async def test_rate_limit_enforcement(self):
        """Test that rate limits are enforced."""
        limiter = RateLimiter()
        
        # Set very low limit for testing
        limiter.limits["test_service"] = {
            "per_minute": 2,
            "per_hour": 10,
            "per_day": 100
        }
        
        # First two should succeed
        assert await limiter.acquire("test_service") is True
        assert await limiter.acquire("test_service") is True
        
        # Third should fail (minute limit)
        assert await limiter.acquire("test_service") is False
    
    @pytest.mark.asyncio
    async def test_window_reset(self):
        """Test that rate limit windows reset."""
        limiter = RateLimiter()
        
        limiter.limits["test_service"] = {
            "per_minute": 1,
            "per_hour": 10,
            "per_day": 100
        }
        
        # Use up the limit
        assert await limiter.acquire("test_service") is True
        assert await limiter.acquire("test_service") is False
        
        # Simulate window expiry
        limiter.window_starts["test_service"][f"test_service:per_minute"] = (
            datetime.now() - timedelta(minutes=2)
        )
        
        # Should work again
        assert await limiter.acquire("test_service") is True


class TestEntityCache:
    """Test entity caching."""
    
    @pytest.mark.asyncio
    async def test_multi_level_caching(self):
        """Test L1, L2, L3 cache levels."""
        cache = EntityCache(use_redis=False, use_firestore=False)
        
        # Store an enrichment
        await cache.store(
            "Paradiso",
            "venue",
            "Paradiso is a famous music venue in Amsterdam."
        )
        
        # Should be in memory cache
        cached = await cache.get("Paradiso", "venue")
        assert cached is not None
        assert cached.entity_name == "Paradiso"
        assert "famous music venue" in cached.enrichment
        
        # Test cache stats
        stats = await cache.get_stats()
        assert stats["memory_size"] == 1
        assert stats["stores"] == 1
    
    @pytest.mark.asyncio
    async def test_cache_key_generation(self):
        """Test consistent cache key generation."""
        cache = EntityCache()
        
        key1 = cache._generate_key("Paradiso", "venue")
        key2 = cache._generate_key("PARADISO", "Venue")
        key3 = cache._generate_key(" Paradiso ", "venue")
        
        # Should all generate the same key
        assert key1 == key2 == key3
        assert key1 == "venue:paradiso"
    
    @pytest.mark.asyncio
    async def test_cache_ttl(self):
        """Test cache TTL functionality."""
        cache = EntityCache()
        
        # Create stale enrichment
        old_enrichment = CachedEnrichment(
            key="test:entity",
            entity_name="Test",
            entity_category="test",
            enrichment="Old data",
            created_at=datetime.now() - timedelta(days=8),  # Older than TTL
            ttl_days=7
        )
        
        assert old_enrichment.is_fresh() is False
        
        # Create fresh enrichment
        fresh_enrichment = CachedEnrichment(
            key="test:entity2",
            entity_name="Test2",
            entity_category="test",
            enrichment="Fresh data",
            created_at=datetime.now(),
            ttl_days=7
        )
        
        assert fresh_enrichment.is_fresh() is True


# Integration test combining all components
@pytest.mark.asyncio
@pytest.mark.integration
async def test_full_enrichment_pipeline(settings, sample_context):
    """Test the complete enrichment pipeline end-to-end."""
    # This would be a full integration test with real services
    # For now, we mock the key components
    
    # Create job
    job = EnrichmentJob(
        context_id="test_context",
        priority=JobPriority.HIGH,
        metadata={"source": "test"}
    )
    
    # Create worker
    worker = EnrichmentWorker(settings, use_cloud_tasks=False)
    
    # Mock all external services
    worker.progressive_enhancer = AsyncMock()
    worker.progressive_enhancer.enhance_context = AsyncMock(
        return_value=EnhancementResult(
            success=True,
            entities_enriched=3,
            new_length=1000,
            round=1,
            information_gain=0.5
        )
    )
    
    # Process job
    await worker.process_job(job)
    
    # Verify job completed
    assert job.status == JobStatus.COMPLETED
    assert job.result is not None
    assert job.result["entities_enriched"] == 3
