"""
Parallel execution utility following Resilience principles.
Provides bounded concurrency with timeout protection.
"""
import asyncio
from typing import List, Dict, Any, Callable, Optional
import logging
from datetime import datetime

logger = logging.getLogger(__name__)

class ParallelExecutor:
    """
    Contract: Execute independent operations in parallel with safety bounds.
    Resilience: Timeout protection, partial result handling.
    Observable: Detailed timing logs for each operation.
    """

    def __init__(self, max_concurrent: int = 5, timeout_seconds: int = 10):
        self.max_concurrent = max_concurrent
        self.timeout = timeout_seconds
        self.semaphore = asyncio.Semaphore(max_concurrent)

    async def execute_parallel(
        self,
        tasks: Dict[str, Callable],
        *args,
        **kwargs
    ) -> Dict[str, Any]:
        """
        Execute multiple async functions in parallel.

        Args:
            tasks: Dictionary of {name: async_function}
            *args, **kwargs: Passed to each function

        Returns:
            Dictionary of {name: result} with None for failed tasks
        """
        results = {}

        async def run_with_timeout(name: str, func: Callable):
            """Run single task with timeout and error handling."""
            start = datetime.now()
            try:
                async with self.semaphore:
                    result = await asyncio.wait_for(
                        func(*args, **kwargs),
                        timeout=self.timeout
                    )
                    elapsed_ms = int((datetime.now() - start).total_seconds() * 1000)
                    logger.info(f"✅ Task '{name}' completed in {elapsed_ms}ms")
                    return name, result
            except asyncio.TimeoutError:
                logger.warning(f"⏱️ Task '{name}' timed out after {self.timeout}s")
                return name, None
            except Exception as e:
                logger.error(f"❌ Task '{name}' failed: {e}")
                return name, None

        # Create all tasks
        all_tasks = [
            run_with_timeout(name, func)
            for name, func in tasks.items()
        ]

        # Run in parallel and collect results
        completed = await asyncio.gather(*all_tasks)

        for name, result in completed:
            results[name] = result

        return results
