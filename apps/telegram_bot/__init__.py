"""
Telegram Bot Service

Purpose:
    Lightweight webhook service that receives images from Telegram bot,
    forwards them to the ingestion API, and sends confirmation messages.
    
    Isolates spam traffic from core ingestion API.
"""

__version__ = "1.0.0"

