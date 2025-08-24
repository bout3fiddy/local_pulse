"""
Token counting implementation using tiktoken.

This module provides utilities for counting tokens in various data structures
to ensure agents stay within their context limits.
"""

import json
import tiktoken
from typing import Any, Dict, List


class TokenCounter:
    """
    Token counter using tiktoken for accurate token counting.
    
    This class provides methods to count tokens in various data structures
    including strings, dictionaries, lists, and message sequences.
    """
    
    def __init__(self, model: str = "gpt-4"):
        """
        Initialize the token counter.
        
        Args:
            model: The model name to use for token encoding (default: gpt-4)
        """
        self.model = model
        self.encoding = tiktoken.encoding_for_model(model)
    
    def count_tokens(self, data: Any) -> int:
        """
        Count tokens in any data structure.
        
        Args:
            data: The data to count tokens for (str, dict, list, or other)
            
        Returns:
            Number of tokens in the data
        """
        if data is None:
            return 0
        
        if isinstance(data, str):
            return len(self.encoding.encode(data))
        elif isinstance(data, (dict, list)):
            # Convert to JSON string for consistent counting
            json_str = json.dumps(data, separators=(',', ':'))
            return len(self.encoding.encode(json_str))
        else:
            # Convert to string representation for other types
            return len(self.encoding.encode(str(data)))
    
    def count_tokens_in_messages(self, messages: List[Any]) -> int:
        """
        Count tokens in a list of messages (for LangChain compatibility).
        
        This method handles both LangChain message objects (with .content attribute)
        and plain message dictionaries or strings.
        
        Args:
            messages: List of messages to count tokens for
            
        Returns:
            Total number of tokens across all messages
        """
        total = 0
        for message in messages:
            if hasattr(message, 'content'):
                # LangChain message object
                total += self.count_tokens(message.content)
            elif isinstance(message, dict) and 'content' in message:
                # Dictionary with content field
                total += self.count_tokens(message['content'])
            else:
                # Treat as raw content
                total += self.count_tokens(message)
        return total
    
    def estimate_response_tokens(self, prompt_tokens: int, 
                               max_response_ratio: float = 0.5) -> int:
        """
        Estimate tokens needed for response based on prompt size.
        
        Args:
            prompt_tokens: Number of tokens in the prompt
            max_response_ratio: Maximum ratio of response to prompt tokens
            
        Returns:
            Estimated number of tokens needed for response
        """
        return int(prompt_tokens * max_response_ratio)
    
    def check_context_limit(self, data: Any, limit: int, 
                          reserve_tokens: int = 1000) -> bool:
        """
        Check if data fits within context limit with reserve for response.
        
        Args:
            data: The data to check
            limit: Maximum token limit
            reserve_tokens: Tokens to reserve for response
            
        Returns:
            True if data fits within limit minus reserve, False otherwise
        """
        tokens_used = self.count_tokens(data)
        return tokens_used <= (limit - reserve_tokens)
