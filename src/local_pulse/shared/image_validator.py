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
    from local_pulse.shared.image_validator import validate_image_upload, ImageValidationError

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

from fastapi import UploadFile
from PIL import Image

from local_pulse.shared.file_validator import (
    read_upload_content,
    sanitize_upload_filename,
    validate_file_extension,
    validate_file_size,
)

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


def sanitize_filename(filename: str | None) -> str:
    """
    Sanitize filename to prevent path traversal attacks.

    Strips path components and returns only the base filename.

    @param filename: Original filename from upload
    @return: Sanitized filename
    @raises ImageValidationError: If filename is missing or empty
    """
    return sanitize_upload_filename(
        filename,
        missing_filename_message=(
            "Missing filename in upload. Please ensure the file has a valid filename."
        ),
        error_type=ImageValidationError,
    )


def validate_extension(filename: str) -> str:
    """
    Validate file extension against allowlist.

    @param filename: Sanitized filename
    @return: Validated extension (lowercase, with dot)
    @raises ImageValidationError: If extension not in allowlist
    """
    return validate_file_extension(
        filename,
        allowed_extensions=ALLOWED_IMAGE_EXTENSIONS,
        missing_extension_message=(
            f"File must have an extension. Allowed: {', '.join(sorted(ALLOWED_IMAGE_EXTENSIONS))}"
        ),
        invalid_extension_message=(
            lambda ext, allowed: (
                f"File type '{ext}' not allowed. Allowed types: {', '.join(sorted(allowed))}"
            )
        ),
        error_type=ImageValidationError,
    )


def verify_image_content(content: bytes) -> None:
    """
    Verify that bytes contain a valid image using Pillow.

    Opens the image and calls verify() to detect truncated or corrupt files.
    This prevents uploading non-image files with image extensions.

    @param content: File content as bytes
    @raises ImageValidationError: If content is not a valid image
    """
    validate_file_size(
        content,
        min_size_bytes=MIN_IMAGE_SIZE,
        max_size_bytes=MAX_IMAGE_SIZE,
        too_small_message=(
            lambda size_bytes,
            min_size: f"File too small ({size_bytes} bytes). Minimum: {min_size} bytes."
        ),
        too_large_message=(
            lambda size_bytes, max_size: (
                f"File too large ({size_bytes / 1024 / 1024:.1f}MB). "
                f"Maximum: {max_size / 1024 / 1024:.0f}MB."
            )
        ),
        error_type=ImageValidationError,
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
    content = await read_upload_content(
        file,
        read_error_prefix="Failed to read uploaded file",
        error_type=ImageValidationError,
    )

    # Step 4: Verify content is actually an image
    verify_image_content(content)

    logger.info(f"Image upload validated: {safe_name} ({len(content)} bytes, {ext})")

    return ext, content
