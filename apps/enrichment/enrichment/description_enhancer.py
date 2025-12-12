"""
Event Description Enhancer - MAK-32

Purpose:
    Synthesizes rich, comprehensive event descriptions from all enriched context.
    Works defensively with whatever enriched data is available:
    - Vision context (genre_hints, atmosphere_tags, event_type)
    - Enriched entities (performers with Spotify/CSE data, venues with Google Places)
    - Poster text (OCR)
    - Website content (if QR code was detected)
    - Original vision description
    
    Generates 2-3 paragraph descriptions that help visitors understand:
    - Event format and type
    - Key performers/artists/organizers with context
    - Venue details and atmosphere
    - Expected vibe and what attendees can expect
    
Design:
    - Defensive: Gracefully handles missing enrichment data
    - Opportunistic: Uses whatever enriched context exists
    - Future-proof: When festival enrichment (MAK-33) is added, will use that too
"""

import logging
import os
from typing import Dict, List, Any, Optional

logger = logging.getLogger(__name__)


class EventDescriptionEnhancer:
    """
    Synthesizes rich event descriptions from all available enriched context.
    
    Uses LLM to combine:
    - Original vision description
    - Enriched entity data (performers, venues)
    - Vision context (genre, atmosphere, style)
    - Poster text
    - Website content (if available)
    
    Produces 2-3 paragraph descriptions suitable for website display.
    """
    
    def __init__(self, api_key: Optional[str] = None, model: Optional[str] = None):
        """
        Initialize description enhancer.
        
        @param api_key: OpenRouter API key (defaults to env var)
        @type api_key: Optional[str]
        @param model: Model name (defaults to env var or gemini-2.0-flash-lite)
        @type model: Optional[str]
        """
        self.api_key = api_key or os.getenv('OPENROUTER_API_KEY')
        self.model = model or os.getenv('MULTIMODAL_MODEL', 'google/gemini-2.0-flash-lite')
        
        if not self.api_key:
            logger.error("❌ OPENROUTER_API_KEY not set - description enhancement will fail")
            raise ValueError("OPENROUTER_API_KEY required for description enhancement")
        
        logger.info(f"✅ Description enhancer initialized with model: {self.model}")
    
    def enhance_description(
        self,
        event: Dict[str, Any],
        enriched_entities: List[Dict[str, Any]],
        vision_context: Dict[str, Any],
        poster_text: str,
        context_document: str = ""
    ) -> str:
        """
        Synthesize rich event description from all available context.
        
        @param event: Event data from vision analysis (includes basic description)
        @type event: Dict[str, Any]
        @param enriched_entities: List of enriched entities with full descriptions
        @type enriched_entities: List[Dict[str, Any]]
        @param vision_context: Vision analysis context (genre_hints, atmosphere_tags, etc.)
        @type vision_context: Dict[str, Any]
        @param poster_text: Extracted poster OCR text
        @type poster_text: str
        @param context_document: Context document (if available)
        @type context_document: str
        @return: Enhanced event description (2-3 paragraphs)
        @rtype: str
        """
        original_description = event.get('description', '')
        event_title = event.get('title', 'Untitled Event')
        
        logger.info(f"🎨 Enhancing description for: {event_title}")
        logger.info(f"   Original length: {len(original_description)} chars")
        logger.info(f"   Enriched entities: {len(enriched_entities)}")
        logger.info(f"   Context document: {len(context_document)} chars")
        
        # Build context from enriched entities
        enriched_context = self._build_enriched_context(enriched_entities)
        
        # Build comprehensive synthesis prompt
        prompt = self._build_synthesis_prompt(
            event_title=event_title,
            original_description=original_description,
            enriched_context=enriched_context,
            vision_context=vision_context,
            poster_text=poster_text,
            context_document=context_document
        )
        
        # Generate enhanced description with LLM
        enhanced_description = self._generate_with_llm(prompt)
        
        logger.info(f"   ✅ Enhanced length: {len(enhanced_description)} chars")
        
        return enhanced_description
    
    def _build_enriched_context(self, enriched_entities: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Extract relevant enriched data from entities for description synthesis.
        
        @param enriched_entities: List of enriched entities
        @type enriched_entities: List[Dict[str, Any]]
        @return: Structured enriched context
        @rtype: Dict[str, Any]
        """
        performers = []
        venues = []
        others = []
        
        for entity in enriched_entities:
            # Only include relevant entities (skip rejected ones)
            if not entity.get('is_relevant', False):
                continue
            
            entity_type = entity.get('entity_type', '').lower()
            name = entity.get('name', '')
            description = entity.get('description', '')
            
            # Build entity context
            entity_info = {
                'name': name,
                'description': description
            }
            
            # Add Spotify data if available
            spotify = entity.get('spotify', {})
            if spotify and spotify.get('genres'):
                entity_info['genres'] = spotify['genres']
                entity_info['popularity'] = spotify.get('popularity', 0)
            
            # Add Google Places data if available
            google_places = entity.get('google_places', {})
            if google_places:
                entity_info['address'] = google_places.get('formatted_address', '')
                entity_info['rating'] = google_places.get('rating')
                entity_info['place_types'] = google_places.get('types', [])
            
            # Categorize entity
            if entity_type == 'venue':
                venues.append(entity_info)
            elif 'musician' in entity_type.lower() or 'band' in entity_type.lower() or 'dj' in entity_type.lower():
                performers.append(entity_info)
            else:
                others.append(entity_info)
        
        return {
            'performers': performers,
            'venues': venues,
            'others': others,
            'has_enrichment': len(performers) > 0 or len(venues) > 0
        }
    
    def _build_synthesis_prompt(
        self,
        event_title: str,
        original_description: str,
        enriched_context: Dict[str, Any],
        vision_context: Dict[str, Any],
        poster_text: str,
        context_document: str
    ) -> str:
        """
        Build comprehensive prompt for LLM description synthesis.
        
        @param event_title: Event title
        @type event_title: str
        @param original_description: Original vision description
        @type original_description: str
        @param enriched_context: Enriched entity context
        @type enriched_context: Dict[str, Any]
        @param vision_context: Vision analysis context
        @type vision_context: Dict[str, Any]
        @param poster_text: Poster OCR text
        @type poster_text: str
        @param context_document: Context document (if available)
        @type context_document: str
        @return: Synthesis prompt
        @rtype: str
        """
        # Build sections based on available data
        sections = []
        
        sections.append(f"EVENT TITLE: {event_title}")
        
        if original_description:
            sections.append(f"\nORIGINAL DESCRIPTION:\n{original_description}")
        
        # Enriched performers section
        if enriched_context['performers']:
            performer_details = []
            for p in enriched_context['performers']:
                details = [f"- {p['name']}"]
                if p.get('description'):
                    details.append(f"  {p['description']}")
                if p.get('genres'):
                    details.append(f"  Genres: {', '.join(p['genres'][:3])}")
                performer_details.append('\n'.join(details))
            
            sections.append(f"\nENRICHED PERFORMERS:\n" + '\n'.join(performer_details))
        
        # Enriched venues section
        if enriched_context['venues']:
            venue_details = []
            for v in enriched_context['venues']:
                details = [f"- {v['name']}"]
                if v.get('description'):
                    details.append(f"  {v['description']}")
                if v.get('address'):
                    details.append(f"  Address: {v['address']}")
                if v.get('rating'):
                    details.append(f"  Rating: {v['rating']}★")
                venue_details.append('\n'.join(details))
            
            sections.append(f"\nENRICHED VENUES:\n" + '\n'.join(venue_details))
        
        # Vision context section
        event_type = vision_context.get('event_type', 'general')
        genre_hints = vision_context.get('genre_hints', [])
        atmosphere_tags = vision_context.get('atmosphere_tags', [])
        
        context_parts = [f"Event Type: {event_type}"]
        if genre_hints:
            context_parts.append(f"Genres: {', '.join(genre_hints)}")
        if atmosphere_tags:
            context_parts.append(f"Atmosphere: {', '.join(atmosphere_tags)}")
        
        sections.append(f"\nVISION CONTEXT:\n" + '\n'.join(context_parts))
        
        # Poster text (truncated only if extremely large)
        MAX_POSTER_TEXT_CHARS = 10_000
        if poster_text:
            truncated_text = (
                poster_text[:MAX_POSTER_TEXT_CHARS] 
                if len(poster_text) > MAX_POSTER_TEXT_CHARS 
                else poster_text
            )
            sections.append(f"\nPOSTER TEXT:\n{truncated_text}")
        
        # Context document (if available, truncated only if extremely large)
        MAX_CONTEXT_DOCUMENT_CHARS = 50_000
        if context_document:
            truncated_context = (
                context_document[:MAX_CONTEXT_DOCUMENT_CHARS] 
                if len(context_document) > MAX_CONTEXT_DOCUMENT_CHARS 
                else context_document
            )
            sections.append(f"\nCONTEXT DOCUMENT:\n{truncated_context}")
        
        # Build final prompt
        context_block = '\n'.join(sections)
        
        prompt = f"""Synthesize factual information about this event into a clear, informative description.

{context_block}

STRUCTURE (use inverted pyramid - most important first):
Write 2-3 short paragraphs, 80-120 words total.

Paragraph 1 (WHAT):
- First sentence: Event format + genre/style + key performers/organizers
- What attendees will experience

Paragraph 2 (WHO):
- Brief context about performers/artists (1 sentence each, max 2 performers)
- Include genres from enriched data

Paragraph 3 (WHERE - if enriched):
- Venue name and character (1-2 sentences)

WRITING PRINCIPLES:
- Lead with most important: what this event is
- Use active voice: "features" not "is featured"
- Be direct and declarative: "X is a Y" not "X is identified as a Y" or "X is known as a Y"
- Avoid hedging language: no "is identified as", "is considered", "is known for", "appears to be", "is listed as"
- Keep sentences under 20 words
- Present tense only
- No marketing language, no calls-to-action
- NEVER INVENT INFORMATION: Only write facts from the provided data
- If limited data is available, write shorter descriptions - do not pad with speculation

EXCLUDE (shown as structured data):
- Dates, times, pricing, addresses

Return ONLY the description, no JSON, no preamble."""
        
        return prompt
    
    def _generate_with_llm(self, prompt: str) -> str:
        """
        Generate enhanced description using LLM.
        
        @param prompt: Synthesis prompt
        @type prompt: str
        @return: Generated description
        @rtype: str
        """
        try:
            from apps.enrichment.core.openrouter import OpenRouterClient
            
            client = OpenRouterClient(
                api_key=self.api_key,
                model=self.model
            )
            
            description = client.generate_text(
                prompt,
                max_tokens=800,
                temperature=0.4
            )
            
            return description.strip()
            
        except Exception as e:
            logger.error(f"❌ LLM generation failed: {e}", exc_info=True)
            raise

