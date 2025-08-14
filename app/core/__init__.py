"""
Core Infrastructure Components

This package contains core infrastructure components:
- Cost monitoring and budget management
- Configuration management
- Prompt management system
- Utility functions
- Error handling and logging
"""

# Import monitoring components only when explicitly needed
# to avoid Google Cloud authentication issues on module import

__all__ = [
    "CostMonitoringService",
    "monitoring_service", 
    "start_monitoring_loop",
    "stop_monitoring_loop",
    "log_api_call",
    "APITransaction",
    "BudgetConfig",
    "PromptManager"
]
