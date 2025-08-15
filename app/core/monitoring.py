"""
Integrated Real-Time Cost Monitoring Service

This module provides telemetry logging and budget monitoring functionality
that runs within the main application process using asyncio.
"""

import asyncio
import logging
from datetime import datetime, timedelta
from typing import Dict, Any, Optional, List
import json
from dataclasses import dataclass, asdict
from google.cloud import firestore
from google.cloud.firestore_v1.base_query import FieldFilter
import os
from dotenv import load_dotenv

load_dotenv()

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

@dataclass
class APITransaction:
    """Data structure for API transaction logging."""
    api_name: str
    user_id: Optional[str]
    timestamp: datetime
    usage_metrics: Dict[str, Any]
    calculated_cost_usd: float
    request_id: Optional[str] = None
    status: str = "success"
    error_message: Optional[str] = None

@dataclass
class BudgetConfig:
    """Data structure for budget configuration."""
    is_monitoring_active: bool
    hourly_budget_usd: float
    daily_budget_usd: float
    monthly_budget_usd: float
    api_pricing: Dict[str, Dict[str, float]]
    actions_on_breach: List[str]
    alert_email: Optional[str] = None
    last_price_refresh: Optional[datetime] = None

class CostMonitoringService:
    """
    Integrated cost monitoring service that runs within the main application.
    
    This service provides:
    1. Real-time telemetry logging for API calls
    2. Background budget monitoring loop
    3. Dynamic price refreshing
    4. Configurable breach actions
    """
    
    def __init__(self):
        """Initialize the monitoring service."""
        self.db = firestore.Client()
        self.monitoring_task: Optional[asyncio.Task] = None
        self.price_refresh_task: Optional[asyncio.Task] = None
        self.is_running = False
        
        # Default pricing for AI providers (will be refreshed from Firestore)
        self.default_pricing = {
            "ai_object_detection": {
                "input_tokens": 0.000001,   # per token
                "output_tokens": 0.000002,  # per token
                "image_processing": 0.000000001,  # per byte
                "inference_time": 0.0001,   # per second
            },
            "ai_multimodal_analysis": {
                "input_tokens": 0.000001,   # per token
                "output_tokens": 0.000002,  # per token
                "image_processing": 0.000000001,  # per byte
                "inference_time": 0.0001,   # per second
            }
        }
    
    async def log_api_transaction(self, transaction: APITransaction) -> None:
        """
        Log an API transaction to Firestore.
        
        Args:
            transaction: APITransaction object containing call details
        """
        try:
            # Convert dataclass to dict for Firestore
            transaction_dict = asdict(transaction)
            transaction_dict['timestamp'] = transaction.timestamp
            
            # Add to Firestore
            doc_ref = self.db.collection('api_logs').document()
            await asyncio.to_thread(doc_ref.set, transaction_dict)
            
            logger.info(f"Logged API transaction: {transaction.api_name} - ${transaction.calculated_cost_usd:.6f}")
            
        except Exception as e:
            logger.error(f"Failed to log API transaction: {e}")
    
    def calculate_cost(self, api_name: str, usage_metrics: Dict[str, Any]) -> float:
        """
        Calculate cost based on usage metrics and current pricing.
        
        Args:
            api_name: Name of the AI service (ai_object_detection, ai_multimodal_analysis)
            usage_metrics: Usage data from AI provider response
            
        Returns:
            Calculated cost in USD
        """
        try:
            pricing = self.get_current_pricing()
            
            if api_name in ["ai_object_detection", "ai_multimodal_analysis"]:
                # Get metrics from standardized AI response
                input_tokens = usage_metrics.get('input_tokens', 0)
                output_tokens = usage_metrics.get('output_tokens', 0)
                inference_time = usage_metrics.get('inference_time_seconds', 0)
                
                # Calculate costs
                service_pricing = pricing.get(api_name, {})
                input_cost = input_tokens * service_pricing.get('input_tokens', 0.000001)
                output_cost = output_tokens * service_pricing.get('output_tokens', 0.000002)
                time_cost = inference_time * service_pricing.get('inference_time', 0.0001)
                
                return input_cost + output_cost + time_cost
            
            else:
                logger.warning(f"Unknown AI service: {api_name}")
                return 0.0
                
        except Exception as e:
            logger.error(f"Error calculating cost for {api_name}: {e}")
            return 0.0
    
    def get_current_pricing(self) -> Dict[str, Dict[str, float]]:
        """Get current pricing from Firestore or use defaults."""
        try:
            # This would be updated by the price refresh task
            # For now, return default pricing
            return self.default_pricing
        except Exception as e:
            logger.error(f"Error getting current pricing: {e}")
            return self.default_pricing
    
    async def get_budget_config(self) -> Optional[BudgetConfig]:
        """
        Retrieve budget configuration from Firestore.
        
        Returns:
            BudgetConfig object or None if not found
        """
        try:
            doc_ref = self.db.collection('configuration').document('budgets')
            doc = await asyncio.to_thread(doc_ref.get)
            
            if doc.exists:
                data = doc.to_dict()
                return BudgetConfig(
                    is_monitoring_active=data.get('is_monitoring_active', False),
                    hourly_budget_usd=data.get('hourly_budget_usd', 1.0),
                    daily_budget_usd=data.get('daily_budget_usd', 10.0),
                    monthly_budget_usd=data.get('monthly_budget_usd', 100.0),
                    api_pricing=data.get('api_pricing', self.default_pricing),
                    actions_on_breach=data.get('actions_on_breach', ['log', 'email']),
                    alert_email=data.get('alert_email'),
                    last_price_refresh=data.get('last_price_refresh')
                )
            else:
                # Create default configuration
                default_config = BudgetConfig(
                    is_monitoring_active=True,
                    hourly_budget_usd=1.0,
                    daily_budget_usd=10.0,
                    monthly_budget_usd=100.0,
                    api_pricing=self.default_pricing,
                    actions_on_breach=['log', 'email'],
                    alert_email=os.getenv('ALERT_EMAIL')
                )
                await self.save_budget_config(default_config)
                return default_config
                
        except Exception as e:
            logger.error(f"Error getting budget config: {e}")
            return None
    
    async def save_budget_config(self, config: BudgetConfig) -> None:
        """Save budget configuration to Firestore."""
        try:
            doc_ref = self.db.collection('configuration').document('budgets')
            config_dict = asdict(config)
            await asyncio.to_thread(doc_ref.set, config_dict)
        except Exception as e:
            logger.error(f"Error saving budget config: {e}")
    
    async def get_recent_spend(self, hours: int = 1) -> float:
        """
        Calculate total spend for the specified time period.
        
        Args:
            hours: Number of hours to look back
            
        Returns:
            Total spend in USD
        """
        try:
            cutoff_time = datetime.now() - timedelta(hours=hours)
            
            # Query Firestore for recent transactions
            query = self.db.collection('api_logs').where(
                filter=FieldFilter("timestamp", ">=", cutoff_time)
            )
            
            docs = await asyncio.to_thread(query.stream)
            
            total_spend = 0.0
            for doc in docs:
                data = doc.to_dict()
                total_spend += data.get('calculated_cost_usd', 0.0)
            
            return total_spend
            
        except Exception as e:
            logger.error(f"Error calculating recent spend: {e}")
            return 0.0
    
    async def execute_breach_actions(self, breach_type: str, current_spend: float, budget: float) -> None:
        """
        Execute configured actions when budget is breached.
        
        Args:
            breach_type: Type of breach (hourly, daily, monthly)
            current_spend: Current spend amount
            budget: Budget limit
        """
        try:
            config = await self.get_budget_config()
            if not config:
                return
            
            breach_message = f"BUDGET BREACH: {breach_type.upper()} - Spend: ${current_spend:.4f}, Budget: ${budget:.4f}"
            
            for action in config.actions_on_breach:
                if action == 'log':
                    logger.warning(breach_message)
                
                elif action == 'email' and config.alert_email:
                    await self.send_alert_email(config.alert_email, breach_message)
                
                elif action == 'disable_api':
                    logger.critical(f"DISABLING API DUE TO BUDGET BREACH: {breach_message}")
                    # This would trigger API disabling logic
                    await self.disable_api_calls()
                
                elif action == 'notify_slack':
                    await self.send_slack_notification(breach_message)
            
        except Exception as e:
            logger.error(f"Error executing breach actions: {e}")
    
    async def send_alert_email(self, email: str, message: str) -> None:
        """Send alert email (placeholder implementation)."""
        try:
            # This would integrate with your email service
            logger.info(f"ALERT EMAIL to {email}: {message}")
        except Exception as e:
            logger.error(f"Error sending alert email: {e}")
    
    async def send_slack_notification(self, message: str) -> None:
        """Send Slack notification (placeholder implementation)."""
        try:
            # This would integrate with Slack webhook
            logger.info(f"SLACK NOTIFICATION: {message}")
        except Exception as e:
            logger.error(f"Error sending Slack notification: {e}")
    
    async def disable_api_calls(self) -> None:
        """Disable API calls (placeholder implementation)."""
        try:
            # This would set a global flag to disable API calls
            logger.critical("API calls have been disabled due to budget breach")
        except Exception as e:
            logger.error(f"Error disabling API calls: {e}")
    
    async def monitoring_loop(self) -> None:
        """
        Main monitoring loop that runs continuously in the background.
        
        This loop:
        1. Checks budget configuration
        2. Calculates recent spend
        3. Compares against budgets
        4. Executes breach actions if needed
        """
        logger.info("Starting cost monitoring loop")
        
        while self.is_running:
            try:
                # Get current budget configuration
                config = await self.get_budget_config()
                if not config:
                    await asyncio.sleep(300)  # 5 minutes
                    continue
                
                # Skip if monitoring is disabled
                if not config.is_monitoring_active:
                    await asyncio.sleep(300)
                    continue
                
                # Check hourly spend
                hourly_spend = await self.get_recent_spend(hours=1)
                if hourly_spend > config.hourly_budget_usd:
                    await self.execute_breach_actions('hourly', hourly_spend, config.hourly_budget_usd)
                
                # Check daily spend
                daily_spend = await self.get_recent_spend(hours=24)
                if daily_spend > config.daily_budget_usd:
                    await self.execute_breach_actions('daily', daily_spend, config.daily_budget_usd)
                
                # Log current spend for monitoring
                logger.info(f"Current spend - Hourly: ${hourly_spend:.4f}, Daily: ${daily_spend:.4f}")
                
                # Sleep for 5 minutes before next check
                await asyncio.sleep(300)
                
            except Exception as e:
                logger.error(f"Error in monitoring loop: {e}")
                await asyncio.sleep(300)
    
    async def price_refresh_loop(self) -> None:
        """
        Background loop to refresh pricing data.
        
        This loop runs every 24 hours to update pricing information
        from service providers or manual configuration.
        """
        logger.info("Starting price refresh loop")
        
        while self.is_running:
            try:
                # Sleep for 24 hours
                await asyncio.sleep(86400)  # 24 hours
                
                # Attempt to refresh pricing
                await self.refresh_pricing()
                
            except Exception as e:
                logger.error(f"Error in price refresh loop: {e}")
                await asyncio.sleep(3600)  # 1 hour on error
    
    async def refresh_pricing(self) -> None:
        """Refresh pricing data from service providers."""
        try:
            logger.info("Refreshing pricing data...")
            
            # This would call pricing APIs or check for manual updates
            # For now, we'll just log that we attempted a refresh
            
            config = await self.get_budget_config()
            if config:
                config.last_price_refresh = datetime.now()
                await self.save_budget_config(config)
            
            logger.info("Pricing refresh completed")
            
        except Exception as e:
            logger.error(f"Error refreshing pricing: {e}")
    
    async def start_monitoring(self) -> None:
        """Start the monitoring service."""
        if self.is_running:
            logger.warning("Monitoring service is already running")
            return
        
        self.is_running = True
        
        # Start monitoring loop
        self.monitoring_task = asyncio.create_task(self.monitoring_loop())
        
        # Start price refresh loop
        self.price_refresh_task = asyncio.create_task(self.price_refresh_loop())
        
        logger.info("Cost monitoring service started")
    
    async def stop_monitoring(self) -> None:
        """Stop the monitoring service."""
        self.is_running = False
        
        if self.monitoring_task:
            self.monitoring_task.cancel()
            try:
                await self.monitoring_task
            except asyncio.CancelledError:
                pass
        
        if self.price_refresh_task:
            self.price_refresh_task.cancel()
            try:
                await self.price_refresh_task
            except asyncio.CancelledError:
                pass
        
        logger.info("Cost monitoring service stopped")

# Global instance
monitoring_service = CostMonitoringService()

async def start_monitoring_loop():
    """Start the monitoring loop (called from main.py)."""
    await monitoring_service.start_monitoring()

async def stop_monitoring_loop():
    """Stop the monitoring loop."""
    await monitoring_service.stop_monitoring()

def log_api_call(api_name: str, usage_metrics: Dict[str, Any], user_id: Optional[str] = None, 
                 request_id: Optional[str] = None, status: str = "success", 
                 error_message: Optional[str] = None) -> None:
    """
    Convenience function to log an API call.
    
    This function should be called from API client modules.
    """
    try:
        # Calculate cost
        calculated_cost = monitoring_service.calculate_cost(api_name, usage_metrics)
        
        # Create transaction
        transaction = APITransaction(
            api_name=api_name,
            user_id=user_id,
            timestamp=datetime.now(),
            usage_metrics=usage_metrics,
            calculated_cost_usd=calculated_cost,
            request_id=request_id,
            status=status,
            error_message=error_message
        )
        
        # Log asynchronously
        asyncio.create_task(monitoring_service.log_api_transaction(transaction))
        
    except Exception as e:
        logger.error(f"Error logging API call: {e}")

