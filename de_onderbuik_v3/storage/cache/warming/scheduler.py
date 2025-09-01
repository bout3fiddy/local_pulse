"""
Warming scheduler for cache warming tasks in De Onderbuik v3.

This module provides scheduling capabilities for cache warming operations,
including periodic warming, cron-based scheduling, and event-driven warming
triggers.

Key Features:
- Periodic task scheduling
- Cron-style scheduling
- Event-driven warming triggers
- Distributed coordination
- Comprehensive error handling and logging

@author: De Onderbuik v3 Team
@version: 1.0.0
"""

import asyncio
from typing import Callable, Dict, Any, Optional, List
from datetime import datetime, timedelta
import croniter

import structlog

from .warmer import CacheWarmer
from .lock_manager import DistributedLockManager

logger = structlog.get_logger(__name__)


class ScheduledTask:
    """
    Represents a scheduled cache warming task.
    
    @param name: Task name
    @type name: str
    @param func: Function to execute
    @type func: Callable
    @param interval_seconds: Interval in seconds (for periodic tasks)
    @type interval_seconds: Optional[int]
    @param cron_expression: Cron expression (for cron tasks)
    @type cron_expression: Optional[str]
    @param enabled: Whether task is enabled
    @type enabled: bool
    """
    
    def __init__(self,
                 name: str,
                 func: Callable,
                 interval_seconds: Optional[int] = None,
                 cron_expression: Optional[str] = None,
                 enabled: bool = True):
        self.name = name
        self.func = func
        self.interval_seconds = interval_seconds
        self.cron_expression = cron_expression
        self.enabled = enabled
        self.last_run = None
        self.next_run = None
        self.run_count = 0
        self.error_count = 0
        
        if cron_expression:
            self.cron = croniter.croniter(cron_expression)
            self._calculate_next_run()
    
    def _calculate_next_run(self):
        """Calculate next run time for cron tasks."""
        if self.cron_expression and self.cron:
            self.next_run = self.cron.get_next(datetime)
    
    def should_run(self) -> bool:
        """Check if task should run now."""
        if not self.enabled:
            return False
        
        now = datetime.now()
        
        if self.interval_seconds:
            # Periodic task
            if self.last_run is None:
                return True
            return (now - self.last_run).total_seconds() >= self.interval_seconds
        
        elif self.cron_expression:
            # Cron task
            return self.next_run and now >= self.next_run
        
        return False
    
    async def run(self):
        """Execute the task."""
        try:
            self.last_run = datetime.now()
            await self.func()
            self.run_count += 1
            
            # Calculate next run for cron tasks
            if self.cron_expression:
                self._calculate_next_run()
                
        except Exception as e:
            self.error_count += 1
            raise e


class WarmingScheduler:
    """
    Scheduler for cache warming tasks with distributed coordination.
    
    This class provides scheduling capabilities for cache warming operations,
    ensuring tasks run at appropriate intervals with distributed coordination.
    """
    
    def __init__(self, cache_warmer: Optional[CacheWarmer] = None):
        """
        Initialize warming scheduler.
        
        @param cache_warmer: Cache warmer instance
        @type cache_warmer: Optional[CacheWarmer]
        """
        self.cache_warmer = cache_warmer or CacheWarmer()
        self.lock_manager = DistributedLockManager()
        
        self.tasks: Dict[str, ScheduledTask] = {}
        self.running = False
        self.scheduler_task = None
        
        self.logger = logger.bind(service="warming_scheduler")
        
        # Set up default tasks
        self._setup_default_tasks()
    
    def _setup_default_tasks(self):
        """Set up default warming tasks."""
        # Warm popular items every hour
        self.schedule_periodic(
            name="popular_items",
            func=self.cache_warmer.warm_popular_items,
            interval_seconds=3600  # 1 hour
        )
        
        # Warm weekend events on Friday at 2 PM
        self.schedule_cron(
            name="weekend_events",
            func=self.cache_warmer.warm_weekend_events,
            cron_expression="0 14 * * 5"  # Friday 2 PM
        )
        
        # Daily cleanup at 3 AM
        self.schedule_cron(
            name="cleanup",
            func=self._cleanup_task,
            cron_expression="0 3 * * *"  # Daily at 3 AM
        )
    
    def schedule_periodic(self,
                         name: str,
                         func: Callable,
                         interval_seconds: int):
        """
        Schedule a periodic task.
        
        @param name: Task name
        @type name: str
        @param func: Function to execute
        @type func: Callable
        @param interval_seconds: Interval in seconds
        @type interval_seconds: int
        """
        task = ScheduledTask(
            name=name,
            func=func,
            interval_seconds=interval_seconds
        )
        
        self.tasks[name] = task
        
        self.logger.info(
            "Scheduled periodic task",
            task_name=name,
            interval_minutes=interval_seconds // 60
        )
    
    def schedule_cron(self,
                     name: str,
                     func: Callable,
                     cron_expression: str):
        """
        Schedule a cron-style task.
        
        @param name: Task name
        @type name: str
        @param func: Function to execute
        @type func: Callable
        @param cron_expression: Cron expression
        @type cron_expression: str
        """
        try:
            task = ScheduledTask(
                name=name,
                func=func,
                cron_expression=cron_expression
            )
            
            self.tasks[name] = task
            
            self.logger.info(
                "Scheduled cron task",
                task_name=name,
                cron_expression=cron_expression,
                next_run=task.next_run.isoformat() if task.next_run else None
            )
            
        except Exception as e:
            self.logger.error(
                "Failed to schedule cron task",
                task_name=name,
                cron_expression=cron_expression,
                error=str(e)
            )
    
    def enable_task(self, name: str):
        """Enable a scheduled task."""
        if name in self.tasks:
            self.tasks[name].enabled = True
            self.logger.info("Task enabled", task_name=name)
        else:
            self.logger.warning("Task not found", task_name=name)
    
    def disable_task(self, name: str):
        """Disable a scheduled task."""
        if name in self.tasks:
            self.tasks[name].enabled = False
            self.logger.info("Task disabled", task_name=name)
        else:
            self.logger.warning("Task not found", task_name=name)
    
    def remove_task(self, name: str):
        """Remove a scheduled task."""
        if name in self.tasks:
            del self.tasks[name]
            self.logger.info("Task removed", task_name=name)
        else:
            self.logger.warning("Task not found", task_name=name)
    
    async def start(self):
        """Start the scheduler."""
        if self.running:
            self.logger.warning("Scheduler already running")
            return
        
        self.running = True
        self.scheduler_task = asyncio.create_task(self._scheduler_loop())
        
        self.logger.info(
            "Warming scheduler started",
            task_count=len(self.tasks)
        )
    
    async def stop(self):
        """Stop the scheduler."""
        self.running = False
        
        if self.scheduler_task:
            self.scheduler_task.cancel()
            try:
                await self.scheduler_task
            except asyncio.CancelledError:
                pass
        
        self.logger.info("Warming scheduler stopped")
    
    async def _scheduler_loop(self):
        """Main scheduler loop."""
        try:
            while self.running:
                # Check each task
                for task_name, task in self.tasks.items():
                    if task.should_run():
                        # Run task with distributed coordination
                        asyncio.create_task(
                            self._run_task_with_coordination(task)
                        )
                
                # Sleep for a short interval
                await asyncio.sleep(10)  # Check every 10 seconds
                
        except asyncio.CancelledError:
            self.logger.info("Scheduler loop cancelled")
        except Exception as e:
            self.logger.error(
                "Scheduler loop error",
                error=str(e)
            )
    
    async def _run_task_with_coordination(self, task: ScheduledTask):
        """Run task with distributed coordination."""
        try:
            # Use distributed lock to prevent duplicate execution
            lock_name = f"scheduled_task_{task.name}"
            
            acquired = await self.lock_manager.acquire_lock(
                lock_name,
                ttl=600,  # 10 minutes max execution time
                instance_id=f"scheduler_{datetime.now().isoformat()}"
            )
            
            if not acquired:
                self.logger.debug(
                    "Task already running on another instance",
                    task_name=task.name
                )
                return
            
            try:
                self.logger.info(
                    "Running scheduled task",
                    task_name=task.name
                )
                
                await task.run()
                
                self.logger.info(
                    "Scheduled task completed",
                    task_name=task.name,
                    run_count=task.run_count
                )
                
            finally:
                # Release the lock
                await self.lock_manager.release_lock(
                    lock_name,
                    instance_id=f"scheduler_{datetime.now().isoformat()}"
                )
                
        except Exception as e:
            self.logger.error(
                "Scheduled task failed",
                task_name=task.name,
                error=str(e),
                error_count=task.error_count
            )
    
    async def _cleanup_task(self):
        """Cleanup task for maintenance."""
        try:
            self.logger.info("Running scheduled cleanup task")
            
            # Cleanup expired locks
            await self.lock_manager.cleanup_expired_locks()
            
            # TODO: Add other cleanup operations
            # - Clear expired cache entries
            # - Clean up old warming statistics
            # - Optimize cache storage
            
            self.logger.info("Scheduled cleanup completed")
            
        except Exception as e:
            self.logger.error(
                "Cleanup task failed",
                error=str(e)
            )
    
    async def run_task_now(self, task_name: str) -> bool:
        """
        Run a specific task immediately.
        
        @param task_name: Name of task to run
        @type task_name: str
        @return: True if task was executed
        @rtype: bool
        """
        try:
            if task_name not in self.tasks:
                self.logger.warning(
                    "Task not found for immediate execution",
                    task_name=task_name
                )
                return False
            
            task = self.tasks[task_name]
            
            self.logger.info(
                "Running task immediately",
                task_name=task_name
            )
            
            await self._run_task_with_coordination(task)
            return True
            
        except Exception as e:
            self.logger.error(
                "Failed to run task immediately",
                task_name=task_name,
                error=str(e)
            )
            return False
    
    def get_task_status(self) -> Dict[str, Any]:
        """
        Get status of all scheduled tasks.
        
        @return: Task status information
        @rtype: Dict[str, Any]
        """
        status = {
            "scheduler_running": self.running,
            "total_tasks": len(self.tasks),
            "tasks": {}
        }
        
        for name, task in self.tasks.items():
            status["tasks"][name] = {
                "enabled": task.enabled,
                "last_run": task.last_run.isoformat() if task.last_run else None,
                "next_run": task.next_run.isoformat() if task.next_run else None,
                "run_count": task.run_count,
                "error_count": task.error_count,
                "interval_seconds": task.interval_seconds,
                "cron_expression": task.cron_expression
            }
        
        return status
    
    async def close(self):
        """Close scheduler and all connections."""
        try:
            await self.stop()
            await self.lock_manager.close()
            await self.cache_warmer.close()
            
            self.logger.info("Warming scheduler closed")
            
        except Exception as e:
            self.logger.warning(
                "Error closing warming scheduler",
                error=str(e)
            )
