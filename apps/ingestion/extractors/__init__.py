"""
Extractors Package

Components:
    - moondream_detector: Poster detection and cropping with Moondream API
    - moondream_classifier: Event poster classification
    - sscd_extractor: SSCD embeddings for duplicate detection
    - qr_decoder: QR code detection using QReader + LLM fallback
"""

from .qr_decoder import decode_qr_code

__all__ = ['decode_qr_code']

