"""
Telegram Bot Integration for Poster Ingestion

Purpose:
    Provides a Telegram bot interface for users to submit poster images.
    Images are processed through the existing PosterIngestionPipeline.
    
Key Features:
    - Accepts photo messages from Telegram users
    - Downloads images to temp storage
    - Processes through ingestion pipeline
    - Sends user-friendly feedback on acceptance/rejection
    - No verification required (unlike WhatsApp Business)

Critical Components:
    - TelegramBotService: Main bot handler
    - handle_photo(): Process incoming photo messages
    - send_feedback(): Provide rich user feedback
    
Navigation:
    - Start bot: TelegramBotService.start()
    - Photo handler: handle_photo()
    - Integration point: PosterIngestionPipeline.ingest()
    
Design Decisions:
    - Uses python-telegram-bot library (async-first)
    - Downloads photos to temp directory (auto-cleanup)
    - Provides detailed feedback (accepted/rejected with reasons)
    - Easy to swap to WhatsApp later (same message handling pattern)
    - Runs alongside FastAPI server
"""

import asyncio
import logging
import os
import tempfile
from pathlib import Path
from typing import Optional

from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from apps.ingestion.core.pipeline import PosterIngestionPipeline, IngestionResult

logger = logging.getLogger(__name__)


class TelegramBotService:
    """
    Telegram bot service for poster ingestion.
    
    Handles incoming photo messages and processes them through
    the PosterIngestionPipeline.
    
    @ivar pipeline: PosterIngestionPipeline instance
    @ivar bot_token: Telegram bot token from BotFather
    @ivar temp_dir: Temporary directory for downloaded images
    """
    
    def __init__(
        self,
        pipeline: PosterIngestionPipeline,
        bot_token: str,
        temp_dir: str = "/tmp/telegram_posters"
    ):
        """
        Initialize Telegram bot service.
        
        @param pipeline: Configured PosterIngestionPipeline
        @param bot_token: Telegram bot token (from @BotFather)
        @param temp_dir: Directory for temporary image downloads
        """
        self.pipeline = pipeline
        self.bot_token = bot_token
        self.temp_dir = Path(temp_dir)
        self.temp_dir.mkdir(parents=True, exist_ok=True)
        
        # Build bot application
        self.application = (
            Application.builder()
            .token(bot_token)
            .build()
        )
        
        # Register handlers
        self.application.add_handler(CommandHandler("start", self.start_command))
        self.application.add_handler(CommandHandler("help", self.help_command))
        self.application.add_handler(CommandHandler("stats", self.stats_command))
        self.application.add_handler(
            MessageHandler(filters.PHOTO, self.handle_photo)
        )
        
        logger.info("🤖 Telegram bot service initialized")
    
    async def start_command(
        self,
        update: Update,
        context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        """
        Handle /start command.
        
        @param update: Telegram update object
        @param context: Telegram context
        """
        await update.message.reply_text(
            "👋 Welcome to LocalPulse Poster Ingestion Bot!\n\n"
            "📸 Simply send me a photo of an event poster and I'll:\n"
            "  1. Detect and crop the poster\n"
            "  2. Check if it's an event poster\n"
            "  3. Check for duplicates\n"
            "  4. Store it for enrichment\n\n"
            "Commands:\n"
            "  /help - Show this message\n"
            "  /stats - View ingestion statistics"
        )
    
    async def help_command(
        self,
        update: Update,
        context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        """
        Handle /help command.
        
        @param update: Telegram update object
        @param context: Telegram context
        """
        await update.message.reply_text(
            "📖 How to use:\n\n"
            "1. Take a photo of an event poster\n"
            "2. Send it to this bot\n"
            "3. Wait for processing (~8 seconds)\n"
            "4. Get feedback on acceptance/rejection\n\n"
            "✅ Accepted posters are stored for enrichment\n"
            "❌ Rejected reasons:\n"
            "  • No poster detected in image\n"
            "  • Not an event poster (ads/menus)\n"
            "  • Duplicate submission"
        )
    
    async def stats_command(
        self,
        update: Update,
        context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        """
        Handle /stats command - show ingestion statistics.
        
        @param update: Telegram update object
        @param context: Telegram context
        """
        stats = self.pipeline.stats
        
        total = stats['total_ingested']
        accepted = stats['accepted']
        rejected = stats['rejected']
        
        acceptance_rate = (accepted / total * 100) if total > 0 else 0
        avg_time = (stats['total_processing_time'] / total) if total > 0 else 0
        
        stats_text = (
            f"📊 Ingestion Statistics\n\n"
            f"Total Processed: {total}\n"
            f"✅ Accepted: {accepted}\n"
            f"❌ Rejected: {rejected}\n"
            f"📈 Acceptance Rate: {acceptance_rate:.1f}%\n"
            f"⏱️  Avg Processing Time: {avg_time:.2f}s"
        )
        
        await update.message.reply_text(stats_text)
    
    async def handle_photo(
        self,
        update: Update,
        context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        """
        Handle incoming photo messages.
        
        Downloads photo, processes through ingestion pipeline,
        and sends user feedback.
        
        @param update: Telegram update object containing photo
        @param context: Telegram context
        """
        logger.info(f"📸 Received photo from user {update.effective_user.id}")
        
        # Send processing message
        processing_msg = await update.message.reply_text(
            "⏳ Processing your poster...\n"
            "This usually takes ~8 seconds."
        )
        
        try:
            # Download photo to temp file
            photo = update.message.photo[-1]  # Get highest quality
            photo_file = await photo.get_file()
            
            # Create temp file with unique name
            temp_filename = f"telegram_{update.message.message_id}_{photo.file_id[:8]}.jpg"
            temp_path = self.temp_dir / temp_filename
            
            logger.info(f"⬇️  Downloading photo: {temp_filename}")
            await photo_file.download_to_drive(str(temp_path))
            
            # Process through ingestion pipeline
            logger.info(f"🔄 Processing through ingestion pipeline: {temp_path}")
            result: IngestionResult = await self.pipeline.ingest(str(temp_path))
            
            # Send feedback to user
            await self.send_feedback(update, result)
            
            # Clean up temp file
            temp_path.unlink(missing_ok=True)
            logger.info(f"🗑️  Cleaned up temp file: {temp_filename}")
            
        except Exception as e:
            logger.error(f"❌ Error processing photo: {e}", exc_info=True)
            await update.message.reply_text(
                f"❌ Error processing your poster:\n{str(e)}\n\n"
                "Please try again or contact support."
            )
        
        finally:
            # Delete processing message
            await processing_msg.delete()
    
    async def send_feedback(
        self,
        update: Update,
        result: IngestionResult
    ) -> None:
        """
        Send rich feedback to user based on ingestion result.
        
        @param update: Telegram update object
        @param result: IngestionResult from pipeline
        """
        if result.accepted:
            feedback = (
                "✅ Poster Accepted!\n\n"
                f"📊 Processing Time: {result.processing_time:.2f}s\n"
                f"🎨 Event Poster: Yes\n"
                f"🔄 Duplicate: No\n\n"
                "Your poster has been stored and will be enriched soon!"
            )
        else:
            # Rejected - provide specific reason
            emoji_map = {
                "No poster detected": "📷",
                "Not an event poster": "📋",
                "Duplicate poster": "🔄",
            }
            
            reason = result.rejection_reason or "Unknown reason"
            emoji = "❌"
            for key, emj in emoji_map.items():
                if key.lower() in reason.lower():
                    emoji = emj
                    break
            
            feedback = (
                f"{emoji} Poster Rejected\n\n"
                f"Reason: {reason}\n"
                f"⏱️  Processing Time: {result.processing_time:.2f}s\n\n"
            )
            
            # Add helpful tips based on rejection reason
            if "no poster detected" in reason.lower():
                feedback += (
                    "💡 Tips:\n"
                    "  • Make sure the poster is clearly visible\n"
                    "  • Try better lighting\n"
                    "  • Get closer to the poster"
                )
            elif "not an event poster" in reason.lower():
                feedback += (
                    "💡 Note:\n"
                    "  We only accept event posters (concerts, shows, etc.)\n"
                    "  Advertisements and menus are filtered out."
                )
            elif "duplicate" in reason.lower():
                feedback += (
                    "💡 Note:\n"
                    "  This poster has already been submitted.\n"
                    "  We avoid processing duplicates."
                )
        
        await update.message.reply_text(feedback)
        logger.info(
            f"📤 Sent feedback to user {update.effective_user.id}: "
            f"{'ACCEPTED' if result.accepted else 'REJECTED'}"
        )
    
    async def start(self) -> None:
        """
        Start the Telegram bot.
        
        Runs the bot in polling mode (suitable for development).
        For production, consider using webhooks instead.
        """
        logger.info("🚀 Starting Telegram bot...")
        await self.application.initialize()
        await self.application.start()
        await self.application.updater.start_polling()
        logger.info("✅ Telegram bot is running!")
    
    async def stop(self) -> None:
        """
        Stop the Telegram bot gracefully.
        """
        logger.info("🛑 Stopping Telegram bot...")
        await self.application.updater.stop()
        await self.application.stop()
        await self.application.shutdown()
        logger.info("✅ Telegram bot stopped")


async def run_telegram_bot(
    pipeline: PosterIngestionPipeline,
    bot_token: Optional[str] = None
) -> None:
    """
    Run Telegram bot with the given ingestion pipeline.
    
    @param pipeline: Configured PosterIngestionPipeline
    @param bot_token: Telegram bot token (uses TELEGRAM_BOT_TOKEN env var if None)
    """
    token = bot_token or os.getenv('TELEGRAM_BOT_TOKEN')
    if not token:
        raise ValueError(
            "Telegram bot token not provided. "
            "Set TELEGRAM_BOT_TOKEN environment variable or pass bot_token parameter."
        )
    
    bot_service = TelegramBotService(pipeline, token)
    
    try:
        await bot_service.start()
        # Keep running until interrupted
        while True:
            await asyncio.sleep(1)
    except KeyboardInterrupt:
        logger.info("⚠️  Received interrupt signal")
    finally:
        await bot_service.stop()

