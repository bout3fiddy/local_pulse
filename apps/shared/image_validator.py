"""
Image Validator - Secure Image Upload Validation Module

Purpose:
    Provides secure validation for image file uploads to prevent:
    - Arbitrary file type uploads (CWE-434)
    - Path traversal via filename injection
    - Content-type spoofing attacks

Security Features:
    - Filename sanitization with os.path.basename()
    - Strict extension allowlist (.jpg, .jpeg, .png, .gif, .webp)
    - Content verification using Pillow (validates actual image data)
    - File size limits

Usage:
    from apps.shared.image_validator import validate_image_upload, ImageValidationError

    @router.post("/upload")
    async def upload_image(file: UploadFile = File(...)):
        try:
            suffix, content = await validate_image_upload(file)
        except ImageValidationError as e:
            raise HTTPException(status_code=400, detail=str(e))

        # suffix is validated extension like ".jpg"
        # content is the file bytes, verified to be a valid image
"""

import io
import logging
import os
from pathlib import Path
from typing import Optional

from fastapi import UploadFile
from PIL import Image

logger = logging.getLogger(__name__)

# Allowed image extensions (lowercase, with leading dot)
ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".webp"}

# Maximum file size (20MB - matches OpenRouter limit)
MAX_IMAGE_SIZE = 20 * 1024 * 1024

# Minimum file size (empty or tiny files are suspicious)
MIN_IMAGE_SIZE = 100


class ImageValidationError(Exception):
    """
    Raised when image validation fails.

    Contains a user-friendly error message suitable for HTTP 400 responses.
    """

    pass


def sanitize_filename(filename: Optional[str]) -> str:
    """
    Sanitize filename to prevent path traversal attacks.

    Strips path components and returns only the base filename.

    @param filename: Original filename from upload
    @return: Sanitized filename
    @raises ImageValidationError: If filename is missing or empty
    """
    if not filename:
        raise ImageValidationError(
            "Missing filename in upload. Please ensure the file has a valid filename."
        )

    # Use os.path.basename to strip any path components (prevents ../ attacks)
    safe_name = os.path.basename(filename)

    if not safe_name or safe_name in (".", ".."):
        raise ImageValidationError("Invalid filename")

    return safe_name


def validate_extension(filename: str) -> str:
    """
    Validate file extension against allowlist.

    @param filename: Sanitized filename
    @return: Validated extension (lowercase, with dot)
    @raises ImageValidationError: If extension not in allowlist
    """
    ext = Path(filename).suffix.lower()

    if not ext:
        raise ImageValidationError(
            f"File must have an extension. Allowed: {', '.join(sorted(ALLOWED_IMAGE_EXTENSIONS))}"
        )

    if ext not in ALLOWED_IMAGE_EXTENSIONS:
        raise ImageValidationError(
            f"File type '{ext}' not allowed. "
            f"Allowed types: {', '.join(sorted(ALLOWED_IMAGE_EXTENSIONS))}"
        )

    return ext


def verify_image_content(content: bytes) -> None:
    """
    Verify that bytes contain a valid image using Pillow.

    Opens the image and calls verify() to detect truncated or corrupt files.
    This prevents uploading non-image files with image extensions.

    @param content: File content as bytes
    @raises ImageValidationError: If content is not a valid image
    """
    if len(content) < MIN_IMAGE_SIZE:
        raise ImageValidationError(
            f"File too small ({len(content)} bytes). Minimum: {MIN_IMAGE_SIZE} bytes."
        )

    if len(content) > MAX_IMAGE_SIZE:
        raise ImageValidationError(
            f"File too large ({len(content) / 1024 / 1024:.1f}MB). Maximum: {MAX_IMAGE_SIZE / 1024 / 1024:.0f}MB."
        )

    try:
        # Open image from bytes
        img = Image.open(io.BytesIO(content))

        # Verify the image data is valid (detects truncated/corrupt files)
        # Note: verify() must be called immediately after open()
        img.verify()

        logger.debug(f"Image verified: format={img.format}, size={img.size}, mode={img.mode}")

    except Image.UnidentifiedImageError as e:
        raise ImageValidationError(
            "File is not a valid image. Please upload a JPEG, PNG, GIF, or WebP image."
        ) from e
    except Image.DecompressionBombError as e:
        raise ImageValidationError(
            "Image dimensions are too large (possible decompression bomb attack)."
        ) from e
    except Exception as e:
        logger.warning(f"Image verification failed: {e}")
        raise ImageValidationError(
            "Failed to verify image content. Please ensure the file is a valid image."
        ) from e


async def validate_image_upload(file: UploadFile) -> tuple[str, bytes]:
    """
    Complete validation pipeline for image uploads.

    Performs:
    1. Filename sanitization (path traversal prevention)
    2. Extension validation (allowlist check)
    3. Content reading
    4. Image content verification (Pillow)

    @param file: FastAPI UploadFile object
    @return: Tuple of (validated_extension, file_content)
    @raises ImageValidationError: If any validation step fails

    Example:
        suffix, content = await validate_image_upload(file)
        # suffix is like ".jpg", content is the raw bytes
    """
    # Step 1: Sanitize filename
    safe_name = sanitize_filename(file.filename)
    logger.debug(f"Sanitized filename: {safe_name}")

    # Step 2: Validate extension
    ext = validate_extension(safe_name)
    logger.debug(f"Validated extension: {ext}")

    # Step 3: Read content
    try:
        content = await file.read()
    except Exception as e:
        raise ImageValidationError(f"Failed to read uploaded file: {e}") from e

    # Step 4: Verify content is actually an image
    verify_image_content(content)

    logger.info(f"Image upload validated: {safe_name} ({len(content)} bytes, {ext})")

    return ext, content


def validate_image_bytes(content: bytes, filename: Optional[str] = None) -> str:
    """
    Validate image content when you already have the bytes.

    Useful when content is already read and you need to validate it.

    @param content: Image content as bytes
    @param filename: Optional filename for extension validation
    @return: Detected/validated extension
    @raises ImageValidationError: If validation fails
    """
    # Verify content first
    verify_image_content(content)

    # If filename provided, validate its extension
    if filename:
        safe_name = sanitize_filename(filename)
        return validate_extension(safe_name)

    # Try to detect format from content
    try:
        img = Image.open(io.BytesIO(content))
        format_to_ext = {
            "JPEG": ".jpg",
            "PNG": ".png",
            "GIF": ".gif",
            "WEBP": ".webp",
        }
        img_format = img.format or "JPEG"
        ext = format_to_ext.get(img_format, ".jpg")
        return ext
    except Exception:
        # Default to .jpg if detection fails (content already verified above)
        return ".jpg"
