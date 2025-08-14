"""
Event Data Extraction Module

This module handles language identification and structured event data extraction
from poster text using Google Gemini with integrated cost monitoring.
"""

import json
from typing import Optional, Dict, Any, List
import logging
from langdetect import detect, DetectorFactory

from ..services.gemini_client import get_gemini_client

# Set seed for consistent language detection
DetectorFactory.seed = 0

logger = logging.getLogger(__name__)


class EventDataExtractor:
    """
    Handles language identification and structured event data extraction.
    
    This class provides functionality to:
    1. Identify the language of extracted text
    2. Extract structured event information using AI
    3. Validate and normalize extracted data
    4. Handle different languages and formats
    """
    
    def __init__(self, 
                 default_language: str = "en",
                 confidence_threshold: float = 0.7,
                 supported_languages: List[str] = None):
        """
        Initialize the event data extractor.
        
        Args:
            default_language: Default language code if detection fails
            confidence_threshold: Minimum confidence for extracted data
            supported_languages: List of supported language codes
        """
        self.default_language = default_language
        self.confidence_threshold = confidence_threshold
        self.supported_languages = supported_languages or [
            'en', 'es', 'fr', 'de', 'it', 'pt', 'nl', 'sv', 'da', 'no'
        ]
        
    async def extract_event_data(self, text: str, user_id: Optional[str] = None) -> Optional[Dict[str, Any]]:
        """
        Extract structured event data from poster text.
        
        Args:
            text: Raw text extracted from poster
            user_id: Optional user identifier for cost tracking
            
        Returns:
            Dictionary containing structured event data or None if extraction failed
        """
        try:
            if not text or len(text.strip()) < 10:
                logger.warning("Text too short for event data extraction")
                return None
            
            # Step 1: Identify language
            language = self._identify_language(text)
            logger.info(f"Detected language: {language}")
            
            # Step 2: Extract structured data using AI
            event_data = await self._extract_with_ai(text, language, user_id)
            
            if event_data:
                # Step 3: Validate and enhance data
                validated_data = self._validate_and_enhance_data(event_data, language)
                
                if validated_data:
                    logger.info("Successfully extracted structured event data")
                    return validated_data
            
            logger.warning("Failed to extract valid event data")
            return None
            
        except Exception as e:
            logger.error(f"Error in event data extraction: {e}")
            return None
    
    def _identify_language(self, text: str) -> str:
        """
        Identify the language of the input text.
        
        Args:
            text: Input text
            
        Returns:
            Language code (e.g., 'en', 'es', 'fr')
        """
        try:
            # Clean text for better detection
            cleaned_text = self._clean_text_for_detection(text)
            
            if len(cleaned_text) < 10:
                return self.default_language
            
            # Detect language
            detected_lang = detect(cleaned_text)
            
            # Check if detected language is supported
            if detected_lang in self.supported_languages:
                return detected_lang
            else:
                logger.warning(f"Unsupported language detected: {detected_lang}, using default: {self.default_language}")
                return self.default_language
                
        except Exception as e:
            logger.error(f"Error in language detection: {e}")
            return self.default_language
    
    def _clean_text_for_detection(self, text: str) -> str:
        """
        Clean text for better language detection.
        
        Args:
            text: Raw text
            
        Returns:
            Cleaned text
        """
        # Remove common non-text elements
        import re
        
        # Remove URLs, emails, and special characters that might confuse detection
        text = re.sub(r'http[s]?://(?:[a-zA-Z]|[0-9]|[$-_@.&+]|[!*\\(\\),]|(?:%[0-9a-fA-F][0-9a-fA-F]))+', '', text)
        text = re.sub(r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}', '', text)
        text = re.sub(r'[^\w\s]', ' ', text)
        
        # Remove excessive whitespace
        text = ' '.join(text.split())
        
        return text
    
    async def _extract_with_ai(self, text: str, language: str, user_id: Optional[str] = None) -> Optional[Dict[str, Any]]:
        """
        Extract structured data using AI (Gemini).
        
        Args:
            text: Input text
            language: Detected language
            user_id: Optional user identifier for cost tracking
            
        Returns:
            Extracted structured data or None
        """
        try:
            gemini_client = get_gemini_client()
            
            # Create language-specific prompt
            prompt = self._create_extraction_prompt(text, language)
            
            # Get AI response
            result = await gemini_client.generate_content(prompt, user_id)
            
            if not result or 'text' not in result:
                return None
            
            # Parse JSON response
            event_data = self._parse_ai_response(result['text'])
            
            return event_data
            
        except Exception as e:
            logger.error(f"Error in AI extraction: {e}")
            return None
    
    def _create_extraction_prompt(self, text: str, language: str) -> str:
        """
        Create a language-specific prompt for event data extraction.
        
        Args:
            text: Input text
            language: Language code
            
        Returns:
            Formatted prompt string
        """
        # Language-specific instructions
        language_instructions = {
            'en': "Analyze the following event poster text and extract structured information.",
            'es': "Analiza el siguiente texto del cartel del evento y extrae información estructurada.",
            'fr': "Analysez le texte d'affiche d'événement suivant et extrayez des informations structurées.",
            'de': "Analysieren Sie den folgenden Event-Poster-Text und extrahieren Sie strukturierte Informationen.",
            'it': "Analizza il seguente testo del poster dell'evento ed estrai informazioni strutturate.",
            'pt': "Analise o seguinte texto do cartaz do evento e extraia informações estruturadas.",
            'nl': "Analyseer de volgende evenement poster tekst en haal gestructureerde informatie eruit.",
        }
        
        instruction = language_instructions.get(language, language_instructions['en'])
        
        prompt = f"""
        {instruction}
        Language: {language}
        
        Text: {text}
        
        Please return a JSON object with the following structure:
        {{
            "title": "Event title",
            "artists": ["Artist 1", "Artist 2"],
            "venue": "Venue name",
            "date": "YYYY-MM-DD",
            "time": "HH:MM",
            "language": "{language}",
            "confidence": 0.95,
            "genre": "Music genre or event type",
            "description": "Brief event description",
            "price": "Ticket price if mentioned",
            "website": "Website URL if mentioned",
            "contact": "Contact information if mentioned"
        }}
        
        Rules:
        1. If any field cannot be determined, use null
        2. For dates, use ISO format (YYYY-MM-DD)
        3. For times, use 24-hour format (HH:MM)
        4. Artists should be an array of strings
        5. Confidence should reflect how certain you are about the extraction (0.0-1.0)
        6. Only include information that is clearly stated in the text
        7. Return only the JSON object, no additional text
        """
        
        return prompt
    
    def _parse_ai_response(self, response_text: str) -> Optional[Dict[str, Any]]:
        """
        Parse AI response and extract JSON data.
        
        Args:
            response_text: Raw AI response
            
        Returns:
            Parsed event data or None
        """
        try:
            # Find JSON in response
            json_start = response_text.find('{')
            json_end = response_text.rfind('}') + 1
            
            if json_start == -1 or json_end == 0:
                return None
            
            json_str = response_text[json_start:json_end]
            event_data = json.loads(json_str)
            
            return event_data
            
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse JSON response: {e}")
            return None
        except Exception as e:
            logger.error(f"Error parsing AI response: {e}")
            return None
    
    def _validate_and_enhance_data(self, event_data: Dict[str, Any], language: str) -> Optional[Dict[str, Any]]:
        """
        Validate and enhance extracted event data.
        
        Args:
            event_data: Raw extracted data
            language: Language code
            
        Returns:
            Validated and enhanced data or None
        """
        try:
            # Check if we have at least one essential field
            essential_fields = ['title', 'artists', 'venue']
            has_essential = any(event_data.get(field) for field in essential_fields)
            
            if not has_essential:
                logger.warning("No essential event information found")
                return None
            
            # Validate confidence score
            confidence = event_data.get('confidence', 0.0)
            if confidence < self.confidence_threshold:
                logger.warning(f"Confidence too low: {confidence}")
                return None
            
            # Enhance and normalize data
            enhanced_data = {
                'title': self._normalize_text(event_data.get('title')),
                'artists': self._normalize_artists(event_data.get('artists', [])),
                'venue': self._normalize_text(event_data.get('venue')),
                'date': self._normalize_date(event_data.get('date')),
                'time': self._normalize_time(event_data.get('time')),
                'language': language,
                'confidence': confidence,
                'genre': self._normalize_text(event_data.get('genre')),
                'description': self._normalize_text(event_data.get('description')),
                'price': self._normalize_text(event_data.get('price')),
                'website': self._normalize_url(event_data.get('website')),
                'contact': self._normalize_text(event_data.get('contact'))
            }
            
            # Remove None values
            enhanced_data = {k: v for k, v in enhanced_data.items() if v is not None}
            
            return enhanced_data
            
        except Exception as e:
            logger.error(f"Error validating event data: {e}")
            return None
    
    def _normalize_text(self, text: Any) -> Optional[str]:
        """Normalize text fields."""
        if not text or not isinstance(text, str):
            return None
        text = text.strip()
        return text if text else None
    
    def _normalize_artists(self, artists: Any) -> List[str]:
        """Normalize artists list."""
        if not artists:
            return []
        if isinstance(artists, str):
            # Split by common separators
            import re
            artists = re.split(r'[,&+]|\sand\s|\sy\s|\set\s', artists)
        if isinstance(artists, list):
            return [self._normalize_text(artist) for artist in artists if self._normalize_text(artist)]
        return []
    
    def _normalize_date(self, date: Any) -> Optional[str]:
        """Normalize date format."""
        if not date or not isinstance(date, str):
            return None
        
        # Basic date validation (more sophisticated parsing could be added)
        import re
        if re.match(r'\d{4}-\d{2}-\d{2}', date.strip()):
            return date.strip()
        return None
    
    def _normalize_time(self, time: Any) -> Optional[str]:
        """Normalize time format."""
        if not time or not isinstance(time, str):
            return None
        
        # Basic time validation
        import re
        if re.match(r'\d{2}:\d{2}', time.strip()):
            return time.strip()
        return None
    
    def _normalize_url(self, url: Any) -> Optional[str]:
        """Normalize URL format."""
        if not url or not isinstance(url, str):
            return None
        
        url = url.strip()
        if url.startswith(('http://', 'https://', 'www.')):
            return url
        return None
    
    def get_supported_languages(self) -> List[str]:
        """
        Get list of supported languages.
        
        Returns:
            List of supported language codes
        """
        return self.supported_languages.copy()
    
    def get_extractor_stats(self) -> Dict[str, Any]:
        """
        Get statistics about the extractor configuration.
        
        Returns:
            Dictionary with extractor statistics
        """
        return {
            "default_language": self.default_language,
            "confidence_threshold": self.confidence_threshold,
            "supported_languages": self.supported_languages,
            "model_provider": "google",
            "model_type": "gemini"
        }
