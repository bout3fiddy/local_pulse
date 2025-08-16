"""
Advanced Modular LLM Prompt System - Version 3.0

This module provides a production-grade, modular, and extensible system for 
constructing highly explicit and context-aware prompts for the Gemini 2.5 Flash model.
This system is designed to be the "brain" of the EventDataExtractor module.
"""

import os
from datetime import date
from typing import List, Dict, Any
import logging

logger = logging.getLogger(__name__)


class PromptManager:
    """
    Manages loading, constructing, and formatting prompts for the LLM.
    This class is designed to be instantiated once and reused.
    
    Built on four foundational principles:
    1. Complete Decoupling: Prompt text stored separately from application logic
    2. Hierarchical Modularity: Master prompt + specialized heuristics
    3. Dynamic Context Injection: Runtime variables injected into prompts
    4. Strict Schema Enforcement: Explicit JSON output structure definition
    """
    
    def __init__(self, prompts_dir: str = "app/prompts"):
        """
        Initializes the PromptManager by loading all prompt components from disk.

        Args:
            prompts_dir: The root directory where prompt files are stored.
        
        Raises:
            FileNotFoundError: If the master_prompt.txt is not found.
        """
        self.prompts_dir = prompts_dir
        self.master_template = self._load_prompt("master_prompt.txt")
        
        if not self.master_template:
            raise FileNotFoundError(
                f"Critical error: 'master_prompt.txt' not found in '{prompts_dir}'"
            )
        
        self.heuristics = self._load_heuristics()
        
        heuristic_count = len([h for h in self.heuristics.split('\n\n') if h.strip()]) if self.heuristics else 0
        logger.info(f"PromptManager v3.0 initialized with {heuristic_count} heuristic modules")
    
    def _load_prompt(self, filename: str) -> str:
        """
        Safely loads a single prompt file.

        Args:
            filename: The name of the file to load relative to the prompts_dir.

        Returns:
            The content of the file as a string, or an empty string if not found.
        """
        file_path = os.path.join(self.prompts_dir, filename)
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read().strip()
                logger.debug(f"Loaded prompt file: {filename} ({len(content)} characters)")
                return content
        except FileNotFoundError:
            # In a real application, this should be logged as a warning.
            logger.warning(f"Prompt file not found at '{file_path}'")
            return ""
        except Exception as e:
            logger.error(f"Error loading prompt file {filename}: {e}")
            return ""
    
    def _load_heuristics(self) -> str:
        """
        Loads all heuristic prompts from the /heuristics subdirectory,
        sorting them alphanumerically to ensure consistent order.

        Returns:
            A single string containing all concatenated heuristics.
        """
        heuristics_path = os.path.join(self.prompts_dir, "heuristics")
        prompt_parts: List[str] = []
        
        if not os.path.isdir(heuristics_path):
            logger.warning(f"Heuristics directory not found: {heuristics_path}")
            return ""
        
        try:
            # Sort filenames to guarantee a consistent prompt structure.
            for filename in sorted(os.listdir(heuristics_path)):
                if filename.endswith(".txt"):
                    file_path = os.path.join(heuristics_path, filename)
                    with open(file_path, 'r', encoding='utf-8') as f:
                        content = f.read().strip()
                        if content:
                            prompt_parts.append(content)
                            logger.debug(f"Loaded heuristic: {filename}")
            
            combined = "\n\n".join(prompt_parts)  # Use double newline for readability
            logger.info(f"Loaded {len(prompt_parts)} heuristic modules")
            return combined
            
        except Exception as e:
            logger.error(f"Error loading heuristics: {e}")
            return ""
    
    def get_full_prompt(self) -> str:
        """
        Constructs the final, complete prompt by combining the master template
        with all loaded heuristics and injecting the current date.

        Returns:
            The fully formatted prompt string ready for the LLM API.
        """
        if not self.master_template:
            logger.error("Cannot construct prompt: master template not loaded")
            return ""
        
        # 1. Inject dynamic context into the master prompt template.
        #    Using .format() is a robust way to handle templating.
        try:
            prompt_with_context = self.master_template.format(
                current_date=date.today().isoformat()
            )
        except KeyError as e:
            logger.error(f"Missing template variable in master prompt: {e}")
            return ""
        
        # 2. Append the loaded heuristics.
        if self.heuristics:
            full_prompt = f"{prompt_with_context}\n{self.heuristics}"
        else:
            full_prompt = prompt_with_context
            logger.warning("No heuristics loaded - using master prompt only")
        
        logger.info(f"Constructed full prompt v3.0 ({len(full_prompt)} characters)")
        return full_prompt
    
    def get_prompt_stats(self) -> Dict[str, Any]:
        """
        Get statistics about loaded prompts.
        
        Returns:
            Dictionary with prompt loading statistics
        """
        heuristic_count = len([h for h in self.heuristics.split('\n\n') if h.strip()]) if self.heuristics else 0
        return {
            "version": "3.0",
            "master_prompt_loaded": bool(self.master_template),
            "master_prompt_length": len(self.master_template),
            "heuristics_loaded": bool(self.heuristics),
            "heuristics_length": len(self.heuristics),
            "heuristic_modules": heuristic_count,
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
        
        if not self.master_template:
            raise FileNotFoundError(
                f"Critical error: 'master_prompt.txt' not found in '{self.prompts_dir}'"
            )
        
        self.heuristics = self._load_heuristics()
        logger.info("Prompt v3.0 reload complete")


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
