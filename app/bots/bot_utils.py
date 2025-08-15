"""
Telegram Bot Utilities

This module provides utility functions for formatting pipeline results
into human-readable messages for Telegram users.
"""

import logging
from typing import Dict, Any, List
from telegram.helpers import escape_markdown

logger = logging.getLogger(__name__)


def format_events_for_telegram(pipeline_result: Dict[str, Any]) -> str:
    """
    Format the pipeline's JSON output for Telegram using MarkdownV2.
    
    This function takes the result from the EventPosterPipeline and converts
    it into a human-readable message with proper Telegram MarkdownV2 formatting.
    All dynamic content is properly escaped to prevent formatting errors.
    
    Args:
        pipeline_result: Dictionary containing the pipeline processing results
        
    Returns:
        Formatted string ready for Telegram with MarkdownV2 syntax
        
    Example:
        >>> result = {
        ...     "events": [
        ...         {
        ...             "eventName": "Summer Festival 2025",
        ...             "venue": {"name": "Central Park", "address": "Utrecht, NL"},
        ...             "date": {"rawText": "July 15, 2025", "iso_startDate": "2025-07-15"},
        ...             "artists": ["The Local Band", "DJ Example"]
        ...         }
        ...     ],
        ...     "processing_stats": {"total_events": 1, "confidence": 0.92}
        ... }
        >>> print(format_events_for_telegram(result))
        🎉 *Found 1 event\\!*
        
        *Event:* Summer Festival 2025
        *Venue:* Central Park
        *Address:* Utrecht, NL
        *Date:* July 15, 2025 \\(2025\\-07\\-15\\)
        *Artists:* The Local Band, DJ Example
    """
    try:
        # Extract events from pipeline result
        events = pipeline_result.get("events", [])
        processing_stats = pipeline_result.get("processing_stats", {})
        
        if not events:
            return _format_no_events_message()
        
        # Build the response message
        message_parts = []
        
        # Header with event count
        event_count = len(events)
        if event_count == 1:
            header = f"🎉 *Found 1 event\\!*"
        else:
            header = f"🎉 *Found {event_count} events\\!*"
        message_parts.append(header)
        message_parts.append("")  # Empty line
        
        # Format each event
        for i, event in enumerate(events):
            if i > 0:
                message_parts.append("─" * 30)  # Separator between events
                message_parts.append("")
            
            event_text = _format_single_event(event)
            message_parts.append(event_text)
        
        # Add processing statistics if available
        confidence = processing_stats.get("confidence")
        if confidence is not None:
            confidence_text = f"📊 *Confidence:* {confidence:.1%}"
            message_parts.append("")
            message_parts.append(escape_markdown(confidence_text, version=2))
        
        return "\n".join(message_parts)
        
    except Exception as e:
        logger.error(f"Error formatting events for Telegram: {e}")
        return _format_error_message()


def _format_single_event(event: Dict[str, Any]) -> str:
    """
    Format a single event into Telegram MarkdownV2 format.
    
    Args:
        event: Event dictionary from the pipeline result
        
    Returns:
        Formatted event string with proper escaping
    """
    lines = []
    
    # Event name
    event_name = event.get("eventName")
    if event_name:
        escaped_name = escape_markdown(str(event_name), version=2)
        lines.append(f"*Event:* {escaped_name}")
    
    # Venue information
    venue = event.get("venue", {})
    if venue:
        venue_name = venue.get("name")
        if venue_name:
            escaped_venue = escape_markdown(str(venue_name), version=2)
            lines.append(f"*Venue:* {escaped_venue}")
        
        venue_address = venue.get("address")
        if venue_address:
            escaped_address = escape_markdown(str(venue_address), version=2)
            lines.append(f"*Address:* {escaped_address}")
    
    # Date information
    date_info = event.get("date", {})
    if date_info:
        raw_date = date_info.get("rawText")
        iso_start = date_info.get("iso_startDate")
        iso_end = date_info.get("iso_endDate")
        
        if raw_date or iso_start:
            date_parts = []
            if raw_date:
                date_parts.append(escape_markdown(str(raw_date), version=2))
            
            # Add ISO dates in parentheses
            if iso_start:
                if iso_end and iso_end != iso_start:
                    iso_text = f"({escape_markdown(str(iso_start), version=2)} to {escape_markdown(str(iso_end), version=2)})"
                else:
                    iso_text = f"\\({escape_markdown(str(iso_start), version=2)}\\)"
                date_parts.append(iso_text)
            
            lines.append(f"*Date:* {' '.join(date_parts)}")
    
    # Time information
    time_info = event.get("time", {})
    if time_info:
        raw_time = time_info.get("rawText")
        iso_time = time_info.get("iso_24h")
        
        if raw_time or iso_time:
            time_parts = []
            if raw_time:
                time_parts.append(escape_markdown(str(raw_time), version=2))
            if iso_time and str(iso_time) != str(raw_time):
                time_parts.append(f"\\({escape_markdown(str(iso_time), version=2)}\\)")
            
            lines.append(f"*Time:* {' '.join(time_parts)}")
    
    # Artists
    artists = event.get("artists", [])
    if artists and any(artists):  # Check if list is not empty and has non-empty values
        # Filter out empty/None artists and escape them
        valid_artists = [escape_markdown(str(artist), version=2) 
                        for artist in artists if artist]
        if valid_artists:
            artists_text = ", ".join(valid_artists)
            lines.append(f"*Artists:* {artists_text}")
    
    # Categories
    categories = event.get("categories", [])
    if categories and any(categories):
        valid_categories = [escape_markdown(str(cat), version=2) 
                          for cat in categories if cat]
        if valid_categories:
            categories_text = ", ".join(valid_categories)
            lines.append(f"*Categories:* {categories_text}")
    
    # Price information
    price = event.get("price", {})
    if price:
        if price.get("isFree"):
            lines.append("*Price:* Free")
        else:
            price_text = price.get("rawText")
            amount = price.get("amount")
            currency = price.get("currency")
            
            if price_text:
                escaped_price = escape_markdown(str(price_text), version=2)
                lines.append(f"*Price:* {escaped_price}")
            elif amount and currency:
                escaped_amount = escape_markdown(f"{amount} {currency}", version=2)
                lines.append(f"*Price:* {escaped_amount}")
    
    # Contact information
    contact = event.get("contactInfo", {})
    if contact:
        website = contact.get("website")
        if website:
            escaped_website = escape_markdown(str(website), version=2)
            lines.append(f"*Website:* {escaped_website}")
        
        email = contact.get("email")
        if email:
            escaped_email = escape_markdown(str(email), version=2)
            lines.append(f"*Email:* {escaped_email}")
    
    # QR Code URL
    qr_url = event.get("qrCodeURL")
    if qr_url:
        escaped_qr = escape_markdown(str(qr_url), version=2)
        lines.append(f"*QR Code:* {escaped_qr}")
    
    # Confidence score
    confidence = event.get("extractionConfidence")
    if confidence is not None:
        confidence_percent = f"{float(confidence):.1%}"
        escaped_confidence = escape_markdown(confidence_percent, version=2)
        lines.append(f"*Confidence:* {escaped_confidence}")
    
    # Detected language
    language = event.get("detectedLanguage")
    if language:
        escaped_lang = escape_markdown(str(language).upper(), version=2)
        lines.append(f"*Language:* {escaped_lang}")
    
    return "\n".join(lines)


def _format_no_events_message() -> str:
    """
    Format a message when no events are found.
    
    Returns:
        User-friendly message indicating no events were detected
    """
    return (
        "🤔 *No events found\\!*\n\n"
        "I couldn't detect any event posters in your image\\. "
        "Please make sure:\n"
        "• The image contains a clear event poster\n"
        "• The text is readable and not too blurry\n"
        "• The poster is well\\-lit and properly framed\n\n"
        "Feel free to try another image\\!"
    )


def _format_error_message() -> str:
    """
    Format a generic error message.
    
    Returns:
        User-friendly error message
    """
    return (
        "🤖 *Oops\\! Something went wrong\\.*\n\n"
        "I encountered an error while processing your image\\. "
        "Please try again, and if the problem persists, "
        "the issue might be temporary\\.\n\n"
        "Thanks for your patience\\!"
    )


def format_welcome_message() -> str:
    """
    Format the welcome message for the /start command.
    
    Returns:
        Welcome message with instructions
    """
    return (
        "🎉 *Welcome to the Event Poster Bot\\!*\n\n"
        "I can help you extract event information from poster images\\. "
        "Just send me a photo of an event poster, and I'll analyze it to find:\n\n"
        "📅 *Event details* \\(name, date, time\\)\n"
        "🎭 *Artists and performers*\n"
        "📍 *Venue information*\n"
        "💰 *Pricing details*\n"
        "🔗 *Contact information*\n\n"
        "*How to use:*\n"
        "1\\. Take a clear photo of an event poster\n"
        "2\\. Send it to me as an image\n"
        "3\\. Wait a few seconds for analysis\n"
        "4\\. Get structured event information\\!\n\n"
        "Ready? Send me your first poster image\\! 📸"
    )
