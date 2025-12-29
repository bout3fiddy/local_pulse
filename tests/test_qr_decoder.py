"""Tests for QR code decoder model service client."""

from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest


class TestDecodeQrCode:
    """Tests for the decode_qr_code function."""

    @pytest.mark.asyncio
    async def test_decode_qr_code_success(self) -> None:
        """Successfully extracts QR URL from model service response."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"url": "https://example.com/event"}
        mock_response.raise_for_status = MagicMock()

        mock_client = AsyncMock()
        mock_client.post.return_value = mock_response

        mock_file_content = b"fake image content"
        mock_file = AsyncMock()
        mock_file.read.return_value = mock_file_content

        with (
            patch("httpx.AsyncClient") as mock_async_client,
            patch("aiofiles.open") as mock_aiofiles,
            patch("apps.ingestion.extractors.qr_decoder.get_gcp_auth_headers") as mock_auth,
            patch.dict("os.environ", {"MODEL_SERVICE_URL": "http://model-service"}),
        ):
            mock_async_client.return_value.__aenter__.return_value = mock_client
            mock_aiofiles.return_value.__aenter__.return_value = mock_file
            mock_auth.return_value = {"Authorization": "Bearer test-token"}

            from apps.ingestion.extractors.qr_decoder import decode_qr_code

            result = await decode_qr_code("/path/to/image.jpg")

            assert result == "https://example.com/event"
            mock_client.post.assert_called_once()
            call_args = mock_client.post.call_args
            assert "http://model-service/decode-qr" in call_args[0]

    @pytest.mark.asyncio
    async def test_decode_qr_code_no_qr_found(self) -> None:
        """Returns None when no QR code detected in image."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {}  # No url field
        mock_response.raise_for_status = MagicMock()

        mock_client = AsyncMock()
        mock_client.post.return_value = mock_response

        mock_file = AsyncMock()
        mock_file.read.return_value = b"fake image"

        with (
            patch("httpx.AsyncClient") as mock_async_client,
            patch("aiofiles.open") as mock_aiofiles,
            patch("apps.ingestion.extractors.qr_decoder.get_gcp_auth_headers") as mock_auth,
            patch.dict("os.environ", {"MODEL_SERVICE_URL": "http://model-service"}),
        ):
            mock_async_client.return_value.__aenter__.return_value = mock_client
            mock_aiofiles.return_value.__aenter__.return_value = mock_file
            mock_auth.return_value = {}

            from apps.ingestion.extractors.qr_decoder import decode_qr_code

            result = await decode_qr_code("/path/to/image.jpg")

            assert result is None

    @pytest.mark.asyncio
    async def test_decode_qr_code_missing_model_service_url(self) -> None:
        """Returns None with warning when MODEL_SERVICE_URL not configured."""
        with patch.dict("os.environ", {}, clear=True):
            # Remove MODEL_SERVICE_URL if it exists
            import os

            os.environ.pop("MODEL_SERVICE_URL", None)

            from apps.ingestion.extractors.qr_decoder import decode_qr_code

            result = await decode_qr_code("/path/to/image.jpg")

            assert result is None

    @pytest.mark.asyncio
    async def test_decode_qr_code_with_explicit_url_param(self) -> None:
        """Uses explicit model_service_url parameter instead of env var."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"url": "https://event.com"}
        mock_response.raise_for_status = MagicMock()

        mock_client = AsyncMock()
        mock_client.post.return_value = mock_response

        mock_file = AsyncMock()
        mock_file.read.return_value = b"image data"

        with (
            patch("httpx.AsyncClient") as mock_async_client,
            patch("aiofiles.open") as mock_aiofiles,
            patch("apps.ingestion.extractors.qr_decoder.get_gcp_auth_headers") as mock_auth,
        ):
            mock_async_client.return_value.__aenter__.return_value = mock_client
            mock_aiofiles.return_value.__aenter__.return_value = mock_file
            mock_auth.return_value = {}

            from apps.ingestion.extractors.qr_decoder import decode_qr_code

            result = await decode_qr_code(
                "/path/to/image.jpg",
                model_service_url="http://custom-model-service",
            )

            assert result == "https://event.com"
            call_args = mock_client.post.call_args
            assert "http://custom-model-service/decode-qr" in call_args[0]

    @pytest.mark.asyncio
    async def test_decode_qr_code_file_not_found(self) -> None:
        """Handles missing image file gracefully."""
        with (
            patch("aiofiles.open") as mock_aiofiles,
            patch("apps.ingestion.extractors.qr_decoder.get_gcp_auth_headers") as mock_auth,
            patch.dict("os.environ", {"MODEL_SERVICE_URL": "http://model-service"}),
        ):
            mock_aiofiles.side_effect = FileNotFoundError("File not found")
            mock_auth.return_value = {}

            from apps.ingestion.extractors.qr_decoder import decode_qr_code

            result = await decode_qr_code("/nonexistent/image.jpg")

            # FileNotFoundError is caught by the generic Exception handler
            assert result is None

    @pytest.mark.asyncio
    async def test_decode_qr_code_request_timeout(self) -> None:
        """Handles HTTP timeout gracefully."""
        mock_file = AsyncMock()
        mock_file.read.return_value = b"image data"

        mock_client = AsyncMock()
        mock_client.post.side_effect = httpx.TimeoutException("Request timed out")

        with (
            patch("httpx.AsyncClient") as mock_async_client,
            patch("aiofiles.open") as mock_aiofiles,
            patch("apps.ingestion.extractors.qr_decoder.get_gcp_auth_headers") as mock_auth,
            patch.dict("os.environ", {"MODEL_SERVICE_URL": "http://model-service"}),
        ):
            mock_async_client.return_value.__aenter__.return_value = mock_client
            mock_aiofiles.return_value.__aenter__.return_value = mock_file
            mock_auth.return_value = {}

            from apps.ingestion.extractors.qr_decoder import decode_qr_code

            result = await decode_qr_code("/path/to/image.jpg")

            # TimeoutException is a subclass of RequestError
            assert result is None

    @pytest.mark.asyncio
    async def test_decode_qr_code_http_error_status(self) -> None:
        """Handles 4xx/5xx HTTP status codes gracefully."""
        mock_file = AsyncMock()
        mock_file.read.return_value = b"image data"

        mock_response = MagicMock()
        mock_response.status_code = 500

        mock_client = AsyncMock()
        mock_client.post.return_value = mock_response
        mock_response.raise_for_status.side_effect = httpx.HTTPStatusError(
            "Internal Server Error",
            request=MagicMock(),
            response=mock_response,
        )

        with (
            patch("httpx.AsyncClient") as mock_async_client,
            patch("aiofiles.open") as mock_aiofiles,
            patch("apps.ingestion.extractors.qr_decoder.get_gcp_auth_headers") as mock_auth,
            patch.dict("os.environ", {"MODEL_SERVICE_URL": "http://model-service"}),
        ):
            mock_async_client.return_value.__aenter__.return_value = mock_client
            mock_aiofiles.return_value.__aenter__.return_value = mock_file
            mock_auth.return_value = {}

            from apps.ingestion.extractors.qr_decoder import decode_qr_code

            result = await decode_qr_code("/path/to/image.jpg")

            assert result is None

    @pytest.mark.asyncio
    async def test_decode_qr_code_invalid_json_response(self) -> None:
        """Handles malformed JSON response gracefully."""
        mock_file = AsyncMock()
        mock_file.read.return_value = b"image data"

        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.raise_for_status = MagicMock()
        mock_response.json.side_effect = ValueError("Invalid JSON")

        mock_client = AsyncMock()
        mock_client.post.return_value = mock_response

        with (
            patch("httpx.AsyncClient") as mock_async_client,
            patch("aiofiles.open") as mock_aiofiles,
            patch("apps.ingestion.extractors.qr_decoder.get_gcp_auth_headers") as mock_auth,
            patch.dict("os.environ", {"MODEL_SERVICE_URL": "http://model-service"}),
        ):
            mock_async_client.return_value.__aenter__.return_value = mock_client
            mock_aiofiles.return_value.__aenter__.return_value = mock_file
            mock_auth.return_value = {}

            from apps.ingestion.extractors.qr_decoder import decode_qr_code

            result = await decode_qr_code("/path/to/image.jpg")

            # ValueError is caught by the generic Exception handler
            assert result is None

    @pytest.mark.asyncio
    async def test_decode_qr_code_network_failure(self) -> None:
        """Handles connection/network errors gracefully."""
        mock_file = AsyncMock()
        mock_file.read.return_value = b"image data"

        mock_client = AsyncMock()
        mock_client.post.side_effect = httpx.ConnectError("Connection refused")

        with (
            patch("httpx.AsyncClient") as mock_async_client,
            patch("aiofiles.open") as mock_aiofiles,
            patch("apps.ingestion.extractors.qr_decoder.get_gcp_auth_headers") as mock_auth,
            patch.dict("os.environ", {"MODEL_SERVICE_URL": "http://model-service"}),
        ):
            mock_async_client.return_value.__aenter__.return_value = mock_client
            mock_aiofiles.return_value.__aenter__.return_value = mock_file
            mock_auth.return_value = {}

            from apps.ingestion.extractors.qr_decoder import decode_qr_code

            result = await decode_qr_code("/path/to/image.jpg")

            # ConnectError is a subclass of RequestError
            assert result is None
