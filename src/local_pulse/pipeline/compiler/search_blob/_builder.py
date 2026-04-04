"""SearchBlobBuilder - orchestrates extraction and builds final blob."""

import logging
from collections.abc import Callable
from typing import Any

from local_pulse.pipeline.parsing.date_parser import (
    parse_date_to_iso,
)
from local_pulse.pipeline.parsing.date_parser import (
    parse_multi_day_dates as shared_parse_multi_day_dates,
)

from ._fields import MarkdownFieldExtractor
from ._models import SearchBlob, SearchBlobComponents
from ._recurrence import RecurrenceDetector

logger = logging.getLogger(__name__)

DateToISOCallable = Callable[[str, str | None], str | None]
MultiDayDatesCallable = Callable[[str], list[str]]


class SearchBlobBuilder:
    """
    Builds SearchBlob from Pulse Script markdown.

    Follows Single Responsibility: Orchestrates extraction components.
    Uses Dependency Injection: Accepts extractors as dependencies.
    """

    def __init__(
        self,
        field_extractor: MarkdownFieldExtractor | None = None,
        date_parser: Any | None = None,
        recurrence_detector: RecurrenceDetector | None = None,
        *,
        region: str | None = None,
        date_to_iso: DateToISOCallable | None = None,
        parse_multi_day_dates: MultiDayDatesCallable | None = None,
    ) -> None:
        """
        Initialize with optional dependency injection.

        @param field_extractor: Markdown field extractor
        @param date_parser: Optional legacy adapter with parse_to_iso/parse_multi_day_dates
        @param recurrence_detector: Recurrence pattern detector
        """
        self.field_extractor = field_extractor or MarkdownFieldExtractor()
        if date_parser is not None:
            self._parse_to_iso = date_parser.parse_to_iso
            self._parse_multi_day_dates = date_parser.parse_multi_day_dates
        else:
            self._parse_to_iso = date_to_iso or (
                lambda date_str, time_str=None: parse_date_to_iso(date_str, time_str, region=region)
            )
            self._parse_multi_day_dates = parse_multi_day_dates or (
                lambda date_str: shared_parse_multi_day_dates(date_str, region=region)
            )
        self.recurrence_detector = recurrence_detector or RecurrenceDetector()

    def build(self, pulse_script: str) -> SearchBlob:
        """
        Build SearchBlob from Pulse Script.

        @param pulse_script: Compiled Pulse Script markdown
        @return: SearchBlob with extracted fields
        """
        if not pulse_script or not pulse_script.strip():
            logger.warning("Empty pulse script provided to build search blob")
            return SearchBlob()

        main_content = self.field_extractor.extract_main_content(pulse_script)

        components = self._extract_components(main_content)
        event_datetime, event_datetimes, is_multi_day = self._parse_dates(
            components.date,
            components.time,
        )
        is_recurring, recurrence_pattern = self.recurrence_detector.detect(main_content)

        blob = self._assemble_blob(
            components=components,
            event_datetime=event_datetime,
            event_datetimes=event_datetimes,
            is_multi_day=is_multi_day,
            is_recurring=is_recurring,
            recurrence_pattern=recurrence_pattern,
        )

        logger.info(
            f"\U0001f4cb Extracted search_blob: title='{components.title}', "
            f"venue='{components.venue_info.name}', "
            f"city='{components.venue_city}', "
            f"artists={len(components.artists)}, tags={len(components.tags)}, "
            f"recurring={is_recurring}, multi_day={is_multi_day}"
        )

        return blob

    def _extract_components(self, main_content: str) -> SearchBlobComponents:
        # Extract basic fields
        title = self.field_extractor.extract_title(main_content)
        date = self.field_extractor.extract_field(main_content, "Date")
        time = self.field_extractor.extract_field(main_content, "Time")
        price = self.field_extractor.extract_field(main_content, "Price")
        if not price:
            for alt_field in ("Pricing", "Cost"):
                price = self.field_extractor.extract_field(main_content, alt_field)
                if price:
                    break

        venue_info = self.field_extractor.extract_venue(main_content)
        venue_city = self.field_extractor.extract_city_from_address(venue_info.address)

        artists = self.field_extractor.extract_artists(main_content)
        participants = self.field_extractor.extract_participants(main_content)
        if not artists and participants:
            artists = participants

        tag_groups = self.field_extractor.extract_tag_groups(main_content)
        tags = self.field_extractor.flatten_tag_groups(tag_groups)
        type_tags = tag_groups.get("type_tags", [])
        event_type_field = self.field_extractor.extract_field(main_content, "Event Type")
        type_tags, event_type = self._normalize_type_tags(event_type_field, type_tags)

        ticketing_url = self.field_extractor.extract_ticketing_url(main_content)
        full_text = self.field_extractor.build_full_text(main_content)

        # Append structured fields so the FTS tsvector covers them.
        extras: list[str] = []
        for val in (title, venue_info.name, venue_city, event_type):
            if val and val.strip():
                extras.append(val.strip())
        extras.extend(a.strip() for a in artists if a and a.strip())
        extras.extend(t.strip() for t in tags if t and t.strip())
        if extras:
            suffix = " ".join(extras)
            full_text = f"{full_text} {suffix}" if full_text else suffix

        return SearchBlobComponents(
            title=title,
            date=date,
            time=time,
            price=price,
            venue_info=venue_info,
            venue_city=venue_city,
            artists=artists,
            participants=participants,
            tags=tags,
            tag_groups=tag_groups,
            type_tags=type_tags,
            event_type=event_type,
            ticketing_url=ticketing_url,
            full_text=full_text,
        )

    def _normalize_type_tags(
        self,
        event_type_field: str | None,
        type_tags: list[str],
    ) -> tuple[list[str], str | None]:
        if event_type_field and event_type_field.lower() not in [t.lower() for t in type_tags]:
            type_tags = [event_type_field.lower(), *type_tags]
        event_type = event_type_field or (type_tags[0] if type_tags else None)
        return type_tags, event_type

    def _parse_dates(
        self,
        date: str | None,
        time: str | None,
    ) -> tuple[str | None, list[str], bool]:
        event_datetime = self._parse_to_iso(date, time) if date else None
        event_datetimes = self._parse_multi_day_dates(date) if date else []
        is_multi_day = len(event_datetimes) > 1
        return event_datetime, event_datetimes, is_multi_day

    def _assemble_blob(
        self,
        *,
        components: SearchBlobComponents,
        event_datetime: str | None,
        event_datetimes: list[str],
        is_multi_day: bool,
        is_recurring: bool,
        recurrence_pattern: str | None,
    ) -> SearchBlob:
        return SearchBlob(
            title=components.title,
            date=components.date,
            time=components.time,
            price=components.price,
            event_datetime=event_datetime,
            event_datetimes=event_datetimes,
            venue_name=components.venue_info.name,
            venue_address=components.venue_info.address,
            venue_city=components.venue_city,
            artists=components.artists,
            participants=components.participants or components.artists,
            tags=components.tags,
            genre_tags=components.tag_groups.get("genre_tags", []),
            vibe_tags=components.tag_groups.get("vibe_tags", []),
            style_tags=components.tag_groups.get("style_tags", []),
            mood_tags=components.tag_groups.get("mood_tags", []),
            type_tags=components.type_tags,
            event_type=components.event_type,
            is_recurring=is_recurring,
            recurrence_pattern=recurrence_pattern,
            is_multi_day=is_multi_day,
            ticketing_url=components.ticketing_url,
            full_text=components.full_text,
        )
