"""
Queue Tool - Asynchronous Job Management

Purpose:
    Wraps the queue system for long-running operations and background processing.
    Provides LangGraph-compatible interface for job submission and monitoring.

Critical Components:
    - QueueTool: Main tool wrapping QueueService
    - Job submission: Async task creation
    - Status monitoring: Job lifecycle tracking
    - Error handling: Failed job management

Navigation Guide:
    1. Start with run() for job operations
    2. See _submit_job() for job creation
    3. Check _get_job_status() for monitoring
    4. Review _cancel_job() for job management

Design Decisions:
    - Wrap existing queue service without modification
    - Support multiple job operations in one tool
    - Async job processing for scalability
    - Comprehensive error handling and logging

Dependencies:
    - Used by: ToolExecutor
    - Depends on: QueueService, JobModels
    - External: ChromaDB (via queue service)

Example Usage:
    tool = QueueTool(queue_service)
    result = await tool.run(
        action="submit",
        job_type="enrichment",
        job_data={"entity_id": "123"}
    )

Performance Notes:
    - Job submission: <50ms
    - Status check: <10ms
    - Memory usage: <1MB per operation
"""

from typing import Dict, Any, Optional
from datetime import datetime

from ...observability.structured_logger import get_logger
from ...queue.job_models import JobType, JobPriority


class QueueTool:
    """Async job management tool."""

    name = "queue_tool"
    description = "Submit and monitor asynchronous jobs"

    metadata = {
        "cost_per_call": 0.0,
        "avg_latency_ms": 50,
        "requires_auth": False,
        "cacheable": False
    }

    def __init__(self, queue_service=None):
        """
        Initialize queue tool.
        
        @param queue_service: Queue service for job management
        @type queue_service: Optional[QueueService]
        """
        self.queue = queue_service
        self.logger = get_logger(f"{__name__}.{self.__class__.__name__}")

    async def run(self, action: str, job_type: str = None,
                  job_data: Dict = None, job_id: str = None, 
                  priority: str = "NORMAL", **kwargs) -> Dict:
        """
        Execute queue operations.

        @param action: Action to perform (submit/status/cancel)
        @type action: str
        @param job_type: Type of job for submit action
        @type job_type: Optional[str]
        @param job_data: Job payload for submit action
        @type job_data: Optional[Dict]
        @param job_id: Job ID for status/cancel actions
        @type job_id: Optional[str]
        @param priority: Job priority (LOW/NORMAL/HIGH/CRITICAL)
        @type priority: str
        @return: Operation result
        @rtype: Dict
        """
        if not self.queue:
            return {
                "success": False,
                "error": "No queue service configured",
                "metadata": {"tool": self.name}
            }

        try:
            if action == "submit":
                return await self._submit_job(job_type, job_data, priority)
            elif action == "status":
                return await self._get_job_status(job_id)
            elif action == "cancel":
                return await self._cancel_job(job_id)
            elif action == "list":
                return await self._list_jobs(kwargs.get("limit", 10))
            else:
                return {
                    "success": False,
                    "error": f"Unknown action: {action}",
                    "metadata": {"tool": self.name}
                }

        except Exception as e:
            self.logger.error(
                f"Queue operation failed",
                extra={"action": action, "error": str(e)},
                exc_info=True
            )
            return {
                "success": False,
                "error": str(e),
                "error_type": type(e).__name__,
                "metadata": {"tool": self.name}
            }

    async def _submit_job(self, job_type: str, job_data: Dict, priority: str) -> Dict:
        """Submit a new job to the queue."""
        if not job_type or not job_data:
            return {
                "success": False,
                "error": "job_type and job_data are required for submit action",
                "metadata": {"tool": self.name}
            }

        try:
            # Convert string to enum if needed
            job_type_enum = self._get_job_type_enum(job_type)
            priority_enum = self._get_priority_enum(priority)

            # Submit job
            if hasattr(self.queue, 'submit_job'):
                job = await self.queue.submit_job(
                    job_type=job_type_enum,
                    payload=job_data,
                    priority=priority_enum
                )
                
                return {
                    "success": True,
                    "job_id": job.id if hasattr(job, 'id') else str(job),
                    "status": job.status.value if hasattr(job, 'status') else "PENDING",
                    "job_type": job_type,
                    "priority": priority,
                    "metadata": {"tool": self.name}
                }
            else:
                return {
                    "success": False,
                    "error": "Queue service has no submit_job method",
                    "metadata": {"tool": self.name}
                }

        except Exception as e:
            self.logger.error(f"Job submission failed: {e}", exc_info=True)
            return {
                "success": False,
                "error": str(e),
                "metadata": {"tool": self.name}
            }

    async def _get_job_status(self, job_id: str) -> Dict:
        """Get status of a specific job."""
        if not job_id:
            return {
                "success": False,
                "error": "job_id is required for status action",
                "metadata": {"tool": self.name}
            }

        try:
            if hasattr(self.queue, 'get_job_status'):
                status = await self.queue.get_job_status(job_id)
                
                return {
                    "success": True,
                    "job_id": job_id,
                    "status": status.value if status else "NOT_FOUND",
                    "metadata": {"tool": self.name}
                }
            else:
                return {
                    "success": False,
                    "error": "Queue service has no get_job_status method",
                    "metadata": {"tool": self.name}
                }

        except Exception as e:
            self.logger.error(f"Status check failed: {e}", exc_info=True)
            return {
                "success": False,
                "error": str(e),
                "metadata": {"tool": self.name}
            }

    async def _cancel_job(self, job_id: str) -> Dict:
        """Cancel a specific job."""
        if not job_id:
            return {
                "success": False,
                "error": "job_id is required for cancel action",
                "metadata": {"tool": self.name}
            }

        try:
            if hasattr(self.queue, 'cancel_job'):
                cancelled = await self.queue.cancel_job(job_id)
                
                return {
                    "success": cancelled,
                    "job_id": job_id,
                    "cancelled": cancelled,
                    "metadata": {"tool": self.name}
                }
            else:
                return {
                    "success": False,
                    "error": "Queue service has no cancel_job method",
                    "metadata": {"tool": self.name}
                }

        except Exception as e:
            self.logger.error(f"Job cancellation failed: {e}", exc_info=True)
            return {
                "success": False,
                "error": str(e),
                "metadata": {"tool": self.name}
            }

    async def _list_jobs(self, limit: int) -> Dict:
        """List recent jobs."""
        try:
            if hasattr(self.queue, 'list_jobs'):
                jobs = await self.queue.list_jobs(limit=limit)
                
                return {
                    "success": True,
                    "jobs": [self._format_job_info(job) for job in jobs],
                    "metadata": {"tool": self.name, "limit": limit}
                }
            else:
                return {
                    "success": False,
                    "error": "Queue service has no list_jobs method",
                    "metadata": {"tool": self.name}
                }

        except Exception as e:
            self.logger.error(f"Job listing failed: {e}", exc_info=True)
            return {
                "success": False,
                "error": str(e),
                "metadata": {"tool": self.name}
            }

    def _get_job_type_enum(self, job_type: str):
        """Convert string to job type enum."""
        try:
            return getattr(JobType, job_type.upper())
        except AttributeError:
            # Fallback to string if enum value not found
            return job_type.upper()

    def _get_priority_enum(self, priority: str):
        """Convert string to priority enum."""
        try:
            return getattr(JobPriority, priority.upper())
        except AttributeError:
            # Fallback to string if enum value not found
            return priority.upper()

    def _format_job_info(self, job) -> Dict:
        """Format job information for response."""
        if hasattr(job, 'model_dump'):
            return job.model_dump()
        elif hasattr(job, '__dict__'):
            return job.__dict__
        else:
            return {"job": str(job)}

    def is_healthy(self) -> bool:
        """Check if the tool is healthy and ready to use."""
        return self.queue is not None
