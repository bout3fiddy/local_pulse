"""
Simplified LLM Prompt System

This module provides a clean, simple prompt system for event data extraction.
No complex heuristics - just a direct, effective prompt.
"""

import os
from datetime import date
from typing import List, Dict, Any
import logging

logger = logging.getLogger(__name__)


class PromptManager:
    """
    Simple prompt manager that loads only the essential master prompt.
    
    Simplified design principles:
    1. Single prompt file - no complex combinations
    2. Clear, direct instructions
    3. Fast loading and minimal overhead
    4. Easy to debug and modify
    """
    
    def __init__(self, prompts_dir: str = "app/prompts"):
        """
        Initialize the PromptManager with a simple master prompt.

        Args:
            prompts_dir: The root directory where prompt files are stored.
        
        Raises:
            FileNotFoundError: If the master prompt is not found.
        """
        self.prompts_dir = prompts_dir
        
        # Try to load simple prompt first, fallback to original if needed
        self.master_template = self._load_prompt("master_prompt_simple.txt")
        if not self.master_template:
            logger.warning("Simple prompt not found, trying original master_prompt.txt")
            self.master_template = self._load_prompt("master_prompt.txt")
        
        if not self.master_template:
            raise FileNotFoundError(
                f"No master prompt found in '{prompts_dir}'. Need master_prompt_simple.txt or master_prompt.txt"
            )
        
        # Skip all heuristics - we're keeping it simple!
        self.heuristics = ""
        
        logger.info(f"✅ Simple PromptManager initialized - {len(self.master_template)} chars, no heuristics")
    
    def _load_prompt(self, filename: str) -> str:
        """
        Load a single prompt file from disk.
        
        Args:
            filename: Name of the prompt file to load
            
        Returns:
            Content of the prompt file, or empty string if not found
        """
        file_path = os.path.join(self.prompts_dir, filename)
        
        if not os.path.exists(file_path):
            logger.warning(f"Prompt file not found: {file_path}")
            return ""
        
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read().strip()
                logger.debug(f"✅ Loaded prompt: {filename} ({len(content)} chars)")
                return content
                
        except Exception as e:
            logger.error(f"❌ Error loading prompt file {filename}: {e}")
            return ""
    
    def get_full_prompt(self) -> str:
        """
        Get the complete prompt with current date injected.
        
        Since we're keeping it simple, this just returns the master template
        with the current date filled in.
        
        Returns:
            The complete prompt ready for the AI model
        """
        if not self.master_template:
            logger.error("❌ No master template available")
            return ""
        
        # Inject current date
        current_date = date.today().strftime("%Y-%m-%d")
        full_prompt = self.master_template.format(current_date=current_date)
        
        logger.debug(f"✅ Generated simple prompt ({len(full_prompt)} chars)")
        return full_prompt
    
    def get_prompt_stats(self) -> Dict[str, Any]:
        """
        Get statistics about the loaded prompt.
        
        Returns:
            Dictionary with prompt statistics
        """
        return {
            "version": "simple",
            "master_prompt_loaded": bool(self.master_template),
            "master_prompt_length": len(self.master_template),
            "heuristics_loaded": False,
            "heuristics_length": 0,
            "heuristic_modules": 0,
            "total_prompt_length": len(self.master_template),
            "prompts_directory": self.prompts_dir,
            "complexity": "simple"
        }
    
    def reload_prompts(self) -> None:
        """
        Reload the prompt file from disk.
        """
        logger.info("🔄 Reloading simple prompt...")
        
        # Try simple first, fallback to original
        self.master_template = self._load_prompt("master_prompt_simple.txt")
        if not self.master_template:
            self.master_template = self._load_prompt("master_prompt.txt")
        
        if not self.master_template:
            raise FileNotFoundError(
                f"No master prompt found in '{self.prompts_dir}'"
            )
        
        logger.info("✅ Simple prompt reload complete")


# Example usage for testing
if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    
    # Initialize simple prompt manager
    pm = PromptManager()
    
    # Get full prompt
    full_prompt = pm.get_full_prompt()
    print("\n" + "="*60)
    print("SIMPLE PROMPT:")
    print("="*60)
    print(full_prompt)
    print("="*60)
    
    # Show stats
    stats = pm.get_prompt_stats()
    print(f"\nPrompt Stats: {stats}")