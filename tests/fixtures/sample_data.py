"""
Sample data for Local Pulse tests.

Contains realistic sample data for events, queries, and API responses
used across multiple test modules.

@author: Local Pulse Team
@version: 3.0.0
"""

from typing import Dict, Any, List
from datetime import datetime, timedelta


# Sample event data variations
SAMPLE_ELECTRONIC_EVENT = {
    "eventName": "ELEKTRON LONGING RESILIENCE",
    "artists": ["PLASTIC PERSOON", "BOTERBOTER", "WILDGROEI", "GIJS VAN POECKE"],
    "venue": {
        "name": "VOGELFREI UTRECHT",
        "address": "Utrecht, Netherlands",
        "locationDetails": None
    },
    "date": {
        "rawText": "31 okt + 01 nov",
        "startDate_iso_8601": "2025-10-31",
        "endDate_iso_8601": "2025-11-01"
    },
    "time": {
        "rawText": "20:00 - 01:00",
        "startTime_24h": "20:00",
        "endTime_24h": "01:00"
    },
    "price": {
        "rawText": "EARLY - €18",
        "priceDescription": None,
        "priceRange": [18.0, 18.0],
        "currency": "EUR",
        "isFree": False
    },
    "contactInfo": {
        "website": "ELEKTRON.EVENTS",
        "email": None,
        "phone": None,
        "socialMedia": [
            {
                "platform": "instagram",
                "handle": "ELEKTRON.EVENTS"
            }
        ]
    },
    "sponsors": [],
    "qrCodeURL": None,
    "fullExtractedText": "ELEKTRON LONGING RESILIENCE electronic music event",
    "detectedLanguage": "nl",
    "extractionConfidence": 0.85
}

SAMPLE_FREE_EVENT = {
    "eventName": "Free Jazz Concert",
    "artists": ["Jazz Trio Amsterdam", "Local Musicians"],
    "venue": {
        "name": "Vondelpark",
        "address": "Amsterdam, Netherlands",
        "locationDetails": "Open air theater"
    },
    "date": {
        "rawText": "This Sunday",
        "startDate_iso_8601": "2025-01-26",
        "endDate_iso_8601": "2025-01-26"
    },
    "time": {
        "rawText": "15:00 - 17:00",
        "startTime_24h": "15:00",
        "endTime_24h": "17:00"
    },
    "price": {
        "rawText": "Free Entry",
        "priceDescription": "Completely free event",
        "priceRange": [0.0, 0.0],
        "currency": "EUR",
        "isFree": True
    },
    "contactInfo": {
        "website": "vondelpark-events.nl",
        "email": "info@vondelpark.nl",
        "phone": None,
        "socialMedia": []
    },
    "sponsors": ["Amsterdam Municipality"],
    "qrCodeURL": None,
    "fullExtractedText": "Free Jazz Concert at Vondelpark Amsterdam",
    "detectedLanguage": "en",
    "extractionConfidence": 0.92
}

SAMPLE_ROCK_EVENT = {
    "eventName": "Rock Night at Paradiso",
    "artists": ["The Rock Band", "Support Act", "Local Opener"],
    "venue": {
        "name": "Paradiso",
        "address": "Weteringschans 6-8, Amsterdam",
        "locationDetails": "Main hall"
    },
    "date": {
        "rawText": "Next Friday",
        "startDate_iso_8601": "2025-01-31",
        "endDate_iso_8601": "2025-01-31"
    },
    "time": {
        "rawText": "20:00 - 23:30",
        "startTime_24h": "20:00",
        "endTime_24h": "23:30"
    },
    "price": {
        "rawText": "€35 - €45",
        "priceDescription": "Advance vs door price",
        "priceRange": [35.0, 45.0],
        "currency": "EUR",
        "isFree": False
    },
    "contactInfo": {
        "website": "paradiso.nl",
        "email": "info@paradiso.nl",
        "phone": "+31 20 626 4521",
        "socialMedia": [
            {
                "platform": "facebook",
                "handle": "ParadisoAmsterdam"
            }
        ]
    },
    "sponsors": ["Heineken", "Local Radio"],
    "qrCodeURL": "https://paradiso.nl/qr/rock-night",
    "fullExtractedText": "Rock Night at Paradiso with The Rock Band",
    "detectedLanguage": "en",
    "extractionConfidence": 0.88
}

# Sample Firestore document structure
SAMPLE_FIRESTORE_DOCUMENT = {
    "processing_id": "test-processing-123",
    "sender_id": "whatsapp:+1234567890",
    "timestamp": "2025-01-19T12:00:00",
    "image_url": "https://storage.googleapis.com/test-bucket/test-image.jpg",
    "image_hash": "abc123def456",
    "analysis_success": True,
    "events": [SAMPLE_ELECTRONIC_EVENT],
    "total_events": 1,
    "processing_time": 12.5,
    "metadata": {
        "image_dimensions": [1080, 1920],
        "analysis_timestamp": "2025-01-19T12:00:00",
        "package_version": "3.0.0"
    },
    "error": None,
    "error_type": None,
    "total_posters_analyzed": 1,
    "successful_extractions": 1,
    "cache_hits": 0,
    "new_llm_calls": 1,
    "poster_processing_stats": []
}

# Sample conversational queries
SAMPLE_QUERIES = {
    "weekend_events": "What electronic music events are happening this weekend?",
    "free_events": "Free concerts in Amsterdam",
    "venue_specific": "Shows at Paradiso tonight",
    "artist_query": "When is Armin van Buuren performing?",
    "price_range": "Rock concerts under €30",
    "general": "What's happening this week?",
    "greeting": "Hello",
    "non_conversational": "Random text message"
}

# Sample OpenRouter API responses
SAMPLE_OPENROUTER_RESPONSES = {
    "poster_analysis": {
        'choices': [
            {
                'message': {
                    'content': "✅ Great! I've registered your event: ELEKTRON LONGING RESILIENCE at VOGELFREI UTRECHT on 31 okt + 01 nov. This electronic music event looks amazing! 🎵 The details have been saved to your events database."
                }
            }
        ]
    },
    "query_response": {
        'choices': [
            {
                'message': {
                    'content': "I found 1 electronic music event this weekend! 🎵 ELEKTRON LONGING RESILIENCE is happening at VOGELFREI UTRECHT from 20:00-01:00. Early bird tickets are €18 and feature amazing artists like PLASTIC PERSOON and BOTERBOTER!"
                }
            }
        ]
    },
    "no_events": {
        'choices': [
            {
                'message': {
                    'content': "I couldn't find any events matching your query. Try asking about different dates, venues, or artists!"
                }
            }
        ]
    }
}

# Sample WhatsApp webhook payloads
SAMPLE_WHATSAPP_PAYLOADS = {
    "image_upload": {
        "From": "whatsapp:+1234567890",
        "MediaUrl0": "https://api.twilio.com/2010-04-01/Accounts/test/Messages/test/Media/test",
        "Body": "Check out this event poster!"
    },
    "conversational_query": {
        "From": "whatsapp:+1234567890",
        "Body": "What electronic music events are happening this weekend?"
    },
    "greeting": {
        "From": "whatsapp:+1234567890",
        "Body": "Hello"
    },
    "non_query": {
        "From": "whatsapp:+1234567890",
        "Body": "Thanks for the info!"
    }
}

# Helper functions for test data generation
def create_event_with_overrides(**overrides) -> Dict[str, Any]:
    """Create an event with specific field overrides."""
    base_event = SAMPLE_ELECTRONIC_EVENT.copy()
    base_event.update(overrides)
    return base_event


def create_firestore_doc_with_events(events: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Create a Firestore document with specific events."""
    doc = SAMPLE_FIRESTORE_DOCUMENT.copy()
    doc["events"] = events
    doc["total_events"] = len(events)
    return doc


def create_query_filters(**filters) -> Dict[str, Any]:
    """Create query filters for testing."""
    from local_pulse.services.conversation.query_parser import QueryFilter
    return QueryFilter(**filters)


# Date helpers for testing
def get_weekend_dates() -> tuple:
    """Get this weekend's dates in ISO format."""
    today = datetime.now().date()
    days_until_saturday = (5 - today.weekday()) % 7
    if days_until_saturday == 0 and today.weekday() == 5:
        saturday = today
    else:
        saturday = today + timedelta(days=days_until_saturday)
    sunday = saturday + timedelta(days=1)
    return (saturday.isoformat(), sunday.isoformat())


def get_today_date() -> str:
    """Get today's date in ISO format."""
    return datetime.now().date().isoformat()


def get_tomorrow_date() -> str:
    """Get tomorrow's date in ISO format."""
    return (datetime.now().date() + timedelta(days=1)).isoformat()
