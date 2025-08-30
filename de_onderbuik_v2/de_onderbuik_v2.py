"""
De Onderbuik v2 - Main initialization and orchestration module.
"""

import asyncio
from pathlib import Path
from typing import Optional

from utils.config_loader import load_config, get_missing_env_vars, validate_required_env_vars
from utils.logging_config import get_logger, StructuredLogger
from utils.cost_tracker import initialize_cost_tracker, CostTracker


logger = get_logger(__name__)


class DeOnderbuikV2:
    """Main orchestrator for De Onderbuik v2 system."""
    
    def __init__(self):
        self.config = None
        self.cost_tracker: Optional[CostTracker] = None
        self.logger = logger
        self.initialized = False
    
    async def initialize(self) -> bool:
        """Initialize the De Onderbuik v2 system."""
        try:
            # Load configuration
            self.config = load_config()
            
            # Validate environment variables
            missing_vars = get_missing_env_vars()
            if missing_vars:
                self.logger.log_error(
                    error_type="missing_environment_variables",
                    error_message=f"Missing required environment variables: {missing_vars}",
                    context={"missing_vars": missing_vars}
                )
                return False
            
            # Initialize cost tracker
            self.cost_tracker = initialize_cost_tracker(self.logger)
            
            # Fetch dynamic pricing
            if self.cost_tracker:
                await self.cost_tracker.fetch_openrouter_pricing()
            
            self.initialized = True
            
            self.logger.log_workflow_step(
                workflow="system_initialization",
                step="complete",
                input_data={"config_loaded": True},
                output_data={"initialized": True},
                duration_ms=0
            )
            
            return True
            
        except Exception as e:
            self.logger.log_error(
                error_type="initialization_failed",
                error_message=str(e),
                context={"step": "system_initialization"}
            )
            return False
    
    def get_status(self) -> dict:
        """Get system status."""
        env_validation = validate_required_env_vars()
        
        return {
            "initialized": self.initialized,
            "config_loaded": self.config is not None,
            "cost_tracker_active": self.cost_tracker is not None,
            "environment_variables": env_validation,
            "missing_required_vars": get_missing_env_vars()
        }


async def main():
    """Main entry point for testing the system."""
    system = DeOnderbuikV2()
    
    print("Initializing De Onderbuik v2...")
    success = await system.initialize()
    
    if success:
        print("✓ System initialized successfully")
        status = system.get_status()
        print(f"Status: {status}")
    else:
        print("✗ System initialization failed")
        status = system.get_status()
        print(f"Status: {status}")


if __name__ == "__main__":
    asyncio.run(main())
