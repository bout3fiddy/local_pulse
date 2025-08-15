"""
Telegram Bot Implementation

This module contains the core bot application and message handlers for the
Event Poster Processing Pipeline Telegram bot. It provides a conversational
interface for users to submit poster images and receive structured event data.
"""

import logging
from io import BytesIO
from typing import Optional

from telegram import Update
from telegram.ext import (
    Application, 
    ApplicationBuilder, 
    CommandHandler, 
    MessageHandler, 
    ContextTypes,
    filters
)
from telegram.constants import ParseMode

from ..core.config import get_settings
from ..pipeline import EventPosterPipeline
from .bot_utils import format_events_for_telegram, format_welcome_message

logger = logging.getLogger(__name__)

# Global bot application instance
_bot_application: Optional[Application] = None


async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Handle the /start command.
    
    Sends a welcome message explaining the bot's purpose and instructions
    for using the image processing functionality.
    
    Args:
        update: Telegram update object containing the message
        context: Bot context for this conversation
    """
    try:
        logger.info(f"Start command received from user {update.effective_user.id}")
        
        welcome_message = format_welcome_message()
        
        await update.message.reply_text(
            welcome_message,
            parse_mode=ParseMode.MARKDOWN_V2
        )
        
    except Exception as e:
        logger.error(f"Error in start command: {e}")
        await update.message.reply_text(
            "🤖 Welcome! Send me an event poster image and I'll analyze it for you.",
            parse_mode=ParseMode.MARKDOWN_V2
        )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Handle the /help command.
    
    Provides detailed instructions on how to use the bot.
    
    Args:
        update: Telegram update object containing the message
        context: Bot context for this conversation
    """
    try:
        logger.info(f"Help command received from user {update.effective_user.id}")
        
        help_message = (
            "🤖 *Event Poster Bot Help*\n\n"
            "*Commands:*\n"
            "/start \\- Show welcome message\n"
            "/help \\- Show this help message\n\n"
            "*How to use:*\n"
            "1\\. Take a clear photo of an event poster\n"
            "2\\. Send the image to me\n"
            "3\\. Wait for analysis \\(usually 5\\-10 seconds\\)\n"
            "4\\. Receive structured event information\n\n"
            "*Tips for best results:*\n"
            "• Ensure good lighting\n"
            "• Keep the poster straight and unobstructed\n"
            "• Use high resolution images\n"
            "• Make sure text is clearly readable\n\n"
            "*Supported formats:*\n"
            "JPG, PNG, WebP, and other common image formats\n\n"
            "Need more help? Contact the development team\\!"
        )
        
        await update.message.reply_text(
            help_message,
            parse_mode=ParseMode.MARKDOWN_V2
        )
        
    except Exception as e:
        logger.error(f"Error in help command: {e}")
        await update.message.reply_text(
            "🤖 I can analyze event poster images. Send me a photo to get started!",
            parse_mode=ParseMode.MARKDOWN_V2
        )


async def image_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Handle incoming photo messages.
    
    This is the main handler that processes poster images through the AI pipeline.
    It downloads the highest resolution photo, processes it through the EventPosterPipeline,
    and returns formatted results to the user.
    
    Args:
        update: Telegram update object containing the photo message
        context: Bot context for this conversation
    """
    user_id = update.effective_user.id
    message_id = update.message.message_id
    
    try:
        logger.info(f"Image received from user {user_id}, message {message_id}")
        
        # Send acknowledgment message immediately
        processing_message = await update.message.reply_text(
            "✅ *Got it\\!* Processing your poster image\\.\\.\\.\n\n"
            "This usually takes 5\\-10 seconds\\. Please wait\\!",
            parse_mode=ParseMode.MARKDOWN_V2
        )
        
        # Get the highest resolution photo
        if not update.message.photo:
            await processing_message.edit_text(
                "❌ *Error:* No photo found in your message\\. Please send an image\\.",
                parse_mode=ParseMode.MARKDOWN_V2
            )
            return
        
        photo = update.message.photo[-1]  # Highest resolution
        logger.debug(f"Processing photo: {photo.file_id}, size: {photo.width}x{photo.height}")
        
        # Download the photo to memory
        try:
            photo_file = await photo.get_file()
            image_buffer = BytesIO()
            await photo_file.download_to_memory(image_buffer)
            image_buffer.seek(0)  # Reset buffer position
            
            logger.debug(f"Downloaded image: {len(image_buffer.getvalue())} bytes")
            
        except Exception as e:
            logger.error(f"Error downloading photo: {e}")
            await processing_message.edit_text(
                "❌ *Error:* Failed to download your image\\. Please try again\\.",
                parse_mode=ParseMode.MARKDOWN_V2
            )
            return
        
        # Process the image through the pipeline
        try:
            # Initialize the pipeline
            pipeline = EventPosterPipeline()
            
            # Process the image
            logger.info(f"Starting pipeline processing for user {user_id}")
            result = await pipeline.process_image(image_bytes=image_buffer.getvalue())
            
            logger.info(f"Pipeline processing completed for user {user_id}")
            logger.debug(f"Pipeline result: {result}")
            
        except Exception as e:
            logger.error(f"Error in pipeline processing: {e}")
            await processing_message.edit_text(
                "🤖 *Oops\\!* Something went wrong while analyzing your image\\. "
                "Please try again, and if the problem persists, try a different image\\.\n\n"
                "Make sure your image is clear and contains an event poster\\!",
                parse_mode=ParseMode.MARKDOWN_V2
            )
            return
        
        # Format the results for Telegram
        try:
            formatted_message = format_events_for_telegram(result)
            
            # Send the results back to the user
            await processing_message.edit_text(
                formatted_message,
                parse_mode=ParseMode.MARKDOWN_V2
            )
            
            logger.info(f"Successfully processed and sent results to user {user_id}")
            
        except Exception as e:
            logger.error(f"Error formatting/sending results: {e}")
            await processing_message.edit_text(
                "✅ *Processing completed\\!* However, I had trouble formatting the results\\. "
                "The image was analyzed successfully\\.",
                parse_mode=ParseMode.MARKDOWN_V2
            )
        
    except Exception as e:
        logger.error(f"Unexpected error in image handler: {e}")
        try:
            await update.message.reply_text(
                "🤖 *Unexpected error\\!* Please try again later\\.",
                parse_mode=ParseMode.MARKDOWN_V2
            )
        except Exception as reply_error:
            logger.error(f"Failed to send error message: {reply_error}")


async def text_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Handle text messages that are not commands.
    
    Provides helpful guidance to users who send text instead of images.
    
    Args:
        update: Telegram update object containing the text message
        context: Bot context for this conversation
    """
    try:
        logger.info(f"Text message received from user {update.effective_user.id}")
        
        await update.message.reply_text(
            "📸 *Please send me an image\\!*\n\n"
            "I can only analyze event poster images\\. "
            "Send me a photo of an event poster and I'll extract the event details for you\\.\n\n"
            "Use /help for more information\\!",
            parse_mode=ParseMode.MARKDOWN_V2
        )
        
    except Exception as e:
        logger.error(f"Error in text handler: {e}")


async def unknown_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Handle unknown commands.
    
    Provides helpful guidance when users send unrecognized commands.
    
    Args:
        update: Telegram update object containing the unknown command
        context: Bot context for this conversation
    """
    try:
        logger.info(f"Unknown command received from user {update.effective_user.id}: {update.message.text}")
        
        await update.message.reply_text(
            "🤔 *Unknown command\\!*\n\n"
            "Available commands:\n"
            "/start \\- Get started\n"
            "/help \\- Show help\n\n"
            "Or simply send me an event poster image to analyze\\!",
            parse_mode=ParseMode.MARKDOWN_V2
        )
        
    except Exception as e:
        logger.error(f"Error in unknown handler: {e}")


def setup_bot_application() -> Application:
    """
    Set up and configure the Telegram bot application.
    
    Creates the bot application instance, registers all handlers, and configures
    the bot for webhook operation. This function should be called once during
    application startup.
    
    Returns:
        Configured Application instance ready for webhook operation
        
    Raises:
        ValueError: If Telegram bot token is not configured
        RuntimeError: If bot setup fails
    """
    try:
        settings = get_settings()
        
        if not settings.telegram_bot_token:
            raise ValueError("Telegram bot token not configured")
        
        logger.info("Setting up Telegram bot application")
        
        # Build the application
        application = (
            ApplicationBuilder()
            .token(settings.telegram_bot_token)
            .build()
        )
        
        # Register command handlers
        application.add_handler(CommandHandler("start", start_command))
        application.add_handler(CommandHandler("help", help_command))
        
        # Register message handlers
        application.add_handler(MessageHandler(filters.PHOTO, image_handler))
        application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_handler))
        
        # Register unknown command handler (must be last)
        application.add_handler(MessageHandler(filters.COMMAND, unknown_handler))
        
        logger.info("Telegram bot application setup completed")
        return application
        
    except Exception as e:
        logger.error(f"Failed to setup bot application: {e}")
        raise RuntimeError(f"Bot setup failed: {e}") from e


def get_bot_application() -> Optional[Application]:
    """
    Get the global bot application instance.
    
    Returns the cached bot application instance, creating it if necessary.
    This ensures a single bot instance is used throughout the application.
    
    Returns:
        Application instance or None if bot is not configured
    """
    global _bot_application
    
    try:
        settings = get_settings()
        
        if not settings.telegram_bot_token:
            logger.warning("Telegram bot not configured (no token)")
            return None
        
        if _bot_application is None:
            _bot_application = setup_bot_application()
            logger.info("Created global bot application instance")
        
        return _bot_application
        
    except Exception as e:
        logger.error(f"Error getting bot application: {e}")
        return None


async def initialize_webhook() -> bool:
    """
    Initialize the webhook with Telegram servers.
    
    Sets up the webhook URL with Telegram so that updates are sent to our endpoint.
    This should be called during application startup if the bot is configured.
    
    Returns:
        True if webhook was set successfully, False otherwise
    """
    try:
        settings = get_settings()
        
        if not settings.telegram_bot_enabled:
            logger.info("Telegram bot not fully configured, skipping webhook setup")
            return False
        
        application = get_bot_application()
        if not application:
            logger.error("Failed to get bot application for webhook setup")
            return False
        
        # Construct webhook URL
        webhook_url = f"{settings.base_webhook_url}/api/v1/telegram/webhook/{settings.telegram_secret_token}"
        
        logger.info(f"Setting webhook URL: {webhook_url}")
        
        # Set the webhook
        await application.bot.set_webhook(
            url=webhook_url,
            allowed_updates=["message", "edited_message"]
        )
        
        logger.info("Webhook set successfully")
        return True
        
    except Exception as e:
        logger.error(f"Failed to set webhook: {e}")
        return False


async def cleanup_webhook() -> bool:
    """
    Clean up the webhook (remove it from Telegram servers).
    
    This should be called during application shutdown to clean up resources.
    
    Returns:
        True if webhook was removed successfully, False otherwise
    """
    try:
        application = get_bot_application()
        if not application:
            return True  # Nothing to clean up
        
        logger.info("Removing webhook")
        await application.bot.delete_webhook()
        
        logger.info("Webhook removed successfully")
        return True
        
    except Exception as e:
        logger.error(f"Failed to remove webhook: {e}")
        return False
