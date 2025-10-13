"""
Tests for Telegram bot integration

Purpose:
    Test the Telegram bot service for poster ingestion.
    Verifies message handling, photo processing, and feedback.

Test Coverage:
    - Bot initialization
    - Command handlers (/start, /help, /stats)
    - Photo message handling
    - Feedback generation
    - Error handling

Design:
    - Uses mocked Telegram objects (no real API calls)
    - Uses mocked ingestion pipeline
    - Focuses on message flow and user experience
"""

import asyncio
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from telegram import Update, User, Message, Chat, PhotoSize, File

from apps.ingestion.api.telegram_bot import TelegramBotService
from apps.ingestion.core.pipeline import IngestionResult


@pytest.fixture
def mock_pipeline():
    """
    Create a mocked PosterIngestionPipeline.
    
    @return: Mocked pipeline with stats
    """
    pipeline = MagicMock()
    pipeline.stats = {
        'total_ingested': 10,
        'accepted': 7,
        'rejected': 3,
        'rejected_non_event': 2,
        'rejected_duplicate': 1,
        'total_processing_time': 85.0
    }
    return pipeline


@pytest.fixture
def telegram_bot_service(mock_pipeline):
    """
    Create TelegramBotService with mocked pipeline.
    
    @param mock_pipeline: Mocked PosterIngestionPipeline
    @return: TelegramBotService instance
    """
    return TelegramBotService(
        pipeline=mock_pipeline,
        bot_token="test_token_123",
        temp_dir="/tmp/test_telegram_posters"
    )


@pytest.fixture
def mock_update():
    """
    Create a mocked Telegram Update object.
    
    @return: Mocked Update with user and message
    """
    update = MagicMock(spec=Update)
    update.effective_user = MagicMock(spec=User)
    update.effective_user.id = 123456
    update.message = MagicMock(spec=Message)
    update.message.message_id = 789
    update.message.reply_text = AsyncMock()
    return update


@pytest.mark.asyncio
async def test_start_command(telegram_bot_service, mock_update):
    """
    Test /start command sends welcome message.
    
    @param telegram_bot_service: TelegramBotService instance
    @param mock_update: Mocked Telegram Update
    """
    context = MagicMock()
    
    await telegram_bot_service.start_command(mock_update, context)
    
    mock_update.message.reply_text.assert_called_once()
    call_args = mock_update.message.reply_text.call_args[0][0]
    assert "Welcome to LocalPulse" in call_args
    assert "send me a photo" in call_args.lower()


@pytest.mark.asyncio
async def test_help_command(telegram_bot_service, mock_update):
    """
    Test /help command sends usage instructions.
    
    @param telegram_bot_service: TelegramBotService instance
    @param mock_update: Mocked Telegram Update
    """
    context = MagicMock()
    
    await telegram_bot_service.help_command(mock_update, context)
    
    mock_update.message.reply_text.assert_called_once()
    call_args = mock_update.message.reply_text.call_args[0][0]
    assert "How to use" in call_args
    assert "Accepted posters" in call_args


@pytest.mark.asyncio
async def test_stats_command(telegram_bot_service, mock_update):
    """
    Test /stats command shows ingestion statistics.
    
    @param telegram_bot_service: TelegramBotService instance
    @param mock_update: Mocked Telegram Update
    """
    context = MagicMock()
    
    await telegram_bot_service.stats_command(mock_update, context)
    
    mock_update.message.reply_text.assert_called_once()
    call_args = mock_update.message.reply_text.call_args[0][0]
    assert "Ingestion Statistics" in call_args
    assert "Total Processed: 10" in call_args
    assert "Accepted: 7" in call_args
    assert "Rejected: 3" in call_args


@pytest.mark.asyncio
async def test_handle_photo_accepted(telegram_bot_service, mock_update, mock_pipeline):
    """
    Test photo handling when poster is accepted.
    
    @param telegram_bot_service: TelegramBotService instance
    @param mock_update: Mocked Telegram Update
    @param mock_pipeline: Mocked PosterIngestionPipeline
    """
    # Mock photo objects
    photo = MagicMock(spec=PhotoSize)
    photo.file_id = "test_file_123"
    mock_update.message.photo = [photo]
    
    # Mock file download
    photo_file = MagicMock(spec=File)
    photo_file.download_to_drive = AsyncMock()
    photo.get_file = AsyncMock(return_value=photo_file)
    
    # Mock processing message
    processing_msg = MagicMock()
    processing_msg.delete = AsyncMock()
    mock_update.message.reply_text = AsyncMock(return_value=processing_msg)
    
    # Mock pipeline result (accepted)
    mock_pipeline.ingest = AsyncMock(return_value=IngestionResult(
        accepted=True,
        is_event_poster=True,
        processing_time=7.5,
        poster_id="poster_123"
    ))
    
    context = MagicMock()
    
    with patch('pathlib.Path.unlink'):
        await telegram_bot_service.handle_photo(mock_update, context)
    
    # Verify pipeline was called
    mock_pipeline.ingest.assert_called_once()
    
    # Verify feedback was sent (2 calls: processing + final)
    assert mock_update.message.reply_text.call_count >= 2
    
    # Get the final feedback message
    final_call = mock_update.message.reply_text.call_args_list[-1][0][0]
    assert "Accepted" in final_call
    assert "Processing Time" in final_call


@pytest.mark.asyncio
async def test_handle_photo_rejected_no_poster(telegram_bot_service, mock_update, mock_pipeline):
    """
    Test photo handling when no poster is detected.
    
    @param telegram_bot_service: TelegramBotService instance
    @param mock_update: Mocked Telegram Update
    @param mock_pipeline: Mocked PosterIngestionPipeline
    """
    # Mock photo objects
    photo = MagicMock(spec=PhotoSize)
    photo.file_id = "test_file_456"
    mock_update.message.photo = [photo]
    
    # Mock file download
    photo_file = MagicMock(spec=File)
    photo_file.download_to_drive = AsyncMock()
    photo.get_file = AsyncMock(return_value=photo_file)
    
    # Mock processing message
    processing_msg = MagicMock()
    processing_msg.delete = AsyncMock()
    mock_update.message.reply_text = AsyncMock(return_value=processing_msg)
    
    # Mock pipeline result (rejected - no poster)
    mock_pipeline.ingest = AsyncMock(return_value=IngestionResult(
        accepted=False,
        is_event_poster=False,
        processing_time=7.2,
        rejection_reason="No poster detected in image"
    ))
    
    context = MagicMock()
    
    with patch('pathlib.Path.unlink'):
        await telegram_bot_service.handle_photo(mock_update, context)
    
    # Get the final feedback message
    final_call = mock_update.message.reply_text.call_args_list[-1][0][0]
    assert "Rejected" in final_call
    assert "No poster detected" in final_call.lower()
    assert "Tips" in final_call


@pytest.mark.asyncio
async def test_handle_photo_rejected_duplicate(telegram_bot_service, mock_update, mock_pipeline):
    """
    Test photo handling when poster is a duplicate.
    
    @param telegram_bot_service: TelegramBotService instance
    @param mock_update: Mocked Telegram Update
    @param mock_pipeline: Mocked PosterIngestionPipeline
    """
    # Mock photo objects
    photo = MagicMock(spec=PhotoSize)
    photo.file_id = "test_file_789"
    mock_update.message.photo = [photo]
    
    # Mock file download
    photo_file = MagicMock(spec=File)
    photo_file.download_to_drive = AsyncMock()
    photo.get_file = AsyncMock(return_value=photo_file)
    
    # Mock processing message
    processing_msg = MagicMock()
    processing_msg.delete = AsyncMock()
    mock_update.message.reply_text = AsyncMock(return_value=processing_msg)
    
    # Mock pipeline result (rejected - duplicate)
    mock_pipeline.ingest = AsyncMock(return_value=IngestionResult(
        accepted=False,
        is_event_poster=True,
        processing_time=7.8,
        rejection_reason="Duplicate poster detected (similarity: 0.95)",
        duplicate_poster_id="poster_456"
    ))
    
    context = MagicMock()
    
    with patch('pathlib.Path.unlink'):
        await telegram_bot_service.handle_photo(mock_update, context)
    
    # Get the final feedback message
    final_call = mock_update.message.reply_text.call_args_list[-1][0][0]
    assert "Rejected" in final_call
    assert "duplicate" in final_call.lower()


@pytest.mark.asyncio
async def test_send_feedback_accepted(telegram_bot_service, mock_update):
    """
    Test feedback generation for accepted poster.
    
    @param telegram_bot_service: TelegramBotService instance
    @param mock_update: Mocked Telegram Update
    """
    result = IngestionResult(
        accepted=True,
        is_event_poster=True,
        processing_time=7.5,
        poster_id="poster_123"
    )
    
    await telegram_bot_service.send_feedback(mock_update, result)
    
    mock_update.message.reply_text.assert_called_once()
    feedback = mock_update.message.reply_text.call_args[0][0]
    assert "✅" in feedback or "Accepted" in feedback
    assert "7.5" in feedback  # processing time


@pytest.mark.asyncio
async def test_send_feedback_rejected(telegram_bot_service, mock_update):
    """
    Test feedback generation for rejected poster.
    
    @param telegram_bot_service: TelegramBotService instance
    @param mock_update: Mocked Telegram Update
    """
    result = IngestionResult(
        accepted=False,
        is_event_poster=False,
        processing_time=7.2,
        rejection_reason="Not an event poster"
    )
    
    await telegram_bot_service.send_feedback(mock_update, result)
    
    mock_update.message.reply_text.assert_called_once()
    feedback = mock_update.message.reply_text.call_args[0][0]
    assert "Rejected" in feedback
    assert "Not an event poster" in feedback


@pytest.mark.asyncio
async def test_handle_photo_error_handling(telegram_bot_service, mock_update, mock_pipeline):
    """
    Test error handling when photo processing fails.
    
    @param telegram_bot_service: TelegramBotService instance
    @param mock_update: Mocked Telegram Update
    @param mock_pipeline: Mocked PosterIngestionPipeline
    """
    # Mock photo objects
    photo = MagicMock(spec=PhotoSize)
    photo.file_id = "test_file_error"
    mock_update.message.photo = [photo]
    
    # Mock file download to raise error
    photo_file = MagicMock(spec=File)
    photo_file.download_to_drive = AsyncMock(side_effect=Exception("Network error"))
    photo.get_file = AsyncMock(return_value=photo_file)
    
    # Mock processing message
    processing_msg = MagicMock()
    processing_msg.delete = AsyncMock()
    mock_update.message.reply_text = AsyncMock(return_value=processing_msg)
    
    context = MagicMock()
    
    await telegram_bot_service.handle_photo(mock_update, context)
    
    # Verify error message was sent
    error_call = None
    for call in mock_update.message.reply_text.call_args_list:
        if "Error" in call[0][0]:
            error_call = call[0][0]
            break
    
    assert error_call is not None
    assert "Error processing" in error_call or "Network error" in error_call


def test_telegram_bot_initialization(mock_pipeline):
    """
    Test TelegramBotService initialization.
    
    @param mock_pipeline: Mocked PosterIngestionPipeline
    """
    bot_service = TelegramBotService(
        pipeline=mock_pipeline,
        bot_token="test_token",
        temp_dir="/tmp/test"
    )
    
    assert bot_service.pipeline == mock_pipeline
    assert bot_service.bot_token == "test_token"
    assert bot_service.temp_dir == Path("/tmp/test")
    assert bot_service.temp_dir.exists()

