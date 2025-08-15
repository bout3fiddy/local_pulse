"""
Telegram Bot Module

This package contains the Telegram bot implementation for the Event Poster
Processing Pipeline, providing a conversational interface for users.
"""

from .telegram_bot import setup_bot_application, get_bot_application
from .bot_utils import format_events_for_telegram

__all__ = [
    "setup_bot_application",
    "get_bot_application", 
    "format_events_for_telegram"
]
