"""
Test Suite for PreEnrichmentProcessor with DIP (Dependency Inversion Principle).

Tests the refactored PreEnrichmentProcessor that accepts injected services
via Protocol types. Focus on behavior: processing logic, service delegation,
error handling, and result creation.

Example Usage:
    uv run pytest tests/test_pre_enrichment.py -v
"""

from dataclasses import dataclass
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest

from local_pulse.pipeline.enrichment.pre_enrichment import (
    PreEnrichmentProcessor,
    PreEnrichmentResult,
)
from local_pulse.pipeline.enrichment.services.content_moderator import ModerationResult
from local_pulse.pipeline.enrichment.services.organizer_agent_processor import OrganizerAgentResult


@dataclass
class MockOrganizerAgentResult:
    """Mock result for vision analysis."""

    success: bool
    vision_result: dict[str, Any] | None = None
    processing_time: float = 1.0
    error: str | None = None


# =============================================================================
# Fixtures
# =============================================================================


@pytest.fixture
def mock_db_pool() -> MagicMock:
    """Mock database connection pool."""
    pool = MagicMock()
    conn = MagicMock()
    conn.execute = AsyncMock()
    conn.fetch = AsyncMock(return_value=[])
    conn.fetchrow = AsyncMock(return_value=None)

    class TransactionContextManager:
        async def __aenter__(self) -> None:
            return None

        async def __aexit__(self, *args: Any) -> None:
            return None

    conn.transaction = MagicMock(return_value=TransactionContextManager())

    class AcquireContextManager:
        async def __aenter__(self) -> AsyncMock:
            return conn

        async def __aexit__(self, *args: Any) -> None:
            pass

    pool.acquire.return_value = AcquireContextManager()
    pool._mock_conn = conn
    return pool


@pytest.fixture
def mock_config() -> MagicMock:
    """Mock configuration object."""
    config = MagicMock()
    config.openrouter_api_key = "test-api-key"
    config.multimodal_model = "test-model"
    config.text_model = "test-text-model"
    config.organizer_agent_max_tokens = 3210
    config.scraper_model = "test-scraper-model"
    config.scraper_max_tokens = 800
    config.google_places_api_key = None  # Disable by default
    return config


@pytest.fixture
def mock_poster_repo() -> MagicMock:
    """Mock poster repository."""
    repo = MagicMock()
    repo.update_status = AsyncMock()
    repo.load_metadata = AsyncMock(
        return_value={
            "poster_id": "test-poster-123",
            "file_path": "/path/to/image.jpg",
            "website_url": "https://example.com",
            "user_provided_urls": None,
            "location_hint": "Utrecht",
            "extra_context": None,
            "ticketing_url": "https://tickets.example.com/event",
        }
    )
    return repo


@pytest.fixture
def mock_event_repo() -> MagicMock:
    """Mock event repository."""
    repo = MagicMock()
    repo.store_events = AsyncMock(return_value=1)
    return repo


@pytest.fixture
def mock_vision_processor() -> MagicMock:
    """Mock vision processor service."""
    processor = MagicMock()
    processor.analyze = AsyncMock(
        return_value=OrganizerAgentResult(
            success=True,
            vision_result={
                "poster_text": "Event Poster Text",
                "entities": [{"name": "Venue Name", "entity_type": "venue", "confidence": 0.9}],
                "events": [{"title": "Test Event", "date": "2024-12-31"}],
                "vision_context": {"event_type": "concert"},
                "moderation": {"is_safe": True},
            },
            processing_time=2.0,
        )
    )
    return processor


@pytest.fixture
def mock_content_moderator() -> MagicMock:
    """Mock content moderator service."""
    moderator = MagicMock()
    moderator.check = MagicMock(return_value=ModerationResult(is_safe=True))
    return moderator


@pytest.fixture
def mock_venue_resolver() -> MagicMock:
    """Mock venue resolver service."""
    resolver = MagicMock()
    resolver.places_extractor = None  # No Google Places by default
    resolver.find_venue_entity = MagicMock(
        return_value={"name": "Test Venue", "entity_type": "venue", "confidence": 0.9}
    )
    resolver.extract_venue_from_fallbacks = MagicMock(return_value=None)
    resolver.store_venue_entity = AsyncMock()
    return resolver


@pytest.fixture
def mock_vision_storage() -> MagicMock:
    """Mock vision storage service."""
    storage = MagicMock()
    storage.get_existing_event_types = AsyncMock(return_value=["concert", "party"])
    storage.store = AsyncMock()
    storage.store_and_reject_poster = AsyncMock()
    storage.register_event_type = AsyncMock()
    return storage


# =============================================================================
# Test: Dependency Injection Works
# =============================================================================


class TestPreEnrichmentDIP:
    """Tests for DIP (Dependency Inversion) in PreEnrichmentProcessor."""

    def test_accepts_injected_vision_processor(
        self,
        mock_db_pool: MagicMock,
        mock_config: MagicMock,
        mock_vision_processor: MagicMock,
    ) -> None:
        """PreEnrichmentProcessor should accept injected OrganizerAgentProcessor."""
        processor = PreEnrichmentProcessor(
            db_pool=mock_db_pool,
            config=mock_config,
            organizer_processor=mock_vision_processor,
        )

        assert processor.organizer_processor is mock_vision_processor

    def test_accepts_injected_content_moderator(
        self,
        mock_db_pool: MagicMock,
        mock_config: MagicMock,
        mock_content_moderator: MagicMock,
    ) -> None:
        """PreEnrichmentProcessor should accept injected ContentModerator."""
        processor = PreEnrichmentProcessor(
            db_pool=mock_db_pool,
            config=mock_config,
            content_moderator=mock_content_moderator,
        )

        assert processor.content_moderator is mock_content_moderator

    def test_accepts_injected_venue_resolver(
        self,
        mock_db_pool: MagicMock,
        mock_config: MagicMock,
        mock_venue_resolver: MagicMock,
    ) -> None:
        """PreEnrichmentProcessor should accept injected VenueResolver."""
        processor = PreEnrichmentProcessor(
            db_pool=mock_db_pool,
            config=mock_config,
            venue_resolver=mock_venue_resolver,
        )

        assert processor.venue_resolver is mock_venue_resolver

    def test_accepts_injected_vision_storage(
        self,
        mock_db_pool: MagicMock,
        mock_config: MagicMock,
        mock_vision_storage: MagicMock,
    ) -> None:
        """PreEnrichmentProcessor should accept injected VisionStorage."""
        processor = PreEnrichmentProcessor(
            db_pool=mock_db_pool,
            config=mock_config,
            organizer_storage=mock_vision_storage,
        )

        assert processor.organizer_storage is mock_vision_storage

    def test_accepts_all_injected_services(
        self,
        mock_db_pool: MagicMock,
        mock_config: MagicMock,
        mock_vision_processor: MagicMock,
        mock_content_moderator: MagicMock,
        mock_venue_resolver: MagicMock,
        mock_vision_storage: MagicMock,
    ) -> None:
        """PreEnrichmentProcessor should accept all services via DIP."""
        processor = PreEnrichmentProcessor(
            db_pool=mock_db_pool,
            config=mock_config,
            organizer_processor=mock_vision_processor,
            content_moderator=mock_content_moderator,
            venue_resolver=mock_venue_resolver,
            organizer_storage=mock_vision_storage,
        )

        assert processor.organizer_processor is mock_vision_processor
        assert processor.content_moderator is mock_content_moderator
        assert processor.venue_resolver is mock_venue_resolver
        assert processor.organizer_storage is mock_vision_storage


# =============================================================================
# Test: Processing Behavior
# =============================================================================


class TestPreEnrichmentProcessing:
    """Tests for PreEnrichmentProcessor processing behavior."""

    @pytest.mark.asyncio
    async def test_returns_error_when_poster_not_found(
        self,
        mock_db_pool: MagicMock,
        mock_config: MagicMock,
        mock_poster_repo: MagicMock,
        mock_vision_processor: MagicMock,
        mock_content_moderator: MagicMock,
        mock_venue_resolver: MagicMock,
        mock_vision_storage: MagicMock,
    ) -> None:
        """Processing should return error when poster metadata not found."""
        mock_poster_repo.load_metadata = AsyncMock(return_value=None)

        processor = PreEnrichmentProcessor(
            db_pool=mock_db_pool,
            config=mock_config,
            organizer_processor=mock_vision_processor,
            content_moderator=mock_content_moderator,
            venue_resolver=mock_venue_resolver,
            organizer_storage=mock_vision_storage,
        )
        processor.poster_repo = mock_poster_repo

        result = await processor.process("non-existent-poster")

        assert result.success is False
        assert "not found" in result.error.lower()

    @pytest.mark.asyncio
    async def test_returns_error_when_vision_analysis_fails(
        self,
        mock_db_pool: MagicMock,
        mock_config: MagicMock,
        mock_poster_repo: MagicMock,
        mock_vision_processor: MagicMock,
        mock_content_moderator: MagicMock,
        mock_venue_resolver: MagicMock,
        mock_vision_storage: MagicMock,
    ) -> None:
        """Processing should return error when vision analysis fails."""
        mock_vision_processor.analyze = AsyncMock(
            return_value=OrganizerAgentResult(
                success=False,
                error="Vision API error",
            )
        )

        processor = PreEnrichmentProcessor(
            db_pool=mock_db_pool,
            config=mock_config,
            organizer_processor=mock_vision_processor,
            content_moderator=mock_content_moderator,
            venue_resolver=mock_venue_resolver,
            organizer_storage=mock_vision_storage,
        )
        processor.poster_repo = mock_poster_repo

        result = await processor.process("test-poster-123")

        assert result.success is False
        assert "vision" in result.error.lower() or "failed" in result.error.lower()

    @pytest.mark.asyncio
    async def test_returns_error_when_content_moderation_rejects(
        self,
        mock_db_pool: MagicMock,
        mock_config: MagicMock,
        mock_poster_repo: MagicMock,
        mock_vision_processor: MagicMock,
        mock_content_moderator: MagicMock,
        mock_venue_resolver: MagicMock,
        mock_vision_storage: MagicMock,
    ) -> None:
        """Processing should return error when content moderation rejects."""
        mock_content_moderator.check = MagicMock(
            return_value=ModerationResult(
                is_safe=False,
                rejection_reason="inappropriate_content",
                rejection_details="Content violates guidelines",
            )
        )

        processor = PreEnrichmentProcessor(
            db_pool=mock_db_pool,
            config=mock_config,
            organizer_processor=mock_vision_processor,
            content_moderator=mock_content_moderator,
            venue_resolver=mock_venue_resolver,
            organizer_storage=mock_vision_storage,
        )
        processor.poster_repo = mock_poster_repo

        result = await processor.process("test-poster-123")

        assert result.success is False
        assert "rejected" in result.error.lower()
        mock_vision_storage.store_and_reject_poster.assert_called_once()


# =============================================================================
# Test: Service Delegation
# =============================================================================


class TestPreEnrichmentServiceDelegation:
    """Tests for service delegation in PreEnrichmentProcessor."""

    @pytest.mark.asyncio
    async def test_calls_vision_processor_analyze(
        self,
        mock_db_pool: MagicMock,
        mock_config: MagicMock,
        mock_poster_repo: MagicMock,
        mock_vision_processor: MagicMock,
        mock_content_moderator: MagicMock,
        mock_venue_resolver: MagicMock,
        mock_vision_storage: MagicMock,
    ) -> None:
        """Processing should call vision processor's analyze method."""
        processor = PreEnrichmentProcessor(
            db_pool=mock_db_pool,
            config=mock_config,
            organizer_processor=mock_vision_processor,
            content_moderator=mock_content_moderator,
            venue_resolver=mock_venue_resolver,
            organizer_storage=mock_vision_storage,
        )
        processor.poster_repo = mock_poster_repo

        await processor.process("test-poster-123")

        mock_vision_processor.analyze.assert_called_once()
        call_kwargs = mock_vision_processor.analyze.call_args.kwargs
        assert call_kwargs["image_path"] == "/path/to/image.jpg"
        context = call_kwargs["context"]
        assert context.max_tokens == mock_config.organizer_agent_max_tokens

    @pytest.mark.asyncio
    async def test_calls_content_moderator_check(
        self,
        mock_db_pool: MagicMock,
        mock_config: MagicMock,
        mock_poster_repo: MagicMock,
        mock_vision_processor: MagicMock,
        mock_content_moderator: MagicMock,
        mock_venue_resolver: MagicMock,
        mock_vision_storage: MagicMock,
    ) -> None:
        """Processing should call content moderator's check method."""
        processor = PreEnrichmentProcessor(
            db_pool=mock_db_pool,
            config=mock_config,
            organizer_processor=mock_vision_processor,
            content_moderator=mock_content_moderator,
            venue_resolver=mock_venue_resolver,
            organizer_storage=mock_vision_storage,
        )
        processor.poster_repo = mock_poster_repo

        await processor.process("test-poster-123")

        mock_content_moderator.check.assert_called_once()

    @pytest.mark.asyncio
    async def test_calls_venue_resolver_find_venue_entity(
        self,
        mock_db_pool: MagicMock,
        mock_config: MagicMock,
        mock_poster_repo: MagicMock,
        mock_event_repo: MagicMock,
        mock_vision_processor: MagicMock,
        mock_content_moderator: MagicMock,
        mock_venue_resolver: MagicMock,
        mock_vision_storage: MagicMock,
    ) -> None:
        """Processing should call venue resolver's find_venue_entity method."""
        processor = PreEnrichmentProcessor(
            db_pool=mock_db_pool,
            config=mock_config,
            organizer_processor=mock_vision_processor,
            content_moderator=mock_content_moderator,
            venue_resolver=mock_venue_resolver,
            organizer_storage=mock_vision_storage,
        )
        processor.poster_repo = mock_poster_repo
        processor.event_repo = mock_event_repo

        await processor.process("test-poster-123")

        mock_venue_resolver.find_venue_entity.assert_called_once()

    @pytest.mark.asyncio
    async def test_calls_vision_storage_store(
        self,
        mock_db_pool: MagicMock,
        mock_config: MagicMock,
        mock_poster_repo: MagicMock,
        mock_event_repo: MagicMock,
        mock_vision_processor: MagicMock,
        mock_content_moderator: MagicMock,
        mock_venue_resolver: MagicMock,
        mock_vision_storage: MagicMock,
    ) -> None:
        """Processing should call vision storage's store method."""
        processor = PreEnrichmentProcessor(
            db_pool=mock_db_pool,
            config=mock_config,
            organizer_processor=mock_vision_processor,
            content_moderator=mock_content_moderator,
            venue_resolver=mock_venue_resolver,
            organizer_storage=mock_vision_storage,
        )
        processor.poster_repo = mock_poster_repo
        processor.event_repo = mock_event_repo

        await processor.process("test-poster-123")

        mock_vision_storage.store.assert_called_once()
        mock_event_repo.store_events.assert_called_once()

    @pytest.mark.asyncio
    async def test_stores_processing_time_from_vision_result(
        self,
        mock_db_pool: MagicMock,
        mock_config: MagicMock,
        mock_poster_repo: MagicMock,
        mock_event_repo: MagicMock,
        mock_vision_processor: MagicMock,
        mock_content_moderator: MagicMock,
        mock_venue_resolver: MagicMock,
        mock_vision_storage: MagicMock,
    ) -> None:
        """Vision storage should persist the vision processing time."""
        processor = PreEnrichmentProcessor(
            db_pool=mock_db_pool,
            config=mock_config,
            organizer_processor=mock_vision_processor,
            content_moderator=mock_content_moderator,
            venue_resolver=mock_venue_resolver,
            organizer_storage=mock_vision_storage,
        )
        processor.poster_repo = mock_poster_repo
        processor.event_repo = mock_event_repo

        await processor.process("test-poster-123")

        storage_call = mock_vision_storage.store.call_args[0][0]
        assert storage_call.processing_time >= 0
        assert (
            storage_call.vision_result.get("vision_processing_time")
            == mock_vision_processor.analyze.return_value.processing_time
        )


# =============================================================================
# Test: Result Creation
# =============================================================================


class TestPreEnrichmentResult:
    """Tests for PreEnrichmentResult dataclass."""

    def test_default_values(self) -> None:
        """Default values should be correctly initialized."""
        result = PreEnrichmentResult(success=True, poster_id="test-123")

        assert result.success is True
        assert result.poster_id == "test-123"
        assert result.vision_result is None
        assert result.venue_data is None
        assert result.context_doc == ""
        assert result.processing_time == 0.0
        assert result.error is None

    def test_error_result(self) -> None:
        """Error result should have error message."""
        result = PreEnrichmentResult(
            success=False,
            poster_id="test-123",
            error="Something went wrong",
        )

        assert result.success is False
        assert result.error == "Something went wrong"

    def test_success_result_with_data(self) -> None:
        """Success result should include vision and venue data."""
        result = PreEnrichmentResult(
            success=True,
            poster_id="test-123",
            vision_result={"entities": [], "events": []},
            venue_data={"name": "Test Venue"},
            context_doc="Context document content",
            processing_time=5.5,
        )

        assert result.success is True
        assert result.vision_result is not None
        assert result.venue_data is not None
        assert result.context_doc == "Context document content"
        assert result.processing_time == 5.5


# =============================================================================
# Test: Stage Properties
# =============================================================================


class TestPreEnrichmentStageProperties:
    """Tests for PreEnrichmentProcessor stage properties."""

    def test_stage_name(
        self,
        mock_db_pool: MagicMock,
        mock_config: MagicMock,
        mock_vision_processor: MagicMock,
        mock_content_moderator: MagicMock,
        mock_venue_resolver: MagicMock,
        mock_vision_storage: MagicMock,
    ) -> None:
        """Stage name should be 'pre_enrichment'."""
        processor = PreEnrichmentProcessor(
            db_pool=mock_db_pool,
            config=mock_config,
            organizer_processor=mock_vision_processor,
            content_moderator=mock_content_moderator,
            venue_resolver=mock_venue_resolver,
            organizer_storage=mock_vision_storage,
        )

        assert processor.stage_name == "pre_enrichment"

    def test_final_status(
        self,
        mock_db_pool: MagicMock,
        mock_config: MagicMock,
        mock_vision_processor: MagicMock,
        mock_content_moderator: MagicMock,
        mock_venue_resolver: MagicMock,
        mock_vision_storage: MagicMock,
    ) -> None:
        """Final status should be 'pending_enrichment'."""
        processor = PreEnrichmentProcessor(
            db_pool=mock_db_pool,
            config=mock_config,
            organizer_processor=mock_vision_processor,
            content_moderator=mock_content_moderator,
            venue_resolver=mock_venue_resolver,
            organizer_storage=mock_vision_storage,
        )

        assert processor._get_final_status() == "pending_enrichment"
