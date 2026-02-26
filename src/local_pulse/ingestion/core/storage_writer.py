"""Storage writer for ingestion pipeline."""

from __future__ import annotations

import asyncio
import logging
import tempfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageOps

from local_pulse.ingestion.core.storage_protocols import StorageBackendProtocol

ACCEPTED_POSTERS_PREFIX = "accepted"
CONTENT_HASH_LENGTH = 12
DERIVATIVE_DIRNAME = "derivatives"
DERIVATIVE_WIDTHS = (320, 480, 640)
DERIVATIVE_JPEG_QUALITY = 60

logger = logging.getLogger(__name__)


class DerivativeGenerationError(Exception):
    """Raised for expected derivative-generation failures."""


@dataclass(frozen=True)
class StorageWriter:
    """Handle storing poster images in the configured backend."""

    backend: StorageBackendProtocol

    async def store(self, image_path: str, content_hash: str) -> str:
        """Store the poster file and return its public URL/path."""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        file_extension = Path(image_path).suffix
        hash_suffix = content_hash[:CONTENT_HASH_LENGTH]
        filename = f"{timestamp}_{hash_suffix}{file_extension}"
        destination_key = f"{ACCEPTED_POSTERS_PREFIX}/{filename}"

        stored_path = await asyncio.to_thread(
            self.backend.store_file,
            str(image_path),
            destination_key,
        )
        await self._store_derivatives(image_path, destination_key)
        return stored_path

    async def _store_derivatives(self, image_path: str, destination_key: str) -> None:
        try:
            await asyncio.to_thread(
                _store_derivatives_sync,
                image_path,
                destination_key,
                self.backend,
            )
        except DerivativeGenerationError as exc:
            logger.warning("Poster derivative generation failed: %s", exc)
        except Exception:
            logger.exception("Unexpected poster derivative failure for %s", image_path)
            raise


def _store_derivatives_sync(
    image_path: str,
    destination_key: str,
    backend: StorageBackendProtocol,
) -> None:
    suffix = Path(image_path).suffix or ".jpg"
    try:
        with Image.open(image_path) as image:
            normalized = ImageOps.exif_transpose(image)
            _render_and_store_derivatives(normalized, suffix, destination_key, backend)
    except (OSError, ValueError) as exc:
        raise DerivativeGenerationError(
            f"Failed to build poster derivatives for {image_path}"
        ) from exc


def _render_and_store_derivatives(
    image: Image.Image,
    suffix: str,
    destination_key: str,
    backend: StorageBackendProtocol,
) -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        for width in DERIVATIVE_WIDTHS:
            derivative_path = _write_derivative(image, width, suffix, tmpdir)
            if not derivative_path:
                continue
            dest_key = _build_derivative_key(destination_key, width)
            backend.store_file(derivative_path, dest_key)


def _write_derivative(
    image: Image.Image,
    width: int,
    suffix: str,
    tmpdir: str,
) -> str | None:
    if image.width <= 0 or image.height <= 0:
        return None
    scale = min(width / image.width, 1.0)
    target_width = max(int(image.width * scale), 1)
    target_height = max(int(image.height * scale), 1)
    resized = image.resize((target_width, target_height), Image.Resampling.LANCZOS)
    output_path = str(Path(tmpdir) / f"{width}{suffix}")
    _save_derivative_image(resized, output_path, suffix)
    return output_path


def _save_derivative_image(image: Image.Image, output_path: str, suffix: str) -> None:
    format_name = _infer_format(suffix)
    if format_name == "JPEG" and image.mode not in ("RGB", "L"):
        image = image.convert("RGB")
    save_kwargs: dict[str, object] = {"format": format_name}
    if format_name == "JPEG":
        save_kwargs["quality"] = DERIVATIVE_JPEG_QUALITY
        save_kwargs["optimize"] = True
        save_kwargs["progressive"] = True
    image.save(output_path, **save_kwargs)


def _infer_format(suffix: str) -> str:
    lowered = suffix.lower()
    if lowered in (".jpg", ".jpeg"):
        return "JPEG"
    if lowered == ".png":
        return "PNG"
    if lowered == ".webp":
        return "WEBP"
    return "JPEG"


def _build_derivative_key(destination_key: str, width: int) -> str:
    path = Path(destination_key)
    return str(path.parent / DERIVATIVE_DIRNAME / str(width) / path.name)
