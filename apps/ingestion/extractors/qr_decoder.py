"""
QR Code Decoder - QReader Only (Stage 1)

Purpose:
    QR code decoding using QReader only (fast, free, accurate).
    No LLM fallback - Stage 1 keeps processing fast and simple.
    
Design:
    - QReader only (YOLOv8 + pyzbar)
    - Returns decoded URL or None
    - No LLM fallback (moved to pre-enrichment if needed)
"""

import logging
import os
from typing import Optional

logger = logging.getLogger(__name__)

# Set library path for pyzbar to find libzbar
os.environ['DYLD_FALLBACK_LIBRARY_PATH'] = '/opt/homebrew/lib'


def decode_qr_with_qreader(image_path: str) -> Optional[str]:
    """
    Decode QR code using QReader (YOLOv8 + pyzbar).
    
    @param image_path: Path to image file
    @type image_path: str
    @return: Decoded URL or None
    @rtype: Optional[str]
    """
    try:
        # Import inside try block to catch ImportError (e.g., missing libGL.so.1 in Docker)
        from qreader import QReader
        import cv2
        
        # Load image
        image = cv2.imread(image_path)
        if image is None:
            logger.warning(f"Could not load image: {image_path}")
            return None
        
        # Decode QR code
        qreader = QReader()
        result = qreader.detect_and_decode(image=image)
        
        if result and result[0]:
            url = result[0]
            logger.info(f"✅ QReader decoded QR: {url}")
            return url
        
        logger.debug("QReader found no QR codes")
        return None
        
    except ImportError as e:
        # SAFE TO CONTINUE: QR detection libraries may not be available (e.g., missing libGL.so.1 in headless Docker).
        # This is non-fatal - posters can be ingested without QR codes.
        logger.warning(f"QReader/cv2 import failed (missing system libraries): {e}")
        logger.info("   QR detection skipped - poster will be ingested without QR URL")
        return None
    except Exception as e:
        # SAFE TO CONTINUE: QR detection failures are non-fatal - posters can be ingested without QR codes.
        # QReader may fail due to image quality, format issues, or missing QR codes, which is acceptable.
        logger.warning(f"QReader failed: {e}")
        return None


async def decode_qr_code(
    image_path: str,
    _api_key: Optional[str] = None  # Unused, kept for API compatibility
) -> Optional[str]:
    """
    Decode QR code using QReader only (Stage 1 - no LLM fallback).
    
    Stage 1 keeps processing fast by using only QReader.
    If QR decode fails here, it can be retried in pre-enrichment stage.
    
    @param image_path: Path to image file
    @type image_path: str
    @param _api_key: DEPRECATED - kept for API compatibility, not used
    @type _api_key: Optional[str]
    @return: Decoded URL or None
    @rtype: Optional[str]
    """
    # QReader only - no LLM fallback in Stage 1
    logger.info("🔍 Attempting QR decode with QReader...")
    url = decode_qr_with_qreader(image_path)
    
    if url:
        return url
    
    logger.info("ℹ️  No QR code detected with QReader")
    return None

