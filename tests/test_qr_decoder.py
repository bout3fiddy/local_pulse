"""
Tests for QR decoder error handling.

Specifically tests ImportError handling when cv2/QReader dependencies
are missing (e.g., libGL.so.1 missing in Docker containers).
"""

from unittest.mock import MagicMock, patch

import pytest

from apps.ingestion.extractors.qr_decoder import decode_qr_code, decode_qr_with_qreader


def test_qr_decoder_handles_import_error():
    """Test that QR decoder gracefully handles ImportError (e.g., missing libGL.so.1)."""
    # Simulate ImportError when importing cv2 (common in Docker containers)
    with patch(
        "builtins.__import__",
        side_effect=ImportError(
            "libGL.so.1: cannot open shared object file: No such file or directory"
        ),
    ):
        result = decode_qr_with_qreader("test_image.jpg")

        # Should return None, not raise exception
        assert result is None


def test_qr_decoder_handles_cv2_import_error():
    """Test that QR decoder handles cv2 ImportError specifically."""
    # Mock import to raise ImportError for cv2
    original_import = __import__

    def mock_import(name, *args, **kwargs):
        if name == "cv2":
            raise ImportError(
                "libGL.so.1: cannot open shared object file: No such file or directory"
            )
        return original_import(name, *args, **kwargs)

    with patch("builtins.__import__", side_effect=mock_import):
        result = decode_qr_with_qreader("test_image.jpg")
        assert result is None


def test_qr_decoder_handles_qreader_import_error():
    """Test that QR decoder handles QReader ImportError."""
    # Mock import to raise ImportError for qreader
    original_import = __import__

    def mock_import(name, *args, **kwargs):
        if name == "qreader":
            raise ImportError("No module named 'qreader'")
        return original_import(name, *args, **kwargs)

    with patch("builtins.__import__", side_effect=mock_import):
        result = decode_qr_with_qreader("test_image.jpg")
        assert result is None


def test_qr_decoder_success():
    """Test successful QR decoding."""
    # Patch imports inside the function
    mock_image = MagicMock()
    mock_qreader_instance = MagicMock()
    mock_qreader_instance.detect_and_decode.return_value = ["https://venue.nl/qr"]

    with patch("cv2.imread", return_value=mock_image):
        with patch("qreader.QReader", return_value=mock_qreader_instance):
            result = decode_qr_with_qreader("test_image.jpg")

            assert result == "https://venue.nl/qr"
            mock_qreader_instance.detect_and_decode.assert_called_once_with(image=mock_image)


def test_qr_decoder_no_qr_code():
    """Test QR decoder when no QR code is found."""
    mock_image = MagicMock()
    mock_qreader_instance = MagicMock()
    mock_qreader_instance.detect_and_decode.return_value = []

    with patch("cv2.imread", return_value=mock_image):
        with patch("qreader.QReader", return_value=mock_qreader_instance):
            result = decode_qr_with_qreader("test_image.jpg")

            assert result is None


def test_qr_decoder_invalid_image():
    """Test QR decoder with invalid image file."""
    with patch("cv2.imread", return_value=None):
        result = decode_qr_with_qreader("invalid_image.jpg")

        assert result is None


@pytest.mark.asyncio
async def test_decode_qr_code_async_handles_import_error():
    """Test async decode_qr_code handles ImportError."""
    with patch("apps.ingestion.extractors.qr_decoder.decode_qr_with_qreader", return_value=None):
        result = await decode_qr_code("test_image.jpg")
        assert result is None


@pytest.mark.asyncio
async def test_decode_qr_code_async_success():
    """Test async decode_qr_code success."""
    with patch(
        "apps.ingestion.extractors.qr_decoder.decode_qr_with_qreader",
        return_value="https://venue.nl/qr",
    ):
        result = await decode_qr_code("test_image.jpg")
        assert result == "https://venue.nl/qr"
