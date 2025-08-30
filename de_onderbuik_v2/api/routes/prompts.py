"""
API endpoints for prompt management, hot-reload, and A/B testing.

This module provides comprehensive REST API endpoints for managing prompt templates,
including validation, A/B testing, analytics, and hot-reload capabilities.
"""

from fastapi import APIRouter, HTTPException, Depends, Query, BackgroundTasks
from fastapi.responses import JSONResponse, PlainTextResponse
from pydantic import BaseModel, Field
from typing import Dict, List, Optional, Any, Union
from datetime import datetime, timedelta
from pathlib import Path
import json
import yaml

import sys
from pathlib import Path
sys.path.append(str(Path(__file__).parent.parent.parent))

from prompts.loader import get_prompt_manager, PromptManager
from prompts.validation import get_prompt_validator, PromptValidator
from prompts.ab_testing import ABTestingFramework, ABTestStatus
from utils.logging_config import get_logger


router = APIRouter(prefix="/api/v2/prompts", tags=["prompts"])
logger = get_logger(__name__)


# Pydantic models for API requests/responses
class PromptRequest(BaseModel):
    """Request model for getting a prompt."""
    name: str = Field(..., description="Prompt name")
    version: str = Field("latest", description="Prompt version")
    variables: Optional[Dict[str, Any]] = Field(None, description="Template variables")
    ab_test_id: Optional[str] = Field(None, description="A/B test identifier")
    request_id: str = Field("", description="Request tracking ID")


class PromptResponse(BaseModel):
    """Response model for prompt data."""
    name: str
    version: str
    templates: Dict[str, str]
    metadata: Dict[str, Any]
    rendered_at: str


class ValidationRequest(BaseModel):
    """Request model for prompt validation."""
    prompt_data: Dict[str, Any] = Field(..., description="Prompt template data")
    prompt_name: str = Field(..., description="Prompt name")
    version: str = Field("1.0", description="Prompt version")
    strict_mode: bool = Field(False, description="Enable strict validation")


class ABTestRequest(BaseModel):
    """Request model for creating A/B tests."""
    test_id: str = Field(..., description="Unique test identifier")
    name: str = Field(..., description="Test name")
    description: str = Field(..., description="Test description")
    prompt_name: str = Field(..., description="Prompt to test")
    variant_a_version: str = Field(..., description="Control version")
    variant_b_version: str = Field(..., description="Treatment version")
    traffic_split: float = Field(0.5, ge=0.0, le=1.0, description="Traffic split for variant A")
    duration_hours: int = Field(24, gt=0, description="Test duration in hours")
    min_samples: int = Field(100, gt=0, description="Minimum samples required")


class ABTestResultRequest(BaseModel):
    """Request model for recording A/B test results."""
    test_id: str = Field(..., description="Test identifier")
    variant: str = Field(..., pattern="^[AB]$", description="Variant used (A or B)")
    metrics: Dict[str, float] = Field(..., description="Performance metrics")
    request_id: str = Field("", description="Request tracking ID")


# Dependency injection
def get_prompt_manager_dep() -> PromptManager:
    """Get prompt manager dependency."""
    manager = get_prompt_manager()
    if not manager:
        raise HTTPException(status_code=503, detail="Prompt manager not initialized")
    return manager


def get_prompt_validator_dep() -> PromptValidator:
    """Get prompt validator dependency."""
    validator = get_prompt_validator()
    if not validator:
        raise HTTPException(status_code=503, detail="Prompt validator not initialized")
    return validator


# Global A/B testing framework (initialize on startup)
ab_testing_framework: Optional[ABTestingFramework] = None


def get_ab_testing_framework() -> ABTestingFramework:
    """Get A/B testing framework dependency."""
    global ab_testing_framework
    if not ab_testing_framework:
        # Initialize with default settings
        tests_dir = Path("./prompts/ab_tests")
        ab_testing_framework = ABTestingFramework(tests_dir=tests_dir, logger=logger)
    return ab_testing_framework


# Prompt Management Endpoints

@router.get("/list")
async def list_prompts(
    prompt_manager: PromptManager = Depends(get_prompt_manager_dep)
) -> Dict[str, Any]:
    """List all available prompts and their versions."""
    try:
        prompts = prompt_manager.list_prompts()
        return {
            "success": True,
            "data": prompts,
            "total_prompts": len(prompts)
        }
    except Exception as e:
        logger.log_error(
            error_type="prompt_list_error",
            error_message="Failed to list prompts",
            context={"error": str(e)}
        )
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/get")
async def get_prompt(
    request: PromptRequest,
    prompt_manager: PromptManager = Depends(get_prompt_manager_dep)
) -> PromptResponse:
    """Get a rendered prompt template."""
    try:
        rendered_prompt = prompt_manager.get_prompt(
            name=request.name,
            version=request.version,
            variables=request.variables,
            ab_test_id=request.ab_test_id,
            request_id=request.request_id
        )
        
        if not rendered_prompt:
            raise HTTPException(
                status_code=404,
                detail=f"Prompt '{request.name}' version '{request.version}' not found"
            )
        
        metadata = rendered_prompt.pop("_metadata", {})
        
        return PromptResponse(
            name=request.name,
            version=request.version,
            templates=rendered_prompt,
            metadata=metadata,
            rendered_at=datetime.utcnow().isoformat()
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.log_error(
            error_type="prompt_get_error",
            error_message=f"Failed to get prompt {request.name}:{request.version}",
            context={"error": str(e), "request": request.dict()}
        )
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/reload")
async def reload_prompts(
    background_tasks: BackgroundTasks,
    prompt_manager: PromptManager = Depends(get_prompt_manager_dep)
) -> Dict[str, Any]:
    """Manually trigger prompt reload."""
    try:
        # Force reload all prompts
        background_tasks.add_task(prompt_manager._load_all_prompts)
        
        return {
            "success": True,
            "message": "Prompt reload initiated",
            "timestamp": datetime.utcnow().isoformat()
        }
    except Exception as e:
        logger.log_error(
            error_type="prompt_reload_error",
            error_message="Failed to reload prompts",
            context={"error": str(e)}
        )
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/rollback/{prompt_name}/{target_version}")
async def rollback_prompt(
    prompt_name: str,
    target_version: str,
    prompt_manager: PromptManager = Depends(get_prompt_manager_dep)
) -> Dict[str, Any]:
    """Rollback a prompt to a previous version."""
    try:
        success = prompt_manager.rollback_prompt(prompt_name, target_version)
        
        if not success:
            raise HTTPException(
                status_code=400,
                detail=f"Failed to rollback prompt '{prompt_name}' to version '{target_version}'"
            )
        
        return {
            "success": True,
            "message": f"Prompt '{prompt_name}' rolled back to version '{target_version}'",
            "timestamp": datetime.utcnow().isoformat()
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.log_error(
            error_type="prompt_rollback_error",
            error_message=f"Failed to rollback prompt {prompt_name} to {target_version}",
            context={"error": str(e)}
        )
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/analytics/{prompt_name}")
async def get_prompt_analytics(
    prompt_name: str,
    version: Optional[str] = Query(None, description="Specific version"),
    days: int = Query(7, ge=1, le=90, description="Days of data to analyze"),
    prompt_manager: PromptManager = Depends(get_prompt_manager_dep)
) -> Dict[str, Any]:
    """Get analytics for a prompt."""
    try:
        analytics = prompt_manager.get_prompt_analytics(
            prompt_name=prompt_name,
            version=version,
            days=days
        )
        
        return {
            "success": True,
            "data": analytics,
            "generated_at": datetime.utcnow().isoformat()
        }
    except Exception as e:
        logger.log_error(
            error_type="prompt_analytics_error",
            error_message=f"Failed to get analytics for prompt {prompt_name}",
            context={"error": str(e)}
        )
        raise HTTPException(status_code=500, detail=str(e))


# Validation Endpoints

@router.post("/validate")
async def validate_prompt(
    request: ValidationRequest,
    prompt_validator: PromptValidator = Depends(get_prompt_validator_dep)
) -> Dict[str, Any]:
    """Validate a prompt template."""
    try:
        validation_result = prompt_validator.validate_prompt(
            prompt_data=request.prompt_data,
            prompt_name=request.prompt_name,
            version=request.version
        )
        
        return {
            "success": True,
            "data": validation_result.to_dict()
        }
    except Exception as e:
        logger.log_error(
            error_type="prompt_validation_error",
            error_message=f"Failed to validate prompt {request.prompt_name}",
            context={"error": str(e)}
        )
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/validate/batch")
async def validate_prompts_batch(
    prompts: Dict[str, Dict[str, Any]],
    prompt_validator: PromptValidator = Depends(get_prompt_validator_dep)
) -> Dict[str, Any]:
    """Validate multiple prompts at once."""
    try:
        results = prompt_validator.validate_batch(prompts)
        
        # Generate summary
        total_prompts = len(results)
        valid_prompts = sum(1 for r in results.values() if r.is_valid)
        
        return {
            "success": True,
            "summary": {
                "total_prompts": total_prompts,
                "valid_prompts": valid_prompts,
                "invalid_prompts": total_prompts - valid_prompts
            },
            "results": {name: result.to_dict() for name, result in results.items()}
        }
    except Exception as e:
        logger.log_error(
            error_type="batch_validation_error",
            error_message="Failed to validate prompts batch",
            context={"error": str(e)}
        )
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/validate/report", response_model=None)
async def generate_validation_report(
    format: str = Query("json", pattern="^(json|yaml)$"),
    prompt_validator: PromptValidator = Depends(get_prompt_validator_dep),
    prompt_manager: PromptManager = Depends(get_prompt_manager_dep)
):
    """Generate a comprehensive validation report for all prompts."""
    try:
        # Get all prompts
        all_prompts = {}
        for prompt_name, versions in prompt_manager.prompts.items():
            for version, prompt_version in versions.items():
                key = f"{prompt_name}:{version}"
                all_prompts[key] = prompt_version.content
        
        # Validate all prompts
        results = prompt_validator.validate_batch(all_prompts)
        
        # Generate report
        report = prompt_validator.generate_report(results, format=format)
        
        if format == "json":
            return JSONResponse(content=json.loads(report))
        else:
            return PlainTextResponse(content=report, media_type="text/yaml")
            
    except Exception as e:
        logger.log_error(
            error_type="validation_report_error",
            error_message="Failed to generate validation report",
            context={"error": str(e)}
        )
        raise HTTPException(status_code=500, detail=str(e))


# A/B Testing Endpoints

@router.post("/ab-test/create")
async def create_ab_test(
    request: ABTestRequest,
    ab_framework: ABTestingFramework = Depends(get_ab_testing_framework)
) -> Dict[str, Any]:
    """Create a new A/B test."""
    try:
        test = ab_framework.create_test(
            test_id=request.test_id,
            name=request.name,
            description=request.description,
            prompt_name=request.prompt_name,
            variant_a_version=request.variant_a_version,
            variant_b_version=request.variant_b_version,
            traffic_split=request.traffic_split,
            max_duration_days=request.duration_hours // 24,
            min_sample_size=request.min_samples
        )
        
        return {
            "success": True,
            "data": {
                "test_id": test.test_id,
                "status": test.status.value,
                "created_at": datetime.utcnow().isoformat()
            }
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.log_error(
            error_type="ab_test_creation_error",
            error_message=f"Failed to create A/B test {request.test_id}",
            context={"error": str(e)}
        )
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/ab-test/{test_id}/start")
async def start_ab_test(
    test_id: str,
    ab_framework: ABTestingFramework = Depends(get_ab_testing_framework)
) -> Dict[str, Any]:
    """Start an A/B test."""
    try:
        success = ab_framework.start_test(test_id)
        
        if not success:
            raise HTTPException(status_code=400, detail=f"Failed to start test {test_id}")
        
        return {
            "success": True,
            "message": f"A/B test {test_id} started",
            "timestamp": datetime.utcnow().isoformat()
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.log_error(
            error_type="ab_test_start_error",
            error_message=f"Failed to start A/B test {test_id}",
            context={"error": str(e)}
        )
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/ab-test/{test_id}/stop")
async def stop_ab_test(
    test_id: str,
    reason: str = Query("manual", description="Reason for stopping"),
    ab_framework: ABTestingFramework = Depends(get_ab_testing_framework)
) -> Dict[str, Any]:
    """Stop an A/B test."""
    try:
        success = ab_framework.stop_test(test_id, reason=reason)
        
        if not success:
            raise HTTPException(status_code=400, detail=f"Failed to stop test {test_id}")
        
        return {
            "success": True,
            "message": f"A/B test {test_id} stopped",
            "reason": reason,
            "timestamp": datetime.utcnow().isoformat()
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.log_error(
            error_type="ab_test_stop_error",
            error_message=f"Failed to stop A/B test {test_id}",
            context={"error": str(e)}
        )
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/ab-test/record")
async def record_ab_test_result(
    request: ABTestResultRequest,
    ab_framework: ABTestingFramework = Depends(get_ab_testing_framework)
) -> Dict[str, Any]:
    """Record a result for an A/B test."""
    try:
        ab_framework.record_result(
            test_id=request.test_id,
            variant=request.variant,
            metrics=request.metrics,
            request_id=request.request_id
        )
        
        return {
            "success": True,
            "message": "Result recorded",
            "timestamp": datetime.utcnow().isoformat()
        }
    except Exception as e:
        logger.log_error(
            error_type="ab_test_record_error",
            error_message=f"Failed to record result for test {request.test_id}",
            context={"error": str(e), "request": request.dict()}
        )
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/ab-test/{test_id}/summary")
async def get_ab_test_summary(
    test_id: str,
    ab_framework: ABTestingFramework = Depends(get_ab_testing_framework)
) -> Dict[str, Any]:
    """Get comprehensive summary of an A/B test."""
    try:
        summary = ab_framework.get_test_summary(test_id)
        
        if not summary:
            raise HTTPException(status_code=404, detail=f"Test {test_id} not found")
        
        return {
            "success": True,
            "data": summary
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.log_error(
            error_type="ab_test_summary_error",
            error_message=f"Failed to get summary for test {test_id}",
            context={"error": str(e)}
        )
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/ab-test/list")
async def list_ab_tests(
    status: Optional[str] = Query(None, description="Filter by status"),
    ab_framework: ABTestingFramework = Depends(get_ab_testing_framework)
) -> Dict[str, Any]:
    """List all A/B tests with optional status filter."""
    try:
        status_filter = None
        if status:
            try:
                status_filter = ABTestStatus(status)
            except ValueError:
                raise HTTPException(status_code=400, detail=f"Invalid status: {status}")
        
        tests = ab_framework.list_tests(status_filter=status_filter)
        
        return {
            "success": True,
            "data": tests,
            "total_tests": len(tests)
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.log_error(
            error_type="ab_test_list_error",
            error_message="Failed to list A/B tests",
            context={"error": str(e)}
        )
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/ab-test/{test_id}/export", response_model=None)
async def export_ab_test_results(
    test_id: str,
    format: str = Query("json", pattern="^(json|yaml)$"),
    ab_framework: ABTestingFramework = Depends(get_ab_testing_framework)
):
    """Export A/B test results in specified format."""
    try:
        exported_data = ab_framework.export_results(test_id, format=format)
        
        if not exported_data:
            raise HTTPException(status_code=404, detail=f"Test {test_id} not found")
        
        if format == "json":
            return JSONResponse(content=json.loads(exported_data))
        else:
            return PlainTextResponse(content=exported_data, media_type="text/yaml")
            
    except HTTPException:
        raise
    except Exception as e:
        logger.log_error(
            error_type="ab_test_export_error",
            error_message=f"Failed to export test {test_id}",
            context={"error": str(e)}
        )
        raise HTTPException(status_code=500, detail=str(e))


# Health and Status Endpoints

@router.get("/health")
async def prompt_system_health(
    prompt_manager: PromptManager = Depends(get_prompt_manager_dep),
    prompt_validator: PromptValidator = Depends(get_prompt_validator_dep),
    ab_framework: ABTestingFramework = Depends(get_ab_testing_framework)
) -> Dict[str, Any]:
    """Get health status of the prompt management system."""
    try:
        # Check prompt manager
        total_prompts = len(prompt_manager.prompts)
        
        # Check active A/B tests
        active_tests = len([
            test for test in ab_framework.tests.values()
            if test.status == ABTestStatus.ACTIVE
        ])
        
        return {
            "success": True,
            "status": "healthy",
            "components": {
                "prompt_manager": {
                    "status": "healthy",
                    "total_prompts": total_prompts,
                    "hot_reload_enabled": prompt_manager.enable_hot_reload
                },
                "prompt_validator": {
                    "status": "healthy",
                    "strict_mode": prompt_validator.strict_mode
                },
                "ab_testing": {
                    "status": "healthy",
                    "active_tests": active_tests,
                    "total_tests": len(ab_framework.tests)
                }
            },
            "timestamp": datetime.utcnow().isoformat()
        }
    except Exception as e:
        logger.log_error(
            error_type="prompt_health_error",
            error_message="Failed to get prompt system health",
            context={"error": str(e)}
        )
        return {
            "success": False,
            "status": "unhealthy",
            "error": str(e),
            "timestamp": datetime.utcnow().isoformat()
        }


@router.get("/metrics")
async def get_prompt_metrics(
    prompt_manager: PromptManager = Depends(get_prompt_manager_dep)
) -> Dict[str, Any]:
    """Get system-wide prompt metrics."""
    try:
        # Calculate metrics from usage data
        total_usage = len(prompt_manager.usage_metrics)
        
        if total_usage == 0:
            return {
                "success": True,
                "data": {
                    "total_usage": 0,
                    "message": "No usage data available"
                }
            }
        
        # Aggregate metrics
        recent_usage = [
            m for m in prompt_manager.usage_metrics
            if m.timestamp >= datetime.utcnow() - timedelta(hours=24)
        ]
        
        success_rate = (
            sum(1 for m in recent_usage if m.success) / len(recent_usage)
            if recent_usage else 0
        )
        
        avg_cost = (
            sum(m.cost_usd for m in recent_usage) / len(recent_usage)
            if recent_usage else 0
        )
        
        avg_latency = (
            sum(m.latency_ms for m in recent_usage) / len(recent_usage)
            if recent_usage else 0
        )
        
        return {
            "success": True,
            "data": {
                "total_usage": total_usage,
                "recent_24h_usage": len(recent_usage),
                "success_rate": round(success_rate, 3),
                "avg_cost_usd": round(avg_cost, 6),
                "avg_latency_ms": round(avg_latency, 2)
            },
            "generated_at": datetime.utcnow().isoformat()
        }
    except Exception as e:
        logger.log_error(
            error_type="prompt_metrics_error",
            error_message="Failed to get prompt metrics",
            context={"error": str(e)}
        )
        raise HTTPException(status_code=500, detail=str(e))
