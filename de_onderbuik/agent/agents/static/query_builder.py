"""
QueryBuilderAgent implementation for translating natural language queries into Firestore queries.

This agent handles comprehensive date parsing, location extraction, and query validation
to convert user queries into structured Firestore query objects.
"""

import re
import json
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional, Tuple
from calendar import monthrange

from de_onderbuik.agent.core.base_agent import BaseAgent
from de_onderbuik.agent.core.protocols import AgentTask, AgentResult, TaskStatus


class QueryBuilderAgent(BaseAgent):
    """
    Agent that translates natural language queries into structured Firestore queries.
    
    Supports comprehensive date parsing, location extraction, keyword detection,
    price filtering, and query validation for the enriched_events collection.
    """
    
    def __init__(self):
        """Initialize the QueryBuilderAgent with parsing patterns and field mappings."""
        super().__init__()
        
        # Firestore schema configuration - centralized field mappings
        self._firestore_schema = {
            'collection': 'enriched_events',
            'common_fields': {
                'category': 'category',
                'start_date': 'startDate',
                'venue_name': 'venue_name',
                'venue_address': 'venue_address',
                'price': 'price',
                'event_name': 'eventName',
                'description': 'description',
                'tags': 'tags'
            },
            'category_specific_fields': {
                'music': {
                    'artist_names': 'all_artist_names',
                    'genres': 'all_genres',
                    'main_artist': 'main_artist_name'
                },
                'sports': {
                    'home_team': 'home_team_name',
                    'away_team': 'away_team_name',
                    'sport_type': 'sport_type',
                    'league': 'league_name'
                },
                'conference': {
                    'topic': 'conference_topic',
                    'speakers': 'speakers',
                    'track': 'track_name'
                }
            },
            'default_order_by': 'startDate',
            'default_limit': 10,
            'max_limit': 50
        }
        
        # Date parsing patterns
        self._date_patterns = {
            'tonight': r'\b(tonight|today)\b',
            'tomorrow': r'\btomorrow\b',
            'this_weekend': r'\bthis\s+weekend\b',
            'next_week': r'\bnext\s+week\b',
            'this_month': r'\bthis\s+month\b',
            'next_month': r'\bnext\s+month\b',
            'this_year': r'\bthis\s+year\b',
        }
        
        # Month name patterns
        self._month_patterns = {
            'january': 1, 'february': 2, 'march': 3, 'april': 4,
            'may': 5, 'june': 6, 'july': 7, 'august': 8,
            'september': 9, 'october': 10, 'november': 11, 'december': 12,
            'jan': 1, 'feb': 2, 'mar': 3, 'apr': 4, 'jun': 6,
            'jul': 7, 'aug': 8, 'sep': 9, 'oct': 10, 'nov': 11, 'dec': 12
        }
        
        # Location patterns
        self._location_patterns = [
            r'\bat\s+([A-Z][a-zA-Z]+(?:\s+[A-Z][a-zA-Z]+)*)',  # "at Paradiso"
            r'\bin\s+([A-Z][a-zA-Z]+(?:\s+[A-Z][a-zA-Z]+)*)',  # "in Amsterdam"
            r'\bvenue[:\s]+([A-Z][a-zA-Z]+(?:\s+[A-Z][a-zA-Z]+)*)',  # "venue: TivoliVredenburg"
        ]
        
        # Price patterns
        self._price_patterns = {
            'free': r'\b(free|gratis)\b',
            'under': r'\bunder\s+€?(\d+)',
            'above': r'\babove\s+€?(\d+)',
            'below': r'\bbelow\s+€?(\d+)',
            'over': r'\bover\s+€?(\d+)',
        }
        
        # Result limit patterns
        self._limit_patterns = [
            r'\b(top|first)\s+(\d+)\b',
            r'\b(\d+)\s+(events?|results?)\b',
        ]
        
        # Category patterns
        self._category_patterns = {
            'music': [
                r'\b(music|concert|band|artist|gig|show|bands)\b',
                r'\b(rock|pop|jazz|classical|electronic|hip.?hop|metal|folk)\b',
            ],
            'sports': [
                r'\b(sports?|game|match|football|soccer|basketball|tennis|hockey)\b',
                r'\b(team|championship|tournament|league)\b',
            ],
            'conference': [
                r'\b(conference|summit|workshop|seminar|meetup|talk|conferences)\b',
                r'\b(tech|technology|ai|business|startup)\b',
            ],
        }
        
        # Valid Firestore operators
        self._valid_operators = ['==', '!=', '<', '<=', '>', '>=', 'array_contains', 'in']
    
    @property
    def agent_type(self) -> str:
        """Return the agent type identifier."""
        return "query_builder"
    
    @property
    def capabilities(self) -> List[str]:
        """Return the list of capabilities this agent supports."""
        return [
            "build_query",  # Primary capability expected by orchestrator
            "parse_natural_language_query",
            "generate_firestore_query", 
            "validate_query"
        ]
    
    @property
    def max_context_tokens(self) -> int:
        """Return the maximum context tokens this agent can handle."""
        return 100
    
    async def _execute_internal(self, task: AgentTask) -> AgentResult:
        """
        Execute the query building task.
        
        Args:
            task: The task containing the natural language query
            
        Returns:
            AgentResult with structured Firestore query or error
        """
        try:
            query_text = task.payload.get('query', '').strip()
            
            if not query_text:
                return self._create_result(
                    task, TaskStatus.FAILURE,
                    error="Empty query provided"
                )
            
            # Parse the natural language query
            parsed_components = self._parse_query(query_text)
            
            # Generate Firestore query
            firestore_query = self._generate_firestore_query(parsed_components)
            
            # Validate the generated query
            validation_result = self._validate_query(firestore_query)
            if not validation_result['valid']:
                return self._create_result(
                    task, TaskStatus.FAILURE,
                    error=f"Invalid query generated: {validation_result['error']}"
                )
            
            # Convert datetime objects to ISO strings for JSON serialization
            serializable_components = self._make_serializable(parsed_components)
            
            return self._create_result(
                task, TaskStatus.SUCCESS,
                result={
                    'firestore_query': firestore_query,
                    'parsed_components': serializable_components,
                    'query_text': query_text
                }
            )
            
        except Exception as e:
            return self._create_result(
                task, TaskStatus.FAILURE,
                error=f"Query building failed: {str(e)}",
                error_type=type(e).__name__
            )
    
    def _parse_query(self, query_text: str) -> Dict[str, Any]:
        """
        Parse natural language query into structured components.
        
        Args:
            query_text: The natural language query string
            
        Returns:
            Dictionary containing parsed components
        """
        query_lower = query_text.lower()
        components = {
            'dates': [],
            'locations': [],
            'categories': [],
            'keywords': [],
            'price_filters': [],
            'limit': 10,
            'original_query': query_text
        }
        
        # Parse dates
        components['dates'] = self._parse_dates(query_lower)
        
        # Parse locations
        components['locations'] = self._parse_locations(query_text)
        
        # Parse categories
        components['categories'] = self._parse_categories(query_lower)
        
        # Parse price filters
        components['price_filters'] = self._parse_price_filters(query_lower)
        
        # Parse result limits
        components['limit'] = self._parse_limit(query_lower)
        
        # Extract remaining keywords
        components['keywords'] = self._extract_keywords(query_text, components)
        
        return components
    
    def _parse_dates(self, query_text: str) -> List[Dict[str, Any]]:
        """Parse date-related expressions from query text."""
        dates = []
        now = datetime.now()
        
        # Check for relative date patterns
        for date_type, pattern in self._date_patterns.items():
            if re.search(pattern, query_text, re.IGNORECASE):
                date_range = self._get_date_range(date_type, now)
                if date_range:
                    dates.append({
                        'type': date_type,
                        'start': date_range[0],
                        'end': date_range[1]
                    })
        
        # Check for month names
        for month_name, month_num in self._month_patterns.items():
            pattern = rf'\b{month_name}\b'
            if re.search(pattern, query_text, re.IGNORECASE):
                year = now.year
                # Handle year rollover for past months
                if month_num < now.month:
                    year += 1
                
                start_date = datetime(year, month_num, 1)
                _, last_day = monthrange(year, month_num)
                end_date = datetime(year, month_num, last_day, 23, 59, 59)
                
                dates.append({
                    'type': 'month',
                    'month': month_name,
                    'start': start_date,
                    'end': end_date
                })
        
        return dates
    
    def _get_date_range(self, date_type: str, now: datetime) -> Optional[Tuple[datetime, datetime]]:
        """Get date range for relative date expressions."""
        if date_type == 'tonight':
            start = now.replace(hour=0, minute=0, second=0, microsecond=0)
            end = now.replace(hour=23, minute=59, second=59, microsecond=999999)
            return (start, end)
        
        elif date_type == 'tomorrow':
            tomorrow = now + timedelta(days=1)
            start = tomorrow.replace(hour=0, minute=0, second=0, microsecond=0)
            end = tomorrow.replace(hour=23, minute=59, second=59, microsecond=999999)
            return (start, end)
        
        elif date_type == 'this_weekend':
            # Find next Friday-Sunday
            days_until_friday = (4 - now.weekday()) % 7
            if days_until_friday == 0 and now.hour >= 18:  # If it's Friday evening
                days_until_friday = 7
            
            friday = now + timedelta(days=days_until_friday)
            sunday = friday + timedelta(days=2)
            
            start = friday.replace(hour=0, minute=0, second=0, microsecond=0)
            end = sunday.replace(hour=23, minute=59, second=59, microsecond=999999)
            return (start, end)
        
        elif date_type == 'next_week':
            # Find next Monday
            days_until_monday = (7 - now.weekday()) % 7
            if days_until_monday == 0:
                days_until_monday = 7
            
            monday = now + timedelta(days=days_until_monday)
            sunday = monday + timedelta(days=6)
            
            start = monday.replace(hour=0, minute=0, second=0, microsecond=0)
            end = sunday.replace(hour=23, minute=59, second=59, microsecond=999999)
            return (start, end)
        
        elif date_type == 'this_month':
            start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
            _, last_day = monthrange(now.year, now.month)
            end = now.replace(day=last_day, hour=23, minute=59, second=59, microsecond=999999)
            return (start, end)
        
        elif date_type == 'next_month':
            if now.month == 12:
                next_month = now.replace(year=now.year + 1, month=1, day=1)
            else:
                next_month = now.replace(month=now.month + 1, day=1)
            
            start = next_month.replace(hour=0, minute=0, second=0, microsecond=0)
            _, last_day = monthrange(next_month.year, next_month.month)
            end = next_month.replace(day=last_day, hour=23, minute=59, second=59, microsecond=999999)
            return (start, end)
        
        elif date_type == 'this_year':
            start = now.replace(month=1, day=1, hour=0, minute=0, second=0, microsecond=0)
            end = now.replace(month=12, day=31, hour=23, minute=59, second=59, microsecond=999999)
            return (start, end)
        
        return None
    
    def _parse_locations(self, query_text: str) -> List[str]:
        """Parse location references from query text using robust, case-insensitive patterns."""
        locations = []
        
        # Simplified, case-insensitive patterns with common stop words
        stop_words = {'tonight', 'tomorrow', 'today', 'this', 'next', 'week', 'weekend', 
                     'month', 'year', 'and', 'or', 'under', 'above', 'free', 'shows', 
                     'events', 'concerts', 'games', 'matches'}
        
        patterns = [
            (r'\bat\s+([a-zA-Z]+(?:\s+[a-zA-Z]+)*)', 'at'),
            (r'\bin\s+([a-zA-Z]+(?:\s+[a-zA-Z]+)*)', 'in'),
            (r'\bvenue[:\s]+([a-zA-Z]+(?:\s+[a-zA-Z]+)*)', 'venue'),
        ]
        
        for pattern, pattern_type in patterns:
            matches = re.findall(pattern, query_text, re.IGNORECASE)
            for match in matches:
                # Clean and validate the location
                location = match.strip()
                if not location:
                    continue
                
                # Split into words and filter out stop words
                words = location.lower().split()
                filtered_words = [word for word in words if word not in stop_words]
                
                # Only keep if we have meaningful location words
                if filtered_words:
                    # Reconstruct with original case for first meaningful word
                    location_parts = location.split()
                    meaningful_parts = []
                    
                    for part in location_parts:
                        if part.lower() in filtered_words:
                            meaningful_parts.append(part)
                        elif meaningful_parts:  # Stop at first stop word after meaningful content
                            break
                    
                    if meaningful_parts:
                        clean_location = ' '.join(meaningful_parts)
                        if clean_location not in locations:
                            locations.append(clean_location)
        
        return locations
    
    def _parse_categories(self, query_text: str) -> List[str]:
        """Parse event categories from query text."""
        categories = []
        
        for category, patterns in self._category_patterns.items():
            for pattern in patterns:
                if re.search(pattern, query_text, re.IGNORECASE):
                    if category not in categories:
                        categories.append(category)
                    break
        
        return categories
    
    def _parse_price_filters(self, query_text: str) -> List[Dict[str, Any]]:
        """Parse price-related filters from query text."""
        price_filters = []
        
        # Check for free events
        if re.search(self._price_patterns['free'], query_text, re.IGNORECASE):
            price_filters.append({'type': 'free', 'value': 0})
        
        # Check for price constraints
        for constraint_type in ['under', 'below', 'above', 'over']:
            pattern = self._price_patterns[constraint_type]
            match = re.search(pattern, query_text, re.IGNORECASE)
            if match:
                price = int(match.group(1))
                operator = '<=' if constraint_type in ['under', 'below'] else '>='
                price_filters.append({
                    'type': constraint_type,
                    'operator': operator,
                    'value': price
                })
        
        return price_filters
    
    def _parse_limit(self, query_text: str) -> int:
        """Parse result limit from query text."""
        for pattern in self._limit_patterns:
            match = re.search(pattern, query_text, re.IGNORECASE)
            if match:
                # Extract the number from either group
                number = None
                for group in match.groups():
                    if group and group.isdigit():
                        number = int(group)
                        break
                
                if number and 1 <= number <= 50:
                    return number
        
        return 10  # Default limit
    
    def _extract_keywords(self, query_text: str, components: Dict[str, Any]) -> List[str]:
        """Extract keywords using a tagging approach to avoid missing important terms."""
        # Use tagging approach - analyze original text for all potential keywords
        all_words = re.findall(r'\b[a-zA-Z]{2,}\b', query_text.lower())
        
        # Define comprehensive stop words and structural words
        stop_words = {
            'the', 'and', 'are', 'any', 'some', 'find', 'show', 'get', 'me', 'for', 'with', 
            'in', 'at', 'on', 'of', 'to', 'a', 'an', 'is', 'be', 'or', 'by', 'from', 'up',
            'about', 'into', 'through', 'during', 'before', 'after', 'above', 'below', 'between',
            'tonight', 'tomorrow', 'today', 'this', 'next', 'week', 'weekend', 'month', 'year',
            'top', 'first', 'under', 'over', 'above', 'below', 'free', 'events', 'event',
            'shows', 'show', 'concerts', 'concert', 'games', 'game', 'matches', 'match',
            'venue', 'venues'
        }
        
        # Extract already identified entities to avoid duplication
        used_words = set()
        
        # Add location words (but keep them as potential keywords too for search)
        for location in components['locations']:
            used_words.update(word.lower() for word in location.split())
        
        # Add month names that were parsed as dates
        for date_info in components['dates']:
            if date_info.get('month'):
                used_words.add(date_info['month'].lower())
        
        # Collect potential keywords
        keywords = []
        for word in all_words:
            word_lower = word.lower()
            
            # Skip stop words
            if word_lower in stop_words:
                continue
                
            # Skip pure numbers
            if word.isdigit():
                continue
                
            # Include meaningful words, even if they were used elsewhere
            # This allows "jazz" to be both a category indicator AND a search keyword
            if len(word) >= 2:
                keywords.append(word_lower)
        
        # Remove duplicates while preserving order
        seen = set()
        unique_keywords = []
        for keyword in keywords:
            if keyword not in seen:
                seen.add(keyword)
                unique_keywords.append(keyword)
        
        return unique_keywords
    
    def _generate_firestore_query(self, components: Dict[str, Any]) -> Dict[str, Any]:
        """Generate Firestore query from parsed components using schema configuration."""
        schema = self._firestore_schema
        
        query = {
            'collection': schema['collection'],
            'filters': [],
            'orderBy': [schema['default_order_by'], 'asc'],
            'limit': min(components['limit'], schema['max_limit'])
        }
        
        # Add category filters
        category = None
        if components['categories']:
            category = components['categories'][0]
            query['filters'].append([schema['common_fields']['category'], '==', category])
        
        # Add date filters
        for date_info in components['dates']:
            start_iso = date_info['start'].isoformat() + 'Z'
            end_iso = date_info['end'].isoformat() + 'Z'
            query['filters'].append([schema['common_fields']['start_date'], '>=', start_iso])
            query['filters'].append([schema['common_fields']['start_date'], '<=', end_iso])
        
        # Add location filters (try venue name first, could extend to address)
        for location in components['locations']:
            query['filters'].append([schema['common_fields']['venue_name'], '==', location])
        
        # Add price filters
        for price_filter in components['price_filters']:
            if price_filter['type'] == 'free':
                query['filters'].append([schema['common_fields']['price'], '==', 0])
            else:
                query['filters'].append([
                    schema['common_fields']['price'], 
                    price_filter['operator'], 
                    price_filter['value']
                ])
        
        # Add keyword filters based on category using schema mappings
        if components['keywords']:
            for keyword in components['keywords']:
                if category and category in schema['category_specific_fields']:
                    # Use category-specific fields
                    category_fields = schema['category_specific_fields'][category]
                    
                    if category == 'music':
                        # Search in artist names (primary field for music)
                        query['filters'].append([category_fields['artist_names'], 'array_contains', keyword])
                    elif category == 'sports':
                        # Search in team names (could be home or away team)
                        query['filters'].append([category_fields['home_team'], '==', keyword])
                    elif category == 'conference':
                        # Search in conference topics
                        query['filters'].append([category_fields['topic'], '==', keyword])
                else:
                    # Generic search in event name when no specific category
                    query['filters'].append([schema['common_fields']['event_name'], 'array_contains', keyword])
        
        return query
    
    def _validate_query(self, query: Dict[str, Any]) -> Dict[str, Any]:
        """Validate the generated Firestore query using schema configuration."""
        try:
            schema = self._firestore_schema
            
            # Check required fields
            if 'collection' not in query:
                return {'valid': False, 'error': 'Missing collection field'}
            
            if query['collection'] != schema['collection']:
                return {'valid': False, 'error': f'Invalid collection name: expected {schema["collection"]}'}
            
            if 'filters' not in query:
                return {'valid': False, 'error': 'Missing filters field'}
            
            # Validate filters
            for filter_clause in query['filters']:
                if not isinstance(filter_clause, list) or len(filter_clause) != 3:
                    return {'valid': False, 'error': f'Invalid filter format: {filter_clause}'}
                
                field, operator, value = filter_clause
                
                if not isinstance(field, str) or not field:
                    return {'valid': False, 'error': f'Invalid field name: {field}'}
                
                if operator not in self._valid_operators:
                    return {'valid': False, 'error': f'Invalid operator: {operator}'}
            
            # Validate limit using schema configuration
            limit = query.get('limit', schema['default_limit'])
            if not isinstance(limit, int) or limit < 1 or limit > schema['max_limit']:
                return {'valid': False, 'error': f'Invalid limit: {limit} (max: {schema["max_limit"]})'}
            
            # Validate orderBy
            if 'orderBy' in query:
                order_by = query['orderBy']
                if not isinstance(order_by, list) or len(order_by) != 2:
                    return {'valid': False, 'error': f'Invalid orderBy format: {order_by}'}
                
                field, direction = order_by
                if direction not in ['asc', 'desc']:
                    return {'valid': False, 'error': f'Invalid sort direction: {direction}'}
            
            return {'valid': True, 'error': None}
            
        except Exception as e:
            return {'valid': False, 'error': f'Validation error: {str(e)}'}
    
    def _make_serializable(self, components: Dict[str, Any]) -> Dict[str, Any]:
        """
        Convert datetime objects to ISO strings for JSON serialization.
        
        Args:
            components: Parsed components dictionary
            
        Returns:
            Dictionary with datetime objects converted to ISO strings
        """
        serializable = components.copy()
        
        # Convert dates
        serializable_dates = []
        for date_info in components['dates']:
            serializable_date = date_info.copy()
            if 'start' in serializable_date and hasattr(serializable_date['start'], 'isoformat'):
                serializable_date['start'] = serializable_date['start'].isoformat()
            if 'end' in serializable_date and hasattr(serializable_date['end'], 'isoformat'):
                serializable_date['end'] = serializable_date['end'].isoformat()
            serializable_dates.append(serializable_date)
        
        serializable['dates'] = serializable_dates
        return serializable
