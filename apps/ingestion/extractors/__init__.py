"""
Extractors Package

Components:
    - sscd_extractor: SSCD embeddings for duplicate detection
    - qr_decoder: QR code detection using QReader (Stage 1 - no LLM fallback)
"""

from .qr_decoder import decode_qr_code

__all__ = ['decode_qr_code']

