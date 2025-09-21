"""
Utils Package - Utility Functions and Helper Services

Purpose:
    Contains utility functions, helper services, and cross-cutting concerns
    used throughout the application.

Components:
    - CostTracker: API cost tracking and monitoring (cost_calculator)
    - RichUtils: Terminal UI utilities and formatting (rich_utils)

Design Principles:
    - Reusable across multiple modules
    - No business logic dependencies
    - Clean, focused interfaces
    - Comprehensive logging and monitoring
    - Performance optimized

Usage:
    from de_onderbuik.utils import CostTracker, print_panel
"""

from .cost_calculator import CostTracker, get_global_cost_tracker, format_cost_summary
from .rich_utils import (
    setup_rich_logging, print_panel, print_success, print_error, 
    print_warning, progress_context
)

__all__ = [
    # Cost tracking
    'CostTracker',
    'get_global_cost_tracker', 
    'format_cost_summary',
    
    # Rich UI utilities
    'setup_rich_logging',
    'print_panel',
    'print_success', 
    'print_error',
    'print_warning',
    'progress_context'
]
