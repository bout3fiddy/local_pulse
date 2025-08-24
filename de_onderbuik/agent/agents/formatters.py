"""
Formatting strategies for ResponseFormatterAgent using the Strategy pattern.

This module contains concrete formatter implementations for different formatting styles,
making the system more extensible and maintainable.
"""

import logging
from abc import ABC, abstractmethod
from datetime import datetime
from typing import Dict, Any, List, Optional

# Avoid circular import by defining enums here or importing from a common module
from enum import Enum

class Platform(Enum):
    """Supported platforms with their constraints."""
    WHATSAPP = "whatsapp"
    API = "api"
    SMS = "sms"

class Locale(Enum):
    """Supported locales."""
    EN = "en"
    NL = "nl"

logger = logging.getLogger(__name__)


class BaseFormatter(ABC):
    """Abstract base class for all formatting strategies."""
    
    @abstractmethod
    def format(self, events: List[Dict[str, Any]], platform: Platform, locale: Locale, 
               config: Dict[str, Any], templates: Dict[str, Any], 
               date_parser, template_getter) -> str:
        """
        Format events according to the specific style.
        
        Args:
            events: List of event dictionaries
            platform: Target platform (WhatsApp, API, etc.)
            locale: Target locale (EN, NL, etc.)
            config: Agent configuration
            templates: Localization templates
            date_parser: Function to parse ISO date strings
            template_getter: Function to get localized templates
            
        Returns:
            Formatted message string
        """
        pass


class ListStyleFormatter(BaseFormatter):
    """Formatter for list-style event display."""
    
    def format(self, events: List[Dict[str, Any]], platform: Platform, locale: Locale,
               config: Dict[str, Any], templates: Dict[str, Any],
               date_parser, template_getter) -> str:
        """Format events as a bullet-point list."""
        limit = self._get_platform_limit(platform, config)
        max_events = min(len(events), config['max_events_display'])
        
        # Create header
        plural = 's' if len(events) > 1 else ''
        if locale == Locale.NL:
            plural = 'en' if len(events) > 1 else ''
        
        header_template = template_getter('found_events')
        header = f"*{header_template.format(count=len(events), plural=plural)}*\n\n"
        
        # Format events
        lines = []
        for i, event in enumerate(events[:max_events]):
            date_str = self._format_date_friendly(event.get('startDate', ''), locale, date_parser, template_getter)
            emoji = "📅" if config['use_emojis'] else ""
            venue_emoji = template_getter('venue_prefix') if config['use_emojis'] else ""
            
            line = f"{emoji} *{event.get('eventName', 'Unknown Event')}*\n   {venue_emoji} _{event.get('venue', 'Unknown Venue')}_ • {date_str} • {event.get('price', 'Unknown')}"
            lines.append(line)
        
        content = "\n\n".join(lines)
        
        # Add footer if multiple events
        footer = ""
        if len(events) > 1:
            footer = f"\n\n{template_getter('reply_for_details')}"
        
        # Add "more events" indicator if truncated
        if len(events) > max_events:
            remaining = len(events) - max_events
            more_template = template_getter('and_more')
            footer += f"\n\n{more_template.format(count=remaining)}"
        
        message = header + content + footer
        
        # Truncate if necessary
        return self._truncate_message(message, limit, locale, template_getter)
    
    def _get_platform_limit(self, platform: Platform, config: Dict[str, Any]) -> int:
        """Get character limit for the platform."""
        platform_limits = {
            Platform.WHATSAPP: config['whatsapp_char_limit'],
            Platform.API: config['api_char_limit'],
            Platform.SMS: config['sms_char_limit']
        }
        return platform_limits.get(platform, config['whatsapp_char_limit'])
    
    def _format_date_friendly(self, date_str: str, locale: Locale, date_parser, template_getter) -> str:
        """Convert ISO date to friendly format."""
        if not date_str:
            return "Date TBD"
        
        dt = date_parser(date_str)
        if not dt:
            return "Date TBD"
        
        try:
            now = datetime.now(dt.tzinfo) if dt.tzinfo else datetime.now()
            diff = dt.date() - now.date()
            
            # Today
            if diff.days == 0:
                time_str = self._format_time(dt, locale, template_getter)
                return f"{template_getter('today')} {template_getter('at_time')} {time_str}"
            
            # Tomorrow
            elif diff.days == 1:
                time_str = self._format_time(dt, locale, template_getter)
                return f"{template_getter('tomorrow')} {template_getter('at_time')} {time_str}"
            
            # This week (next 7 days)
            elif 0 < diff.days <= 7:
                weekdays = template_getter('this_week')
                weekday = weekdays[dt.weekday()]
                time_str = self._format_time(dt, locale, template_getter)
                return f"{weekday} {template_getter('at_time')} {time_str}"
            
            # Future dates
            else:
                months = template_getter('months')
                month = months[dt.month - 1]
                time_str = self._format_time(dt, locale, template_getter)
                return f"{month} {dt.day} {template_getter('at_time')} {time_str}"
                
        except Exception as e:
            logger.error(f"Error formatting date {date_str}: {e}")
            return "Date TBD"
    
    def _format_time(self, dt: datetime, locale: Locale, template_getter) -> str:
        """Format time according to locale preferences."""
        # This would need access to config, but for now use 12h format
        return dt.strftime("%I:%M %p").lower()
    
    def _truncate_message(self, message: str, limit: int, locale: Locale, template_getter) -> str:
        """Intelligently truncate message to fit platform limits."""
        if len(message) <= limit:
            return message
        
        # Find the last complete event that fits
        lines = message.split('\n')
        truncated_lines = []
        current_length = 0
        
        # Reserve space for continuation indicator
        continuation = f"\n\n{template_getter('and_more').format(count='X')}"
        reserve_space = len(continuation) + 10  # Extra buffer
        
        for line in lines:
            line_length = len(line) + 1  # +1 for newline
            if current_length + line_length + reserve_space > limit:
                break
            
            truncated_lines.append(line)
            current_length += line_length
        
        if len(truncated_lines) < len(lines):
            # Add continuation indicator
            truncated_message = '\n'.join(truncated_lines)
            # Try to estimate how many events were cut off
            remaining_lines = len(lines) - len(truncated_lines)
            estimated_events = max(1, remaining_lines // 3)  # Rough estimate
            
            continuation = f"\n\n{template_getter('and_more').format(count=estimated_events)}"
            return truncated_message + continuation
        
        return '\n'.join(truncated_lines)


class DetailedStyleFormatter(BaseFormatter):
    """Formatter for detailed-style event display."""
    
    def format(self, events: List[Dict[str, Any]], platform: Platform, locale: Locale,
               config: Dict[str, Any], templates: Dict[str, Any],
               date_parser, template_getter) -> str:
        """Format events with full details."""
        limit = self._get_platform_limit(platform, config)
        max_events = min(len(events), 5)  # Fewer events for detailed view
        
        # Create header
        plural = 's' if len(events) > 1 else ''
        if locale == Locale.NL:
            plural = 'en' if len(events) > 1 else ''
        
        header_template = template_getter('found_events')
        header = f"*{header_template.format(count=len(events), plural=plural)}*\n\n"
        
        # Format events with details
        sections = []
        for i, event in enumerate(events[:max_events]):
            date_str = self._format_date_friendly(event.get('startDate', ''), locale, date_parser, template_getter)
            
            section = f"*{i+1}. {event.get('eventName', 'Unknown Event')}*\n"
            section += f"📍 {event.get('venue', 'Unknown Venue')}\n"
            section += f"📅 {date_str}\n"
            section += f"💰 {event.get('price', 'Unknown')}\n"
            
            # Add category-specific details
            if 'artists' in event:
                section += f"🎵 {event['artists']}\n"
            elif 'teams' in event:
                section += f"⚽ {event['teams']}\n"
            elif 'topic' in event:
                section += f"💼 {event['topic']}\n"
            
            # Add description if available
            description = event.get('description', '')
            if description:
                section += f"ℹ️ {description}\n"
            
            sections.append(section)
        
        content = "\n".join(sections)
        
        # Add "more events" indicator if truncated
        footer = ""
        if len(events) > max_events:
            remaining = len(events) - max_events
            more_template = template_getter('and_more')
            footer = f"\n{more_template.format(count=remaining)}"
        
        message = header + content + footer
        
        # Truncate if necessary
        return self._truncate_message(message, limit, locale, template_getter)
    
    def _get_platform_limit(self, platform: Platform, config: Dict[str, Any]) -> int:
        """Get character limit for the platform."""
        platform_limits = {
            Platform.WHATSAPP: config['whatsapp_char_limit'],
            Platform.API: config['api_char_limit'],
            Platform.SMS: config['sms_char_limit']
        }
        return platform_limits.get(platform, config['whatsapp_char_limit'])
    
    def _format_date_friendly(self, date_str: str, locale: Locale, date_parser, template_getter) -> str:
        """Convert ISO date to friendly format."""
        if not date_str:
            return "Date TBD"
        
        dt = date_parser(date_str)
        if not dt:
            return "Date TBD"
        
        try:
            now = datetime.now(dt.tzinfo) if dt.tzinfo else datetime.now()
            diff = dt.date() - now.date()
            
            # Today
            if diff.days == 0:
                time_str = self._format_time(dt, locale, template_getter)
                return f"{template_getter('today')} {template_getter('at_time')} {time_str}"
            
            # Tomorrow
            elif diff.days == 1:
                time_str = self._format_time(dt, locale, template_getter)
                return f"{template_getter('tomorrow')} {template_getter('at_time')} {time_str}"
            
            # This week (next 7 days)
            elif 0 < diff.days <= 7:
                weekdays = template_getter('this_week')
                weekday = weekdays[dt.weekday()]
                time_str = self._format_time(dt, locale, template_getter)
                return f"{weekday} {template_getter('at_time')} {time_str}"
            
            # Future dates
            else:
                months = template_getter('months')
                month = months[dt.month - 1]
                time_str = self._format_time(dt, locale, template_getter)
                return f"{month} {dt.day} {template_getter('at_time')} {time_str}"
                
        except Exception as e:
            logger.error(f"Error formatting date {date_str}: {e}")
            return "Date TBD"
    
    def _format_time(self, dt: datetime, locale: Locale, template_getter) -> str:
        """Format time according to locale preferences."""
        return dt.strftime("%I:%M %p").lower()
    
    def _truncate_message(self, message: str, limit: int, locale: Locale, template_getter) -> str:
        """Intelligently truncate message to fit platform limits."""
        if len(message) <= limit:
            return message
        
        # Find the last complete event that fits
        lines = message.split('\n')
        truncated_lines = []
        current_length = 0
        
        # Reserve space for continuation indicator
        continuation = f"\n\n{template_getter('and_more').format(count='X')}"
        reserve_space = len(continuation) + 10  # Extra buffer
        
        for line in lines:
            line_length = len(line) + 1  # +1 for newline
            if current_length + line_length + reserve_space > limit:
                break
            
            truncated_lines.append(line)
            current_length += line_length
        
        if len(truncated_lines) < len(lines):
            # Add continuation indicator
            truncated_message = '\n'.join(truncated_lines)
            # Try to estimate how many events were cut off
            remaining_lines = len(lines) - len(truncated_lines)
            estimated_events = max(1, remaining_lines // 3)  # Rough estimate
            
            continuation = f"\n\n{template_getter('and_more').format(count=estimated_events)}"
            return truncated_message + continuation
        
        return '\n'.join(truncated_lines)


class CompactStyleFormatter(BaseFormatter):
    """Formatter for compact-style event display."""
    
    def format(self, events: List[Dict[str, Any]], platform: Platform, locale: Locale,
               config: Dict[str, Any], templates: Dict[str, Any],
               date_parser, template_getter) -> str:
        """Format events as one-line entries."""
        limit = self._get_platform_limit(platform, config)
        max_events = min(len(events), config['max_events_display'])
        
        # Create header
        plural = 's' if len(events) > 1 else ''
        if locale == Locale.NL:
            plural = 'en' if len(events) > 1 else ''
        
        header_template = template_getter('found_events')
        header = f"*{header_template.format(count=len(events), plural=plural)}*\n\n"
        
        # Format events compactly
        lines = []
        for i, event in enumerate(events[:max_events]):
            date_str = self._format_date_compact(event.get('startDate', ''), locale, date_parser, template_getter)
            line = f"{i+1}. *{event.get('eventName', 'Unknown')[:30]}* - {event.get('venue', 'Unknown')[:20]} - {date_str} - {event.get('price', '?')}"
            lines.append(line)
        
        content = "\n".join(lines)
        
        # Add "more events" indicator if truncated
        footer = ""
        if len(events) > max_events:
            remaining = len(events) - max_events
            more_template = template_getter('and_more')
            footer = f"\n\n{more_template.format(count=remaining)}"
        
        message = header + content + footer
        
        # Truncate if necessary
        return self._truncate_message(message, limit, locale, template_getter)
    
    def _get_platform_limit(self, platform: Platform, config: Dict[str, Any]) -> int:
        """Get character limit for the platform."""
        platform_limits = {
            Platform.WHATSAPP: config['whatsapp_char_limit'],
            Platform.API: config['api_char_limit'],
            Platform.SMS: config['sms_char_limit']
        }
        return platform_limits.get(platform, config['whatsapp_char_limit'])
    
    def _format_date_compact(self, date_str: str, locale: Locale, date_parser, template_getter) -> str:
        """Format date in compact form."""
        if not date_str:
            return "TBD"
        
        dt = date_parser(date_str)
        if not dt:
            return "TBD"
        
        try:
            now = datetime.now(dt.tzinfo) if dt.tzinfo else datetime.now()
            diff = dt.date() - now.date()
            
            if diff.days == 0:
                return template_getter('today')
            elif diff.days == 1:
                return template_getter('tomorrow')
            elif 0 < diff.days <= 7:
                weekdays = template_getter('this_week')
                return weekdays[dt.weekday()][:3]  # Abbreviated
            else:
                months = template_getter('months')
                month = months[dt.month - 1]
                return f"{month} {dt.day}"
                
        except Exception as e:
            logger.error(f"Error formatting compact date {date_str}: {e}")
            return "TBD"
    
    def _truncate_message(self, message: str, limit: int, locale: Locale, template_getter) -> str:
        """Intelligently truncate message to fit platform limits."""
        if len(message) <= limit:
            return message
        
        # Find the last complete event that fits
        lines = message.split('\n')
        truncated_lines = []
        current_length = 0
        
        # Reserve space for continuation indicator
        continuation = f"\n\n{template_getter('and_more').format(count='X')}"
        reserve_space = len(continuation) + 10  # Extra buffer
        
        for line in lines:
            line_length = len(line) + 1  # +1 for newline
            if current_length + line_length + reserve_space > limit:
                break
            
            truncated_lines.append(line)
            current_length += line_length
        
        if len(truncated_lines) < len(lines):
            # Add continuation indicator
            truncated_message = '\n'.join(truncated_lines)
            # Try to estimate how many events were cut off
            remaining_lines = len(lines) - len(truncated_lines)
            estimated_events = max(1, remaining_lines // 3)  # Rough estimate
            
            continuation = f"\n\n{template_getter('and_more').format(count=estimated_events)}"
            return truncated_message + continuation
        
        return '\n'.join(truncated_lines)


class GroupedStyleFormatter(BaseFormatter):
    """Formatter for grouped-style event display."""
    
    def format(self, events: List[Dict[str, Any]], platform: Platform, locale: Locale,
               config: Dict[str, Any], templates: Dict[str, Any],
               date_parser, template_getter) -> str:
        """Format events grouped by date."""
        limit = self._get_platform_limit(platform, config)
        
        # Group events by date
        groups = {}
        for event in events:
            date_key = self._get_date_key(event.get('startDate', ''), date_parser)
            if date_key not in groups:
                groups[date_key] = []
            groups[date_key].append(event)
        
        # Sort groups by date
        sorted_groups = sorted(groups.items())
        
        # Create header
        plural = 's' if len(events) > 1 else ''
        if locale == Locale.NL:
            plural = 'en' if len(events) > 1 else ''
        
        header_template = template_getter('found_events')
        header = f"*{header_template.format(count=len(events), plural=plural)}*\n\n"
        
        # Format groups
        sections = []
        events_shown = 0
        max_events = config['max_events_display']
        
        for date_key, group_events in sorted_groups:
            if events_shown >= max_events:
                break
            
            date_header = f"*{self._format_date_friendly(group_events[0].get('startDate', ''), locale, date_parser, template_getter)}*\n"
            
            event_lines = []
            for event in group_events:
                if events_shown >= max_events:
                    break
                
                time_str = self._format_time_only(event.get('startDate', ''), locale, date_parser, template_getter)
                line = f"• {event.get('eventName', 'Unknown')[:40]} - {event.get('venue', 'Unknown')[:25]} ({time_str})"
                event_lines.append(line)
                events_shown += 1
            
            if event_lines:
                sections.append(date_header + "\n".join(event_lines))
        
        content = "\n\n".join(sections)
        
        # Add "more events" indicator if truncated
        footer = ""
        if len(events) > events_shown:
            remaining = len(events) - events_shown
            more_template = template_getter('and_more')
            footer = f"\n\n{more_template.format(count=remaining)}"
        
        message = header + content + footer
        
        # Truncate if necessary
        return self._truncate_message(message, limit, locale, template_getter)
    
    def _get_platform_limit(self, platform: Platform, config: Dict[str, Any]) -> int:
        """Get character limit for the platform."""
        platform_limits = {
            Platform.WHATSAPP: config['whatsapp_char_limit'],
            Platform.API: config['api_char_limit'],
            Platform.SMS: config['sms_char_limit']
        }
        return platform_limits.get(platform, config['whatsapp_char_limit'])
    
    def _get_date_key(self, date_str: str, date_parser) -> str:
        """Get a sortable date key for grouping."""
        if not date_str:
            return "9999-12-31"  # Sort unknown dates last
        
        dt = date_parser(date_str)
        if not dt:
            return "9999-12-31"
        
        return dt.strftime("%Y-%m-%d")
    
    def _format_date_friendly(self, date_str: str, locale: Locale, date_parser, template_getter) -> str:
        """Convert ISO date to friendly format."""
        if not date_str:
            return "Date TBD"
        
        dt = date_parser(date_str)
        if not dt:
            return "Date TBD"
        
        try:
            now = datetime.now(dt.tzinfo) if dt.tzinfo else datetime.now()
            diff = dt.date() - now.date()
            
            # Today
            if diff.days == 0:
                time_str = self._format_time(dt, locale, template_getter)
                return f"{template_getter('today')} {template_getter('at_time')} {time_str}"
            
            # Tomorrow
            elif diff.days == 1:
                time_str = self._format_time(dt, locale, template_getter)
                return f"{template_getter('tomorrow')} {template_getter('at_time')} {time_str}"
            
            # This week (next 7 days)
            elif 0 < diff.days <= 7:
                weekdays = template_getter('this_week')
                weekday = weekdays[dt.weekday()]
                time_str = self._format_time(dt, locale, template_getter)
                return f"{weekday} {template_getter('at_time')} {time_str}"
            
            # Future dates
            else:
                months = template_getter('months')
                month = months[dt.month - 1]
                time_str = self._format_time(dt, locale, template_getter)
                return f"{month} {dt.day} {template_getter('at_time')} {time_str}"
                
        except Exception as e:
            logger.error(f"Error formatting date {date_str}: {e}")
            return "Date TBD"
    
    def _format_time(self, dt: datetime, locale: Locale, template_getter) -> str:
        """Format time according to locale preferences."""
        return dt.strftime("%I:%M %p").lower()
    
    def _format_time_only(self, date_str: str, locale: Locale, date_parser, template_getter) -> str:
        """Extract and format only the time portion."""
        if not date_str:
            return "TBD"
        
        dt = date_parser(date_str)
        if not dt:
            return "TBD"
        
        return self._format_time(dt, locale, template_getter)
    
    def _truncate_message(self, message: str, limit: int, locale: Locale, template_getter) -> str:
        """Intelligently truncate message to fit platform limits."""
        if len(message) <= limit:
            return message
        
        # Find the last complete event that fits
        lines = message.split('\n')
        truncated_lines = []
        current_length = 0
        
        # Reserve space for continuation indicator
        continuation = f"\n\n{template_getter('and_more').format(count='X')}"
        reserve_space = len(continuation) + 10  # Extra buffer
        
        for line in lines:
            line_length = len(line) + 1  # +1 for newline
            if current_length + line_length + reserve_space > limit:
                break
            
            truncated_lines.append(line)
            current_length += line_length
        
        if len(truncated_lines) < len(lines):
            # Add continuation indicator
            truncated_message = '\n'.join(truncated_lines)
            # Try to estimate how many events were cut off
            remaining_lines = len(lines) - len(truncated_lines)
            estimated_events = max(1, remaining_lines // 3)  # Rough estimate
            
            continuation = f"\n\n{template_getter('and_more').format(count=estimated_events)}"
            return truncated_message + continuation
        
        return '\n'.join(truncated_lines)
