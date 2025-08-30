"""
Prompt Management System Initialization.

This module initializes the comprehensive prompt management system including:
- PromptManager for hot-reload and versioning
- PromptValidator for quality assurance
- ABTestingFramework for performance optimization
"""

from pathlib import Path
from typing import Optional

from .loader import initialize_prompt_manager, get_prompt_manager, PromptManager
from .validation import initialize_prompt_validator, get_prompt_validator, PromptValidator
from .ab_testing import ABTestingFramework
import sys
from pathlib import Path
sys.path.append(str(Path(__file__).parent.parent))

from utils.logging_config import get_logger, StructuredLogger
from utils.cost_tracker import get_cost_tracker, CostTracker


def initialize_prompt_system(
    prompts_dir: Path,
    logger: Optional[StructuredLogger] = None,
    cost_tracker: Optional[CostTracker] = None,
    enable_hot_reload: bool = True,
    enable_ab_testing: bool = True,
    strict_validation: bool = False
) -> tuple[PromptManager, PromptValidator, Optional[ABTestingFramework]]:
    """
    Initialize the complete prompt management system.
    
    Args:
        prompts_dir: Directory containing prompt templates
        logger: Logger instance for system events
        cost_tracker: Cost tracking instance
        enable_hot_reload: Enable hot-reload functionality
        enable_ab_testing: Enable A/B testing framework
        strict_validation: Enable strict validation mode
        
    Returns:
        Tuple of (PromptManager, PromptValidator, ABTestingFramework)
    """
    if not logger:
        logger = get_logger(__name__)
    
    if not cost_tracker:
        cost_tracker = get_cost_tracker()
    
    logger.log_workflow_step(
        workflow="prompt_system_initialization",
        step="starting_initialization",
        input_data={
            "prompts_dir": str(prompts_dir),
            "hot_reload": enable_hot_reload,
            "ab_testing": enable_ab_testing,
            "strict_validation": strict_validation
        },
        output_data={},
        duration_ms=0
    )
    
    try:
        # Initialize prompt manager
        prompt_manager = initialize_prompt_manager(
            prompts_dir=prompts_dir,
            logger=logger,
            cost_tracker=cost_tracker,
            enable_hot_reload=enable_hot_reload
        )
        
        # Initialize validator
        prompt_validator = initialize_prompt_validator(
            logger=logger,
            strict_mode=strict_validation
        )
        
        # Initialize A/B testing framework
        ab_framework = None
        if enable_ab_testing:
            ab_tests_dir = prompts_dir / "ab_tests"
            ab_tests_dir.mkdir(exist_ok=True)
            ab_framework = ABTestingFramework(
                tests_dir=ab_tests_dir,
                logger=logger,
                auto_stop_tests=True
            )
        
        logger.log_workflow_step(
            workflow="prompt_system_initialization",
            step="initialization_complete",
            input_data={},
            output_data={
                "prompt_manager_initialized": True,
                "validator_initialized": True,
                "ab_testing_initialized": ab_framework is not None,
                "total_prompts_loaded": len(prompt_manager.prompts)
            },
            duration_ms=0
        )
        
        return prompt_manager, prompt_validator, ab_framework
        
    except Exception as e:
        logger.log_error(
            error_type="prompt_system_initialization_error",
            error_message="Failed to initialize prompt management system",
            context={"error": str(e), "prompts_dir": str(prompts_dir)}
        )
        raise


def get_prompt_system() -> tuple[Optional[PromptManager], Optional[PromptValidator]]:
    """
    Get the initialized prompt management system components.
    
    Returns:
        Tuple of (PromptManager, PromptValidator) or (None, None) if not initialized
    """
    return get_prompt_manager(), get_prompt_validator()


__all__ = [
    "initialize_prompt_system",
    "get_prompt_system",
    "initialize_prompt_manager",
    "get_prompt_manager",
    "initialize_prompt_validator", 
    "get_prompt_validator",
    "PromptManager",
    "PromptValidator",
    "ABTestingFramework"
]
