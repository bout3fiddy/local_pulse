"""
QR Code Decoder - Model Service Client (Stage 1)

Purpose:
    QR code decoding via model service HTTP call.
    QReader (heavy ML) moved to model service for lightweight ingestion.

Design:
    - Calls model service /decode-qr endpoint
    - Returns decoded URL or None
    - No local ML dependencies
"""

import logging
import os
from typing import Optional

import httpx

logger = logging.getLogger(__name__)


def _get_identity_token(audience: str) -> Optional[str]:
    """
    Get Google Cloud identity token for service-to-service authentication.

    @param audience: Target service URL (the model service URL)
    @return: Identity token or None if not in Cloud Run
    """
    try:
        import google.auth.transport.requests
        from google.auth import default
        from google.oauth2 import id_token

        # Get credentials and create token
        credentials, _ = default()
        request = google.auth.transport.requests.Request()

        # Fetch ID token for the target audience
        token = id_token.fetch_id_token(request, audience)
        return token
    except Exception as e:
        logger.debug(f"Could not get identity token (expected in local dev): {e}")
        return None


async def decode_qr_code(
    image_path: str,
    model_service_url: Optional[str] = None,
) -> Optional[str]:
    """
    Decode QR code by calling model service.

    @param image_path: Path to image file
    @type image_path: str
    @param model_service_url: URL of model service (defaults to MODEL_SERVICE_URL env var)
    @type model_service_url: Optional[str]
    @return: Decoded URL or None
    @rtype: Optional[str]
    """
    url = model_service_url or os.getenv("MODEL_SERVICE_URL")

    if not url:
        logger.warning("MODEL_SERVICE_URL not configured - QR decode skipped")
        return None

    logger.info("🔍 Calling model service for QR decode...")

    try:
        # Get identity token for authenticated Cloud Run service
        headers = {}
        token = _get_identity_token(url)
        if token:
            headers["Authorization"] = f"Bearer {token}"

        async with httpx.AsyncClient(timeout=30.0) as client:
            with open(image_path, "rb") as f:
                files = {"file": ("poster.jpg", f, "image/jpeg")}
                response = await client.post(f"{url}/decode-qr", files=files, headers=headers)

            response.raise_for_status()
            data = response.json()

            if data.get("url"):
                logger.info(f"✅ QR decoded: {data['url']}")
                return data["url"]

            logger.info("ℹ️  No QR code detected")
            return None

    except httpx.RequestError as e:
        # SAFE TO CONTINUE: QR detection failures are non-fatal
        logger.warning(f"Model service request failed: {e}")
        return None
    except httpx.HTTPStatusError as e:
        # SAFE TO CONTINUE: QR detection failures are non-fatal
        logger.warning(f"Model service returned error: {e.response.status_code}")
        return None
    except Exception as e:
        # SAFE TO CONTINUE: QR detection failures are non-fatal
        logger.warning(f"QR decode failed: {e}")
        return None
