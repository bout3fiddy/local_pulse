"""Recurrence pattern detection for events."""

from local_pulse.shared.locale_data import (
    get_weekday_number,
    normalize_recurrence_keyword,
)

from ._regex import SearchBlobRegex


class RecurrenceDetector:
    """
    Detects recurring event patterns in content.

    Supports multiple languages for weekday names and recurrence keywords
    via the locale_data module.
    """

    WEEKDAY_NAMES = (
        "monday",
        "tuesday",
        "wednesday",
        "thursday",
        "friday",
        "saturday",
        "sunday",
    )

    # English patterns for quick matching.
    WEEKDAY_PATTERN = SearchBlobRegex.RECURRING_WEEKDAY_PATTERN
    FREQUENCY_PATTERN = SearchBlobRegex.RECURRING_FREQUENCY_PATTERN

    def detect(self, content: str) -> tuple[bool, str | None]:
        """
        Detect if content describes a recurring event.

        Supports multiple languages for weekday detection.

        @return: Tuple of (is_recurring, pattern_name)
        """
        # First try English "every X" pattern
        match = self.WEEKDAY_PATTERN.search(content)
        if match:
            return True, f"every_{match.group(1).lower()}"

        # Try frequency patterns
        match = self.FREQUENCY_PATTERN.search(content)
        if match:
            return True, match.group(1).lower()

        # Check for multilingual weekday names with recurrence keywords
        content_lower = content.lower()
        words = content_lower.split()

        # Look for recurrence keywords in any language
        for word_index, word in enumerate(words):
            normalized = normalize_recurrence_keyword(word)
            if normalized == "every":
                # Look for weekday name after "every" equivalent
                for following_word in words[word_index + 1 : word_index + 3]:
                    weekday_num = get_weekday_number(following_word)
                    if weekday_num is not None:
                        return True, f"every_{self.WEEKDAY_NAMES[weekday_num]}"
            elif normalized in ("weekly", "bi-weekly", "monthly"):
                return True, normalized

        return False, None
