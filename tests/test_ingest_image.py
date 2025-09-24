"""
Tests for Image Ingestion and OCR Utility - Comprehensive test coverage

Purpose:
    Comprehensive test suite for the image ingestion and multimodal OCR utility
    covering image loading, processing, base64 encoding, and multimodal API calls.
    Tests both successful operations and various failure scenarios.

Test Coverage:
    - Image loading from URLs and file paths
    - Image format conversion and processing
    - Base64 encoding and size optimization
    - Multimodal API payload construction
    - OCR text extraction functionality
    - Error handling for various failure modes
    - Edge cases and boundary conditions

Navigation Guide:
    1. Image loading tests: test_load_image_*
    2. Image processing tests: test_encode_image_*
    3. OCR functionality tests: test_ingest_and_extract_*
    4. Error handling tests: test_*_error scenarios
    5. Edge case tests: test_edge_cases_*

Design Decisions:
    - Uses pytest fixtures for clean test setup
    - Mock external API calls and file operations
    - Test image processing with synthetic images
    - Comprehensive error scenario coverage
    - Environment variable mocking for isolation
"""

import pytest
import os
import base64
import io
from unittest.mock import patch, MagicMock, mock_open
from PIL import Image
import requests

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from de_onderbuik.ingest_image import (
    ImageIngestor,
    ImageIngestionError,
    ImageLoadError,
    ImageProcessingError,
    extract_text_from_image,
    DEFAULT_OCR_PROMPT
)


class TestImageIngestorInitialization:
    """Test image ingestor initialization and configuration."""
    
    @patch.dict(os.environ, {
        "OPENROUTER_API_KEY": "test-api-key",
        "MULTIMODAL_MODEL": "test-model"
    })
    def test_ingestor_initialization_success(self):
        """Test successful ingestor initialization."""
        ingestor = ImageIngestor()
        
        assert ingestor.openrouter_client.api_key == "test-api-key"
        assert ingestor.openrouter_client.model == "test-model"
        assert ingestor.max_image_size == 20 * 1024 * 1024
    
    @patch.dict(os.environ, {
        "OPENROUTER_API_KEY": "test-api-key",
        "MULTIMODAL_MODEL": "test-model"
    })
    def test_ingestor_initialization_with_parameters(self):
        """Test ingestor initialization with custom parameters."""
        ingestor = ImageIngestor(
            api_key="custom-key",
            model="custom-model",
            timeout=60.0,
            max_image_size=10 * 1024 * 1024
        )
        
        assert ingestor.openrouter_client.api_key == "custom-key"
        assert ingestor.openrouter_client.model == "custom-model"
        assert ingestor.openrouter_client.timeout == 60.0
        assert ingestor.max_image_size == 10 * 1024 * 1024


class TestImageLoading:
    """Test image loading from various sources."""
    
    @pytest.fixture
    def ingestor(self):
        """Create test ingestor instance."""
        with patch.dict(os.environ, {
            "OPENROUTER_API_KEY": "test-api-key",
            "MULTIMODAL_MODEL": "test-model"
        }):
            return ImageIngestor()
    
    @pytest.fixture
    def test_image(self):
        """Create a test PIL image."""
        image = Image.new('RGB', (100, 100), color='red')
        return image
    
    def test_is_url_detection(self, ingestor):
        """Test URL detection functionality."""
        assert ingestor._is_url("https://example.com/image.jpg") == True
        assert ingestor._is_url("http://example.com/image.png") == True
        assert ingestor._is_url("ftp://example.com/image.gif") == True
        assert ingestor._is_url("/path/to/image.jpg") == False
        assert ingestor._is_url("image.jpg") == False
        assert ingestor._is_url("") == False
    
    @patch('requests.get')
    def test_load_image_from_url_success(self, mock_get, ingestor, test_image):
        """Test successful image loading from URL."""
        # Create image bytes
        buffer = io.BytesIO()
        test_image.save(buffer, format='JPEG')
        image_bytes = buffer.getvalue()
        
        # Mock successful response
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.headers = {'content-type': 'image/jpeg'}
        mock_response.content = image_bytes
        mock_response.raise_for_status = MagicMock()
        mock_get.return_value = mock_response
        
        result = ingestor._load_image_from_url("https://example.com/test.jpg")
        
        assert isinstance(result, Image.Image)
        assert result.size == (100, 100)
        mock_get.assert_called_once()
    
    @patch('requests.get')
    def test_load_image_from_url_request_error(self, mock_get, ingestor):
        """Test image loading from URL with request error."""
        mock_get.side_effect = requests.exceptions.RequestException("Connection failed")
        
        with pytest.raises(ImageLoadError) as exc_info:
            ingestor._load_image_from_url("https://example.com/test.jpg")
        
        assert "Failed to download image from URL" in str(exc_info.value)
    
    @patch('os.path.exists')
    @patch('os.path.isfile')
    @patch('PIL.Image.open')
    def test_load_image_from_path_success(self, mock_open, mock_isfile, mock_exists, ingestor, test_image):
        """Test successful image loading from file path."""
        mock_exists.return_value = True
        mock_isfile.return_value = True
        mock_open.return_value = test_image
        
        result = ingestor._load_image_from_path("/path/to/test.jpg")
        
        assert isinstance(result, Image.Image)
        assert result.size == (100, 100)
        mock_open.assert_called_once_with("/path/to/test.jpg")
    
    @patch('os.path.exists')
    def test_load_image_from_path_file_not_found(self, mock_exists, ingestor):
        """Test image loading from non-existent file path."""
        mock_exists.return_value = False
        
        with pytest.raises(ImageLoadError) as exc_info:
            ingestor._load_image_from_path("/path/to/nonexistent.jpg")
        
        assert "File not found" in str(exc_info.value)
    
    @patch('os.path.exists')
    @patch('os.path.isfile')
    def test_load_image_from_path_not_file(self, mock_isfile, mock_exists, ingestor):
        """Test image loading from directory path."""
        mock_exists.return_value = True
        mock_isfile.return_value = False
        
        with pytest.raises(ImageLoadError) as exc_info:
            ingestor._load_image_from_path("/path/to/directory")
        
        assert "Path is not a file" in str(exc_info.value)


class TestImageProcessing:
    """Test image processing and encoding functionality."""
    
    @pytest.fixture
    def ingestor(self):
        """Create test ingestor instance."""
        with patch.dict(os.environ, {
            "OPENROUTER_API_KEY": "test-api-key",
            "MULTIMODAL_MODEL": "test-model"
        }):
            return ImageIngestor()
    
    def test_encode_image_to_base64_rgb(self, ingestor):
        """Test base64 encoding of RGB image."""
        image = Image.new('RGB', (50, 50), color='blue')
        
        result = ingestor._encode_image_to_base64(image)
        
        assert isinstance(result, str)
        assert len(result) > 0
        
        # Verify it's valid base64
        try:
            decoded = base64.b64decode(result)
            assert len(decoded) > 0
        except Exception:
            pytest.fail("Result is not valid base64")
    
    def test_encode_image_to_base64_rgba(self, ingestor):
        """Test base64 encoding of RGBA image with transparency."""
        image = Image.new('RGBA', (50, 50), color=(255, 0, 0, 128))
        
        result = ingestor._encode_image_to_base64(image)
        
        assert isinstance(result, str)
        assert len(result) > 0
    
    def test_encode_image_to_base64_palette(self, ingestor):
        """Test base64 encoding of palette mode image."""
        image = Image.new('P', (50, 50))
        
        result = ingestor._encode_image_to_base64(image)
        
        assert isinstance(result, str)
        assert len(result) > 0
    
    def test_resize_if_needed_large_image(self, ingestor):
        """Test resizing of large image."""
        large_image = Image.new('RGB', (4000, 3000), color='green')
        
        result = ingestor._resize_if_needed(large_image)
        
        # Should be resized to max dimension of 2048
        max_dim = max(result.size)
        assert max_dim <= 2048
        
        # Aspect ratio should be preserved
        original_ratio = 4000 / 3000
        result_ratio = result.size[0] / result.size[1]
        assert abs(original_ratio - result_ratio) < 0.01
    
    def test_resize_if_needed_small_image(self, ingestor):
        """Test that small images are not resized."""
        small_image = Image.new('RGB', (100, 100), color='yellow')
        
        result = ingestor._resize_if_needed(small_image)
        
        # Should remain the same size
        assert result.size == (100, 100)
    
    def test_build_multimodal_payload(self, ingestor):
        """Test multimodal API payload construction."""
        base64_image = "test_base64_string"
        prompt = "Extract text from this image"
        
        payload = ingestor._build_multimodal_payload(
            base64_image, prompt, 1000, 0.5
        )
        
        expected_structure = {
            "model": ingestor.openrouter_client.model,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "text",
                            "text": prompt
                        },
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:image/jpeg;base64,{base64_image}"
                            }
                        }
                    ]
                }
            ],
            "max_tokens": 1000,
            "temperature": 0.5,
            "stream": False
        }
        
        assert payload == expected_structure


class TestOCRFunctionality:
    """Test OCR text extraction functionality."""
    
    @pytest.fixture
    def ingestor(self):
        """Create test ingestor instance."""
        with patch.dict(os.environ, {
            "OPENROUTER_API_KEY": "test-api-key",
            "MULTIMODAL_MODEL": "test-model"
        }):
            return ImageIngestor()
    
    @patch('requests.Session.post')
    @patch.object(ImageIngestor, '_load_image')
    @patch.object(ImageIngestor, '_encode_image_to_base64')
    def test_ingest_and_extract_success(self, mock_encode, mock_load, mock_post, ingestor):
        """Test successful image ingestion and text extraction."""
        # Mock image loading and encoding
        test_image = Image.new('RGB', (100, 100), color='white')
        mock_load.return_value = test_image
        mock_encode.return_value = "test_base64_string"
        
        # Mock successful API response
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "choices": [
                {
                    "message": {
                        "content": "Extracted text from poster"
                    }
                }
            ]
        }
        mock_post.return_value = mock_response
        
        result = ingestor.ingest_and_extract("test_image.jpg")
        
        assert result == "Extracted text from poster"
        mock_load.assert_called_once_with("test_image.jpg")
        mock_encode.assert_called_once_with(test_image)
        mock_post.assert_called_once()

    @patch('requests.Session.post')
    @patch.object(ImageIngestor, '_load_image')
    @patch.object(ImageIngestor, '_encode_image_to_base64')
    def test_ingest_and_extract_structured_payload(self, mock_encode, mock_load, mock_post, ingestor):
        """Test ingestion returning structured payload."""
        test_image = Image.new('RGB', (100, 100), color='white')
        mock_load.return_value = test_image
        mock_encode.return_value = "test_base64_string"

        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "choices": [
                {
                    "message": {
                        "content": "{\"poster_text\": \"Example\"}"
                    }
                }
            ]
        }
        mock_post.return_value = mock_response

        result = ingestor.ingest_and_extract(
            "test_image.jpg",
            return_structured=True
        )

        assert isinstance(result, dict)
        assert result["choices"][0]["message"]["content"] == "{\"poster_text\": \"Example\"}"

        mock_load.assert_called_once_with("test_image.jpg")
        mock_encode.assert_called_once_with(test_image)
        mock_post.assert_called_once()
    
    def test_ingest_and_extract_empty_source(self, ingestor):
        """Test ingestion with empty image source."""
        result = ingestor.ingest_and_extract("")
        assert result == ""
        
        result = ingestor.ingest_and_extract("   ")
        assert result == ""
    
    @patch.object(ImageIngestor, '_load_image')
    def test_ingest_and_extract_load_error(self, mock_load, ingestor):
        """Test ingestion with image loading error."""
        mock_load.side_effect = ImageLoadError("Failed to load image")
        
        with pytest.raises(ImageIngestionError) as exc_info:
            ingestor.ingest_and_extract("test_image.jpg")
        
        assert "Failed to process image" in str(exc_info.value)
    
    @patch('requests.Session.post')
    @patch.object(ImageIngestor, '_load_image')
    @patch.object(ImageIngestor, '_encode_image_to_base64')
    def test_ingest_and_extract_api_error(self, mock_encode, mock_load, mock_post, ingestor):
        """Test ingestion with API error."""
        # Mock successful image processing
        test_image = Image.new('RGB', (100, 100), color='white')
        mock_load.return_value = test_image
        mock_encode.return_value = "test_base64_string"
        
        # Mock API error
        mock_response = MagicMock()
        mock_response.status_code = 400
        mock_response.text = "Bad request"
        mock_post.return_value = mock_response
        
        with pytest.raises(ImageIngestionError) as exc_info:
            ingestor.ingest_and_extract("test_image.jpg")
        
        assert "Failed to process image" in str(exc_info.value)
    
    @patch('requests.Session.post')
    @patch.object(ImageIngestor, '_load_image')
    @patch.object(ImageIngestor, '_encode_image_to_base64')
    def test_ingest_and_extract_custom_prompt(self, mock_encode, mock_load, mock_post, ingestor):
        """Test ingestion with custom prompt."""
        # Mock successful processing
        test_image = Image.new('RGB', (100, 100), color='white')
        mock_load.return_value = test_image
        mock_encode.return_value = "test_base64_string"
        
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "choices": [{"message": {"content": "Custom extraction result"}}]
        }
        mock_post.return_value = mock_response
        
        custom_prompt = "Extract only event dates from this poster"
        result = ingestor.ingest_and_extract("test_image.jpg", custom_prompt=custom_prompt)
        
        assert result == "Custom extraction result"
        
        # Verify custom prompt was used in API call
        call_args = mock_post.call_args
        payload = call_args[1]['json']
        message_content = payload['messages'][0]['content']
        text_content = next(item for item in message_content if item['type'] == 'text')
        assert text_content['text'] == custom_prompt


class TestConvenienceFunction:
    """Test convenience function for simple usage."""
    
    @patch.dict(os.environ, {
        "OPENROUTER_API_KEY": "test-api-key",
        "MULTIMODAL_MODEL": "test-model"
    })
    @patch.object(ImageIngestor, 'ingest_and_extract')
    def test_extract_text_from_image_success(self, mock_ingest):
        """Test convenience function works correctly."""
        mock_ingest.return_value = "Extracted text from convenience function"
        
        result = extract_text_from_image("test_image.jpg")
        
        assert result == "Extracted text from convenience function"
        mock_ingest.assert_called_once_with("test_image.jpg", None)
    
    @patch.dict(os.environ, {
        "OPENROUTER_API_KEY": "test-api-key",
        "MULTIMODAL_MODEL": "default-model"
    })
    @patch.object(ImageIngestor, 'ingest_and_extract')
    def test_extract_text_from_image_with_custom_params(self, mock_ingest):
        """Test convenience function with custom parameters."""
        mock_ingest.return_value = "Custom extraction result"
        
        custom_prompt = "Extract event information"
        result = extract_text_from_image(
            "test_image.jpg", 
            custom_prompt=custom_prompt,
            model="custom-model"
        )
        
        assert result == "Custom extraction result"
        mock_ingest.assert_called_once_with("test_image.jpg", custom_prompt)


class TestEdgeCases:
    """Test edge cases and boundary conditions."""
    
    @pytest.fixture
    def ingestor(self):
        """Create test ingestor instance."""
        with patch.dict(os.environ, {
            "OPENROUTER_API_KEY": "test-api-key",
            "MULTIMODAL_MODEL": "test-model"
        }):
            return ImageIngestor()
    
    def test_various_image_formats(self, ingestor):
        """Test handling of various image formats."""
        formats_to_test = ['RGB', 'RGBA', 'L', 'P', 'CMYK']
        
        for format_mode in formats_to_test:
            if format_mode == 'CMYK':
                # CMYK requires specific size
                image = Image.new(format_mode, (50, 50), color=(100, 50, 0, 25))
            elif format_mode == 'L':
                image = Image.new(format_mode, (50, 50), color=128)
            elif format_mode == 'P':
                image = Image.new(format_mode, (50, 50))
            else:
                image = Image.new(format_mode, (50, 50), color=(255, 0, 0, 128) if format_mode == 'RGBA' else (255, 0, 0))
            
            try:
                result = ingestor._encode_image_to_base64(image)
                assert isinstance(result, str)
                assert len(result) > 0
            except Exception as e:
                pytest.fail(f"Failed to encode {format_mode} image: {e}")
    
    def test_very_large_image_compression(self, ingestor):
        """Test handling of very large images."""
        # Create a large image that will exceed size limits
        large_image = Image.new('RGB', (5000, 5000), color='red')
        
        # Should not raise exception and should return valid base64
        result = ingestor._encode_image_to_base64(large_image)
        
        assert isinstance(result, str)
        assert len(result) > 0
        
        # Verify the resulting size is within limits
        decoded = base64.b64decode(result)
        assert len(decoded) <= ingestor.max_image_size
    
    def test_unicode_in_prompts(self, ingestor):
        """Test handling of unicode characters in prompts."""
        unicode_prompt = "Extract text: 中文 العربية русский 🎉"
        base64_image = "test_base64"
        
        payload = ingestor._build_multimodal_payload(
            base64_image, unicode_prompt, 1000, 0.5
        )
        
        # Should handle unicode without issues
        text_content = payload['messages'][0]['content'][0]['text']
        assert text_content == unicode_prompt
    
    def test_default_ocr_prompt_structure(self):
        """Test that default OCR prompt is well-structured."""
        assert isinstance(DEFAULT_OCR_PROMPT, str)
        assert len(DEFAULT_OCR_PROMPT) > 50  # Should be substantial
        assert "text" in DEFAULT_OCR_PROMPT.lower()
        assert "image" in DEFAULT_OCR_PROMPT.lower()
        # Should mention poster/event context
        assert any(word in DEFAULT_OCR_PROMPT.lower() for word in ['poster', 'flyer', 'event'])
