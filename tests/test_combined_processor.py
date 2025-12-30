"""
Tests for CombinedProcessor - Stage 1 Ingestion Pipeline

Purpose:
    Tests the CombinedProcessor class which orchestrates the Stage 1 ingestion
    pipeline: model service call, duplicate detection, QR decode, storage,
    database persistence, and enrichment triggering.

Test Coverage:
    - process_image: Main pipeline orchestration
    - publish_to_pubsub: Pub/Sub message publishing
    - get_stats: Statistics tracking

Design:
    Uses mocked dependencies (database pool, HTTP clients, storage backends)
    to test business logic without external service dependencies.
"""

import os
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from apps.ingestion.core.combined_processor import (
    CombinedProcessor,
    IngestionMetadata,
    ProcessingResult,
    publish_to_pubsub,
)

# =============================================================================
# Fixtures
# =============================================================================


@pytest.fixture
def mock_db_pool():
    """Create a mock database connection pool with proper async context manager."""
    pool = MagicMock()
    conn = AsyncMock()

    # Mock connection methods
    conn.fetchrow = AsyncMock()
    conn.fetch = AsyncMock()
    conn.fetchval = AsyncMock()
    conn.execute = AsyncMock()

    # Create proper async context manager for acquire()
    class AcquireContextManager:
        async def __aenter__(self):
            return conn

        async def __aexit__(self, exc_type, exc_val, exc_tb):
            return None

    pool.acquire.return_value = AcquireContextManager()
    pool._mock_conn = conn

    return pool


@pytest.fixture
def mock_config():
    """Mock configuration object."""
    config = MagicMock()
    config.similarity_threshold = 0.95
    return config


@pytest.fixture
def mock_storage_backend():
    """Mock storage backend implementing StorageBackendProtocol."""
    backend = MagicMock()
    backend.store_file.return_value = "https://storage.example.com/accepted/poster.jpg"
    backend.get_public_url.return_value = "https://storage.example.com/poster.jpg"
    return backend


@pytest.fixture
def mock_cost_formatter():
    """Mock cost summary formatter."""
    formatter = MagicMock()
    formatter.format.return_value = ["Cost line 1", "Cost line 2"]
    return formatter


@pytest.fixture
def processor(mock_db_pool, mock_config, mock_storage_backend, mock_cost_formatter):
    """Create CombinedProcessor with mocked dependencies."""
    with patch.dict(os.environ, {"MODEL_SERVICE_URL": "http://localhost:8082"}):
        return CombinedProcessor(
            db_pool=mock_db_pool,
            config=mock_config,
            storage_backend=mock_storage_backend,
            cost_formatter=mock_cost_formatter,
        )


@pytest.fixture
def sample_model_response():
    """Sample response from model service."""
    return {
        "embedding": [0.1] * 960,
        "similar_posters": [],
        "processing_time": 0.5,
    }


@pytest.fixture
def sample_duplicate_response():
    """Sample response with duplicate detected."""
    return {
        "embedding": [0.1] * 960,
        "similar_posters": [{"poster_id": "existing-poster-uuid", "similarity": 0.98}],
        "processing_time": 0.5,
    }


# =============================================================================
# Tests for publish_to_pubsub Function
# =============================================================================


class TestPublishToPubsub:
    """Tests for the publish_to_pubsub function."""

    def test_publish_to_pubsub_success(self):
        """Test successful Pub/Sub message publish returns message ID."""
        with patch.dict(
            os.environ,
            {"GCP_PROJECT_ID": "test-project", "ENRICHMENT_TOPIC": "test-topic"},
        ):
            # Mock the google.cloud.pubsub_v1 module that's imported inside the function
            with patch.dict(
                "sys.modules",
                {"google.cloud": MagicMock(), "google.cloud.pubsub_v1": MagicMock()},
            ):
                # Import after mocking sys.modules
                from google.cloud import pubsub_v1

                mock_publisher = MagicMock()
                mock_future = MagicMock()
                mock_future.result.return_value = "msg-12345"
                mock_publisher.publish.return_value = mock_future
                mock_publisher.topic_path.return_value = "projects/test-project/topics/test-topic"
                pubsub_v1.PublisherClient.return_value = mock_publisher

                result = publish_to_pubsub("poster-uuid-123")

                assert result == "msg-12345"
                mock_publisher.publish.assert_called_once()
                # Verify poster_id was passed as attribute
                call_kwargs = mock_publisher.publish.call_args[1]
                assert call_kwargs["poster_id"] == "poster-uuid-123"

    def test_publish_to_pubsub_missing_project_id(self):
        """Test returns None when GCP_PROJECT_ID is not set."""
        with patch.dict(os.environ, {}, clear=True):
            # Ensure GCP_PROJECT_ID is not set
            if "GCP_PROJECT_ID" in os.environ:
                del os.environ["GCP_PROJECT_ID"]

            result = publish_to_pubsub("poster-uuid-123")

            assert result is None

    def test_publish_to_pubsub_publish_failure(self):
        """Test returns None on publish error."""
        with patch.dict(
            os.environ,
            {"GCP_PROJECT_ID": "test-project", "ENRICHMENT_TOPIC": "test-topic"},
        ):
            # Mock the google.cloud.pubsub_v1 module that's imported inside the function
            with patch.dict(
                "sys.modules",
                {"google.cloud": MagicMock(), "google.cloud.pubsub_v1": MagicMock()},
            ):
                from google.cloud import pubsub_v1

                mock_publisher = MagicMock()
                mock_publisher.topic_path.return_value = "projects/test-project/topics/test-topic"
                mock_publisher.publish.side_effect = Exception("Pub/Sub connection failed")
                pubsub_v1.PublisherClient.return_value = mock_publisher

                result = publish_to_pubsub("poster-uuid-123")

                assert result is None


# =============================================================================
# Tests for CombinedProcessor.process_image
# =============================================================================


class TestProcessImageSuccess:
    """Tests for successful process_image scenarios."""

    @pytest.mark.asyncio
    async def test_process_image_new_poster_success(
        self, processor, sample_model_response, tmp_path
    ):
        """Test happy path: new poster accepted with all steps completing."""
        image_path = tmp_path / "test_poster.jpg"
        image_path.write_bytes(b"fake image content")

        with patch.object(processor, "_call_model_service", new_callable=AsyncMock) as mock_model:
            with patch.object(processor, "_store_poster") as mock_store:
                with patch.object(
                    processor, "_store_to_database", new_callable=AsyncMock
                ) as mock_db:
                    with patch.object(
                        processor, "_trigger_enrichment", new_callable=AsyncMock
                    ) as mock_trigger:
                        # Patch at the module where it's imported in combined_processor
                        with patch(
                            "apps.ingestion.core.combined_processor.decode_qr_code",
                            new_callable=AsyncMock,
                        ) as mock_qr:
                            mock_model.return_value = sample_model_response
                            mock_store.return_value = "https://storage.example.com/poster.jpg"
                            mock_db.return_value = "new-poster-uuid"
                            mock_qr.return_value = "https://event.example.com"

                            result = await processor.process_image(str(image_path))

                            assert result.accepted is True
                            assert result.poster_id == "new-poster-uuid"
                            assert result.is_duplicate is False
                            assert result.qr_url == "https://event.example.com"
                            assert result.processing_time > 0
                            assert "successfully" in result.message.lower()

                            mock_model.assert_called_once()
                            mock_store.assert_called_once()
                            mock_db.assert_called_once()
                            mock_trigger.assert_called_once_with("new-poster-uuid")

    @pytest.mark.asyncio
    async def test_process_image_with_metadata(self, processor, sample_model_response, tmp_path):
        """Test process_image correctly passes metadata through pipeline."""
        image_path = tmp_path / "test_poster.jpg"
        image_path.write_bytes(b"fake image content")

        metadata = {
            "user_provided_urls": ["https://example.com"],
            "location_hint": "Amsterdam",
            "extra_context": "Jazz concert",
            "ticketing_url": "https://tickets.example.com",
            "uploaded_by": "test@example.com",
        }

        with patch.object(processor, "_call_model_service", new_callable=AsyncMock) as mock_model:
            with patch.object(processor, "_store_poster") as mock_store:
                with patch.object(
                    processor, "_store_to_database", new_callable=AsyncMock
                ) as mock_db:
                    with patch.object(processor, "_trigger_enrichment", new_callable=AsyncMock):
                        with patch(
                            "apps.ingestion.core.combined_processor.decode_qr_code",
                            new_callable=AsyncMock,
                        ) as mock_qr:
                            mock_model.return_value = sample_model_response
                            mock_store.return_value = "https://storage.example.com/poster.jpg"
                            mock_db.return_value = "new-poster-uuid"
                            mock_qr.return_value = None

                            await processor.process_image(str(image_path), metadata)

                            call_args = mock_db.call_args
                            ingestion_metadata = call_args.kwargs["metadata"]
                            assert isinstance(ingestion_metadata, IngestionMetadata)
                            assert ingestion_metadata.user_provided_urls == ["https://example.com"]
                            assert ingestion_metadata.location_hint == "Amsterdam"
                            assert ingestion_metadata.uploaded_by == "test@example.com"


class TestProcessImageDuplicate:
    """Tests for duplicate detection in process_image."""

    @pytest.mark.asyncio
    async def test_process_image_duplicate_detected(
        self, processor, mock_db_pool, sample_duplicate_response, tmp_path
    ):
        """Test returns existing poster info when duplicate found."""
        image_path = tmp_path / "test_poster.jpg"
        image_path.write_bytes(b"fake image content")

        with patch.object(processor, "_call_model_service", new_callable=AsyncMock) as mock_model:
            with patch.object(
                processor, "_get_poster_public_url", new_callable=AsyncMock
            ) as mock_url:
                mock_model.return_value = sample_duplicate_response
                mock_url.return_value = "https://storage.example.com/existing.jpg"

                result = await processor.process_image(str(image_path))

                # Verify duplicate result
                assert result.accepted is True  # Duplicates are still "accepted"
                assert result.is_duplicate is True
                assert result.poster_id == "existing-poster-uuid"
                assert result.duplicate_similarity == 0.98
                assert result.poster_url == "https://storage.example.com/existing.jpg"
                assert "duplicate" in result.message.lower()

                # Verify stats updated
                assert processor.stats["duplicates_found"] == 1


class TestProcessImageFailures:
    """Tests for failure scenarios in process_image."""

    @pytest.mark.asyncio
    async def test_process_image_file_not_found(self, processor):
        """Test graceful failure when image path doesn't exist."""
        result = await processor.process_image("/nonexistent/path/poster.jpg")

        assert result.accepted is False
        assert "not found" in result.message.lower()
        assert result.processing_time > 0

    @pytest.mark.asyncio
    async def test_process_image_model_service_unavailable(self, processor, tmp_path):
        """Test handles model service failures gracefully."""
        image_path = tmp_path / "test_poster.jpg"
        image_path.write_bytes(b"fake image content")

        with patch.object(processor, "_call_model_service", new_callable=AsyncMock) as mock_model:
            mock_model.return_value = None  # Model service unavailable

            result = await processor.process_image(str(image_path))

            assert result.accepted is False
            assert "model service" in result.message.lower()

    @pytest.mark.asyncio
    async def test_process_image_storage_failure(self, processor, sample_model_response, tmp_path):
        """Test handles storage backend errors gracefully."""
        image_path = tmp_path / "test_poster.jpg"
        image_path.write_bytes(b"fake image content")

        with patch.object(processor, "_call_model_service", new_callable=AsyncMock) as mock_model:
            with patch.object(processor, "_store_poster") as mock_store:
                mock_model.return_value = sample_model_response
                mock_store.side_effect = Exception("Storage connection failed")

                result = await processor.process_image(str(image_path))

                assert result.accepted is False
                assert "pipeline error" in result.message.lower()

    @pytest.mark.asyncio
    async def test_process_image_database_failure(self, processor, sample_model_response, tmp_path):
        """Test handles database connection/query errors gracefully."""
        image_path = tmp_path / "test_poster.jpg"
        image_path.write_bytes(b"fake image content")

        with patch.object(processor, "_call_model_service", new_callable=AsyncMock) as mock_model:
            with patch.object(processor, "_store_poster") as mock_store:
                with patch.object(
                    processor, "_store_to_database", new_callable=AsyncMock
                ) as mock_db:
                    with patch(
                        "apps.ingestion.core.combined_processor.decode_qr_code",
                        new_callable=AsyncMock,
                    ) as mock_qr:
                        mock_model.return_value = sample_model_response
                        mock_store.return_value = "https://storage.example.com/poster.jpg"
                        mock_db.side_effect = Exception("Database connection lost")
                        mock_qr.return_value = None

                        result = await processor.process_image(str(image_path))

                        assert result.accepted is False
                        assert "pipeline error" in result.message.lower()

    @pytest.mark.asyncio
    async def test_process_image_qr_failure_continues(
        self, processor, sample_model_response, tmp_path
    ):
        """Test QR decode failure doesn't fail pipeline - QR is optional."""
        image_path = tmp_path / "test_poster.jpg"
        image_path.write_bytes(b"fake image content")

        with patch.object(processor, "_call_model_service", new_callable=AsyncMock) as mock_model:
            with patch.object(processor, "_store_poster") as mock_store:
                with patch.object(
                    processor, "_store_to_database", new_callable=AsyncMock
                ) as mock_db:
                    with patch.object(processor, "_trigger_enrichment", new_callable=AsyncMock):
                        with patch(
                            "apps.ingestion.core.combined_processor.decode_qr_code",
                            new_callable=AsyncMock,
                        ) as mock_qr:
                            mock_model.return_value = sample_model_response
                            mock_store.return_value = "https://storage.example.com/poster.jpg"
                            mock_db.return_value = "new-poster-uuid"
                            mock_qr.return_value = None

                            result = await processor.process_image(str(image_path))

                            assert result.accepted is True
                            assert result.qr_url is None
                            assert result.poster_id == "new-poster-uuid"

    @pytest.mark.asyncio
    async def test_process_image_enrichment_failure_deletes_poster(
        self, processor, sample_model_response, tmp_path
    ):
        """Test enrichment failure deletes poster and returns failure."""
        image_path = tmp_path / "test_poster.jpg"
        image_path.write_bytes(b"fake image content")

        with patch.object(processor, "_call_model_service", new_callable=AsyncMock) as mock_model:
            with patch.object(processor, "_store_poster") as mock_store:
                with patch.object(
                    processor, "_store_to_database", new_callable=AsyncMock
                ) as mock_db:
                    with patch.object(
                        processor, "_trigger_enrichment", new_callable=AsyncMock
                    ) as mock_trigger:
                        with patch.object(
                            processor, "_delete_poster", new_callable=AsyncMock
                        ) as mock_delete:
                            with patch(
                                "apps.ingestion.core.combined_processor.decode_qr_code",
                                new_callable=AsyncMock,
                            ) as mock_qr:
                                mock_model.return_value = sample_model_response
                                mock_store.return_value = "https://storage.example.com/poster.jpg"
                                mock_db.return_value = "new-poster-uuid"
                                mock_qr.return_value = None
                                mock_trigger.return_value = False  # Enrichment failed

                                result = await processor.process_image(str(image_path))

                                assert result.accepted is False
                                assert "enrichment failed" in result.message.lower()
                                mock_delete.assert_called_once_with("new-poster-uuid")


# =============================================================================
# Tests for CombinedProcessor.get_stats
# =============================================================================


class TestGetStats:
    """Tests for the get_stats method."""

    def test_get_stats_returns_copy(self, processor):
        """Test get_stats returns a copy of stats dict, not the original."""
        # Set initial stats
        processor.stats = {
            "total_processed": 10,
            "accepted": 8,
            "duplicates_found": 2,
            "qr_detected": 5,
        }

        stats = processor.get_stats()

        # Verify it's a copy
        assert stats == processor.stats
        assert stats is not processor.stats

        # Modify the returned copy
        stats["new_key"] = 100
        stats["total_processed"] = 999

        # Original should be unchanged
        assert "new_key" not in processor.stats
        assert processor.stats["total_processed"] == 10

    @pytest.mark.asyncio
    async def test_get_stats_accumulates(self, processor, sample_model_response, tmp_path):
        """Test stats increment correctly after processing."""
        image_path = tmp_path / "test_poster.jpg"
        image_path.write_bytes(b"fake image content")

        initial_stats = processor.get_stats()
        assert initial_stats["total_processed"] == 0
        assert initial_stats["accepted"] == 0

        with patch.object(processor, "_call_model_service", new_callable=AsyncMock) as mock_model:
            with patch.object(processor, "_store_poster") as mock_store:
                with patch.object(
                    processor, "_store_to_database", new_callable=AsyncMock
                ) as mock_db:
                    with patch.object(processor, "_trigger_enrichment", new_callable=AsyncMock):
                        with patch(
                            "apps.ingestion.core.combined_processor.decode_qr_code",
                            new_callable=AsyncMock,
                        ) as mock_qr:
                            mock_model.return_value = sample_model_response
                            mock_store.return_value = "https://storage.example.com/poster.jpg"
                            mock_db.return_value = "new-poster-uuid"
                            mock_qr.return_value = "https://qr.example.com"

                            await processor.process_image(str(image_path))

        final_stats = processor.get_stats()
        assert final_stats["total_processed"] == 1
        assert final_stats["accepted"] == 1
        assert final_stats["qr_detected"] == 1


# =============================================================================
# Tests for Internal Helper Methods
# =============================================================================


class TestCallModelService:
    """Tests for _call_model_service method."""

    @pytest.mark.asyncio
    async def test_call_model_service_no_url_configured(self, mock_db_pool, mock_config):
        """Test returns None when MODEL_SERVICE_URL not configured."""
        with patch.dict(os.environ, {}, clear=True):
            # Remove MODEL_SERVICE_URL if present
            if "MODEL_SERVICE_URL" in os.environ:
                del os.environ["MODEL_SERVICE_URL"]

            processor = CombinedProcessor(
                db_pool=mock_db_pool,
                config=mock_config,
            )
            processor.model_service_url = ""  # Explicitly empty

            result = await processor._call_model_service("/path/to/image.jpg")

            assert result is None

    @pytest.mark.asyncio
    async def test_call_model_service_success(
        self, mock_db_pool, mock_config, mock_storage_backend
    ):
        """Test returns parsed JSON on successful request."""
        processor = CombinedProcessor(
            db_pool=mock_db_pool, config=mock_config, storage_backend=mock_storage_backend
        )
        processor.model_service_url = "http://model-service"

        mock_response = MagicMock()
        mock_response.raise_for_status = MagicMock()
        mock_response.json.return_value = {"embedding": [0.1], "similar_posters": []}

        mock_file = AsyncMock()
        mock_file.read.return_value = b"image-bytes"

        with (
            patch("aiofiles.open") as mock_open,
            patch("apps.ingestion.core.combined_processor.upload_file_with_auth") as mock_upload,
        ):
            mock_open.return_value.__aenter__.return_value = mock_file
            mock_upload.return_value = mock_response

            result = await processor._call_model_service("/path/to/image.jpg")

            assert result == {"embedding": [0.1], "similar_posters": []}

    @pytest.mark.asyncio
    async def test_call_model_service_request_error(
        self, mock_db_pool, mock_config, mock_storage_backend
    ):
        """Test returns None on request error."""
        import httpx

        processor = CombinedProcessor(
            db_pool=mock_db_pool, config=mock_config, storage_backend=mock_storage_backend
        )
        processor.model_service_url = "http://model-service"

        mock_file = AsyncMock()
        mock_file.read.return_value = b"image-bytes"

        with (
            patch("aiofiles.open") as mock_open,
            patch("apps.ingestion.core.combined_processor.upload_file_with_auth") as mock_upload,
        ):
            mock_open.return_value.__aenter__.return_value = mock_file
            mock_upload.side_effect = httpx.RequestError(
                "request failed",
                request=MagicMock(),
            )

            result = await processor._call_model_service("/path/to/image.jpg")

            assert result is None

    @pytest.mark.asyncio
    async def test_call_model_service_http_status_error(
        self, mock_db_pool, mock_config, mock_storage_backend
    ):
        """Test returns None on HTTP status error."""
        import httpx

        processor = CombinedProcessor(
            db_pool=mock_db_pool, config=mock_config, storage_backend=mock_storage_backend
        )
        processor.model_service_url = "http://model-service"

        mock_file = AsyncMock()
        mock_file.read.return_value = b"image-bytes"

        response = MagicMock()
        response.status_code = 500

        with (
            patch("aiofiles.open") as mock_open,
            patch("apps.ingestion.core.combined_processor.upload_file_with_auth") as mock_upload,
        ):
            mock_open.return_value.__aenter__.return_value = mock_file
            mock_upload.side_effect = httpx.HTTPStatusError(
                "server error",
                request=MagicMock(),
                response=response,
            )

            result = await processor._call_model_service("/path/to/image.jpg")

            assert result is None


class TestGetEventUrl:
    """Tests for _get_event_url method."""

    def test_get_event_url_format(self, processor):
        """Test event URL is correctly formatted."""
        poster_id = "test-poster-uuid"

        url = processor._get_event_url(poster_id)

        assert poster_id in url
        assert url.endswith("/")
        assert "/event/" in url


# =============================================================================
# Tests for ProcessingResult Dataclass
# =============================================================================


class TestProcessingResult:
    """Tests for ProcessingResult dataclass."""

    def test_default_values(self):
        """Test ProcessingResult has sensible defaults."""
        result = ProcessingResult(accepted=False)

        assert result.accepted is False
        assert result.poster_id is None
        assert result.poster_url is None
        assert result.is_duplicate is False
        assert result.duplicate_similarity is None
        assert result.processing_time == 0.0
        assert result.qr_url is None
        assert result.message == ""

    def test_with_all_values(self):
        """Test ProcessingResult with all values set."""
        result = ProcessingResult(
            accepted=True,
            poster_id="uuid-123",
            poster_url="https://example.com/poster.jpg",
            is_duplicate=True,
            duplicate_similarity=0.95,
            existing_event_url="https://example.com/event/uuid-123/",
            processing_time=2.5,
            qr_url="https://qr.example.com",
            event_title="Jazz Night",
            venue_name="Blue Note",
            vision_completed=True,
            message="Success",
        )

        assert result.accepted is True
        assert result.poster_id == "uuid-123"
        assert result.duplicate_similarity == 0.95
        assert result.processing_time == 2.5


# =============================================================================
# Tests for IngestionMetadata Dataclass
# =============================================================================


class TestIngestionMetadata:
    """Tests for IngestionMetadata dataclass."""

    def test_default_values(self):
        """Test IngestionMetadata has sensible defaults."""
        metadata = IngestionMetadata()

        assert metadata.user_provided_urls is None
        assert metadata.location_hint is None
        assert metadata.extra_context is None
        assert metadata.ticketing_url is None
        assert metadata.uploaded_by is None

    def test_with_all_values(self):
        """Test IngestionMetadata with all values set."""
        metadata = IngestionMetadata(
            user_provided_urls=["https://example.com", "https://event.com"],
            location_hint="Amsterdam, Netherlands",
            extra_context="Annual jazz festival",
            ticketing_url="https://tickets.example.com",
            uploaded_by="user@example.com",
        )

        assert metadata.user_provided_urls is not None
        assert len(metadata.user_provided_urls) == 2
        assert metadata.location_hint == "Amsterdam, Netherlands"
        assert metadata.uploaded_by == "user@example.com"
