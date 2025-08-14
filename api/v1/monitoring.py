"""
API endpoints for cost monitoring and budget management.
"""

from fastapi import APIRouter, HTTPException, Depends
from typing import Dict, Any, List, Optional
from datetime import datetime, timedelta
from pydantic import BaseModel, Field

from src.core.monitoring import monitoring_service, BudgetConfig
from models import EventData

router = APIRouter(prefix="/monitoring", tags=["monitoring"])

class BudgetConfigRequest(BaseModel):
    """Request model for budget configuration updates."""
    is_monitoring_active: bool = Field(True, description="Whether monitoring is active")
    hourly_budget_usd: float = Field(1.0, ge=0.0, description="Hourly budget in USD")
    daily_budget_usd: float = Field(10.0, ge=0.0, description="Daily budget in USD")
    monthly_budget_usd: float = Field(100.0, ge=0.0, description="Monthly budget in USD")
    actions_on_breach: List[str] = Field(['log', 'email'], description="Actions to take on budget breach")
    alert_email: Optional[str] = Field(None, description="Email for alerts")

class BudgetConfigResponse(BaseModel):
    """Response model for budget configuration."""
    is_monitoring_active: bool
    hourly_budget_usd: float
    daily_budget_usd: float
    monthly_budget_usd: float
    actions_on_breach: List[str]
    alert_email: Optional[str]
    last_price_refresh: Optional[datetime]

class CostSummary(BaseModel):
    """Cost summary for a time period."""
    period: str
    total_cost_usd: float
    api_breakdown: Dict[str, float]
    transaction_count: int
    start_time: datetime
    end_time: datetime

class MonitoringStatus(BaseModel):
    """Overall monitoring status."""
    is_active: bool
    current_hourly_spend: float
    current_daily_spend: float
    hourly_budget: float
    daily_budget: float
    hourly_breach: bool
    daily_breach: bool
    last_check: datetime

@router.get("/status", response_model=MonitoringStatus)
async def get_monitoring_status():
    """Get current monitoring status and spend information."""
    try:
        # Get budget configuration
        config = await monitoring_service.get_budget_config()
        if not config:
            raise HTTPException(status_code=500, detail="Failed to get budget configuration")
        
        # Get current spend
        hourly_spend = await monitoring_service.get_recent_spend(hours=1)
        daily_spend = await monitoring_service.get_recent_spend(hours=24)
        
        return MonitoringStatus(
            is_active=config.is_monitoring_active,
            current_hourly_spend=hourly_spend,
            current_daily_spend=daily_spend,
            hourly_budget=config.hourly_budget_usd,
            daily_budget=config.daily_budget_usd,
            hourly_breach=hourly_spend > config.hourly_budget_usd,
            daily_breach=daily_spend > config.daily_budget_usd,
            last_check=datetime.now()
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error getting monitoring status: {str(e)}")

@router.get("/budget", response_model=BudgetConfigResponse)
async def get_budget_config():
    """Get current budget configuration."""
    try:
        config = await monitoring_service.get_budget_config()
        if not config:
            raise HTTPException(status_code=500, detail="Failed to get budget configuration")
        
        return BudgetConfigResponse(
            is_monitoring_active=config.is_monitoring_active,
            hourly_budget_usd=config.hourly_budget_usd,
            daily_budget_usd=config.daily_budget_usd,
            monthly_budget_usd=config.monthly_budget_usd,
            actions_on_breach=config.actions_on_breach,
            alert_email=config.alert_email,
            last_price_refresh=config.last_price_refresh
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error getting budget config: {str(e)}")

@router.put("/budget", response_model=BudgetConfigResponse)
async def update_budget_config(request: BudgetConfigRequest):
    """Update budget configuration."""
    try:
        # Create new config
        config = BudgetConfig(
            is_monitoring_active=request.is_monitoring_active,
            hourly_budget_usd=request.hourly_budget_usd,
            daily_budget_usd=request.daily_budget_usd,
            monthly_budget_usd=request.monthly_budget_usd,
            api_pricing=monitoring_service.default_pricing,  # Keep existing pricing
            actions_on_breach=request.actions_on_breach,
            alert_email=request.alert_email,
            last_price_refresh=datetime.now()
        )
        
        # Save to Firestore
        await monitoring_service.save_budget_config(config)
        
        return BudgetConfigResponse(
            is_monitoring_active=config.is_monitoring_active,
            hourly_budget_usd=config.hourly_budget_usd,
            daily_budget_usd=config.daily_budget_usd,
            monthly_budget_usd=config.monthly_budget_usd,
            actions_on_breach=config.actions_on_breach,
            alert_email=config.alert_email,
            last_price_refresh=config.last_price_refresh
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error updating budget config: {str(e)}")

@router.get("/costs/{hours}", response_model=CostSummary)
async def get_cost_summary(hours: int = Field(1, ge=1, le=168, description="Hours to look back")):
    """Get cost summary for the specified time period."""
    try:
        if hours < 1 or hours > 168:  # Max 1 week
            raise HTTPException(status_code=400, detail="Hours must be between 1 and 168")
        
        # Get total spend
        total_spend = await monitoring_service.get_recent_spend(hours=hours)
        
        # Get API breakdown (this would require additional Firestore queries)
        # For now, return a simplified breakdown
        api_breakdown = {
            "replicate": total_spend * 0.7,  # Estimate
            "gemini": total_spend * 0.3,     # Estimate
            "huggingface": 0.0               # Not used in current implementation
        }
        
        end_time = datetime.now()
        start_time = end_time - timedelta(hours=hours)
        
        return CostSummary(
            period=f"last_{hours}_hours",
            total_cost_usd=total_spend,
            api_breakdown=api_breakdown,
            transaction_count=0,  # Would need additional query
            start_time=start_time,
            end_time=end_time
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error getting cost summary: {str(e)}")

@router.post("/refresh-pricing")
async def refresh_pricing():
    """Manually trigger pricing refresh."""
    try:
        await monitoring_service.refresh_pricing()
        return {"message": "Pricing refresh initiated successfully"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error refreshing pricing: {str(e)}")

@router.get("/pricing")
async def get_current_pricing():
    """Get current API pricing information."""
    try:
        pricing = monitoring_service.get_current_pricing()
        return {
            "pricing": pricing,
            "last_updated": datetime.now().isoformat()
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error getting pricing: {str(e)}")

@router.post("/test-alert")
async def test_alert():
    """Test alert functionality."""
    try:
        config = await monitoring_service.get_budget_config()
        if config and config.alert_email:
            await monitoring_service.send_alert_email(
                config.alert_email,
                "TEST ALERT: This is a test alert from the monitoring system."
            )
            return {"message": f"Test alert sent to {config.alert_email}"}
        else:
            return {"message": "No alert email configured"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error sending test alert: {str(e)}")
