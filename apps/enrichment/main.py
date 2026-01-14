"""
Enrichment Worker - Main Service

Purpose:
    Entry point for the standalone enrichment worker process.
    Configures environment and logging, then exposes EnrichmentWorker.
"""

import logging
import sys

from dotenv import load_dotenv

from apps.enrichment.worker import EnrichmentWorker

# Load environment variables
load_dotenv()

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)

__all__ = ["EnrichmentWorker"]
