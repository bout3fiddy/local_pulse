#!/usr/bin/env python3
"""
Proof of Concept: Conversation Memory Service
Quick implementation to demonstrate conversation context management.

This is a minimal implementation showing the core concepts.
Full implementation would include persistence, more sophisticated entity tracking, etc.
"""

from typing import Dict, List, Optional, Any
from datetime import datetime, timedelta
from dataclasses import dataclass, field
import json
import re


@dataclass
class Entity:
    """Represents an entity mentioned in conversation."""
    type: str  # event, venue, artist, date, location
    value: Any
    name: str
    timestamp: datetime
    metadata: Dict = field(default_factory=dict)
    
    def is_recent(self, seconds: int = 300) -> bool:
        """Check if entity was mentioned recently."""
        return (datetime.utcnow() - self.timestamp).total_seconds() < seconds


class ConversationMemory:
    """
    Manages conversation context and entity tracking.
    
    This is a simplified version for demonstration.
    Production version would include:
    - Redis/Firestore persistence
    - More sophisticated entity extraction
    - Context summarization for long conversations
    """
    
    def __init__(self, session_id: str, memory_window: int = 10):
        self.session_id = session_id
        self.memory_window = memory_window
        self.messages: List[Dict] = []
        self.entities: Dict[str, List[Entity]] = {
            'event': [],
            'venue': [],
            'artist': [],
            'date': [],
            'location': []
        }
        self.current_event_context = None
        self.last_query_results = None
        
    def add_user_message(self, content: str):
        """Add user message to history."""
        self.messages.append({
            'role': 'user',
            'content': content,
            'timestamp': datetime.utcnow().isoformat()
        })
        self._trim_memory()
        
    def add_assistant_message(self, content: str, metadata: Dict = None):
        """Add assistant response with optional metadata."""
        message = {
            'role': 'assistant',
            'content': content,
            'timestamp': datetime.utcnow().isoformat()
        }
        if metadata:
            message['metadata'] = metadata
            # Extract entities from metadata
            self._extract_entities_from_metadata(metadata)
        
        self.messages.append(message)
        self._trim_memory()
        
    def _extract_entities_from_metadata(self, metadata: Dict):
        """Extract and track entities from response metadata."""
        # Example: After image analysis or query results
        if 'event_data' in metadata:
            event = metadata['event_data']
            if 'event_name' in event:
                self.add_entity('event', event['event_name'], event)
            if 'venue' in event:
                self.add_entity('venue', event['venue'], {'name': event['venue']})
            if 'artists' in event:
                for artist in event.get('artists', []):
                    self.add_entity('artist', artist, {'name': artist})
                    
        if 'results' in metadata:
            # Track entities from search results
            for result in metadata['results'][:3]:  # Top 3 results
                if 'event_name' in result:
                    self.add_entity('event', result['event_name'], result)
                    
    def add_entity(self, entity_type: str, name: str, data: Dict):
        """Add an entity to tracking."""
        entity = Entity(
            type=entity_type,
            value=data,
            name=name,
            timestamp=datetime.utcnow(),
            metadata=data
        )
        
        if entity_type in self.entities:
            # Remove old instances of same entity
            self.entities[entity_type] = [
                e for e in self.entities[entity_type] 
                if e.name.lower() != name.lower()
            ]
            # Add new instance at beginning (most recent)
            self.entities[entity_type].insert(0, entity)
            # Keep only recent entities
            self.entities[entity_type] = self.entities[entity_type][:5]
            
        # Update current context
        if entity_type == 'event':
            self.current_event_context = data
            
    def resolve_reference(self, text: str) -> str:
        """
        Resolve pronouns and references to actual entities.
        
        Examples:
        - "this event" -> "LOOSE ENDS"
        - "that venue" -> "BETON-T"
        - "there" -> "Utrecht"
        """
        resolved_text = text
        
        # Reference patterns
        patterns = {
            r'\b(this|that|the)\s+event\b': self._get_last_entity('event'),
            r'\b(this|that|the)\s+venue\b': self._get_last_entity('venue'),
            r'\b(this|that|the)\s+artist\b': self._get_last_entity('artist'),
            r'\b(there|this place|that place)\b': self._get_last_entity('location'),
            r'\bwhen is (it|this|that)\b': f"when is {self._get_last_entity('event')}",
            r'\bwhere is (it|this|that)\b': f"where is {self._get_last_entity('event')}",
        }
        
        for pattern, replacement in patterns.items():
            if replacement:
                resolved_text = re.sub(pattern, replacement, resolved_text, flags=re.IGNORECASE)
                
        return resolved_text
        
    def _get_last_entity(self, entity_type: str) -> Optional[str]:
        """Get the most recently mentioned entity of a type."""
        if entity_type in self.entities and self.entities[entity_type]:
            recent_entities = [e for e in self.entities[entity_type] if e.is_recent()]
            if recent_entities:
                return recent_entities[0].name
        return None
        
    def get_context_for_llm(self) -> str:
        """
        Format conversation context for LLM understanding.
        """
        context_parts = []
        
        # Recent messages
        recent_messages = self.messages[-5:] if len(self.messages) > 5 else self.messages
        if recent_messages:
            context_parts.append("Recent conversation:")
            for msg in recent_messages:
                role = "User" if msg['role'] == 'user' else "Assistant"
                content = msg['content'][:200]  # Truncate long messages
                context_parts.append(f"  {role}: {content}")
                
        # Current entities in focus
        context_parts.append("\nEntities in context:")
        for entity_type, entities in self.entities.items():
            recent = [e for e in entities if e.is_recent()]
            if recent:
                names = [e.name for e in recent[:2]]
                context_parts.append(f"  {entity_type}: {', '.join(names)}")
                
        # Current event context
        if self.current_event_context:
            context_parts.append(f"\nCurrent event focus: {self.current_event_context.get('event_name', 'Unknown')}")
            
        return "\n".join(context_parts)
        
    def _trim_memory(self):
        """Keep only recent messages in memory."""
        if len(self.messages) > self.memory_window:
            self.messages = self.messages[-self.memory_window:]
            
    def get_follow_up_suggestions(self) -> List[str]:
        """
        Generate contextual follow-up suggestions based on conversation.
        """
        suggestions = []
        
        # If we just showed an event
        if self.current_event_context:
            event_name = self.current_event_context.get('event_name', '')
            venue = self.current_event_context.get('venue', '')
            
            suggestions.extend([
                f"Tell me more about {event_name}",
                f"How do I get to {venue}?" if venue else "How do I get there?",
                "What other events are similar?",
                "When does it start?"
            ])
            
        # If we have recent search results
        elif self.last_query_results:
            suggestions.extend([
                "Show me more events",
                "Filter by this weekend",
                "Only free events",
                "What's closest to me?"
            ])
            
        return suggestions[:3]  # Return top 3 suggestions


# Example usage showing how this would integrate with the CLI
async def enhanced_process_query(
    user_input: str,
    memory: ConversationMemory,
    api_client
) -> Dict:
    """
    Process user query with conversation context.
    """
    
    # 1. Add user message to memory
    memory.add_user_message(user_input)
    
    # 2. Resolve references in the query
    resolved_query = memory.resolve_reference(user_input)
    
    # 3. If query changed, we resolved a reference
    if resolved_query != user_input:
        print(f"  [Resolved: '{user_input}' → '{resolved_query}']")
        
    # 4. Check if this is about current context
    if "this" in user_input.lower() or "that" in user_input.lower():
        # Add context to query
        if memory.current_event_context:
            event_name = memory.current_event_context.get('event_name')
            if event_name and event_name not in resolved_query:
                resolved_query = f"{resolved_query} {event_name}"
                
    # 5. Execute the resolved query
    results = await api_client.query(resolved_query)
    
    # 6. Update memory with results
    memory.add_assistant_message(
        f"Found {len(results)} results for: {resolved_query}",
        metadata={'results': results, 'original_query': user_input}
    )
    
    # 7. Store results for future reference
    memory.last_query_results = results
    
    return {
        'results': results,
        'resolved_query': resolved_query,
        'suggestions': memory.get_follow_up_suggestions(),
        'context': memory.get_context_for_llm()
    }


# Quick test
if __name__ == "__main__":
    # Simulate a conversation
    memory = ConversationMemory("test-session-123")
    
    # User analyzes an image
    memory.add_assistant_message(
        "Found event: LOOSE ENDS festival",
        metadata={
            'event_data': {
                'event_name': 'LOOSE ENDS',
                'venue': 'BETON-T',
                'location': 'Utrecht',
                'date': 'August 23',
                'artists': ['THE BUG CLUB', 'BOWL', 'CROWS']
            }
        }
    )
    
    # User asks follow-up
    test_queries = [
        "where is this event?",
        "when does it start?",
        "who's playing at that venue?",
        "tell me about THE BUG CLUB"
    ]
    
    print("Testing reference resolution:")
    print("-" * 40)
    for query in test_queries:
        resolved = memory.resolve_reference(query)
        print(f"Original: {query}")
        print(f"Resolved: {resolved}")
        print()
        
    print("\nContext for LLM:")
    print("-" * 40)
    print(memory.get_context_for_llm())
    
    print("\nFollow-up suggestions:")
    print("-" * 40)
    for suggestion in memory.get_follow_up_suggestions():
        print(f"  • {suggestion}")
