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
    from apps.enrichment.utils import CostTracker, print_panel
"""

from .cost_calculator import CostTracker, format_cost_summary, get_global_cost_tracker
from .pricing_utils import normalize_pricing
from .rich_utils import (
    print_error,
    print_panel,
    print_success,
    print_warning,
    progress_context,
    setup_rich_logging,
)
from .text_utils import smart_truncate, smart_truncate_json

__all__ = [
    # Cost tracking
    'CostTracker',
    'get_global_cost_tracker',
    'format_cost_summary',

    # Pricing utilities
    'normalize_pricing',

    # Rich UI utilities
    'setup_rich_logging',
    'print_panel',
    'print_success',
    'print_error',
    'print_warning',
    'progress_context',
    
    # Text utilities
    'smart_truncate',
    'smart_truncate_json'
]
