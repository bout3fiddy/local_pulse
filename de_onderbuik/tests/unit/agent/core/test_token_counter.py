"""
Unit tests for the TokenCounter class.

Tests token counting functionality across various data types
and message formats to ensure accurate token management.
"""

import json
import pytest
import tiktoken

from de_onderbuik.agent.core.token_counter import TokenCounter


class TestTokenCounter:
    """Test the TokenCounter class."""
    
    def test_initialization_default_model(self):
        """Test initialization with default model."""
        counter = TokenCounter()
        assert counter.model == "gpt-4"
        assert counter.encoding is not None
    
    def test_initialization_custom_model(self):
        """Test initialization with custom model."""
        counter = TokenCounter(model="gpt-3.5-turbo")
        assert counter.model == "gpt-3.5-turbo"
        assert counter.encoding is not None
    
    def test_count_tokens_none(self):
        """Test token counting for None input."""
        counter = TokenCounter()
        assert counter.count_tokens(None) == 0
    
    def test_count_tokens_empty_string(self):
        """Test token counting for empty string."""
        counter = TokenCounter()
        assert counter.count_tokens("") == 0
    
    def test_count_tokens_simple_string(self):
        """Test token counting for simple strings."""
        counter = TokenCounter()
        
        # Test simple words
        result = counter.count_tokens("hello")
        assert result > 0
        assert isinstance(result, int)
        
        # Test longer text
        text = "This is a longer piece of text to test token counting."
        result = counter.count_tokens(text)
        assert result > 5  # Should be multiple tokens
    
    def test_count_tokens_dictionary(self):
        """Test token counting for dictionary data."""
        counter = TokenCounter()
        
        data = {
            "key1": "value1",
            "key2": "value2",
            "nested": {
                "inner_key": "inner_value"
            }
        }
        
        result = counter.count_tokens(data)
        assert result > 0
        
        # Should be equivalent to JSON string token count
        json_str = json.dumps(data, separators=(',', ':'))
        expected = len(counter.encoding.encode(json_str))
        assert result == expected
    
    def test_count_tokens_list(self):
        """Test token counting for list data."""
        counter = TokenCounter()
        
        data = ["item1", "item2", {"nested": "object"}, 123]
        
        result = counter.count_tokens(data)
        assert result > 0
        
        # Should be equivalent to JSON string token count
        json_str = json.dumps(data, separators=(',', ':'))
        expected = len(counter.encoding.encode(json_str))
        assert result == expected
    
    def test_count_tokens_other_types(self):
        """Test token counting for other data types."""
        counter = TokenCounter()
        
        # Test integer
        result = counter.count_tokens(12345)
        assert result > 0
        
        # Test float
        result = counter.count_tokens(123.45)
        assert result > 0
        
        # Test boolean
        result = counter.count_tokens(True)
        assert result > 0
    
    def test_count_tokens_consistency(self):
        """Test that token counting is consistent across calls."""
        counter = TokenCounter()
        
        data = {"test": "data", "numbers": [1, 2, 3]}
        
        result1 = counter.count_tokens(data)
        result2 = counter.count_tokens(data)
        
        assert result1 == result2
    
    def test_count_tokens_in_messages_empty(self):
        """Test counting tokens in empty message list."""
        counter = TokenCounter()
        assert counter.count_tokens_in_messages([]) == 0
    
    def test_count_tokens_in_messages_strings(self):
        """Test counting tokens in list of strings."""
        counter = TokenCounter()
        
        messages = ["Hello", "How are you?", "I'm fine, thanks!"]
        
        result = counter.count_tokens_in_messages(messages)
        
        # Should equal sum of individual token counts
        expected = sum(counter.count_tokens(msg) for msg in messages)
        assert result == expected
    
    def test_count_tokens_in_messages_with_content_attr(self):
        """Test counting tokens in messages with content attribute."""
        counter = TokenCounter()
        
        class MockMessage:
            def __init__(self, content):
                self.content = content
        
        messages = [
            MockMessage("Hello world"),
            MockMessage("This is a test message"),
            MockMessage("Another message here")
        ]
        
        result = counter.count_tokens_in_messages(messages)
        
        # Should equal sum of content token counts
        expected = sum(counter.count_tokens(msg.content) for msg in messages)
        assert result == expected
    
    def test_count_tokens_in_messages_dict_format(self):
        """Test counting tokens in dictionary format messages."""
        counter = TokenCounter()
        
        messages = [
            {"content": "Hello world", "role": "user"},
            {"content": "Hi there!", "role": "assistant"},
            {"content": "How can I help?", "role": "assistant"}
        ]
        
        result = counter.count_tokens_in_messages(messages)
        
        # Should count only content fields
        expected = sum(counter.count_tokens(msg["content"]) for msg in messages)
        assert result == expected
    
    def test_count_tokens_in_messages_mixed_format(self):
        """Test counting tokens in mixed message formats."""
        counter = TokenCounter()
        
        class MockMessage:
            def __init__(self, content):
                self.content = content
        
        messages = [
            "Plain string message",
            MockMessage("Message with content attr"),
            {"content": "Dict with content", "role": "user"},
            {"other": "Dict without content"}
        ]
        
        result = counter.count_tokens_in_messages(messages)
        
        # Calculate expected result
        expected = (
            counter.count_tokens("Plain string message") +
            counter.count_tokens("Message with content attr") +
            counter.count_tokens("Dict with content") +
            counter.count_tokens({"other": "Dict without content"})
        )
        
        assert result == expected
    
    def test_estimate_response_tokens(self):
        """Test response token estimation."""
        counter = TokenCounter()
        
        # Test with default ratio
        prompt_tokens = 100
        result = counter.estimate_response_tokens(prompt_tokens)
        assert result == 50  # 100 * 0.5
        
        # Test with custom ratio
        result = counter.estimate_response_tokens(prompt_tokens, max_response_ratio=0.3)
        assert result == 30  # 100 * 0.3
        
        # Test with zero tokens
        result = counter.estimate_response_tokens(0)
        assert result == 0
    
    def test_check_context_limit_within_limit(self):
        """Test context limit checking when within limits."""
        counter = TokenCounter()
        
        # Small data that should fit
        data = "Short text"
        result = counter.check_context_limit(data, limit=1000, reserve_tokens=100)
        assert result is True
    
    def test_check_context_limit_exceeds_limit(self):
        """Test context limit checking when exceeding limits."""
        counter = TokenCounter()
        
        # Large data that should exceed limit
        data = "Very long text " * 1000  # Repeat to make it large
        result = counter.check_context_limit(data, limit=100, reserve_tokens=50)
        assert result is False
    
    def test_check_context_limit_edge_case(self):
        """Test context limit checking at boundary conditions."""
        counter = TokenCounter()
        
        # Test exactly at limit
        data = "test"
        tokens = counter.count_tokens(data)
        
        # Should pass when tokens + reserve = limit
        result = counter.check_context_limit(
            data, 
            limit=tokens + 100, 
            reserve_tokens=100
        )
        assert result is True
        
        # Should fail when tokens + reserve > limit
        result = counter.check_context_limit(
            data, 
            limit=tokens + 99, 
            reserve_tokens=100
        )
        assert result is False
    
    def test_check_context_limit_none_data(self):
        """Test context limit checking with None data."""
        counter = TokenCounter()
        
        result = counter.check_context_limit(None, limit=1000, reserve_tokens=100)
        assert result is True  # None should always pass
    
    def test_different_models_same_interface(self):
        """Test that different models provide same interface."""
        models = ["gpt-4", "gpt-3.5-turbo"]
        
        for model in models:
            counter = TokenCounter(model=model)
            
            # All methods should work
            assert counter.count_tokens("test") > 0
            assert counter.count_tokens_in_messages(["test"]) > 0
            assert counter.estimate_response_tokens(100) == 50
            assert counter.check_context_limit("test", 1000, reserve_tokens=10) is True
    
    def test_token_counting_accuracy(self):
        """Test token counting accuracy against tiktoken directly."""
        counter = TokenCounter()
        
        test_texts = [
            "Hello world",
            "This is a longer sentence with multiple words.",
            "Special characters: !@#$%^&*()",
            "Numbers: 123456789",
            "Mixed: Hello123 World!@# Test456"
        ]
        
        for text in test_texts:
            result = counter.count_tokens(text)
            expected = len(counter.encoding.encode(text))
            assert result == expected
    
    def test_complex_data_structures(self):
        """Test token counting with complex nested data structures."""
        counter = TokenCounter()
        
        complex_data = {
            "users": [
                {
                    "id": 1,
                    "name": "John Doe",
                    "email": "john@example.com",
                    "preferences": {
                        "theme": "dark",
                        "notifications": True,
                        "languages": ["en", "es", "fr"]
                    }
                },
                {
                    "id": 2,
                    "name": "Jane Smith",
                    "email": "jane@example.com",
                    "preferences": {
                        "theme": "light",
                        "notifications": False,
                        "languages": ["en", "de"]
                    }
                }
            ],
            "metadata": {
                "total_count": 2,
                "last_updated": "2024-01-01T00:00:00Z",
                "version": "1.0.0"
            }
        }
        
        result = counter.count_tokens(complex_data)
        assert result > 0
        
        # Verify consistency with JSON encoding
        json_str = json.dumps(complex_data, separators=(',', ':'))
        expected = len(counter.encoding.encode(json_str))
        assert result == expected
