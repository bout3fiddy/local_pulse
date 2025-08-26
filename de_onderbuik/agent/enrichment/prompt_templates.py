"""
Reusable prompt templates for LLM synthesis operations.

This module contains all synthesis prompt templates to reduce code duplication.
"""

from typing import Dict, Any


class PromptTemplates:
    """Collection of prompt templates for different entity types."""
    
    @staticmethod
    def get_venue_synthesis_template() -> str:
        """Get the venue synthesis prompt template."""
        return '''Based on these search results about the venue "{entity_name}":

{search_text}

Extract and synthesize the information into this JSON structure:
{{
    "name": "Full venue name",
    "address": "Complete street address",
    "coordinates": {{"lat": 0.0, "lng": 0.0}},
    "venue_type": "concert_hall|club|theater|arena|stadium|bar|restaurant|conference_center|other",
    "capacity": 500,
    "website": "https://example.com",
    "phone": "+31 20 123 4567",
    "description": "Brief description (100 words max)",
    "amenities": ["parking", "bar", "restaurant", "accessibility"],
    "accessibility": "wheelchair_accessible|limited|not_accessible|unknown",
    "opening_hours": "Mon-Sun: 10:00-22:00",
    "social_media": {{
        "instagram": "https://instagram.com/venue",
        "facebook": "https://facebook.com/venue"
    }}
}}

Important:
- Use only information found in the search results
- If information is not available, use null for that field
- Ensure coordinates are valid lat/lng numbers if found
- Look specifically for venue websites, booking pages, or official pages
- Find social media accounts (Instagram, Facebook) for the venue
- Keep description under 100 words

CRITICAL EXTRACTION INSTRUCTIONS FOR VENUES:
- Look for official venue websites like "https://venuename.com" or booking/event pages
- Find Instagram links like "https://instagram.com/venuename" 
- Find Facebook pages like "https://facebook.com/venuename"
- Look for contact information, booking pages, or "about us" sections
- Extract any official social media handles or links mentioned

RESPONSE FORMAT REQUIREMENTS:
- Return ONLY valid JSON - no explanations, no markdown formatting, no additional text
- Start your response with {{ and end with }}
- Use proper JSON syntax with double quotes for all strings
- Do not include comments or extra formatting in the JSON
- If you cannot find information, use null for that field'''

    @staticmethod
    def get_artist_synthesis_template() -> str:
        """Get the artist synthesis prompt template."""
        return '''Based on these search results about the artist "{entity_name}":

{search_text}

Extract and synthesize the information into this JSON structure. Pay special attention to extracting Spotify and MusicBrainz identifiers:
{{
    "name": "Full artist name",
    "genres": ["electronic", "house", "techno"],
    "biography": "Brief biography (150 words max)",
    "country": "Country of origin", 
    "popularity": 50,
    "spotify_id": "4Z8W4fKeB5YxbusRsdQVPb",
    "musicbrainz_id": "b10bbbfc-cf9e-42e0-be17-e2c3e1d2600d",
    "website": "https://example.com",
    "social_media": {{
        "instagram": "https://instagram.com/artist",
        "twitter": "https://twitter.com/artist", 
        "facebook": "https://facebook.com/artist",
        "youtube": "https://youtube.com/artist",
        "spotify": "https://open.spotify.com/artist/4Z8W4fKeB5YxbusRsdQVPb",
        "soundcloud": "https://soundcloud.com/artist"
    }},
    "record_labels": ["Label 1", "Label 2"],
    "notable_works": ["Album 1", "Hit Song", "Collaboration"],
    "achievements": ["Award 1", "Chart position", "Festival headliner"],
    "description": "Brief description focusing on musical style and career highlights",
    "sources": ["https://source1.com", "https://source2.com"]
}}

CRITICAL EXTRACTION INSTRUCTIONS:
- Look specifically for Spotify URLs like "https://open.spotify.com/artist/[SPOTIFY_ID]" and extract the ID part
- Look for MusicBrainz URLs like "https://musicbrainz.org/artist/[MUSICBRAINZ_ID]" and extract the UUID
- Extract the artist ID from any Spotify embed codes or API references
- Find Instagram links like "https://instagram.com/artistname" or "https://www.instagram.com/artistname"
- Find Twitter links like "https://twitter.com/artistname" or "https://x.com/artistname" 
- Find Facebook pages like "https://facebook.com/artistname" or "https://www.facebook.com/artistname"
- Look for official websites, bandcamp pages, or artist homepages
- Extract YouTube channel URLs like "https://youtube.com/@artistname" or "https://youtube.com/c/artistname"
- If you find partial IDs or references, include them - don't leave as null unless truly not found
- Pay attention to social media sections, music platform links, embedded players, and "follow us" sections
- Use only information found in the search results
- If information is not available, use null for that field (but try hard to find all social media links)
- Keep biography under 150 words

RESPONSE FORMAT REQUIREMENTS:
- Return ONLY valid JSON - no explanations, no markdown formatting, no additional text
- Start your response with {{ and end with }}
- Use proper JSON syntax with double quotes for all strings
- Do not include comments or extra formatting in the JSON
- If you cannot find information, use null for that field'''

    @staticmethod
    def get_instructor_synthesis_template() -> str:
        """Get the instructor synthesis prompt template."""
        return '''Based on these search results about the instructor "{entity_name}":

{search_text}

Extract and synthesize the information into this JSON structure:
{{
    "name": "Full instructor name",
    "title": "Professional title (Dr., Prof., etc.)",
    "organization": "Current organization/institution",
    "expertise": ["Python", "Machine Learning", "Data Science"],
    "biography": "Professional biography (150 words max)",
    "credentials": ["PhD Computer Science", "Certified Trainer"],
    "experience_years": 10,
    "website": "https://example.com",
    "social_media": {{
        "linkedin": "https://linkedin.com/in/instructor",
        "twitter": "https://twitter.com/instructor"
    }},
    "courses_taught": ["Course 1", "Workshop 2"],
    "publications": ["Paper 1", "Book Title"],
    "languages": ["English", "Dutch"],
    "description": "Brief description of teaching style and expertise"
}}

Important:
- Use only information found in the search results
- If information is not available, use null for that field
- Keep biography under 150 words
- Focus on professional qualifications and teaching experience
- Return only valid JSON, no additional text'''

    @staticmethod
    def get_organization_synthesis_template() -> str:
        """Get the organization synthesis prompt template."""
        return '''Based on these search results about the organization "{entity_name}":

{search_text}

Extract and synthesize the information into this JSON structure:
{{
    "name": "Full organization name",
    "type": "company|nonprofit|educational|government|other",
    "industry": "Technology|Education|Healthcare|etc",
    "founded": "2010",
    "headquarters": "City, Country",
    "website": "https://example.com",
    "description": "Brief description (150 words max)",
    "size": "1-50|51-200|201-1000|1000+",
    "social_media": {{
        "linkedin": "https://linkedin.com/company/org",
        "twitter": "https://twitter.com/org"
    }},
    "contact": {{
        "email": "info@example.com",
        "phone": "+31 20 123 4567"
    }},
    "services": ["Service 1", "Service 2"],
    "mission": "Organization mission statement"
}}

Important:
- Use only information found in the search results
- If information is not available, use null for that field
- Keep description under 150 words
- Focus on organization's purpose and activities
- Return only valid JSON, no additional text'''

    @staticmethod
    def get_generic_synthesis_template() -> str:
        """Get the generic synthesis prompt template."""
        return '''Based on these search results about "{entity_name}" (type: {entity_type}):

{search_text}

Extract and synthesize the information into this JSON structure:
{{
    "name": "Full name",
    "type": "{entity_type}",
    "description": "Comprehensive description (200 words max)",
    "website": "https://example.com",
    "contact": {{
        "email": "contact@example.com",
        "phone": "+31 20 123 4567"
    }},
    "social_media": {{
        "website": "https://example.com",
        "social_platform": "https://platform.com/entity"
    }},
    "location": "City, Country",
    "additional_info": {{
        "key1": "value1",
        "key2": "value2"
    }}
}}

Important:
- Use only information found in the search results
- If information is not available, use null for that field
- Keep description under 200 words
- Extract any relevant additional information
- Return only valid JSON, no additional text'''

    @classmethod
    def format_search_results(cls, search_results: list, max_results: int = 5) -> str:
        """Format search results for inclusion in prompts."""
        formatted_results = []
        for i, result in enumerate(search_results[:max_results], 1):
            formatted_results.append(f"""
Source {i}:
Title: {result.get('title', 'N/A')}
URL: {result.get('url', 'N/A')}
Content: {result.get('content', 'N/A')[:300]}...
""")
        return "\n".join(formatted_results)

    @classmethod
    def get_template_for_entity_type(cls, entity_type: str) -> str:
        """Get the appropriate template for a given entity type."""
        entity_type_lower = entity_type.lower()
        
        if entity_type_lower == 'venue':
            return cls.get_venue_synthesis_template()
        elif entity_type_lower in ['artist', 'musician', 'performer']:
            return cls.get_artist_synthesis_template()
        elif entity_type_lower in ['instructor', 'teacher', 'speaker']:
            return cls.get_instructor_synthesis_template()
        elif entity_type_lower in ['organization', 'company']:
            return cls.get_organization_synthesis_template()
        else:
            return cls.get_generic_synthesis_template()