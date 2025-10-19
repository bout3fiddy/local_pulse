"""
Vision Worker Service - Stage 2 of Three-Stage Pipeline

Purpose:
    Lightweight worker that runs vision/OCR analysis on posters.
    Stores structured JSON results for subsequent enrichment.

Structure:
    - main.py: FastAPI service
    - config.py: Configuration management
    - vision_processor.py: Vision analysis logic
"""

__version__ = "1.0.0"

