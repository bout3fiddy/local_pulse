"""
Modular LLM Prompt System

This module provides a clean separation between prompt text and business logic,
allowing for dynamic prompt construction with runtime context injection.
"""

import os
from datetime import date
from typing import Dict, Any
import logging

logger = logging.getLogger(__name__)


class PromptManager:
    """
    Manages modular prompt construction for LLM interactions.
    
    This class handles loading prompt templates from external files,
    injecting runtime context, and combining master prompts with
    specific heuristics for optimal LLM performance.
    """
    
    def __init__(self, prompts_dir: str = "prompts"):
        """
        Initialize the PromptManager.
        
        Args:
            prompts_dir: Directory containing prompt files (default: "prompts")
        """
        self.prompts_dir = prompts_dir
        self.master_template = self._load_prompt("master_prompt.txt")
        self.heuristics = self._load_heuristics()
        
        if not self.master_template:
            logger.warning(f"Master prompt not found at {prompts_dir}/master_prompt.txt")
        
        heuristic_count = len(self.heuristics.split('\n')) if self.heuristics else 0
        logger.info(f"PromptManager initialized with {heuristic_count} heuristics")
    
    def _load_prompt(self, filename: str) -> str:
        """
        Load a single prompt file from the prompts directory.
        
        Args:
            filename: Name of the prompt file to load
            
        Returns:
            Content of the prompt file, or empty string if not found
        """
        try:
            file_path = os.path.join(self.prompts_dir, filename)
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read().strip()
                logger.debug(f"Loaded prompt file: {filename} ({len(content)} characters)")
                return content
        except FileNotFoundError:
            logger.error(f"Prompt file not found: {filename}")
            return ""
        except Exception as e:
            logger.error(f"Error loading prompt file {filename}: {e}")
            return ""
    
    def _load_heuristics(self) -> str:
        """
        Load and combine all heuristic prompts in sorted order.
        
        Returns:
            Combined heuristics text, or empty string if no heuristics found
        """
        heuristics_path = os.path.join(self.prompts_dir, "heuristics")
        
        if not os.path.isdir(heuristics_path):
            logger.warning(f"Heuristics directory not found: {heuristics_path}")
            return ""
        
        prompts = []
        
        try:
            # Sort files to ensure consistent prompt order
            for filename in sorted(os.listdir(heuristics_path)):
                if filename.endswith(".txt"):
                    file_path = os.path.join(heuristics_path, filename)
                    with open(file_path, 'r', encoding='utf-8') as f:
                        content = f.read().strip()
                        if content:
                            prompts.append(content)
                            logger.debug(f"Loaded heuristic: {filename}")
            
            combined = "\n".join(prompts)
            logger.info(f"Loaded {len(prompts)} heuristic files")
            return combined
            
        except Exception as e:
            logger.error(f"Error loading heuristics: {e}")
            return ""
    
    def get_full_prompt(self, context_overrides: Dict[str, Any] = None) -> str:
        """
        Construct the final prompt with dynamic context injection.
        
        Args:
            context_overrides: Optional dictionary to override default context values
            
        Returns:
            Complete prompt ready for LLM consumption
        """
        if not self.master_template:
            logger.error("Cannot construct prompt: master template not loaded")
            return ""
        
        # Default context
        context = {
            "current_date": date.today().isoformat()
        }
        
        # Apply any overrides
        if context_overrides:
            context.update(context_overrides)
        
        # Inject dynamic context into the master prompt template
        prompt = self.master_template
        for key, value in context.items():
            placeholder = f"{{{{{key}}}}}"
            prompt = prompt.replace(placeholder, str(value))
            logger.debug(f"Injected context: {key} = {value}")
        
        # Append the loaded heuristics
        if self.heuristics:
            full_prompt = f"{prompt}\n{self.heuristics}"
        else:
            full_prompt = prompt
            logger.warning("No heuristics loaded - using master prompt only")
        
        logger.info(f"Constructed full prompt ({len(full_prompt)} characters)")
        return full_prompt
    
    def get_prompt_stats(self) -> Dict[str, Any]:
        """
        Get statistics about loaded prompts.
        
        Returns:
            Dictionary with prompt loading statistics
        """
        return {
            "master_prompt_loaded": bool(self.master_template),
            "master_prompt_length": len(self.master_template),
            "heuristics_loaded": bool(self.heuristics),
            "heuristics_length": len(self.heuristics),
            "total_prompt_length": len(self.master_template) + len(self.heuristics),
            "prompts_directory": self.prompts_dir
        }
    
    def reload_prompts(self) -> None:
        """
        Reload all prompt files from disk.
        
        Useful for development or when prompt files have been updated.
        """
        logger.info("Reloading all prompt files...")
        self.master_template = self._load_prompt("master_prompt.txt")
        self.heuristics = self._load_heuristics()
        logger.info("Prompt reload complete")


# Example usage for testing
if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    
    # Initialize prompt manager
    pm = PromptManager()
    
    # Get full prompt
    full_prompt = pm.get_full_prompt()
    print("\n" + "="*80)
    print("CONSTRUCTED PROMPT:")
    print("="*80)
    print(full_prompt)
    print("="*80)
    
    # Show stats
    stats = pm.get_prompt_stats()
    print(f"\nPrompt Stats: {stats}")
