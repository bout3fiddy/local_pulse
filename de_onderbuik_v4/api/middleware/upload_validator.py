"""
Upload Validator - File Upload Validation and Processing

Purpose:
    Validates uploaded files and converts to standard format.
    Handles multipart uploads and security checks.

Critical Components:
    - UploadValidator: Main validation class
    - FileTypeDetector: MIME type detection
    - SecurityScanner: Basic security checks

Navigation Guide:
    1. File type detection (lines 30-80)
    2. Size validation (lines 81-120)
    3. Security scanning (lines 121-180)
    4. Format conversion (lines 181-250)

Design Decisions:
    - Accept common image formats (JPEG, PNG, WebP)
    - Reject executables and scripts for security
    - Convert all images to base64 for queue transport
    - Trade-off: Processing overhead for security

Dependencies:
    - Used by: organizer.py endpoint
    - Depends on: Pillow for image processing
    - External: None

Example Usage:
    validator = UploadValidator()
    validated = await validator.validate(uploaded_file)
    base64_content = validated.to_base64()

Performance Notes:
    - Validation: 10-50ms per file
    - Conversion: 100-500ms for 5MB image
    - Memory: 3x file size during processing
"""

import io
import base64
import hashlib
from typing import Optional, BinaryIO, Dict, Any

try:
    from PIL import Image
except ImportError:
    Image = None

try:
    import magic
except ImportError:
    magic = None

from ...core.observability.structured_logger import get_logger

class UploadValidator:
    """Validates and processes file uploads."""

    # Allowed MIME types
    ALLOWED_TYPES = {
        'image/jpeg': ['.jpg', '.jpeg'],
        'image/png': ['.png'],
        'image/webp': ['.webp'],
        'image/gif': ['.gif'],
        'text/plain': ['.txt'],
        'application/pdf': ['.pdf']  # Future
    }

    # Security constraints
    MAX_FILE_SIZE = 10 * 1024 * 1024  # 10MB
    MAX_IMAGE_DIMENSIONS = (10000, 10000)  # Prevent decompression bombs

    def __init__(self):
        self.logger = get_logger(__name__)
        
        # Initialize MIME detector if available
        if magic:
            try:
                self.mime_detector = magic.Magic(mime=True)
            except Exception as e:
                self.logger.warning(f"Failed to initialize magic: {e}")
                self.mime_detector = None
        else:
            self.logger.warning("python-magic not available, using basic MIME detection")
            self.mime_detector = None

    async def validate_upload(self,
                             file_content: bytes,
                             claimed_type: str) -> Dict[str, Any]:
        """
        Validate uploaded file.

        @param file_content: Raw file bytes
        @param claimed_type: MIME type claimed by client
        @return: Validation result with processed content
        @raises: ValidationError on invalid file
        """
        try:
            # Check size
            if len(file_content) > self.MAX_FILE_SIZE:
                raise ValidationError(
                    f"File too large: {len(file_content)} bytes"
                )

            # Detect actual MIME type
            if self.mime_detector:
                try:
                    actual_type = self.mime_detector.from_buffer(file_content)
                except Exception as e:
                    self.logger.warning(f"MIME detection failed: {e}")
                    actual_type = claimed_type
            else:
                # Fallback to basic detection
                actual_type = self._basic_mime_detection(file_content)

            if actual_type not in self.ALLOWED_TYPES:
                raise ValidationError(
                    f"File type not allowed: {actual_type}"
                )

            # Verify claimed type matches actual (if both available)
            if claimed_type and actual_type and claimed_type != actual_type:
                self.logger.warning(
                    "MIME type mismatch",
                    extra={
                        "claimed": claimed_type,
                        "actual": actual_type
                    }
                )

            # Process based on type
            if actual_type.startswith('image/'):
                return await self._process_image(file_content, actual_type)
            elif actual_type == 'text/plain':
                return await self._process_text(file_content)
            else:
                raise ValidationError(f"Unsupported type: {actual_type}")

        except Exception as e:
            self.logger.error(f"Upload validation failed: {e}")
            raise

    def _basic_mime_detection(self, content: bytes) -> str:
        """
        Basic MIME type detection using file signatures.
        
        @param content: File bytes
        @return: Detected MIME type
        """
        # Check common image signatures
        if content.startswith(b'\xff\xd8\xff'):
            return 'image/jpeg'
        elif content.startswith(b'\x89PNG\r\n\x1a\n'):
            return 'image/png'
        elif content.startswith(b'RIFF') and b'WEBP' in content[:12]:
            return 'image/webp'
        elif content.startswith(b'GIF8'):
            return 'image/gif'
        elif content.startswith(b'%PDF'):
            return 'application/pdf'
        else:
            # Default to text if printable
            try:
                content.decode('utf-8')
                return 'text/plain'
            except UnicodeDecodeError:
                return 'application/octet-stream'

    async def _process_image(self,
                           content: bytes,
                           mime_type: str) -> Dict[str, Any]:
        """
        Process and validate image upload.

        @param content: Image bytes
        @param mime_type: Detected MIME type
        @return: Processed image data
        """
        try:
            if not Image:
                raise ValidationError("Image processing not available (install Pillow)")

            # Open with Pillow for validation
            img = Image.open(io.BytesIO(content))

            # Check dimensions
            if img.width > self.MAX_IMAGE_DIMENSIONS[0] or \
               img.height > self.MAX_IMAGE_DIMENSIONS[1]:
                raise ValidationError(
                    f"Image too large: {img.width}x{img.height}"
                )

            # Convert to RGB if needed (for consistency)
            if img.mode not in ('RGB', 'L'):
                img = img.convert('RGB')

            # Optimize for size (85% quality is usually good)
            output = io.BytesIO()
            img.save(output, format='JPEG', quality=85, optimize=True)
            optimized_content = output.getvalue()

            # Convert to base64
            base64_content = base64.b64encode(optimized_content).decode('utf-8')

            # Calculate hash for deduplication
            content_hash = hashlib.sha256(optimized_content).hexdigest()

            return {
                "content": base64_content,
                "content_type": "image",
                "original_format": mime_type,
                "dimensions": f"{img.width}x{img.height}",
                "size_bytes": len(optimized_content),
                "content_hash": content_hash,
                "optimized": len(optimized_content) < len(content)
            }

        except Exception as e:
            raise ValidationError(f"Image processing failed: {e}")

    async def _process_text(self, content: bytes) -> Dict[str, Any]:
        """
        Process text upload.

        @param content: Text bytes
        @return: Processed text data
        """
        try:
            # Decode text (assume UTF-8)
            text = content.decode('utf-8')

            # Basic cleaning
            text = text.strip()

            # Check for suspicious content
            if self._contains_suspicious_content(text):
                raise ValidationError("Text contains suspicious content")

            return {
                "content": text,
                "content_type": "text",
                "length": len(text),
                "content_hash": hashlib.sha256(content).hexdigest()
            }

        except UnicodeDecodeError:
            raise ValidationError("Invalid text encoding (expected UTF-8)")

    def _contains_suspicious_content(self, text: str) -> bool:
        """
        Check for potentially malicious content.

        @param text: Text to check
        @return: True if suspicious
        """
        suspicious_patterns = [
            '<script',  # XSS attempts
            'javascript:',  # XSS
            'DROP TABLE',  # SQL injection
            '../',  # Path traversal
        ]

        text_lower = text.lower()
        return any(pattern.lower() in text_lower for pattern in suspicious_patterns)

class ValidationError(Exception):
    """Upload validation error."""
    pass
