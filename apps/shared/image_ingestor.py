"""
Image Ingestion and OCR Utility - Multimodal Text Extraction from Posters

Purpose:
    Standalone utility for ingesting images (from URLs or file paths) and using
    OpenRouter's multimodal models to perform OCR and extract text from posters.
    Provides a simple interface for poster text extraction with comprehensive
    error handling and image processing capabilities.

Critical Components:
    - ImageIngestor: Main class handling image loading and multimodal processing
    - ingest_and_extract(): Primary method for image ingestion and OCR
    - Image processing utilities for URL downloads and file loading
    - Base64 encoding for multimodal API compatibility
    - OCR-optimized prompts for poster text extraction

Navigation Guide:
    1. Start with ImageIngestor.ingest_and_extract() for main functionality
    2. Image loading in _load_image_from_url() and _load_image_from_path()
    3. Base64 encoding in _encode_image_to_base64()
    4. Multimodal API calls in _extract_text_with_multimodal()
    5. OCR prompt optimization in DEFAULT_OCR_PROMPT

Design Decisions:
    - Uses Pillow for robust image processing and format support
    - Base64 encoding for multimodal API compatibility
    - Extends OpenRouter client for multimodal message support
    - OCR-specific prompts optimized for poster text extraction
    - Comprehensive error handling for various image sources
    - Memory-efficient image processing with size optimization
    - Lightweight core with optional Rich display via utilities

Dependencies:
    - Used by: Poster analysis pipelines, OCR workflows
    - Depends on: Pillow, requests, base64, OpenRouter client
    - External: OpenRouter API with multimodal model support

Example Usage:
    from apps.enrichment.ingest_image import ImageIngestor

    # From URL
    ingestor = ImageIngestor()
    text = ingestor.ingest_and_extract("https://example.com/poster.jpg")

    # From file path
    text = ingestor.ingest_and_extract("/path/to/poster.jpg")

Performance Notes:
    - Image processing: <1 second for typical poster images
    - API response time: 3-10 seconds depending on image complexity
    - Memory usage: ~10-50MB depending on image size
    - Automatic image resizing for API limits (max 20MB)
"""

import base64
import io
import logging
import os
from typing import Any, Optional
from urllib.parse import urlparse

import requests
from dotenv import load_dotenv
from PIL import Image

from apps.enrichment.core.openrouter import (
    OpenRouterAPIError,
    OpenRouterClient,
)
from apps.enrichment.utils.rich_utils import (
    format_file_size,
    print_error,
    print_extraction_summary,
    print_key_value_pairs,
    print_panel,
    print_warning,
    progress_context,
    setup_rich_logging,
)
from apps.shared.constants import HTTP_OK, MIN_ARGS_WITH_OPTION
from apps.shared.url_validator import URLValidationError, validate_url_safe

# Load environment variables
load_dotenv()

# Configure logging
logger = logging.getLogger(__name__)

# Constants
DEFAULT_MAX_IMAGE_SIZE = 20 * 1024 * 1024  # 20MB - OpenRouter limit
DEFAULT_RESIZE_MAX_DIMENSION = 2048  # Max width/height for resizing
SUPPORTED_FORMATS = {"JPEG", "PNG", "GIF", "BMP", "TIFF", "WEBP"}
DEFAULT_TIMEOUT_SECONDS = 30.0

# OCR-optimized prompt for poster text extraction
DEFAULT_OCR_PROMPT = """
Look at this image and identify the main, central poster. Extract ONLY text from that main poster.

Rules:
- Find the largest, most prominent poster in the image
- Extract text ONLY from that main poster - ignore all other text
- Do not include text from: background posters, venue information, other overlapping materials, or content outside poster boundaries
- Focus exclusively on the main poster content within its borders/frame
- Remove visual symbols: +, +++, bullets, decorative elements
- Clean format: one piece of text per line
- Focus on: event title, performer names, date, time, main venue, website
- Ignore environmental context or surrounding areas outside the poster

Extract only the core poster content, nothing else.
"""


class ImageIngestionError(Exception):
    """Base exception for image ingestion related errors."""

    pass


class ImageLoadError(ImageIngestionError):
    """Raised when image loading fails."""

    pass


class ImageProcessingError(ImageIngestionError):
    """Raised when image processing fails."""

    pass


class ImageIngestor:
    """
    Image ingestion and OCR processor using multimodal models.

    Handles loading images from URLs or file paths, processing them for
    multimodal API compatibility, and extracting text using OCR capabilities.
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        timeout: float = DEFAULT_TIMEOUT_SECONDS,
        max_image_size: int = DEFAULT_MAX_IMAGE_SIZE,
    ):
        """
        Initialize image ingestor with multimodal capabilities.

        @param api_key: OpenRouter API key (defaults to OPENROUTER_API_KEY env var)
        @type api_key: Optional[str]
        @param model: Model name (defaults to MULTIMODAL_MODEL env var)
        @type model: Optional[str]
        @param timeout: Request timeout in seconds
        @type timeout: float
        @param max_image_size: Maximum image size in bytes
        @type max_image_size: int
        @raises: OpenRouterConfigurationError if configuration is invalid
        """
        self.openrouter_client = OpenRouterClient(api_key=api_key, model=model, timeout=timeout)
        self.max_image_size = max_image_size
        self.timeout = timeout

        logger.info(f"Image ingestor initialized with model: {self.openrouter_client.model}")

    def ingest_and_extract(
        self,
        image_source: str,
        custom_prompt: Optional[str] = None,
        max_tokens: Optional[int] = None,
        temperature: float = 0.1,
        *,
        display_progress: bool = False,
        return_structured: bool = False,
        poster_id: Optional[str] = None,
        run_id: Optional[str] = None,
        stage: Optional[str] = None,
    ) -> str:
        """
        Ingest image and extract text using multimodal OCR.

        @param image_source: Image URL or file path
        @type image_source: str
        @param custom_prompt: Custom OCR prompt (defaults to optimized poster prompt)
        @type custom_prompt: Optional[str]
        @param max_tokens: Maximum tokens to generate (None = no limit)
        @type max_tokens: Optional[int]
        @param temperature: Sampling temperature (low for OCR accuracy)
        @type temperature: float
        @param display_progress: Whether to show progress indicators
        @type display_progress: bool
        @return: Extracted text content
        @rtype: str
        @raises: ImageIngestionError if processing fails
        """
        if not image_source or not image_source.strip():
            print_warning("Empty image source provided")
            return ""

        if display_progress:
            print_panel(f"🖼️  Processing Image: {image_source}", style="bold blue")

        try:
            if display_progress:
                with progress_context("📥 Loading image...") as (progress, task):
                    image = self._load_image(image_source)
                    if progress and task:
                        progress.update(task, description="✅ Image loaded successfully")
            else:
                image = self._load_image(image_source)

            # Display image info if requested
            if display_progress:
                self._display_image_info(image, image_source)

            if display_progress:
                with progress_context("🔄 Processing image for API...") as (progress, task):
                    base64_image = self._encode_image_to_base64(image)
                    if progress and task:
                        progress.update(task, description="✅ Image encoded successfully")
            else:
                base64_image = self._encode_image_to_base64(image)

            # Extract text using multimodal model
            prompt = custom_prompt or DEFAULT_OCR_PROMPT

            if display_progress:
                with progress_context("🤖 Extracting text with AI model...") as (progress, task):
                    extracted_text = self._extract_text_with_multimodal(
                        base64_image,
                        prompt,
                        max_tokens,
                        temperature,
                        return_structured=return_structured,
                        poster_id=poster_id,
                        run_id=run_id,
                        stage=stage,
                    )
                    if progress and task:
                        progress.update(task, description="✅ Text extraction complete")
            else:
                extracted_text = self._extract_text_with_multimodal(
                    base64_image,
                    prompt,
                    max_tokens,
                    temperature,
                    return_structured=return_structured,
                    poster_id=poster_id,
                    run_id=run_id,
                    stage=stage,
                )

            # Display results if requested
            if display_progress:
                print_extraction_summary(extracted_text, image_source)

            return extracted_text

        except Exception as e:
            error_msg = f"Failed to process image '{image_source[:50]}...': {e}"
            print_error(str(e))
            logger.exception(error_msg)
            raise ImageIngestionError(error_msg) from e

    def _display_image_info(self, image: Image.Image, source: str) -> None:
        """Display image information."""
        # Determine source type
        source_type = "URL" if self._is_url(source) else "File"

        # Calculate file size if it's a local file
        file_size = "N/A"
        if source_type == "File" and os.path.exists(source):
            size_bytes = os.path.getsize(source)
            file_size = format_file_size(size_bytes)

        image_info = {
            "Source Type": source_type,
            "Format": image.format or "Unknown",
            "Mode": image.mode,
            "Size": f"{image.size[0]} × {image.size[1]} pixels",
            "File Size": file_size,
        }

        print_key_value_pairs(image_info, "📊 Image Information")

    def _load_image(self, image_source: str) -> Image.Image:
        """
        Load image from URL or file path.

        @param image_source: Image URL or file path
        @return: PIL Image object
        @raises: ImageLoadError if loading fails
        """
        try:
            if self._is_url(image_source):
                return self._load_image_from_url(image_source)
            else:
                return self._load_image_from_path(image_source)
        except Exception as e:
            raise ImageLoadError(f"Failed to load image from '{image_source}': {e}") from e

    def _is_url(self, source: str) -> bool:
        """Check if source is a URL."""
        try:
            result = urlparse(source)
            return all([result.scheme, result.netloc])
        except Exception:
            return False

    def _load_image_from_url(self, url: str) -> Image.Image:
        """
        Load image from URL with SSRF protection.

        Security: This method validates URLs before fetching to prevent SSRF attacks.
        It blocks private/loopback/link-local IPs, cloud metadata endpoints,
        and validates each redirect hop.

        @param url: Image URL
        @return: PIL Image object
        @raises: ImageLoadError if download fails or URL is blocked
        """
        logger.info(f"Loading image from URL: {url[:100]}...")

        try:
            # SSRF Protection: Validate URL before making any request
            # This blocks private IPs, cloud metadata endpoints, and non-HTTP(S) schemes
            validate_url_safe(url)
        except URLValidationError as e:
            logger.warning(f"SSRF protection blocked URL: {url[:100]} - {e}")
            raise ImageLoadError(f"URL not allowed: {e}") from e

        try:
            # Disable automatic redirects to prevent SSRF via redirect chains
            # Each redirect must be explicitly validated
            response = requests.get(
                url,
                timeout=self.timeout,
                stream=True,
                allow_redirects=False,
            )

            # Handle redirects manually with validation
            redirect_count = 0
            max_redirects = 3

            while response.is_redirect or response.is_permanent_redirect:
                redirect_count += 1
                if redirect_count > max_redirects:
                    raise ImageLoadError(
                        f"Too many redirects (max {max_redirects}). Possible redirect loop."
                    )

                redirect_url = response.headers.get("Location")
                if not redirect_url:
                    raise ImageLoadError("Redirect response missing Location header")

                # Handle relative redirects
                if redirect_url.startswith("/"):
                    from urllib.parse import urlparse

                    parsed = urlparse(url)
                    redirect_url = f"{parsed.scheme}://{parsed.netloc}{redirect_url}"

                # Validate redirect target before following
                try:
                    validate_url_safe(redirect_url)
                except URLValidationError as e:
                    logger.warning(f"SSRF protection blocked redirect to: {redirect_url[:100]}")
                    raise ImageLoadError(f"Redirect URL not allowed: {e}") from e

                logger.info(
                    f"Following redirect {redirect_count}/{max_redirects}: {redirect_url[:100]}"
                )
                response = requests.get(
                    redirect_url,
                    timeout=self.timeout,
                    stream=True,
                    allow_redirects=False,
                )

            response.raise_for_status()

            # Check content type
            content_type = response.headers.get("content-type", "").lower()
            if not content_type.startswith("image/"):
                logger.warning(f"Unexpected content type: {content_type}")

            # Load image from response content
            image = Image.open(io.BytesIO(response.content))
            logger.info(f"Successfully loaded image: {image.format} {image.size}")
            return image

        except requests.exceptions.RequestException as e:
            raise ImageLoadError(f"Failed to download image from URL: {e}") from e
        except ImageLoadError:
            raise
        except Exception as e:
            raise ImageLoadError(f"Failed to process downloaded image: {e}") from e

    def _load_image_from_path(self, file_path: str) -> Image.Image:
        """
        Load image from file path.

        @param file_path: Local file path
        @return: PIL Image object
        @raises: ImageLoadError if file loading fails
        """
        logger.info(f"Loading image from path: {file_path}")

        if not os.path.exists(file_path):
            raise ImageLoadError(f"File not found: {file_path}")

        if not os.path.isfile(file_path):
            raise ImageLoadError(f"Path is not a file: {file_path}")

        try:
            image = Image.open(file_path)
            logger.info(f"Successfully loaded image: {image.format} {image.size}")
            return image
        except Exception as e:
            raise ImageLoadError(f"Failed to open image file: {e}") from e

    def _encode_image_to_base64(self, image: Image.Image) -> str:
        """
        Encode PIL Image to base64 string for API compatibility.

        @param image: PIL Image object
        @return: Base64 encoded image string
        @raises: ImageProcessingError if encoding fails
        """
        try:
            # Convert to RGB if necessary (for JPEG compatibility)
            if image.mode in ("RGBA", "LA", "P"):
                # Create white background for transparency
                background = Image.new("RGB", image.size, (255, 255, 255))
                if image.mode == "P":
                    image = image.convert("RGBA")
                background.paste(image, mask=image.split()[-1] if image.mode == "RGBA" else None)
                image = background
            elif image.mode != "RGB":
                image = image.convert("RGB")

            # Resize if too large
            image = self._resize_if_needed(image)

            # Save to bytes buffer
            buffer = io.BytesIO()
            image.save(buffer, format="JPEG", quality=85, optimize=True)
            buffer.seek(0)

            # Check size limit
            image_bytes = buffer.getvalue()
            if len(image_bytes) > self.max_image_size:
                logger.warning(
                    f"Image size {len(image_bytes)} exceeds limit {self.max_image_size}, compressing further"
                )
                # Try lower quality
                buffer = io.BytesIO()
                image.save(buffer, format="JPEG", quality=60, optimize=True)
                image_bytes = buffer.getvalue()

                if len(image_bytes) > self.max_image_size:
                    raise ImageProcessingError(
                        f"Image too large even after compression: {len(image_bytes)} bytes"
                    )

            # Encode to base64
            base64_string = base64.b64encode(image_bytes).decode("utf-8")
            logger.info(f"Successfully encoded image to base64: {len(base64_string)} characters")
            return base64_string

        except Exception as e:
            raise ImageProcessingError(f"Failed to encode image to base64: {e}") from e

    def _resize_if_needed(self, image: Image.Image) -> Image.Image:
        """
        Resize image if it exceeds maximum dimensions.

        @param image: PIL Image object
        @return: Resized PIL Image object
        """
        width, height = image.size
        max_dim = max(width, height)

        if max_dim > DEFAULT_RESIZE_MAX_DIMENSION:
            # Calculate new dimensions maintaining aspect ratio
            ratio = DEFAULT_RESIZE_MAX_DIMENSION / max_dim
            new_width = int(width * ratio)
            new_height = int(height * ratio)

            logger.info(f"Resizing image from {width}x{height} to {new_width}x{new_height}")
            image = image.resize((new_width, new_height), Image.Resampling.LANCZOS)

        return image

    def _extract_text_with_multimodal(
        self,
        base64_image: str,
        prompt: str,
        max_tokens: Optional[int],
        temperature: float,
        *,
        return_structured: bool = False,
        poster_id: Optional[str] = None,
        run_id: Optional[str] = None,
        stage: Optional[str] = None,
    ) -> str:
        """
        Extract text using multimodal model with image input.

        @param base64_image: Base64 encoded image
        @param prompt: OCR prompt
        @param max_tokens: Maximum tokens to generate (None = no limit)
        @param temperature: Sampling temperature
        @param poster_id: Optional poster ID for cost tracking
        @param run_id: Optional run ID for cost tracking
        @param stage: Optional stage name for cost tracking
        @return: Extracted text
        @raises: OpenRouterAPIError if API call fails
        """
        import time

        from apps.enrichment.utils.cost_calculator import APIProvider, get_global_cost_tracker

        start_time = time.time()
        try:
            # Build multimodal payload
            payload = self._build_multimodal_payload(base64_image, prompt, max_tokens, temperature)

            # Make API request
            headers = self.openrouter_client._build_request_headers()

            logger.info(f"Extracting text using multimodal model: {self.openrouter_client.model}")

            response = self.openrouter_client.session.post(
                "https://openrouter.ai/api/v1/chat/completions",
                headers=headers,
                json=payload,
                timeout=self.openrouter_client.timeout,
            )

            if response.status_code != HTTP_OK:
                error_msg = f"Multimodal API request failed with status {response.status_code}: {response.text}"
                logger.error(error_msg)
                raise OpenRouterAPIError(error_msg)

            data = response.json()
            extracted_text = self.openrouter_client._parse_response(data)

            # Extract usage data and track cost
            usage_data = data.get("usage", {})
            actual_input_tokens = usage_data.get("prompt_tokens", 0)
            actual_output_tokens = usage_data.get("completion_tokens", 0)
            actual_cost = usage_data.get("total_cost", 0.0)
            duration_ms = (time.time() - start_time) * 1000

            cost_tracker = get_global_cost_tracker()
            if actual_cost > 0:
                cost = actual_cost
            else:
                cost = cost_tracker.calculate_openrouter_cost(
                    model=self.openrouter_client.model,
                    input_tokens=actual_input_tokens,
                    output_tokens=actual_output_tokens,
                    images=1,  # One image in multimodal call
                )

            cost_tracker.track_api_call(
                provider=APIProvider.OPENROUTER,
                cost=cost,
                metadata={
                    "model": self.openrouter_client.model,
                    "input_tokens": actual_input_tokens,
                    "output_tokens": actual_output_tokens,
                    "max_tokens": max_tokens,
                    "temperature": temperature,
                    "actual_cost": actual_cost,
                    "generation_id": data.get("id", "unknown"),
                    "operation": "multimodal_vision",
                    "images": 1,
                },
                duration_ms=duration_ms,
                success=True,
                poster_id=poster_id,
                run_id=run_id,
                stage=stage,
            )

            if return_structured:
                return data

            return extracted_text

        except Exception as e:
            duration_ms = (time.time() - start_time) * 1000
            cost_tracker = get_global_cost_tracker()
            cost_tracker.track_api_call(
                provider=APIProvider.OPENROUTER,
                cost=0.0,
                metadata={
                    "model": self.openrouter_client.model,
                    "operation": "multimodal_vision",
                    "images": 1,
                },
                duration_ms=duration_ms,
                success=False,
                error_message=str(e),
                poster_id=poster_id,
                run_id=run_id,
                stage=stage,
            )
            error_msg = f"Failed to extract text with multimodal model: {e}"
            logger.exception(error_msg)
            raise OpenRouterAPIError(error_msg) from e

    def _build_multimodal_payload(
        self, base64_image: str, prompt: str, max_tokens: Optional[int], temperature: float
    ) -> dict[str, Any]:
        """
        Build multimodal API payload with image and text.

        @param base64_image: Base64 encoded image
        @param prompt: Text prompt
        @param max_tokens: Maximum tokens (None = no limit)
        @param temperature: Sampling temperature
        @return: API payload dictionary
        """
        payload: dict[str, Any] = {
            "model": self.openrouter_client.model,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:image/jpeg;base64,{base64_image}"},
                        },
                    ],
                }
            ],
            "temperature": temperature,
            "stream": False,
        }
        if max_tokens is not None:
            payload["max_tokens"] = max_tokens
        return payload


# Convenience function for simple usage
def extract_text_from_image(
    image_source: str, custom_prompt: Optional[str] = None, model: Optional[str] = None
) -> str:
    """
    Convenience function for simple image OCR.

    @param image_source: Image URL or file path
    @type image_source: str
    @param custom_prompt: Custom OCR prompt
    @type custom_prompt: Optional[str]
    @param model: Model override
    @type model: Optional[str]
    @return: Extracted text content
    @rtype: str
    @raises: ImageIngestionError if processing fails
    """
    ingestor = ImageIngestor(model=model)
    return ingestor.ingest_and_extract(image_source, custom_prompt)


def main():
    """Main CLI function for image ingestion tool."""
    import sys

    # Setup Rich logging for CLI
    setup_rich_logging()

    if len(sys.argv) < MIN_ARGS_WITH_OPTION:
        print_panel(
            "[cyan]Usage:[/cyan] python -m de_onderbuik.ingest_image <image_url_or_path> [custom_prompt]\n\n"
            "[yellow]Examples:[/yellow]\n"
            "  python -m de_onderbuik.ingest_image poster.jpg\n"
            "  python -m de_onderbuik.ingest_image https://example.com/image.png\n"
            "  python -m de_onderbuik.ingest_image poster.jpg 'Extract event details only'",
            title="🖼️ Image OCR Tool",
            style="blue",
        )
        sys.exit(1)

    image_source = sys.argv[1]
    custom_prompt = sys.argv[MIN_ARGS_WITH_OPTION] if len(sys.argv) > MIN_ARGS_WITH_OPTION else None

    try:
        # Display welcome header
        print_panel(
            "🤖 [bold]Image OCR Text Extraction Tool[/bold]", style="bold magenta", fit=True
        )

        # Process the image with progress display
        ingestor = ImageIngestor()
        ingestor.ingest_and_extract(image_source, custom_prompt, display_progress=True)

    except KeyboardInterrupt:
        print_warning("Operation cancelled by user")
        sys.exit(1)
    except Exception as e:
        print_error(f"Fatal Error: {str(e)}")
        sys.exit(1)


# CLI interface for direct usage
if __name__ == "__main__":
    main()
