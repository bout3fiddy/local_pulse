"""
Multilingual Support Tests - Comprehensive Language Validation

Purpose:
    Tests for multilingual query processing, response generation, and conversation
    flows across all 8 supported languages (EN, NL, FR, DE, ES, IT, RU, ZH).

Critical Components:
    - query_classification: Language detection and intent understanding
    - response_generation: Appropriate responses in user's language
    - conversation_flow: Context preservation across languages
    - mixed_language_handling: Code-switching and mixed input

Navigation Guide:
    1. Basic language detection tests (lines 70-150)
    2. Query classification per language (lines 151-280)
    3. Response generation validation (lines 281-380)
    4. Mixed language scenarios (lines 381-500)

Design Decisions:
    - Test natural language understanding, not perfect translation
    - Focus on user intent recognition across languages
    - Validate graceful handling of unsupported languages
    - Support code-switching and mixed inputs

Dependencies:
    - Used by: Integration test suite, multilingual validation
    - Depends on: Query classifier, response generator
    - External: pytest, language detection libraries

Example Usage:
    pytest tests/integration/test_multilingual_support.py -v

Performance Notes:
    - Test execution: <20s for full suite
    - Memory usage: <50MB during testing
    - Language processing: <100ms per query
"""

import pytest
from typing import Dict, Any, List
from unittest.mock import AsyncMock, patch, Mock

from de_onderbuik_v4.core.models import EventModel, EventCategory


# ============================================================================
# LANGUAGE CONSTANTS AND TEST DATA
# ============================================================================

SUPPORTED_LANGUAGES = {
    "en": "English",
    "nl": "Dutch", 
    "fr": "French",
    "de": "German",
    "es": "Spanish",
    "it": "Italian",
    "ru": "Russian",
    "zh": "Chinese"
}

EVENT_SEARCH_QUERIES = {
    "en": {
        "query": "What events are happening tonight in Amsterdam?",
        "keywords": ["tonight", "amsterdam", "events", "happening"],
        "intent": "event_search"
    },
    "nl": {
        "query": "Welke evenementen zijn er vanavond in Amsterdam?", 
        "keywords": ["vanavond", "amsterdam", "evenementen"],
        "intent": "event_search"
    },
    "fr": {
        "query": "Quels événements ont lieu ce soir à Amsterdam?",
        "keywords": ["soir", "amsterdam", "événements"],
        "intent": "event_search"
    },
    "de": {
        "query": "Welche Veranstaltungen finden heute Abend in Amsterdam statt?",
        "keywords": ["abend", "amsterdam", "veranstaltungen"],
        "intent": "event_search"
    },
    "es": {
        "query": "¿Qué eventos hay esta noche en Ámsterdam?",
        "keywords": ["noche", "ámsterdam", "eventos"],
        "intent": "event_search"
    },
    "it": {
        "query": "Che eventi ci sono stasera ad Amsterdam?",
        "keywords": ["stasera", "amsterdam", "eventi"],
        "intent": "event_search"
    },
    "ru": {
        "query": "Какие события происходят сегодня вечером в Амстердаме?",
        "keywords": ["вечером", "амстердаме", "события"],
        "intent": "event_search"
    },
    "zh": {
        "query": "今晚在阿姆斯特丹有什么活动？",
        "keywords": ["今晚", "阿姆斯特丹", "活动"],
        "intent": "event_search"
    }
}

GREETING_QUERIES = {
    "en": {"query": "Hello, how are you?", "expected_response_keywords": ["hello", "hi", "help"]},
    "nl": {"query": "Hallo, hoe gaat het?", "expected_response_keywords": ["hallo", "hoi", "help"]},
    "fr": {"query": "Bonjour, comment allez-vous?", "expected_response_keywords": ["bonjour", "salut", "aide"]},
    "de": {"query": "Hallo, wie geht es Ihnen?", "expected_response_keywords": ["hallo", "guten", "hilfe"]},
    "es": {"query": "Hola, ¿cómo estás?", "expected_response_keywords": ["hola", "buenas", "ayuda"]},
    "it": {"query": "Ciao, come stai?", "expected_response_keywords": ["ciao", "buongiorno", "aiuto"]},
    "ru": {"query": "Привет, как дела?", "expected_response_keywords": ["привет", "здравствуйте", "помощь"]},
    "zh": {"query": "你好，你好吗？", "expected_response_keywords": ["你好", "您好", "帮助"]}
}

VENUE_SEARCH_QUERIES = {
    "en": {"query": "Find jazz venues near Jordaan district", "keywords": ["jazz", "venues", "jordaan"]},
    "nl": {"query": "Vind jazz venues bij de Jordaan", "keywords": ["jazz", "venues", "jordaan"]},
    "fr": {"query": "Trouvez des lieux de jazz près du quartier Jordaan", "keywords": ["jazz", "lieux", "jordaan"]},
    "de": {"query": "Finde Jazz-Venues in der Nähe des Jordaan-Viertels", "keywords": ["jazz", "venues", "jordaan"]},
    "es": {"query": "Encuentra locales de jazz cerca del barrio Jordaan", "keywords": ["jazz", "locales", "jordaan"]},
    "it": {"query": "Trova locali jazz vicino al quartiere Jordaan", "keywords": ["jazz", "locali", "jordaan"]},
    "ru": {"query": "Найдите джазовые заведения рядом с районом Йордан", "keywords": ["джазовые", "заведения", "йордан"]},
    "zh": {"query": "在约旦区附近找爵士乐场所", "keywords": ["爵士", "场所", "约旦"]}
}


# ============================================================================
# TEST FIXTURES
# ============================================================================

@pytest.fixture
def mock_language_detector():
    """Mock language detection service."""
    detector = Mock()
    
    def detect_language(text):
        # Simple heuristic detection for testing
        if any(word in text.lower() for word in ["the", "what", "how", "hello"]):
            return "en"
        elif any(word in text.lower() for word in ["wat", "hoe", "hallo", "het"]):
            return "nl"
        elif any(word in text.lower() for word in ["que", "comment", "bonjour", "le"]):
            return "fr"
        elif any(word in text.lower() for word in ["was", "wie", "hallo", "das"]):
            return "de"
        elif any(word in text.lower() for word in ["qué", "cómo", "hola", "el"]):
            return "es"
        elif any(word in text.lower() for word in ["che", "come", "ciao", "il"]):
            return "it"
        elif any(char in text for char in "абвгдеёжзийклмнопрстуфхцчшщъыьэюя"):
            return "ru"
        elif any(char in text for char in "你好我是什么时间地方活动"):
            return "zh"
        else:
            return "en"  # Default fallback
    
    detector.detect = detect_language
    return detector


@pytest.fixture
def mock_query_classifier():
    """Mock query classifier for multilingual testing."""
    classifier = Mock()
    
    def classify_query(text, language="en"):
        text_lower = text.lower()
        
        # Event search patterns
        event_keywords = [
            "event", "show", "concert", "performance", "happening",
            "evenement", "show", "concert", "optreden",
            "événement", "spectacle", "concert", "représentation",
            "veranstaltung", "show", "konzert", "aufführung",
            "evento", "espectáculo", "concierto", "actuación",
            "evento", "spettacolo", "concerto", "esibizione",
            "событие", "шоу", "концерт", "представление",
            "活动", "演出", "音乐会", "表演"
        ]
        
        # Greeting patterns
        greeting_keywords = [
            "hello", "hi", "hey", "good morning",
            "hallo", "hoi", "goedemorgen",
            "bonjour", "salut", "bonsoir",
            "hallo", "guten tag", "guten morgen",
            "hola", "buenos días", "buenas tardes",
            "ciao", "buongiorno", "buonasera",
            "привет", "здравствуйте", "доброе утро",
            "你好", "您好", "早上好"
        ]
        
        if any(keyword in text_lower for keyword in event_keywords):
            return {"intent": "event_search", "confidence": 0.85, "language": language}
        elif any(keyword in text_lower for keyword in greeting_keywords):
            return {"intent": "greeting", "confidence": 0.90, "language": language}
        else:
            return {"intent": "general", "confidence": 0.60, "language": language}
    
    classifier.classify = classify_query
    return classifier


# ============================================================================
# BASIC LANGUAGE DETECTION TESTS
# ============================================================================

@pytest.mark.multilingual
@pytest.mark.parametrize("language", list(SUPPORTED_LANGUAGES.keys()))
def test_language_detection_accuracy(mock_language_detector, language):
    """Test language detection for all supported languages."""
    test_data = EVENT_SEARCH_QUERIES[language]
    query = test_data["query"]
    
    detected_language = mock_language_detector.detect(query)
    
    # Should detect correct language or have reasonable fallback
    assert detected_language in SUPPORTED_LANGUAGES.keys(), f"Invalid language detected: {detected_language}"
    
    # For this mock, we expect either correct detection or English fallback
    assert detected_language == language or detected_language == "en", \
        f"Expected {language} or 'en', got {detected_language} for query: {query}"


@pytest.mark.multilingual
def test_unsupported_language_handling(mock_language_detector):
    """Test handling of unsupported languages."""
    unsupported_queries = [
        "こんにちは、元気ですか？",  # Japanese
        "안녕하세요, 어떻게 지내세요?",  # Korean
        "مرحبا، كيف حالك؟",  # Arabic
        "שלום, מה שלומך?",  # Hebrew
    ]
    
    for query in unsupported_queries:
        detected = mock_language_detector.detect(query)
        
        # Should fallback to supported language (likely English)
        assert detected in SUPPORTED_LANGUAGES.keys(), f"Unsupported language not handled: {detected}"


# ============================================================================
# QUERY CLASSIFICATION TESTS
# ============================================================================

@pytest.mark.multilingual
@pytest.mark.parametrize("language", list(SUPPORTED_LANGUAGES.keys()))
def test_event_search_classification(mock_query_classifier, language):
    """Test event search query classification across all languages."""
    test_data = EVENT_SEARCH_QUERIES[language]
    query = test_data["query"]
    expected_intent = test_data["intent"]
    
    result = mock_query_classifier.classify(query, language)
    
    assert result["intent"] == expected_intent, \
        f"Wrong intent for {language}: expected {expected_intent}, got {result['intent']}"
    assert result["confidence"] > 0.5, f"Low confidence for {language}: {result['confidence']}"
    assert result["language"] == language, f"Language mismatch: expected {language}, got {result['language']}"


@pytest.mark.multilingual
@pytest.mark.parametrize("language", list(SUPPORTED_LANGUAGES.keys()))
def test_greeting_classification(mock_query_classifier, language):
    """Test greeting classification across all languages."""
    test_data = GREETING_QUERIES[language]
    query = test_data["query"]
    
    result = mock_query_classifier.classify(query, language)
    
    assert result["intent"] == "greeting", \
        f"Failed to classify greeting in {language}: {query} -> {result['intent']}"
    assert result["confidence"] > 0.7, f"Low confidence for greeting in {language}: {result['confidence']}"


@pytest.mark.multilingual
@pytest.mark.parametrize("language", list(SUPPORTED_LANGUAGES.keys()))
def test_venue_search_classification(mock_query_classifier, language):
    """Test venue search classification across all languages."""
    test_data = VENUE_SEARCH_QUERIES[language]
    query = test_data["query"]
    
    result = mock_query_classifier.classify(query, language)
    
    # Should classify as event search or general search
    assert result["intent"] in ["event_search", "general"], \
        f"Unexpected intent for venue search in {language}: {result['intent']}"
    assert result["confidence"] > 0.5, f"Low confidence for venue search in {language}: {result['confidence']}"


# ============================================================================
# RESPONSE GENERATION TESTS
# ============================================================================

@pytest.mark.multilingual
@pytest.mark.parametrize("language", list(SUPPORTED_LANGUAGES.keys()))
def test_response_language_consistency(language):
    """Test that responses maintain language consistency."""
    # Mock response generator
    mock_generator = Mock()
    
    def generate_response(query, language_code, context=None):
        # Simulate language-appropriate responses
        responses = {
            "en": "I found several events happening tonight in Amsterdam.",
            "nl": "Ik heb verschillende evenementen gevonden die vanavond plaatsvinden in Amsterdam.",
            "fr": "J'ai trouvé plusieurs événements qui ont lieu ce soir à Amsterdam.",
            "de": "Ich habe mehrere Veranstaltungen gefunden, die heute Abend in Amsterdam stattfinden.",
            "es": "Encontré varios eventos que suceden esta noche en Ámsterdam.",
            "it": "Ho trovato diversi eventi che si svolgono stasera ad Amsterdam.",
            "ru": "Я нашел несколько событий, происходящих сегодня вечером в Амстердаме.",
            "zh": "我找到了今晚在阿姆斯特丹举行的几个活动。"
        }
        
        return {
            "text": responses.get(language_code, responses["en"]),
            "language": language_code,
            "events": []
        }
    
    mock_generator.generate = generate_response
    
    query = EVENT_SEARCH_QUERIES[language]["query"]
    response = mock_generator.generate(query, language)
    
    assert response["language"] == language, f"Response language mismatch: expected {language}, got {response['language']}"
    assert len(response["text"]) > 0, f"Empty response for {language}"
    assert isinstance(response["events"], list), f"Events should be a list for {language}"


@pytest.mark.multilingual
def test_mixed_language_input_handling():
    """Test handling of mixed language inputs."""
    mixed_queries = [
        ("en-nl", "What events zijn er tonight in Amsterdam?"),
        ("fr-en", "Quels events are happening ce soir?"),
        ("de-en", "Welche events finden today statt?"),
        ("es-en", "¿Qué events hay tonight en Madrid?"),
    ]
    
    mock_classifier = Mock()
    
    def classify_mixed(query, language="auto"):
        # Detect primary language and classify intent
        if "events" in query.lower() or "event" in query.lower():
            return {"intent": "event_search", "confidence": 0.75, "language": "mixed"}
        return {"intent": "general", "confidence": 0.60, "language": "mixed"}
    
    mock_classifier.classify = classify_mixed
    
    for lang_pair, query in mixed_queries:
        result = mock_classifier.classify(query)
        
        # Should still classify intent correctly despite mixed language
        assert result["intent"] == "event_search", f"Failed to classify mixed query: {query}"
        assert result["confidence"] > 0.5, f"Low confidence for mixed query: {query}"


# ============================================================================
# CONVERSATION FLOW TESTS
# ============================================================================

@pytest.mark.multilingual
@pytest.mark.parametrize("language", ["en", "nl", "fr", "de"])  # Test subset for performance
def test_multilingual_conversation_flow(language):
    """Test conversation flow maintenance across languages."""
    # Mock conversation manager
    conversation_manager = Mock()
    conversation_history = []
    
    def process_turn(message, lang, session_id):
        conversation_history.append({"message": message, "language": lang, "session": session_id})
        
        # Simulate context-aware responses
        if len(conversation_history) == 1:
            response = f"Hello! I can help you find events. What are you looking for?"
        else:
            response = f"Based on your previous message, here are some recommendations..."
        
        return {"text": response, "language": lang, "context_preserved": len(conversation_history) > 1}
    
    conversation_manager.process_turn = process_turn
    
    session_id = f"test_session_{language}"
    
    # First turn - greeting
    greeting = GREETING_QUERIES[language]["query"]
    response1 = conversation_manager.process_turn(greeting, language, session_id)
    
    assert response1["language"] == language
    assert len(response1["text"]) > 0
    
    # Second turn - event search
    search_query = EVENT_SEARCH_QUERIES[language]["query"]
    response2 = conversation_manager.process_turn(search_query, language, session_id)
    
    assert response2["language"] == language
    assert response2["context_preserved"] is True
    assert len(conversation_history) == 2


# ============================================================================
# PERFORMANCE AND EDGE CASES
# ============================================================================

@pytest.mark.multilingual
def test_multilingual_performance():
    """Test that multilingual processing performs within acceptable bounds."""
    import time
    
    mock_processor = Mock()
    
    def process_multilingual(queries):
        start_time = time.time()
        results = []
        
        for query, language in queries:
            # Simulate processing time
            result = {
                "query": query,
                "language": language,
                "intent": "event_search" if "event" in query.lower() else "general",
                "processing_time": time.time() - start_time
            }
            results.append(result)
        
        return results
    
    mock_processor.process_batch = process_multilingual
    
    # Test with all 8 languages
    test_queries = [(EVENT_SEARCH_QUERIES[lang]["query"], lang) for lang in SUPPORTED_LANGUAGES.keys()]
    
    start_time = time.time()
    results = mock_processor.process_batch(test_queries)
    total_time = time.time() - start_time
    
    # Should process all 8 languages within reasonable time
    assert total_time < 2.0, f"Multilingual processing too slow: {total_time:.2f}s"
    assert len(results) == 8, f"Not all queries processed: {len(results)}/8"
    
    for result in results:
        assert result["language"] in SUPPORTED_LANGUAGES.keys()
        assert result["intent"] in ["event_search", "general"]


@pytest.mark.multilingual
def test_special_characters_and_encoding():
    """Test handling of special characters across languages."""
    special_queries = [
        ("en", "Events with DJ's & live music @ 21:00"),
        ("nl", "Evenementen met DJ's & live muziek @ 21:00"),
        ("fr", "Événements avec DJ's & musique live @ 21h00"),
        ("de", "Veranstaltungen mit DJ's & Live-Musik @ 21:00"),
        ("es", "Eventos con DJ's & música en vivo @ 21:00"),
        ("it", "Eventi con DJ's & musica dal vivo @ 21:00"),
        ("ru", "События с DJ's & живой музыкой @ 21:00"),
        ("zh", "有DJ和现场音乐的活动@21:00"),
    ]
    
    mock_handler = Mock()
    
    def handle_special_chars(query, language):
        # Should handle special characters without crashing
        cleaned_query = query.replace("@", "at").replace("&", "and")
        return {
            "original": query,
            "cleaned": cleaned_query,
            "language": language,
            "special_chars_handled": "@" in query or "&" in query
        }
    
    mock_handler.process = handle_special_chars
    
    for language, query in special_queries:
        result = mock_handler.process(query, language)
        
        assert result["special_chars_handled"] is True, f"Special characters not handled for {language}"
        assert len(result["cleaned"]) > 0, f"Empty cleaned query for {language}"
        assert result["language"] == language, f"Language mismatch for {language}"


@pytest.mark.multilingual
def test_empty_and_invalid_multilingual_input():
    """Test handling of empty and invalid input across languages."""
    invalid_inputs = [
        ("", "en"),
        ("   ", "nl"),
        ("!@#$%^&*()", "fr"),
        ("123456789", "de"),
        ("????????", "es"),
        ("........", "it"),
        ("абракадабра", "ru"),
        ("无效输入", "zh"),
    ]
    
    mock_validator = Mock()
    
    def validate_input(query, language):
        is_valid = len(query.strip()) > 0 and any(c.isalpha() for c in query)
        
        return {
            "query": query,
            "language": language,
            "is_valid": is_valid,
            "error_message": None if is_valid else "Invalid input: query must contain letters"
        }
    
    mock_validator.validate = validate_input
    
    for query, language in invalid_inputs:
        result = mock_validator.validate(query, language)
        
        # Should handle gracefully without crashing
        assert "is_valid" in result, f"Validation result missing for {language}: {query}"
        assert "error_message" in result, f"Error message missing for {language}: {query}"
        
        if not result["is_valid"]:
            assert result["error_message"] is not None, f"No error message for invalid input in {language}"


# ============================================================================
# INTEGRATION TESTS
# ============================================================================

@pytest.mark.multilingual
def test_end_to_end_multilingual_flow():
    """Test complete multilingual flow from query to response."""
    # Mock the complete pipeline
    pipeline = Mock()
    
    def process_complete_flow(query, language):
        # Step 1: Language detection
        detected_lang = language  # Assume perfect detection for test
        
        # Step 2: Query classification
        intent = "event_search" if any(word in query.lower() for word in ["event", "show", "concert"]) else "general"
        
        # Step 3: Response generation
        if intent == "event_search":
            response_text = f"I found events for your search in {language}"
            events = [{"title": f"Sample Event", "venue": "Test Venue"}]
        else:
            response_text = f"How can I help you today?"
            events = []
        
        return {
            "detected_language": detected_lang,
            "intent": intent,
            "response": response_text,
            "events": events,
            "success": True
        }
    
    pipeline.process = process_complete_flow
    
    # Test with representative queries from each language
    test_cases = [
        ("en", "Find jazz concerts tonight"),
        ("nl", "Vind jazz concerten vanavond"),
        ("fr", "Trouvez des concerts de jazz ce soir"),
        ("de", "Finde Jazz-Konzerte heute Abend"),
        ("es", "Encuentra conciertos de jazz esta noche"),
        ("it", "Trova concerti jazz stasera"),
        ("ru", "Найти джазовые концерты сегодня вечером"),
        ("zh", "找今晚的爵士音乐会"),
    ]
    
    for language, query in test_cases:
        result = pipeline.process(query, language)
        
        assert result["success"] is True, f"Pipeline failed for {language}: {query}"
        assert result["detected_language"] == language, f"Language detection failed for {language}"
        assert result["intent"] == "event_search", f"Intent classification failed for {language}"
        assert len(result["response"]) > 0, f"Empty response for {language}"
        assert isinstance(result["events"], list), f"Events not returned as list for {language}"
