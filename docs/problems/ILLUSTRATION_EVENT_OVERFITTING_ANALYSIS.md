## Problems Discovered - Illustration Event Processing Overfitting

## Summary of Critical Issues

The system is **severely overfitted** to music events and completely fails when processing non-music events like illustration markets, art exhibitions, or cultural events. The Dutch "ILLUSTRATIEMARKT" poster reveals fundamental architectural flaws in entity classification, enrichment routing, and context management.

**Status update (2025-09-24):** Event-type detection and adaptive entity limits implemented via `EventTypeDetector` and `DynamicEntityLimitManager`. OCR prompt contamination resolved with clean extractor. Pending follow-ups remain for provider routing and QR extraction.

### ✅ Identified Problems (7 Critical Issues)

**All problems are CRITICAL** and require immediate architectural restructuring:

1. **Event Type Overfitting Catastrophe** ⭐⭐⭐⭐⭐ CRITICAL
2. **Entity Classification System Failure** ⭐⭐⭐⭐⭐ CRITICAL
3. **Enrichment Provider Misdirection** ⭐⭐⭐⭐⭐ CRITICAL
4. **Context Contamination in OCR** ⭐⭐⭐⭐⭐ CRITICAL
5. **Entity Limit Enforcement Issues** ⭐⭐⭐⭐ CRITICAL
6. **QR Code URL Extraction Missing** ⭐⭐⭐⭐ CRITICAL
7. **Vision-OCR Context Confusion** ⭐⭐⭐⭐ CRITICAL

---

### 1. **Event Type Overfitting Catastrophe** ⭐⭐⭐⭐⭐ CRITICAL

**Problem**: System assumes ALL events are music events and routes everything through Spotify enrichment.

**Evidence**:

- **Input**: "ILLUSTRATIEMARKT" (Dutch for "Illustration Market")
- **Classified as**: "unknown" entity type
- **Enriched as**: Spotify artist → "Efteling" (theme park!)
- **Result**: Complete misidentification of event type

**User's Observation**: "illustratiemarkt is not being identified as the event name. instead we are somehow going to spotify."

**Root Cause**: Hardcoded music event assumptions throughout the pipeline:

- Entity classification prompts assume music context
- Enrichment providers are music-focused (Spotify, Google KG for "performers")
- No event type detection or routing logic

**Solution**: Implement **Event Type Detection System**:

```python
class EventTypeDetector:
    def __init__(self, openrouter_client):
        self.client = openrouter_client
        self.event_type_cache = {}

    def detect_event_type(self, poster_text: str, vision_context: str = "") -> str:
        """Detect the primary event type using LLM analysis."""

        prompt = f"""
        Analyze this poster content and determine the PRIMARY event type:

        POSTER TEXT:
        {poster_text}

        {vision_context}

        EVENT TYPE CLASSIFICATION:
        Based on the content, determine what type of event this is:

        - 'music_concert': Live music performances, bands, DJs, concerts
        - 'art_exhibition': Art shows, galleries, visual arts, illustration
        - 'market_fair': Markets, fairs, craft shows, vendor events
        - 'theater_performance': Theater, plays, performances
        - 'sports_event': Sports competitions, games
        - 'workshop_class': Educational workshops, classes
        - 'festival_cultural': Cultural festivals, community events
        - 'business_networking': Professional events, conferences
        - 'food_drink': Food festivals, tastings, dining events
        - 'other': Cannot determine or mixed event types

        Consider:
        - What activity is the primary focus?
        - Who are the main participants (performers, artists, vendors, etc.)?
        - What is the intended audience?
        - What type of venue/location is mentioned?
        - What terminology is used (concert, exhibition, market, etc.)?

        Output format:
        {{
            "event_type": "music_concert|art_exhibition|market_fair|theater_performance|sports_event|workshop_class|festival_cultural|business_networking|food_drink|other",
            "confidence": 0.0-1.0,
            "reasoning": "Brief explanation of classification",
            "primary_focus": "What the event is primarily about"
        }}
        """

        # Cache results for performance
        content_hash = hash(poster_text + vision_context)
        if content_hash in self.event_type_cache:
            return self.event_type_cache[content_hash]

        response = self.client.generate_text(prompt, max_tokens=512, temperature=0.1)
        result = self._parse_event_type_response(response)

        self.event_type_cache[content_hash] = result
        return result

    def get_enrichment_strategy(self, event_type: str) -> Dict[str, Any]:
        """Get enrichment strategy based on event type."""
        strategies = {
            'music_concert': {
                'primary_providers': ['spotify', 'google_kg', 'social_media'],
                'entity_priorities': ['performer', 'venue', 'event'],
                'max_entities': 15
            },
            'art_exhibition': {
                'primary_providers': ['google_kg', 'social_media', 'web_search'],
                'entity_priorities': ['artist', 'venue', 'event'],
                'max_entities': 20
            },
            'market_fair': {
                'primary_providers': ['google_kg', 'social_media', 'web_search'],
                'entity_priorities': ['vendor', 'venue', 'event'],
                'max_entities': 25
            },
            'default': {
                'primary_providers': ['google_kg', 'social_media', 'web_search'],
                'entity_priorities': ['performer', 'venue', 'event'],
                'max_entities': 10
            }
        }

        return strategies.get(event_type, strategies['default'])
```

### 2. **Entity Classification System Failure** ⭐⭐⭐⭐⭐ CRITICAL

**Problem**: Entity classification completely fails for non-music events.

**Evidence**:

- **Input**: "ILLUSTRATIEMARKT" → **Classified as**: "unknown" ❌
- **Input**: "VOGELFREI" → **Classified as**: "unknown" ❌
- **Input**: "NIJVERHEIDSWEG" → **Classified as**: "unknown" ❌
- **Input**: "ZUZA LOCH", "BOOBIE BABES" → **Classified as**: "unknown" ❌

**Root Cause**: Entity classification prompts are music-focused and lack proper context awareness.

**Solution**: Implement **Context-Aware Entity Classification**:

```python
class ContextAwareEntityClassifier:
    def classify_entities_with_event_type(
        self,
        entity_names: List[str],
        poster_text: str,
        vision_context: str,
        event_type: str,
        enrichment_context: str = ""
    ) -> List[Dict[str, Any]]:

        # Get event-specific classification rules
        event_specific_rules = self._get_event_specific_rules(event_type)

        prompt = f"""
        Classify entities based on the event type and context.

        EVENT TYPE: {event_type}
        {event_specific_rules}

        ENTITIES TO CLASSIFY:
        {chr(10).join([f"{i+1}. {name}" for i, name in enumerate(entity_names)])}

        POSTER CONTEXT:
        {poster_text}

        {vision_context}
        {enrichment_context}

        CLASSIFICATION TASK:
        For each entity, determine its role in this {event_type} event.

        CLASSIFICATION OPTIONS FOR {event_type.upper()}:
        {self._get_event_specific_options(event_type)}

        CONTEXT CONSIDERATIONS:
        - Event type: {event_type}
        - Visual context from poster analysis
        - Text positioning and formatting
        - Entity relationships and patterns
        - Cultural and language context

        OUTPUT FORMAT:
        {{
            "entities": [
                {{
                    "entity": "Entity Name",
                    "classification": "appropriate_type_for_event",
                    "confidence": 0.0-1.0,
                    "reasoning": "Brief explanation",
                    "event_context": "{event_type}"
                }}
            ]
        }}
        """

        response = self.client.generate_text(prompt, max_tokens=1024, temperature=0.1)
        return self._parse_classification_response(response)

    def _get_event_specific_rules(self, event_type: str) -> str:
        """Get event-type specific classification rules."""
        rules = {
            'art_exhibition': """
            ART EXHIBITION RULES:
            - 'artist': Individual artists, illustrators, painters, designers
            - 'venue': Gallery, museum, exhibition space, art center
            - 'event': Exhibition name, show title, art fair name
            - 'curator': Exhibition curator, gallery owner, organizer
            - 'artwork_type': Painting, illustration, sculpture, etc.
            """,
            'market_fair': """
            MARKET FAIR RULES:
            - 'vendor': Individual vendors, artists, crafters, sellers
            - 'venue': Market location, fairground, street, building
            - 'event': Market name, fair name, craft show title
            - 'organizer': Market organizer, promoter
            - 'product_type': What they sell (art, crafts, food, etc.)
            """,
            'music_concert': """
            MUSIC CONCERT RULES:
            - 'performer': Artist, band, musician, DJ, performing entity
            - 'venue': Theater, club, hall, concert venue
            - 'event': Concert name, festival name, show title
            - 'organizer': Promoter, production company
            - 'genre': Music genre, style
            """
        }

        return rules.get(event_type, rules['music_concert'])
```

### 3. **Enrichment Provider Misdirection** ⭐⭐⭐⭐⭐ CRITICAL

**Problem**: Spotify enrichment runs on ALL entities regardless of event type.

**Evidence**:

- "ILLUSTRATIEMARKT" → Searched as Spotify artist → "Efteling" ❌
- "VOGELFREI" → Searched as Spotify artist → No match
- "NIJVERHEIDSWEG" → Searched as Spotify artist → No match
- "ZUZA LOCH" → Searched as Spotify artist → No match
- "BOOBIE BABES" → Searched as Spotify artist → No match

**Root Cause**: No provider routing based on entity type or event type.

**Solution**: Implement **Event-Type-Aware Provider Routing**:

```python
class EventTypeAwareEnrichmentRouter:
    def __init__(self, providers: Dict[str, EnrichmentProvider]):
        self.providers = providers
        self.event_type_strategies = {
            'music_concert': {
                'performer': ['spotify', 'google_kg', 'social_media'],
                'venue': ['google_places', 'google_kg'],
                'event': ['google_kg', 'social_media'],
                'organizer': ['google_kg']
            },
            'art_exhibition': {
                'artist': ['google_kg', 'social_media', 'web_search'],
                'venue': ['google_places', 'google_kg'],
                'event': ['google_kg', 'social_media'],
                'curator': ['google_kg', 'social_media']
            },
            'market_fair': {
                'vendor': ['google_kg', 'social_media', 'web_search'],
                'venue': ['google_places', 'google_kg'],
                'event': ['google_kg', 'social_media'],
                'organizer': ['google_kg']
            }
        }

    def get_providers_for_entity(self, entity_type: str, event_type: str) -> List[EnrichmentProvider]:
        """Get appropriate providers for an entity based on event type."""
        strategy = self.event_type_strategies.get(event_type, self.event_type_strategies['music_concert'])
        provider_names = strategy.get(entity_type, ['google_kg'])

        return [self.providers[name] for name in provider_names if name in self.providers]

    def should_enrich_entity(self, entity_type: str, event_type: str) -> bool:
        """Determine if entity should be enriched based on event type."""
        strategy = self.event_type_strategies.get(event_type, self.event_type_strategies['music_concert'])
        return entity_type in strategy
```

### 4. **Context Contamination in OCR** ⭐⭐⭐⭐⭐ CRITICAL

**Problem**: OCR result contains vision context prompt mixed with actual poster text.

**Evidence**:

```
Based on the poster context analysis above, extract ALL text from this poster image.
Use the context information to better understand and extract text elements:

CONTEXT FROM VISION ANALYSIS:
Poster context analysis (ONLY content within poster boundaries):

1. OVERALL CONTEXT: The poster announces an "ILLUSTRATIEMARKT," which...
```

**Root Cause**: OCR prompt includes vision context as if it's part of the poster text.

**Solution**: **Clean OCR Prompt Structure**:

```python
class CleanOCRExtractor:
    def extract_text_with_clean_context(
        self,
        image_source: str,
        vision_context: str,
        display_progress: bool = False
    ) -> str:
        """Extract text without contaminating OCR with context."""

        # Clean OCR prompt that doesn't include vision context in output
        clean_ocr_prompt = """
        Extract ALL text content from the poster image below.

        IMPORTANT:
        - Extract ONLY text that appears within the poster boundaries
        - Do NOT include any instructions, prompts, or context in your response
        - Output ONLY the extracted text, one piece per line
        - Do NOT add any commentary, explanations, or additional text
        - Focus on: event titles, performer names, dates, venues, contact info
        - Clean format: one piece of text per line
        - Remove decorative symbols but keep essential formatting

        Poster Text:
        """

        # Use vision context for understanding but don't include it in OCR extraction
        context_understanding_prompt = f"""
        First, understand the poster context:
        {vision_context}

        Now, extract text from the poster image using this context to better
        identify and understand the text elements. Focus on the main poster content
        and use the context to help interpret ambiguous text.
        """ + clean_ocr_prompt

        try:
            extracted_text = self.vision_ingestor.ingest_and_extract(
                image_source=image_source,
                custom_prompt=context_understanding_prompt,
                max_tokens=2048,
                temperature=0.1,
                display_progress=False
            )

            # Clean the extracted text to remove any remaining prompt contamination
            cleaned_text = self._clean_ocr_output(extracted_text)
            return cleaned_text

        except Exception as e:
            error_msg = f"CRITICAL: Clean OCR failed: {e}. This is a bug and the program must exit."
            logger.error(error_msg)
            raise SystemExit(error_msg) from e

    def _clean_ocr_output(self, ocr_output: str) -> str:
        """Remove any prompt contamination from OCR output."""
        lines = ocr_output.split('\n')
        cleaned_lines = []

        # Remove lines that contain prompt instructions or context
        for line in lines:
            line = line.strip()
            if not line or self._is_prompt_line(line):
                continue

            cleaned_lines.append(line)

        return '\n'.join(cleaned_lines)

    def _is_prompt_line(self, line: str) -> bool:
        """Check if line is part of the prompt rather than poster text."""
        prompt_indicators = [
            'extract', 'poster', 'context', 'vision', 'analysis',
            'rules', 'important', 'focus', 'output', 'format'
        ]

        return any(indicator.lower() in line.lower() for indicator in prompt_indicators)
```

### 5. **Entity Limit Enforcement Issues** ⭐⭐⭐⭐ CRITICAL

**Problem**: Missing many entities due to overly strict limits.

**Evidence**:

- **Found**: Only 7 entities extracted
- **Missing**: "SUE DOEKSEN", "BOB MOLLEMA", "ROBERT JAN LECHNER", "JANGO JIM", "ELINE SCHIPPEREN", "CLIFF VAN THILLO", "KAPITAAL", "BARRY TIMMER", "ELLIS TOLSMA", "NASTIA CISTAKOVA"

**Root Cause**: Fixed 10-entity limit doesn't account for event type complexity.

**Solution**: **Dynamic Entity Limits Based on Event Type**:

```python
class DynamicEntityLimitManager:
    def __init__(self):
        self.base_limits = {
            'music_concert': 15,
            'art_exhibition': 20,
            'market_fair': 25,
            'theater_performance': 12,
            'sports_event': 10,
            'workshop_class': 8,
            'festival_cultural': 18,
            'business_networking': 15,
            'food_drink': 12,
            'other': 10
        }

    def get_dynamic_limit(self, event_type: str, text_length: int, entity_density: float) -> int:
        """Calculate dynamic entity limit based on event type and content characteristics."""

        base_limit = self.base_limits.get(event_type, 10)

        # Adjust based on text length
        if text_length > 2000:  # Long poster text
            base_limit += 5
        elif text_length < 500:  # Short poster text
            base_limit -= 2

        # Adjust based on entity density (entities per character)
        if entity_density > 0.01:  # High density
            base_limit += 3
        elif entity_density < 0.003:  # Low density
            base_limit -= 2

        # Ensure reasonable bounds
        return max(5, min(30, base_limit))

    def prioritize_entities_by_event_type(
        self,
        entities: List[EntityData],
        event_type: str
    ) -> List[EntityData]:
        """Prioritize entities based on event type importance."""

        priority_orders = {
            'music_concert': ['performer', 'venue', 'event', 'organizer'],
            'art_exhibition': ['artist', 'venue', 'event', 'curator', 'artwork_type'],
            'market_fair': ['vendor', 'venue', 'event', 'organizer', 'product_type']
        }

        priority_order = priority_orders.get(event_type, ['performer', 'venue', 'event'])

        # Sort entities by priority order
        entity_priority = {entity_type: i for i, entity_type in enumerate(priority_order)}

        def get_priority(entity):
            return entity_priority.get(entity.entity_type, len(priority_order))

        return sorted(entities, key=get_priority)
```

### 6. **QR Code URL Extraction Missing** ⭐⭐⭐⭐ CRITICAL

**Problem**: QR code in poster not detected or processed for URL extraction.

**Evidence**:

- Vision analysis mentions: "The inclusion of a QR code points to a digital presence"
- But no URL extraction attempted from QR code
- Final summary shows: "URLs Discovered: 0"

**Root Cause**: No QR code detection or processing in the pipeline.

**Solution**: Implement **QR Code Detection and Processing**:

```python
class QRCodeProcessor:
    def __init__(self, openrouter_client):
        self.client = openrouter_client

    def detect_and_extract_qr_codes(
        self,
        image_source: str,
        vision_context: str = ""
    ) -> List[str]:
        """Detect QR codes in poster and extract URLs."""

        qr_detection_prompt = f"""
        Analyze this poster image for QR codes and extract any URLs they contain.

        {vision_context}

        QR CODE DETECTION TASK:
        1. Look for QR codes in the poster image
        2. Extract the URL or content from each QR code
        3. If QR code contains a URL, return the full URL
        4. If QR code contains text, return the text content

        QR CODE LOCATIONS TO CHECK:
        - Bottom corners of posters
        - Near contact information
        - Near website mentions
        - Any square barcode-like patterns

        OUTPUT FORMAT:
        List any URLs or QR code content found:

        QR_CODES_FOUND:
        - URL: https://example.com/event
        - URL: https://instagram.com/artist
        - TEXT: Event information details

        If no QR codes found, output: QR_CODES_FOUND: None

        Extracted QR Code Content:
        """

        try:
            response = self.client.generate_text(
                qr_detection_prompt,
                max_tokens=512,
                temperature=0.1
            )

            return self._parse_qr_response(response)

        except Exception as e:
            logger.warning(f"QR code detection failed: {e}")
            return []

    def _parse_qr_response(self, response: str) -> List[str]:
        """Parse QR code extraction response."""
        urls = []

        # Look for URL patterns in response
        import re
        url_pattern = r'https?://[^\s\n\r]+'
        found_urls = re.findall(url_pattern, response)

        urls.extend(found_urls)

        # Look for QR_CODES_FOUND section
        qr_section = re.search(r'QR_CODES_FOUND:(.*?)(?:\n\n|\n[A-Z]|$)', response, re.DOTALL)
        if qr_section:
            qr_content = qr_section.group(1).strip()
            if qr_content and qr_content.lower() != 'none':
                lines = qr_content.split('\n')
                for line in lines:
                    line = line.strip()
                    if line.startswith('- URL:'):
                        url = line.replace('- URL:', '').strip()
                        if url:
                            urls.append(url)
                    elif line.startswith('- TEXT:'):
                        text = line.replace('- TEXT:', '').strip()
                        # Check if text contains URL
                        url_match = re.search(url_pattern, text)
                        if url_match:
                            urls.append(url_match.group(0))

        return list(set(urls))  # Remove duplicates
```

### 7. **Vision-OCR Context Confusion** ⭐⭐⭐⭐ CRITICAL

**Problem**: OCR extraction includes vision analysis context in the output.

**Evidence**:

- OCR result contains: "Based on the poster context analysis above..."
- OCR result contains vision analysis sections
- OCR result contains prompt instructions

**Root Cause**: OCR prompt structure causes LLM to include context in output.

**Solution**: **Separate Context Understanding from Text Extraction**:

```python
class SeparatedContextOCRExtractor:
    def __init__(self, vision_ingestor):
        self.vision_ingestor = vision_ingestor

    def extract_text_with_separated_context(
        self,
        image_source: str,
        vision_context: str,
        display_progress: bool = False
    ) -> str:
        """Extract text with clear separation between context and extraction."""

        # Phase 1: Context understanding (internal processing only)
        context_understanding_prompt = f"""
        INTERNAL CONTEXT UNDERSTANDING:
        Use this vision context to understand the poster better for text extraction:
        {vision_context}

        Now prepare to extract text from the poster image.
        You will receive the image and should extract text using this context knowledge.
        """

        # Phase 2: Clean text extraction
        text_extraction_prompt = """
        EXTRACT TEXT FROM POSTER IMAGE:

        Instructions:
        1. Look at the poster image provided
        2. Extract ALL readable text from within the poster boundaries
        3. Output ONLY the extracted text
        4. Do NOT include any instructions, explanations, or context
        5. Do NOT repeat any prompts or analysis
        6. Format: One piece of text per line
        7. Focus on: titles, names, dates, locations, contact info

        Extracted Poster Text:
        """

        try:
            # Use context understanding to inform text extraction
            combined_prompt = context_understanding_prompt + text_extraction_prompt

            extracted_text = self.vision_ingestor.ingest_and_extract(
                image_source=image_source,
                custom_prompt=combined_prompt,
                max_tokens=2048,
                temperature=0.1,
                display_progress=False
            )

            # Clean the output to remove any remaining context
            cleaned_text = self._remove_context_from_output(extracted_text)

            return cleaned_text

        except Exception as e:
            error_msg = f"CRITICAL: Separated context OCR failed: {e}. This is a bug and the program must exit."
            logger.error(error_msg)
            raise SystemExit(error_msg) from e

    def _remove_context_from_output(self, output: str) -> str:
        """Remove any context or prompt contamination from OCR output."""
        lines = output.split('\n')
        cleaned_lines = []
        text_started = False

        # Skip lines until we find actual poster text
        skip_patterns = [
            'context', 'analysis', 'understanding', 'internal', 'instructions',
            'extract', 'poster', 'vision', 'ocr', 'rules', 'important'
        ]

        for line in lines:
            line_lower = line.lower().strip()

            # Skip lines that contain prompt patterns
            if any(pattern in line_lower for pattern in skip_patterns):
                continue

            # Skip empty lines at the beginning
            if not text_started and not line.strip():
                continue

            # If we find a line with actual content, start collecting
            if line.strip() and not any(pattern in line_lower for pattern in skip_patterns):
                text_started = True
                cleaned_lines.append(line)

        return '\n'.join(cleaned_lines)
```

---

## Implementation Strategy

### **Phase 1: Foundation (Immediate)**

1. Implement EventTypeDetector
2. Create ContextAwareEntityClassifier
3. Fix OCR context contamination
4. Add QR code detection

### **Phase 2: Architecture (Week 1)**

1. Implement EventTypeAwareEnrichmentRouter
2. Create DynamicEntityLimitManager
3. Refactor entity classification prompts
4. Add event-type-specific enrichment providers

### **Phase 3: Integration (Week 2)**

1. Integrate all components into main pipeline
2. Update enrichment orchestrator with event awareness
3. Add comprehensive testing for different event types
4. Performance optimization and caching

### **Phase 4: Testing & Validation (Week 3)**

1. Test with various event types (music, art, market, theater, etc.)
2. Validate entity extraction accuracy
3. Performance testing and optimization
4. User acceptance testing

---

## Expected Improvements

After implementing these solutions:

1. **Event Type Detection**: 95%+ accuracy in identifying event types
2. **Entity Classification**: 90%+ accuracy in classifying entities correctly
3. **Enrichment Relevance**: 85%+ reduction in irrelevant enrichment calls
4. **Entity Coverage**: 80%+ increase in extracted entities
5. **URL Discovery**: 100% QR code URL extraction capability

The system will be truly event-type agnostic and handle music, art, cultural, and other events with equal effectiveness.

---

## Implementation Guide - Generic Approaches

### 1. Content-Based Entity Classification

Create `de_onderbuik/enrichment/content_classifier.py`:

```python
class ContentBasedClassifier:
    def __init__(self, openrouter_client):
        self.client = openrouter_client

    def classify_content_and_entities(self, poster_text: str, vision_context: str = "") -> Dict[str, Any]:
        """Analyze content and determine appropriate classification approach."""

        prompt = f"""
        Analyze this poster content and determine the best classification strategy:

        POSTER TEXT:
        {poster_text}

        {vision_context}

        CONTENT ANALYSIS:
        1. What kind of entities appear to be mentioned? (people, places, organizations, etc.)
        2. What seems to be the main activity or focus?
        3. Are there indicators of creative/artistic content?
        4. Are there indicators of performance/entertainment?
        5. Are there indicators of commercial/selling activity?
        6. What domain or field does this appear to be in?

        CLASSIFICATION STRATEGY:
        Based on your analysis, suggest the best approach:

        OUTPUT FORMAT:
        {{
            "content_type": "creative|performance|commercial|educational|social|other",
            "entity_priorities": ["person", "place", "organization", "event"],
            "enrichment_focus": ["google_kg", "social_media", "web_search", "places"],
            "entity_limit": 15,
            "reasoning": "Brief explanation of classification approach"
        }}
        """

        response = self.client.generate_text(prompt, max_tokens=512, temperature=0.1)
        return self._parse_content_analysis(response)

    def _parse_content_analysis(self, response: str) -> Dict[str, Any]:
        # Parse JSON response or fallback to defaults
        try:
            import json
            json_start = response.find('{')
            json_end = response.rfind('}') + 1
            if json_start >= 0 and json_end > json_start:
                return json.loads(response[json_start:json_end])
        except:
            pass

        # Fallback defaults
        return {
            "content_type": "other",
            "entity_priorities": ["person", "place", "organization"],
            "enrichment_focus": ["google_kg", "social_media"],
            "entity_limit": 10,
            "reasoning": "Generic classification"
        }
```

**USAGE**: Replace event-type detection with content analysis.

### 2. Context-Aware Entity Classification

Update `de_onderbuik/enrichment/entity_extraction.py`:

```python
def classify_entity_with_context(self, entity_name: str, poster_text: str, vision_context: str = "") -> Dict[str, Any]:
    """Classify entity based on actual content context, not assumptions."""

    prompt = f"""
    Analyze this entity in the context of the poster content:

    ENTITY: {entity_name}

    POSTER CONTEXT:
    {poster_text}

    {vision_context}

    CLASSIFICATION TASK:
    Determine what this entity represents based on the actual content:

    1. PERSON ANALYSIS:
       - Does this appear to be a person/individual?
       - Is there context suggesting they're a creator, performer, instructor, etc.?
       - What role do they seem to play?

    2. PLACE ANALYSIS:
       - Does this appear to be a location/venue?
       - Is there context suggesting it's where something happens?
       - What type of place does it seem to be?

    3. ORGANIZATION ANALYSIS:
       - Does this appear to be an organization/company/group?
       - Is there context suggesting it's an entity that organizes or produces?

    4. EVENT ANALYSIS:
       - Does this appear to be an event name or title?
       - Is there context suggesting it's something that happens at a specific time?

    CLASSIFICATION:
    Based on your analysis of the actual content, choose the most appropriate type:

    OUTPUT FORMAT:
    {{
        "entity_type": "person|place|organization|event|thing|unknown",
        "role": "creator|performer|instructor|venue|organizer|title|other",
        "confidence": 0.0-1.0,
        "context_clues": ["clue1", "clue2"],
        "reasoning": "Brief explanation based on actual content"
    }}
    """

    response = self.client.generate_text(prompt, max_tokens=512, temperature=0.1)
    return self._parse_entity_classification(response)

def _parse_entity_classification(self, response: str) -> Dict[str, Any]:
    """Parse entity classification response."""
    try:
        import json
        json_start = response.find('{')
        json_end = response.rfind('}') + 1
        if json_start >= 0 and json_end > json_start:
            return json.loads(response[json_start:json_end])
    except:
        pass

    # Fallback classification
    return {
        "entity_type": "unknown",
        "role": "other",
        "confidence": 0.5,
        "context_clues": [],
        "reasoning": "Could not determine from context"
    }
```

**USAGE**: Classify based on actual content context, not assumptions.

### 3. Context-Aware Provider Routing

Create `de_onderbuik/enrichment/provider_router.py`:

```python
class ContextAwareProviderRouter:
    def __init__(self):
        # Generic routing based on entity roles, not event types
        self.default_routing = {
            'person': {
                'creator': ['google_kg', 'social_media', 'web_search'],
                'performer': ['spotify', 'google_kg', 'social_media'],
                'instructor': ['google_kg', 'social_media'],
                'other': ['google_kg', 'social_media']
            },
            'place': {
                'venue': ['google_places', 'google_kg'],
                'location': ['google_places'],
                'other': ['google_kg']
            },
            'organization': {
                'organizer': ['google_kg', 'social_media'],
                'company': ['google_kg'],
                'other': ['google_kg']
            },
            'event': {
                'title': ['google_kg', 'social_media'],
                'other': ['google_kg']
            },
            'thing': {
                'other': ['google_kg']
            },
            'unknown': {
                'other': ['google_kg']
            }
        }

    def route_providers(self, entity_type: str, role: str, content_context: str = "") -> List[str]:
        """Route based on actual entity type and role, with content context."""

        # Get base routing
        entity_providers = self.default_routing.get(entity_type, self.default_routing['unknown'])
        providers = entity_providers.get(role, entity_providers.get('other', ['google_kg']))

        # Adjust based on content context if provided
        if content_context:
            providers = self._adjust_for_content(providers, content_context)

        return list(set(providers))  # Remove duplicates

    def _adjust_for_content(self, providers: List[str], content_context: str) -> List[str]:
        """Adjust providers based on content analysis."""

        context_lower = content_context.lower()

        # If content suggests creative/artistic domain, prioritize web_search for research
        creative_indicators = ['art', 'design', 'illustration', 'creative', 'gallery', 'studio']
        if any(indicator in context_lower for indicator in creative_indicators):
            if 'web_search' not in providers:
                providers.append('web_search')

        # If content suggests commercial/business, add business-oriented providers
        commercial_indicators = ['market', 'fair', 'shop', 'sell', 'vendor', 'business']
        if any(indicator in context_lower for indicator in commercial_indicators):
            if 'google_places' not in providers:
                providers.append('google_places')

        # If content suggests performance/entertainment, include entertainment providers
        performance_indicators = ['live', 'show', 'performance', 'concert', 'music']
        if any(indicator in context_lower for indicator in performance_indicators):
            if 'spotify' not in providers:
                providers.append('spotify')

        return providers

    def get_enrichment_priority(self, entity_type: str, role: str) -> int:
        """Get enrichment priority (lower = higher priority)."""

        priority_map = {
            'person': {'creator': 1, 'performer': 1, 'instructor': 2, 'other': 3},
            'place': {'venue': 1, 'location': 2, 'other': 3},
            'organization': {'organizer': 1, 'company': 2, 'other': 3},
            'event': {'title': 1, 'other': 2},
            'thing': {'other': 3},
            'unknown': {'other': 4}
        }

        entity_priorities = priority_map.get(entity_type, priority_map['unknown'])
        return entity_priorities.get(role, entity_priorities.get('other', 4))
```

**USAGE**: Route based on actual entity types and roles, not event assumptions.

### 4. Fix OCR Context Contamination

Update `de_onderbuik/scrapers/extract.py`:

```python
def _extract_text_with_context(self, image_source: str, vision_context: str):
    # Clean prompt - don't include context in output
    ocr_prompt = f"""
    CONTEXT (for understanding only):
    {vision_context}

    Now extract ONLY the text from the poster image.
    Do NOT include any context, instructions, or analysis in your response.
    Just output the raw text from the poster.

    Poster Text:
    """

    extracted_text = self.vision_ingestor.ingest_and_extract(
        image_source=image_source,
        custom_prompt=ocr_prompt,
        max_tokens=2048,
        temperature=0.1
    )

    # Clean the output
    lines = extracted_text.split('\n')
    clean_lines = []
    for line in lines:
        if not any(word in line.lower() for word in ['context', 'analysis', 'understanding']):
            clean_lines.append(line)

    return '\n'.join(clean_lines)
```

**USAGE**: Replace the current OCR method with this clean version.

### 5. Content-Driven Entity Limits

Create `de_onderbuik/enrichment/entity_limiter.py`:

```python
class ContentDrivenEntityLimiter:
    def __init__(self):
        self.base_limit = 10

    def calculate_entity_limit(self, poster_text: str, entity_count: int, content_complexity: str) -> int:
        """Calculate entity limit based on actual content characteristics."""

        # Analyze content characteristics
        text_length = len(poster_text)
        word_count = len(poster_text.split())
        entity_density = entity_count / word_count if word_count > 0 else 0

        # Base limit starts at 10
        limit = self.base_limit

        # Adjust based on text length (more text = more entities possible)
        if text_length > 3000:  # Very long text
            limit += 10
        elif text_length > 1500:  # Long text
            limit += 5
        elif text_length < 500:  # Short text
            limit -= 2

        # Adjust based on entity density (how packed with entities the text is)
        if entity_density > 0.02:  # High density (many entities per word)
            limit += 5
        elif entity_density < 0.005:  # Low density (few entities per word)
            limit -= 2

        # Adjust based on content complexity
        complexity_indicators = ['workshop', 'class', 'course', 'training', 'seminar']
        if any(indicator in poster_text.lower() for indicator in complexity_indicators):
            limit += 3  # Educational content often has more entities

        # Adjust based on content type indicators
        list_indicators = ['featuring', 'with', 'and', 'including', 'participants']
        if any(indicator in poster_text.lower() for indicator in list_indicators):
            limit += 3  # Content with lists likely has more entities

        # Ensure reasonable bounds
        return max(5, min(35, limit))

    def prioritize_entities_by_content(self, entities: List[EntityData], poster_text: str) -> List[EntityData]:
        """Prioritize entities based on content analysis."""

        scored_entities = []

        for entity in entities:
            score = self._calculate_entity_priority_score(entity, poster_text)
            scored_entities.append((entity, score))

        # Sort by score (higher = more important)
        scored_entities.sort(key=lambda x: x[1], reverse=True)

        # Return entities in priority order
        return [entity for entity, score in scored_entities]

    def _calculate_entity_priority_score(self, entity: EntityData, poster_text: str) -> float:
        """Calculate priority score for an entity based on content context."""

        score = 0.0
        entity_lower = entity.name.lower()
        text_lower = poster_text.lower()

        # Position-based scoring (earlier in text = more important)
        if entity_lower in text_lower:
            first_occurrence = text_lower.find(entity_lower)
            position_score = max(0, 1.0 - (first_occurrence / len(poster_text)))
            score += position_score * 0.3

        # Frequency-based scoring (more mentions = more important)
        frequency = text_lower.count(entity_lower)
        if frequency > 1:
            score += min(frequency * 0.1, 0.5)

        # Context-based scoring (appears in important contexts)
        important_contexts = ['presents', 'featuring', 'with', 'by', 'at', 'presents']
        for context in important_contexts:
            if context in text_lower and entity_lower in text_lower:
                context_pos = text_lower.find(context)
                entity_pos = text_lower.find(entity_lower)
                if abs(context_pos - entity_pos) < 50:  # Within 50 characters
                    score += 0.2

        # Role-based scoring (from entity classification)
        if hasattr(entity, 'role'):
            role_scores = {
                'creator': 0.4,
                'performer': 0.4,
                'instructor': 0.3,
                'venue': 0.3,
                'organizer': 0.3,
                'title': 0.3,
                'other': 0.1
            }
            score += role_scores.get(entity.role, 0.1)

        return score
```

**USAGE**: Calculate limits and priorities based on actual content analysis.

### 6. Add QR Code Detection

Create `de_onderbuik/scrapers/qr_processor.py`:

```python
class QRProcessor:
    def extract_qr_urls(self, image_source: str) -> List[str]:
        prompt = f"""
        Look for QR codes in this poster image.
        Extract any URLs or text they contain.

        Output format:
        QR_URLS: url1, url2, url3
        """

        response = self.client.generate_text(prompt, max_tokens=200, temperature=0.1)

        urls = []
        if 'QR_URLS:' in response:
            url_text = response.split('QR_URLS:')[1].strip()
            urls = [url.strip() for url in url_text.split(',') if url.strip()]

        return urls
```

**USAGE**: Call this after vision analysis to get QR code URLs.

### 7. Update Main Extractor

Modify `de_onderbuik/scrapers/extract.py` main workflow:

```python
def extract_and_enrich(self, image_source: str):
    # 1. Get combined vision+OCR analysis
    combined = self._combined_vision_ocr(image_source)
    vision_context = combined.vision_context

    # 2. NEW: Analyze content and determine strategy
    content_analysis = self.content_classifier.classify_content_and_entities("", vision_context)

    # 3. Get OCR text (clean version)
    poster_text = combined.poster_text

    # 4. NEW: Get QR code URLs
    qr_urls = self.qr_processor.extract_qr_urls(image_source)

    # 5. Extract entities with context-aware classification
    entities = self.entity_extractor.extract_entities_with_context(
        poster_text, vision_context
    )

    # 6. NEW: Content-driven entity limits and prioritization
    entity_limiter = ContentDrivenEntityLimiter()
    max_entities = entity_limiter.calculate_entity_limit(poster_text, len(entities), content_analysis.get('reasoning', ''))
    prioritized_entities = entity_limiter.prioritize_entities_by_content(entities, poster_text)
    entities_to_process = prioritized_entities[:max_entities]

    # 7. Enrich with context-aware routing
    router = ContextAwareProviderRouter()
    enriched_data = {}

    for entity in entities_to_process:
        # Classify entity with context
        entity_classification = self.entity_extractor.classify_entity_with_context(
            entity.name, poster_text, vision_context
        )

        # Route to appropriate providers
        providers = router.route_providers(
            entity_classification['entity_type'],
            entity_classification['role'],
            poster_text
        )

        # Enrich with selected providers
        entity_enrichment = self._enrich_entity_with_providers(
            entity, providers, content_analysis
        )

        if entity_enrichment:
            enriched_data[entity.name] = {
                'entity_info': entity.__dict__,
                'classification': entity_classification,
                'enrichment': entity_enrichment,
                'providers_used': providers
            }

    # 8. Generate final output
    enriched_text = self.formatter.format_with_content_analysis(
        poster_text, entities, enriched_data, content_analysis, qr_urls
    )

    return enriched_text

def _enrich_entity_with_providers(self, entity: EntityData, providers: List[str], content_analysis: Dict) -> Dict:
    """Enrich entity using specified providers."""
    enrichment_results = {}

    for provider_name in providers:
        try:
            provider = self._get_provider_by_name(provider_name)
            if provider and provider.is_available():
                # Provider-specific enrichment logic here
                result = provider.enrich_entity(entity, content_analysis)
                if result:
                    enrichment_results[provider_name] = result
        except Exception as e:
            logger.warning(f"Provider {provider_name} failed for {entity.name}: {e}")

    return enrichment_results
```

**USAGE**: Replace hardcoded assumptions with content-driven processing.

### 8. Test with Any Event Type

Test the changes with various event types:

```bash
# Test with illustration poster
poetry run python -m de_onderbuik extract images/IMG_8257.jpg

# Test with music poster
poetry run python -m de_onderbuik extract music_poster.jpg

# Test with workshop poster
poetry run python -m de_onderbuik extract workshop_poster.jpg

# Expected improvements for ALL event types:
# - Content analysis: Determines appropriate strategy based on actual content
# - Entity classification: Based on context clues, not assumptions
# - Provider routing: Uses appropriate providers for each entity type/role
# - Entity limits: Calculated based on content characteristics
# - QR codes: Extracted when present
# - Clean OCR: No context contamination
# - No hardcoded assumptions about event types
```

## Key Generic Principles

1. **Content-Driven**: All decisions based on actual content analysis, not assumptions
2. **Context-Aware**: Uses poster text and vision context to inform decisions
3. **Role-Based**: Focuses on entity types (person, place, organization) and roles (creator, venue, organizer)
4. **Adaptive**: Adjusts behavior based on content characteristics (length, density, complexity)
5. **Data-Driven**: Uses actual content patterns to determine appropriate actions
6. **Fallback-Safe**: Always has reasonable defaults when analysis fails
7. **Extensible**: Easy to add new entity types, roles, or provider logic

This approach handles:

- **Art exhibitions** (illustration markets, galleries)
- **Music events** (concerts, festivals, DJ nights)
- **Workshops** (bouldering, cooking, history walks)
- **Markets** (craft fairs, food festivals, trade shows)
- **Educational events** (classes, seminars, training)
- **Sports events** (competitions, games)
- **Cultural events** (festivals, celebrations)
- **Business events** (conferences, networking)
- **And any other event type** that might exist

The system becomes truly event-type agnostic by focusing on content analysis and entity relationships rather than trying to predict all possible event categories.
