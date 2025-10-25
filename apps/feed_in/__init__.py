"""
Feed In Service - External Input Gateway

Purpose:
    Lightweight webhook service that receives images from external sources,
    forwards them to the ingestion API, and sends confirmations.
    
    Current implementation: Telegram Bot
    Isolates spam traffic from core ingestion API.

Structure:
    - main.py: FastAPI service entry point
    - webhook.py: Telegram webhook handler
    - config.py: Configuration management
"""

__version__ = "1.0.0"

