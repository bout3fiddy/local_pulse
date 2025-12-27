"""
Date Service - Date and time parsing utilities.

Pure functions for detecting date/time information in text strings
and separating schedule strings into date and time components.
Supports multiple languages (English, Dutch, French, German, Spanish).
"""

import re
from datetime import datetime
from typing import Optional

from dateutil import parser as dateutil_parser

from apps.shared.constants import MIN_TEXT_LENGTH_FOR_DATE

__all__ = ["contains_date_info", "contains_time_info", "separate_schedule_strings"]


def contains_date_info(text: str) -> bool:
    """
    Check if a string contains date information using robust date parsing.

    Uses dateutil.parser which supports multiple languages and date formats.
    This is more robust than hardcoded language detection.

    @type text: str
    @param text: Text string to check for date information

    @rtype: bool
    @return: True if text appears to contain date information, False otherwise
    """
    if not text or not isinstance(text, str):
        return False

    text = text.strip()
    if not text:
        return False

    # Try to parse as date using dateutil (supports multiple languages)
    try:
        # Use fuzzy=True to allow parsing dates within text
        # This handles cases like "Saturday, December 13" or "13 décembre"
        parsed_date = dateutil_parser.parse(text, fuzzy=True, default=datetime.now())

        # Check if we actually parsed meaningful date components
        # Reject pure time strings (e.g., "19:00", "7 PM")
        # Accept strings that contain day/month/year information
        text_lower = text.lower()

        # If it's just a time (HH:MM format), it's not a date
        if re.match(r"^\d{1,2}[:\.]\d{2}(\s*(am|pm|AM|PM))?$", text.strip()):
            return False

        # Check for common date indicators (day names, month names, year patterns)
        # dateutil can parse these in multiple languages
        has_day_name = any(
            day in text_lower
            for day in [
                "monday",
                "tuesday",
                "wednesday",
                "thursday",
                "friday",
                "saturday",
                "sunday",
                "maandag",
                "dinsdag",
                "woensdag",
                "donderdag",
                "vrijdag",
                "zaterdag",
                "zondag",
                "lundi",
                "mardi",
                "mercredi",
                "jeudi",
                "vendredi",
                "samedi",
                "dimanche",
                "montag",
                "dienstag",
                "mittwoch",
                "donnerstag",
                "freitag",
                "samstag",
                "sonntag",
                "lunes",
                "martes",
                "miércoles",
                "jueves",
                "viernes",
                "sábado",
                "domingo",
            ]
        )

        has_month_name = any(
            month in text_lower
            for month in [
                "january",
                "february",
                "march",
                "april",
                "may",
                "june",
                "july",
                "august",
                "september",
                "october",
                "november",
                "december",
                "januari",
                "februari",
                "maart",
                "mei",
                "juni",
                "juli",
                "augustus",
                "oktober",
                "janvier",
                "février",
                "mars",
                "avril",
                "mai",
                "juin",
                "juillet",
                "août",
                "septembre",
                "octobre",
                "novembre",
                "décembre",
                "januar",
                "februar",
                "märz",
                "april",
                "mai",
                "juni",
                "juli",
                "august",
                "september",
                "oktober",
                "november",
                "dezember",
                "enero",
                "febrero",
                "marzo",
                "abril",
                "mayo",
                "junio",
                "julio",
                "agosto",
                "septiembre",
                "octubre",
                "noviembre",
                "diciembre",
            ]
        )

        # Check for date patterns (DD/MM/YYYY, DD-MM-YYYY, etc.)
        has_date_pattern = bool(re.search(r"\d{1,2}[/\-\.]\d{1,2}[/\-\.]\d{2,4}", text))

        # Check for year mention
        has_year = bool(re.search(r"\b(19|20)\d{2}\b", text))

        # If we have day name, month name, date pattern, or year, it's likely a date
        if has_day_name or has_month_name or has_date_pattern or has_year:
            return True

        # Additional check: if dateutil parsed it and it's not just a time,
        # and the original text is longer than a simple time string, consider it a date
        if len(text) > MIN_TEXT_LENGTH_FOR_DATE and parsed_date:
            # Check if parsed date has meaningful date components (not just defaulted)
            # This is a heuristic - dateutil might default to today, so we check text content
            return True

    except (ValueError, TypeError, OverflowError):
        # dateutil couldn't parse it as a date
        pass

    return False


def contains_time_info(text: str) -> bool:
    """
    Check if a string contains time information.

    @type text: str
    @param text: Text string to check for time information

    @rtype: bool
    @return: True if text appears to contain time information, False otherwise
    """
    if not text or not isinstance(text, str):
        return False

    text_lower = text.lower().strip()
    if not text_lower:
        return False

    # Check for time patterns (HH:MM, HH.MM, etc.)
    if re.search(r"\d{1,2}[:\.]\d{2}", text):
        return True

    # Check for time-related keywords
    time_keywords = [
        "doors",
        "support",
        "open",
        "act",
        "starts",
        "begins",
        "ends",
        "deuren",
        "openen",
        "begint",
        "eindigt",  # Dutch
        "portes",
        "ouvre",
        "commence",
        "finit",  # French
        "türen",
        "öffnet",
        "beginnt",
        "endet",  # German
        "puertas",
        "abre",
        "comienza",
        "termina",  # Spanish
    ]

    return any(keyword in text_lower for keyword in time_keywords)


def separate_schedule_strings(schedule: Optional[list[str]]) -> dict:
    """
    Separate schedule strings into date strings and time strings.

    Uses robust date parsing to detect dates in multiple languages,
    replacing the fragile hardcoded language detection approach.

    @type schedule: Optional[List[str]]
    @param schedule: List of schedule strings (can be dates, times, or mixed)

    @rtype: dict
    @return: Dictionary with 'dates' and 'times' keys containing lists of strings
    """
    if not schedule:
        return {"dates": [], "times": []}

    date_strings = []
    time_strings = []

    for s in schedule:
        if not s or not isinstance(s, str):
            continue

        s = s.strip()
        if not s:
            continue

        # Check if it contains date information
        if contains_date_info(s):
            date_strings.append(s)
        # Check if it contains time information (but not date)
        elif contains_time_info(s):
            time_strings.append(s)
        # If neither, default to treating as date string (fallback)
        # This handles edge cases where dateutil might miss something
        else:
            date_strings.append(s)

    return {"dates": date_strings, "times": time_strings}
