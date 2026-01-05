"""
QR Code Decoder - Model Service Client (Stage 1)

QR code decoding via model service HTTP call.
QReader (heavy ML) moved to model service for lightweight ingestion.
"""

import logging

import aiofiles
import httpx

from apps.shared.http_client import async_http_client, upload_file_with_auth
from apps.shared.settings import settings

logger = logging.getLogger(__name__)

# Configurable timeout for QR decode requests (default: 30 seconds)
QR_DECODE_UPLOAD_FILENAME = "poster.jpg"
QR_DECODE_CONTENT_TYPE = "image/jpeg"


async def decode_qr_code(
    image_path: str,
    model_service_url: str | None = None,
    *,
    image_bytes: bytes | None = None,
) -> str | None:
    """
    Decode QR code by calling model service.

    @param image_path: Path to image file
    @type image_path: str
    @param model_service_url: URL of model service (defaults to MODEL_SERVICE_URL env var)
    @type model_service_url: Optional[str]
    @return: Decoded URL or None
    @rtype: Optional[str]
    """
    base_url = model_service_url or settings.model_service_url

    if not base_url:
        logger.warning("MODEL_SERVICE_URL not configured - QR decode skipped")
        return None

    decode_url = f"{base_url}/decode-qr"
    logger.info("Calling model service for QR decode...")

    try:
        async with async_http_client(timeout=settings.qr_decode_timeout_seconds) as client:
            if image_bytes is None:
                async with aiofiles.open(image_path, "rb") as f:
                    content = await f.read()
            else:
                content = image_bytes
            response = await upload_file_with_auth(
                client,
                decode_url,
                content,
                filename=QR_DECODE_UPLOAD_FILENAME,
                content_type=QR_DECODE_CONTENT_TYPE,
                target_url=base_url,
            )

            response.raise_for_status()
            data = response.json()

            if data.get("url"):
                logger.info(f"QR decoded: {data['url']}")
                return data["url"]

            logger.info("No QR code detected")
            return None

    except httpx.RequestError as e:
        # QR detection is optional - network failures are recoverable
        logger.warning(
            "QR decode skipped: model service request failed",
            extra={"error_type": type(e).__name__, "error": str(e), "image_path": image_path},
        )
        return None
    except httpx.HTTPStatusError as e:
        # QR detection is optional - HTTP errors are recoverable
        logger.warning(
            "QR decode skipped: model service returned error",
            extra={"status_code": e.response.status_code, "image_path": image_path},
        )
        return None
    except Exception as e:
        # Unexpected errors should be logged at ERROR level for observability
        logger.error(
            "QR decode failed with unexpected error",
            extra={"error_type": type(e).__name__, "error": str(e), "image_path": image_path},
            exc_info=True,
        )
        return None
