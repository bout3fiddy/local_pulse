"""
Telegram Bot Runner for Poster Ingestion

Purpose:
    Standalone script to run the Telegram bot for poster ingestion.
    Can be run independently or alongside the FastAPI server.

Usage:
    python -m apps.ingestion.run_telegram_bot

Environment Variables:
    - TELEGRAM_BOT_TOKEN: Bot token from @BotFather (required)
    - MOONDREAM_API_KEY: Moondream API key (required)
    - DATABASE_URL: PostgreSQL connection string (required)
"""

import asyncio
import logging
import os
import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from apps.ingestion.api.telegram_bot import run_telegram_bot
from apps.ingestion.core.database import create_db_pool
from apps.ingestion.core.pipeline import PosterIngestionPipeline

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


async def main():
    """
    Main entry point for Telegram bot.
    
    Sets up database connection and ingestion pipeline,
    then starts the Telegram bot.
    """
    logger.info("🚀 Starting LocalPulse Telegram Bot")
    
    # Check required environment variables
    required_vars = ['TELEGRAM_BOT_TOKEN', 'MOONDREAM_API_KEY', 'DATABASE_URL']
    missing = [var for var in required_vars if not os.getenv(var)]
    if missing:
        logger.error(f"❌ Missing required environment variables: {', '.join(missing)}")
        logger.error("Please set the following:")
        logger.error("  export TELEGRAM_BOT_TOKEN='your_bot_token'")
        logger.error("  export MOONDREAM_API_KEY='your_api_key'")
        logger.error("  export DATABASE_URL='postgresql://...'")
        sys.exit(1)
    
    # Create database pool
    logger.info("📊 Connecting to database...")
    db_pool = await create_db_pool(
        os.getenv('DATABASE_URL'),
        min_size=2,
        max_size=10
    )
    logger.info("✅ Database connected")
    
    # Create ingestion pipeline
    logger.info("🔧 Initializing ingestion pipeline...")
    pipeline = PosterIngestionPipeline(
        db_pool=db_pool,
        storage_dir="storage/posters",
        similarity_threshold=0.80,
        moondream_api_key=os.getenv('MOONDREAM_API_KEY')
    )
    logger.info("✅ Pipeline initialized")
    
    try:
        # Run Telegram bot
        await run_telegram_bot(
            pipeline=pipeline,
            bot_token=os.getenv('TELEGRAM_BOT_TOKEN')
        )
    finally:
        # Clean up database pool
        await db_pool.close()
        logger.info("✅ Database connection closed")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("👋 Telegram bot stopped by user")
    except Exception as e:
        logger.error(f"❌ Fatal error: {e}", exc_info=True)
        sys.exit(1)

