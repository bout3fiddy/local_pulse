"""Image ingestion and OCR extraction utilities."""

from __future__ import annotations

import logging
import os
from typing import Any

from dotenv import load_dotenv
from PIL import Image

from apps.integrations.openrouter.client import OpenRouterClient
from apps.shared.cli.rich_utils import (
    format_file_size,
    print_error,
    print_extraction_summary,
    print_key_value_pairs,
    print_panel,
    print_warning,
    progress_context,
)
from apps.shared.image_errors import ImageIngestionError
from apps.shared.image_extractor import ImageExtractor
from apps.shared.image_loader import ImageLoader
from apps.shared.image_transformer import (
    DEFAULT_MAX_IMAGE_SIZE_BYTES,
    DEFAULT_RESIZE_MAX_DIMENSION,
    ImageTransformer,
)
from apps.shared.settings import settings

# Load environment variables
load_dotenv()

logger = logging.getLogger(__name__)

DEFAULT_TIMEOUT_SECONDS = 30.0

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


class ImageIngestor:
    """Image ingestion and OCR processor using multimodal models."""

    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        timeout: float = DEFAULT_TIMEOUT_SECONDS,
        max_image_size: int = DEFAULT_MAX_IMAGE_SIZE_BYTES,
        resize_max_dimension: int = DEFAULT_RESIZE_MAX_DIMENSION,
        image_loader: ImageLoader | None = None,
        image_transformer: ImageTransformer | None = None,
        image_extractor: ImageExtractor | None = None,
    ) -> None:
        effective_model = model or settings.multimodal_model
        openrouter_client = OpenRouterClient(
            api_key=api_key,
            model=effective_model,
            timeout=timeout,
        )

        self.image_loader = image_loader or ImageLoader(timeout=timeout)
        self.image_transformer = image_transformer or ImageTransformer(
            max_image_size=max_image_size,
            resize_max_dimension=resize_max_dimension,
        )
        self.image_extractor = image_extractor or ImageExtractor(client=openrouter_client)
        self.openrouter_client = openrouter_client
        self.timeout = timeout

        logger.info("Image ingestor initialized with model: %s", self.openrouter_client.model)

    def ingest_and_extract(
        self,
        image_source: str,
        custom_prompt: str | None = None,
        max_tokens: int | None = None,
        temperature: float = 0.1,
        *,
        display_progress: bool = False,
        poster_id: str | None = None,
        run_id: str | None = None,
        stage: str | None = None,
    ) -> str:
        """Ingest an image and extract text using multimodal OCR."""
        if not image_source or not image_source.strip():
            message = "Image source must be a non-empty string"
            print_warning(message)
            raise ImageIngestionError(message)

        if display_progress:
            print_panel(f"🖼️  Processing Image: {image_source}", style="bold blue")

        try:
            image = self._load_image_with_progress(image_source, display_progress=display_progress)
            if display_progress:
                self._display_image_info(image, image_source)

            base64_image = self._encode_image_with_progress(
                image, display_progress=display_progress
            )
            prompt = custom_prompt or DEFAULT_OCR_PROMPT

            extracted_text = self._extract_text_with_progress(
                base64_image,
                prompt,
                max_tokens,
                temperature,
                display_progress=display_progress,
                poster_id=poster_id,
                run_id=run_id,
                stage=stage,
            )

            if display_progress:
                print_extraction_summary(extracted_text, image_source)

            return extracted_text

        except ImageIngestionError:
            raise
        except Exception as exc:
            error_msg = f"Failed to process image '{image_source[:50]}...': {exc}"
            print_error(str(exc))
            logger.exception(error_msg)
            raise ImageIngestionError(error_msg) from exc

    def _load_image_with_progress(
        self, image_source: str, *, display_progress: bool
    ) -> Image.Image:
        if not display_progress:
            return self._load_image(image_source)

        with progress_context("📥 Loading image...") as (progress, task):
            image = self._load_image(image_source)
            if progress and task:
                progress.update(task, description="✅ Image loaded successfully")
            return image

    def _encode_image_with_progress(self, image: Image.Image, *, display_progress: bool) -> str:
        if not display_progress:
            return self._encode_image(image)

        with progress_context("🔄 Processing image for API...") as (progress, task):
            encoded = self._encode_image(image)
            if progress and task:
                progress.update(task, description="✅ Image encoded successfully")
            return encoded

    def _extract_text_with_progress(
        self,
        base64_image: str,
        prompt: str,
        max_tokens: int | None,
        temperature: float,
        *,
        display_progress: bool,
        poster_id: str | None,
        run_id: str | None,
        stage: str | None,
    ) -> str:
        if not display_progress:
            return self._extract_text_with_multimodal(
                base64_image=base64_image,
                prompt=prompt,
                max_tokens=max_tokens,
                temperature=temperature,
                poster_id=poster_id,
                run_id=run_id,
                stage=stage,
            )

        with progress_context("🤖 Extracting text with AI model...") as (progress, task):
            extracted = self._extract_text_with_multimodal(
                base64_image=base64_image,
                prompt=prompt,
                max_tokens=max_tokens,
                temperature=temperature,
                poster_id=poster_id,
                run_id=run_id,
                stage=stage,
            )
            if progress and task:
                progress.update(task, description="✅ Text extraction complete")
            return extracted

    def _display_image_info(self, image: Image.Image, source: str) -> None:
        source_type = "URL" if self.image_loader.is_url(source) else "File"
        file_size = "N/A"
        if source_type == "File" and os.path.exists(source):
            file_size = format_file_size(os.path.getsize(source))

        image_info: dict[str, Any] = {
            "Source Type": source_type,
            "Format": image.format or "Unknown",
            "Mode": image.mode,
            "Size": f"{image.size[0]} × {image.size[1]} pixels",
            "File Size": file_size,
        }

        print_key_value_pairs(image_info, "📊 Image Information")

    def _load_image(self, image_source: str) -> Image.Image:
        return self.image_loader.load(image_source)

    def _encode_image(self, image: Image.Image) -> str:
        return self.image_transformer.encode_base64(image)

    def _extract_text_with_multimodal(
        self,
        *,
        base64_image: str,
        prompt: str,
        max_tokens: int | None,
        temperature: float,
        poster_id: str | None = None,
        run_id: str | None = None,
        stage: str | None = None,
    ) -> str:
        return self.image_extractor.extract_text(
            base64_image=base64_image,
            prompt=prompt,
            max_tokens=max_tokens,
            temperature=temperature,
            poster_id=poster_id,
            run_id=run_id,
            stage=stage,
        )
