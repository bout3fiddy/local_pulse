"""
ResponseFormatterAgent implementation for sophisticated message formatting.

This agent creates user-friendly, platform-optimized messages with proper length validation,
multiple formatting styles, localization support, and intelligent truncation.

Refactored with:
- Externalized templates in YAML files
- Consolidated date parsing utility
- Strategy pattern for formatting styles
"""

import os
import yaml
import logging
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional, Union
from enum import Enum

from de_onderbuik.agent.core.base_agent import BaseAgent
from de_onderbuik.agent.core.protocols import AgentTask, AgentResult, TaskStatus
from de_onderbuik.agent.agents.formatters import (
    BaseFormatter, ListStyleFormatter, DetailedStyleFormatter,
    CompactStyleFormatter, GroupedStyleFormatter, Platform, Locale
)

logger = logging.getLogger(__name__)


class FormatStyle(Enum):
    """Available formatting styles."""
    LIST = "list"
    DETAILED = "detailed"
    COMPACT = "compact"
    GROUPED = "grouped"





class ResponseFormatterAgent(BaseAgent):
    """
    Agent for sophisticated message formatting with platform optimization.
    
    Provides multiple formatting styles, intelligent truncation, localization support,
    and platform-specific optimizations for user-friendly message delivery.
    """
    
    def __init__(self, config: Optional[Dict[str, Any]] = None):
        """Initialize the ResponseFormatterAgent with configuration."""
        super().__init__()
        
        # Configuration with defaults
        default_config = {
            'whatsapp_char_limit': 4096,
            'api_char_limit': 8192,
            'sms_char_limit': 160,
            'max_events_display': 10,
            'use_emojis': True,
            'default_locale': 'en',
            'date_format_24h': False
        }
        self._config = default_config.copy()
        if config:
            self._config.update(config)
        
        # Platform constraints
        self._platform_limits = {
            Platform.WHATSAPP: self._config['whatsapp_char_limit'],
            Platform.API: self._config['api_char_limit'],
            Platform.SMS: self._config['sms_char_limit']
        }
        
        # Load localization templates from YAML files
        self._templates = self._load_templates()
        
        # Error message templates
        self._error_templates = {
            'no_results': 'error_no_results',
            'invalid_query': 'error_invalid_query',
            'system_error': 'error_system'
        }
        
        # Initialize formatting strategies (Strategy pattern)
        self._formatters = {
            FormatStyle.LIST: ListStyleFormatter(),
            FormatStyle.DETAILED: DetailedStyleFormatter(),
            FormatStyle.COMPACT: CompactStyleFormatter(),
            FormatStyle.GROUPED: GroupedStyleFormatter()
        }
    
    @property
    def agent_type(self) -> str:
        """Return the agent type identifier."""
        return "response_formatter"
    
    @property
    def capabilities(self) -> List[str]:
        """Return the list of capabilities this agent supports."""
        return [
            "format_data_for_whatsapp",
            "format_data_for_api", 
            "format_error_message"
        ]
    
    @property
    def max_context_tokens(self) -> int:
        """Return the maximum context tokens this agent can handle."""
        return 8000  # Higher limit for formatting large event lists
    
    def _load_templates(self) -> Dict[Locale, Dict[str, Any]]:
        """Load localization templates from YAML files."""
        templates = {}
        
        # Get the directory where this file is located
        current_dir = os.path.dirname(os.path.abspath(__file__))
        locales_dir = os.path.join(current_dir, '..', '..', 'locales')
        
        for locale in Locale:
            locale_file = os.path.join(locales_dir, f"{locale.value}.yaml")
            try:
                with open(locale_file, 'r', encoding='utf-8') as f:
                    templates[locale] = yaml.safe_load(f)
                logger.debug(f"Loaded templates for locale: {locale.value}")
            except FileNotFoundError:
                logger.error(f"Template file not found: {locale_file}")
                # Fallback to minimal English templates
                templates[locale] = {
                    'no_results': "No events found",
                    'found_events': "Found {count} event{plural}:",
                    'today': "Today",
                    'tomorrow': "Tomorrow"
                }
            except Exception as e:
                logger.error(f"Error loading templates for {locale.value}: {e}")
                templates[locale] = {}
        
        return templates
    
    def _parse_iso_date(self, date_str: str) -> Optional[datetime]:
        """
        Parse ISO date string into timezone-aware datetime object.
        
        Consolidates all date parsing logic into a single, robust utility.
        """
        if not date_str:
            return None
        
        try:
            # Modern datetime.fromisoformat handles the 'Z' suffix correctly
            return datetime.fromisoformat(date_str.replace('Z', '+00:00'))
        except (ValueError, TypeError) as e:
            logger.warning(f"Could not parse date string: {date_str} - {e}")
            return None
    
    def _get_template(self, locale: Locale, key: str) -> Any:
        """Get localized template string or data."""
        return self._templates.get(locale, self._templates.get(Locale.EN, {})).get(key, key)
    
    async def _execute_internal(self, task: AgentTask) -> AgentResult:
        """
        Execute the response formatting task.
        
        Args:
            task: The task containing formatting parameters
            
        Returns:
            AgentResult with formatted message
        """
        try:
            payload = task.payload
            capability = task.capability
            
            # Validate required parameters
            if capability not in self.capabilities:
                return self._create_result(
                    task, TaskStatus.FAILURE,
                    error=f"Unsupported capability: {capability}"
                )
            
            # Route to appropriate formatting method
            if capability == "format_data_for_whatsapp":
                result = self._format_whatsapp_message(payload)
            elif capability == "format_data_for_api":
                result = self._format_api_response(payload)
            elif capability == "format_error_message":
                result = self._format_error_message(payload)
            else:
                return self._create_result(
                    task, TaskStatus.FAILURE,
                    error=f"Unknown capability: {capability}"
                )
            
            return self._create_result(
                task, TaskStatus.SUCCESS,
                result={'formatted_message': result}
            )
            
        except Exception as e:
            logger.error(f"Response formatting failed: {str(e)}")
            return self._create_result(
                task, TaskStatus.FAILURE,
                error=f"Response formatting failed: {str(e)}",
                error_type=type(e).__name__
            )
    
    def _format_whatsapp_message(self, payload: Dict[str, Any]) -> str:
        """
        Format events for WhatsApp with platform-specific optimizations.
        
        Uses Strategy pattern to delegate formatting to appropriate formatter.
        
        Args:
            payload: Dictionary containing events, style, and locale
            
        Returns:
            Formatted WhatsApp message
        """
        events = payload.get('events', [])
        style = FormatStyle(payload.get('style', 'list'))
        locale = Locale(payload.get('locale', self._config['default_locale']))
        
        if not events:
            return self._get_template(locale, 'no_results')
        
        # Select the appropriate formatting strategy
        formatter = self._formatters.get(style, self._formatters[FormatStyle.LIST])
        
        # Execute the formatting strategy
        return formatter.format(
            events=events,
            platform=Platform.WHATSAPP,
            locale=locale,
            config=self._config,
            templates=self._templates,
            date_parser=self._parse_iso_date,
            template_getter=lambda key: self._get_template(locale, key)
        )
    
    def _format_api_response(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        """
        Format events for API response with structured data.
        
        Args:
            payload: Dictionary containing events and metadata
            
        Returns:
            Structured API response
        """
        events = payload.get('events', [])
        metadata = payload.get('metadata', {})
        
        return {
            'events': events,
            'count': len(events),
            'metadata': metadata,
            'formatted_at': datetime.now().isoformat(),
            'has_more': metadata.get('next_page_token') is not None
        }
    
    def _format_error_message(self, payload: Dict[str, Any]) -> str:
        """
        Format error messages with helpful suggestions.
        
        Args:
            payload: Dictionary containing error_type, context, and locale
            
        Returns:
            Formatted error message
        """
        error_type = payload.get('error_type', 'system_error')
        context = payload.get('context', {})
        locale = Locale(payload.get('locale', self._config['default_locale']))
        
        template_key = self._error_templates.get(error_type, 'error_system')
        template = self._get_template(locale, template_key)
        
        # Format template with context
        if 'query' in context:
            template = template.format(query=context['query'])
        
        return template
    
    def _format_date_friendly(self, date_str: str, locale: Locale) -> str:
        """Convert ISO date to friendly format using consolidated date parser."""
        dt = self._parse_iso_date(date_str)
        if not dt:
            return "Date TBD"
        
        try:
            now = datetime.now(dt.tzinfo) if dt.tzinfo else datetime.now()
            diff = dt.date() - now.date()
            
            # Today
            if diff.days == 0:
                time_str = self._format_time(dt, locale)
                return f"{self._get_template(locale, 'today')} {self._get_template(locale, 'at_time')} {time_str}"
            
            # Tomorrow
            elif diff.days == 1:
                time_str = self._format_time(dt, locale)
                return f"{self._get_template(locale, 'tomorrow')} {self._get_template(locale, 'at_time')} {time_str}"
            
            # This week (next 7 days)
            elif 0 < diff.days <= 7:
                weekdays = self._get_template(locale, 'this_week')
                weekday = weekdays[dt.weekday()]
                time_str = self._format_time(dt, locale)
                return f"{weekday} {self._get_template(locale, 'at_time')} {time_str}"
            
            # Future dates
            else:
                months = self._get_template(locale, 'months')
                month = months[dt.month - 1]
                time_str = self._format_time(dt, locale)
                return f"{month} {dt.day} {self._get_template(locale, 'at_time')} {time_str}"
                
        except Exception as e:
            logger.error(f"Error formatting date {date_str}: {e}")
            return "Date TBD"
    
    def _format_time(self, dt: datetime, locale: Locale) -> str:
        """Format time according to locale preferences."""
        if self._config['date_format_24h']:
            return dt.strftime("%H:%M")
        else:
            return dt.strftime("%I:%M %p").lower()
    
    def _count_unicode_chars(self, text: str) -> int:
        """Count Unicode characters correctly."""
        return len(text)

    def get_formatting_metrics(self) -> Dict[str, Any]:
        """Get formatting-specific metrics."""
        return {
            'supported_platforms': [p.value for p in Platform],
            'supported_locales': [l.value for l in Locale],
            'supported_styles': [s.value for s in FormatStyle],
            'platform_limits': {p.value: limit for p, limit in self._platform_limits.items()},
            'config': self._config
        }
