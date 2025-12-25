"""
Extractors Package

Components:
    - qr_decoder: QR code detection via model service HTTP call

Note: All heavy ML processing (embeddings, QR detection) moved to model_service
"""

from .qr_decoder import decode_qr_code

__all__ = ["decode_qr_code"]
