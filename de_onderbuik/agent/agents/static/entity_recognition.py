"""
Simplified EntityRecognitionAgent for identifying enrichable entities.

This agent analyzes raw event data and identifies entities that can be enriched,
using simple pattern matching and returning basic dictionaries.
"""

import logging
from de_onderbuik.utils.logging_config import get_logger
from typing import Dict, Any, List

from de_onderbuik.agent.core.base_agent import BaseAgent
from de_onderbuik.agent.core.protocols import AgentTask, AgentResult, TaskStatus

logger = get_logger(__name__)


class EntityRecognitionAgent(BaseAgent):
    """
    Simplified agent for identifying enrichable entities from raw event data.
    
    This agent analyzes event data and identifies entities that can be enriched,
    returning simple dictionaries for use by the plan-and-execute system.
    """
    
    def __init__(self):
        """Initialize the entity recognition agent."""
        super().__init__()
        
        # Statistics tracking
        self._recognition_stats = {
            'total_analyses': 0,
            'entities_identified': 0,
            'entities_by_type': {
                'venue': 0,
                'artist': 0,
                'speaker': 0,
                'instructor': 0,
                'organization': 0
            }
        }
    
    @property
    def agent_type(self) -> str:
        """Return the agent type identifier."""
        return 'entity_recognition'
    
    @property
    def capabilities(self) -> List[str]:
        """Return the list of capabilities this agent supports."""
        return ['identify_enrichable_entities']
    
    @property
    def max_context_tokens(self) -> int:
        """Return the maximum context tokens this agent can handle."""
        return 2000
    
    async def _execute_internal(self, task: AgentTask) -> AgentResult:
        """
        Execute entity recognition on raw event data.
        
        Args:
            task: The entity recognition task
            
        Returns:
            AgentResult with identified entities
        """
        try:
            raw_event_data = task.payload.get('raw_event_data')
            if not raw_event_data:
                return self._create_result(
                    task, TaskStatus.FAILURE,
                    error="No raw event data provided"
                )
            
            # Extract events from the raw data
            extracted_data = raw_event_data.get('extractedData', [])
            if not extracted_data:
                return self._create_result(
                    task, TaskStatus.FAILURE,
                    error="No extracted data found in raw event"
                )
            
            # Identify entities across all events
            all_entities = []
            for event_data in extracted_data:
                entities = self._identify_entities_in_event(event_data)
                all_entities.extend(entities)
            
            # Update statistics
            self._recognition_stats['total_analyses'] += 1
            self._recognition_stats['entities_identified'] += len(all_entities)
            
            for entity in all_entities:
                entity_type = entity['entity_type']
                if entity_type in self._recognition_stats['entities_by_type']:
                    self._recognition_stats['entities_by_type'][entity_type] += 1
            
            return self._create_result(
                task, TaskStatus.SUCCESS,
                result={
                    'entities': all_entities,
                    'entity_count': len(all_entities),
                    'entity_types_found': list(set(e['entity_type'] for e in all_entities))
                }
            )
            
        except Exception as e:
            logger.error(f"Entity recognition failed: {e}")
            return self._create_result(
                task, TaskStatus.FAILURE,
                error=str(e), error_type=type(e).__name__
            )
    
    def _identify_entities_in_event(self, event_data: Dict[str, Any]) -> List[Dict[str, Any]]:
        """
        Identify all enrichable entities within a single event.
        
        Args:
            event_data: Single event data dictionary (from extractedData)
            
        Returns:
            List of identified entity dictionaries
        """
        entities = []
        
        # Create base context for this event using correct field names
        event_context = {
            'event_name': event_data.get('event_name', ''),
            'event_date': event_data.get('date_time', ''),
            'event_description': event_data.get('description', ''),
            'location': event_data.get('location', 'Amsterdam')
        }
        
        # Identify venues using correct field name
        venue_name = event_data.get('venue_name')
        if venue_name and isinstance(venue_name, str) and venue_name.strip():
            entities.append({
                'entity_type': 'venue',
                'entity_name': venue_name.strip(),  # Add entity_name field
                'name': venue_name.strip(),
                'context': {
                    **event_context,
                    'venue_type': self._infer_venue_type(venue_name, event_data)
                },
                'confidence': 0.95
            })
        
        # Identify artists/performers using correct field name
        artists = event_data.get('artists', [])
        if isinstance(artists, list):
            for artist_name in artists:
                if isinstance(artist_name, str) and artist_name.strip():
                    entities.append({
                        'entity_type': 'artist',
                        'entity_name': artist_name.strip(),  # Add entity_name field
                        'name': artist_name.strip(),
                        'context': {
                            **event_context,
                            'role': 'performer',
                            'genre_hints': self._extract_genre_hints(event_data)
                        },
                        'confidence': 0.9
                    })
        
        # Identify speakers (for conferences/talks)
        if self._is_conference_event(event_data):
            speakers = event_data.get('speakers', [])
            if isinstance(speakers, list):
                for speaker_name in speakers:
                    if isinstance(speaker_name, str) and speaker_name.strip():
                        entities.append({
                            'entity_type': 'speaker',
                            'name': speaker_name.strip(),
                            'context': {
                                **event_context,
                                'role': 'speaker',
                                'event_type': 'conference'
                            },
                            'confidence': 0.9
                        })
        
        # Identify instructors (for workshops/classes)
        if self._is_workshop_event(event_data):
            instructors = event_data.get('instructors', event_data.get('teachers', []))
            if isinstance(instructors, list):
                for instructor_name in instructors:
                    if isinstance(instructor_name, str) and instructor_name.strip():
                        entities.append({
                            'entity_type': 'instructor',
                            'name': instructor_name.strip(),
                            'context': {
                                **event_context,
                                'role': 'instructor',
                                'event_type': 'workshop'
                            },
                            'confidence': 0.9
                        })
        
        # Identify organizations
        organizer = event_data.get('organizer')
        if organizer and isinstance(organizer, str) and organizer.strip():
            entities.append({
                'entity_type': 'organization',
                'name': organizer.strip(),
                'context': {
                    **event_context,
                    'role': 'organizer',
                    'org_type': self._infer_organization_type(organizer)
                },
                'confidence': 0.8
            })
        
        return entities
    
    def _is_conference_event(self, event_data: Dict[str, Any]) -> bool:
        """Check if this looks like a conference/talk event."""
        event_name = event_data.get('eventName', '').lower()
        description = event_data.get('description', '').lower()
        
        conference_keywords = ['conference', 'seminar', 'workshop', 'talk', 'keynote', 'presentation', 'lecture']
        return any(keyword in event_name or keyword in description for keyword in conference_keywords)
    
    def _is_workshop_event(self, event_data: Dict[str, Any]) -> bool:
        """Check if this looks like a workshop/class event."""
        event_name = event_data.get('eventName', '').lower()
        description = event_data.get('description', '').lower()
        
        workshop_keywords = ['workshop', 'class', 'course', 'training', 'lesson', 'tutorial']
        return any(keyword in event_name or keyword in description for keyword in workshop_keywords)
    
    def _infer_venue_type(self, venue_name: str, event_data: Dict[str, Any]) -> str:
        """Infer the type of venue based on name and context."""
        venue_lower = venue_name.lower()
        
        if any(word in venue_lower for word in ['theater', 'theatre']):
            return 'theater'
        elif any(word in venue_lower for word in ['club', 'bar']):
            return 'club'
        elif any(word in venue_lower for word in ['hall', 'center', 'centre']):
            return 'concert_hall'
        elif any(word in venue_lower for word in ['stadium', 'arena']):
            return 'stadium'
        elif any(word in venue_lower for word in ['hotel', 'conference']):
            return 'conference_center'
        else:
            return 'unknown'
    
    def _extract_genre_hints(self, event_data: Dict[str, Any]) -> List[str]:
        """Extract genre hints from event data."""
        genre_hints = []
        
        event_text = f"{event_data.get('eventName', '')} {event_data.get('description', '')}".lower()
        
        music_genres = [
            'electronic', 'techno', 'house', 'trance', 'ambient', 'jazz', 'rock', 'pop',
            'hip-hop', 'rap', 'classical', 'folk', 'indie', 'metal', 'punk', 'reggae'
        ]
        
        for genre in music_genres:
            if genre in event_text:
                genre_hints.append(genre)
        
        return genre_hints[:3]  # Limit to top 3 hints
    
    def _infer_organization_type(self, org_name: str) -> str:
        """Infer the type of organization."""
        org_lower = org_name.lower()
        
        if any(suffix in org_lower for suffix in ['inc', 'corp', 'ltd']):
            return 'company'
        elif any(word in org_lower for word in ['foundation', 'charity']):
            return 'nonprofit'
        elif any(word in org_lower for word in ['university', 'college', 'school']):
            return 'educational'
        else:
            return 'unknown'
    
    def get_recognition_stats(self) -> Dict[str, Any]:
        """Get entity recognition statistics."""
        return self._recognition_stats.copy()
    
    def reset_stats(self) -> None:
        """Reset recognition statistics."""
        self._recognition_stats = {
            'total_analyses': 0,
            'entities_identified': 0,
            'entities_by_type': {
                'venue': 0,
                'artist': 0,
                'speaker': 0,
                'instructor': 0,
                'organization': 0
            }
        }
