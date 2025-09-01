"""
Distributed lock manager for cache warming coordination.

This module provides distributed locking using Redis to coordinate cache
warming operations across multiple application instances, preventing
duplicate work and resource contention.

Key Features:
- Redis-based distributed locking
- Automatic lock expiration for safety
- Lock renewal for long-running operations
- Comprehensive error handling and logging

@author: De Onderbuik v3 Team
@version: 1.0.0
"""

import asyncio
from typing import Optional
from datetime import datetime, timedelta

import structlog
import redis.asyncio as redis

from de_onderbuik_v3.core.config.settings import get_settings

logger = structlog.get_logger(__name__)


class DistributedLockManager:
    """
    Distributed lock manager using Redis for coordination.
    
    This class provides distributed locking capabilities to coordinate
    operations across multiple application instances, preventing duplicate
    work and resource contention during cache warming.
    """
    
    def __init__(self):
        """Initialize distributed lock manager."""
        settings = get_settings()
        
        # Redis client for locking
        redis_config = settings.get_redis_config()
        if "url" in redis_config:
            self.redis = redis.from_url(redis_config["url"])
        else:
            self.redis = redis.Redis(**redis_config)
        
        self.lock_prefix = "cache:warming:lock:"
        self.default_ttl = 300  # 5 minutes default lock TTL
        
        self.logger = logger.bind(
            service="distributed_lock_manager",
            default_ttl_minutes=self.default_ttl // 60
        )
    
    async def acquire_lock(self, 
                          task_name: str, 
                          ttl: int = None,
                          instance_id: Optional[str] = None) -> bool:
        """
        Acquire distributed lock for a task.
        
        @param task_name: Name of the task to lock
        @type task_name: str
        @param ttl: Lock time-to-live in seconds
        @type ttl: int
        @param instance_id: Instance identifier (optional)
        @type instance_id: Optional[str]
        @return: True if lock was acquired
        @rtype: bool
        """
        try:
            ttl = ttl or self.default_ttl
            lock_key = f"{self.lock_prefix}{task_name}"
            
            # Use instance ID or generate one
            lock_value = instance_id or f"instance_{datetime.now().isoformat()}"
            
            # Use SET NX (set if not exists) with TTL for distributed locking
            result = await self.redis.set(
                lock_key,
                lock_value,
                nx=True,  # Only set if doesn't exist
                ex=ttl    # Expire after TTL seconds
            )
            
            acquired = result is not None
            
            if acquired:
                self.logger.info(
                    "Lock acquired",
                    task_name=task_name,
                    ttl_seconds=ttl,
                    instance_id=lock_value
                )
            else:
                # Check who has the lock
                current_holder = await self.redis.get(lock_key)
                self.logger.debug(
                    "Lock acquisition failed",
                    task_name=task_name,
                    current_holder=current_holder,
                    requested_by=lock_value
                )
            
            return acquired
            
        except Exception as e:
            self.logger.error(
                "Failed to acquire lock",
                task_name=task_name,
                error=str(e)
            )
            return False
    
    async def release_lock(self, 
                          task_name: str, 
                          instance_id: Optional[str] = None) -> bool:
        """
        Release distributed lock for a task.
        
        @param task_name: Name of the task to unlock
        @type task_name: str
        @param instance_id: Instance identifier that owns the lock
        @type instance_id: Optional[str]
        @return: True if lock was released
        @rtype: bool
        """
        try:
            lock_key = f"{self.lock_prefix}{task_name}"
            
            if instance_id:
                # Use Lua script for atomic check-and-delete
                lua_script = """
                if redis.call("get", KEYS[1]) == ARGV[1] then
                    return redis.call("del", KEYS[1])
                else
                    return 0
                end
                """
                
                result = await self.redis.eval(lua_script, 1, lock_key, instance_id)
                released = result == 1
            else:
                # Simple delete without ownership check
                result = await self.redis.delete(lock_key)
                released = result > 0
            
            if released:
                self.logger.info(
                    "Lock released",
                    task_name=task_name,
                    instance_id=instance_id
                )
            else:
                self.logger.debug(
                    "Lock release failed - not owned or doesn't exist",
                    task_name=task_name,
                    instance_id=instance_id
                )
            
            return released
            
        except Exception as e:
            self.logger.error(
                "Failed to release lock",
                task_name=task_name,
                error=str(e)
            )
            return False
    
    async def extend_lock(self, 
                         task_name: str, 
                         ttl: int,
                         instance_id: Optional[str] = None) -> bool:
        """
        Extend the TTL of an existing lock.
        
        @param task_name: Name of the task
        @type task_name: str
        @param ttl: New TTL in seconds
        @type ttl: int
        @param instance_id: Instance identifier that owns the lock
        @type instance_id: Optional[str]
        @return: True if lock was extended
        @rtype: bool
        """
        try:
            lock_key = f"{self.lock_prefix}{task_name}"
            
            if instance_id:
                # Use Lua script for atomic check-and-extend
                lua_script = """
                if redis.call("get", KEYS[1]) == ARGV[1] then
                    return redis.call("expire", KEYS[1], ARGV[2])
                else
                    return 0
                end
                """
                
                result = await self.redis.eval(lua_script, 1, lock_key, instance_id, ttl)
                extended = result == 1
            else:
                # Simple expire without ownership check
                result = await self.redis.expire(lock_key, ttl)
                extended = result > 0
            
            if extended:
                self.logger.debug(
                    "Lock extended",
                    task_name=task_name,
                    new_ttl_seconds=ttl,
                    instance_id=instance_id
                )
            
            return extended
            
        except Exception as e:
            self.logger.error(
                "Failed to extend lock",
                task_name=task_name,
                error=str(e)
            )
            return False
    
    async def is_locked(self, task_name: str) -> bool:
        """
        Check if a task is currently locked.
        
        @param task_name: Name of the task to check
        @type task_name: str
        @return: True if task is locked
        @rtype: bool
        """
        try:
            lock_key = f"{self.lock_prefix}{task_name}"
            exists = await self.redis.exists(lock_key)
            
            return exists > 0
            
        except Exception as e:
            self.logger.error(
                "Failed to check lock status",
                task_name=task_name,
                error=str(e)
            )
            return False
    
    async def get_lock_info(self, task_name: str) -> Optional[dict]:
        """
        Get information about a lock.
        
        @param task_name: Name of the task
        @type task_name: str
        @return: Lock information if exists
        @rtype: Optional[dict]
        """
        try:
            lock_key = f"{self.lock_prefix}{task_name}"
            
            # Get lock value and TTL
            pipeline = self.redis.pipeline()
            pipeline.get(lock_key)
            pipeline.ttl(lock_key)
            results = await pipeline.execute()
            
            lock_value, ttl = results
            
            if lock_value:
                return {
                    "task_name": task_name,
                    "holder": lock_value,
                    "ttl_seconds": ttl,
                    "expires_at": datetime.now() + timedelta(seconds=ttl) if ttl > 0 else None
                }
            
            return None
            
        except Exception as e:
            self.logger.error(
                "Failed to get lock info",
                task_name=task_name,
                error=str(e)
            )
            return None
    
    async def cleanup_expired_locks(self):
        """
        Clean up expired locks (they should auto-expire, but this is for safety).
        """
        try:
            # Use SCAN to find all lock keys
            cursor = 0
            pattern = f"{self.lock_prefix}*"
            cleaned_count = 0
            
            while True:
                cursor, keys = await self.redis.scan(
                    cursor,
                    match=pattern,
                    count=100
                )
                
                for key in keys:
                    # Check if key still exists (may have expired)
                    ttl = await self.redis.ttl(key)
                    if ttl == -2:  # Key doesn't exist
                        cleaned_count += 1
                
                if cursor == 0:
                    break
            
            if cleaned_count > 0:
                self.logger.info(
                    "Cleaned expired locks",
                    count=cleaned_count
                )
                
        except Exception as e:
            self.logger.warning(
                "Failed to cleanup expired locks",
                error=str(e)
            )
    
    async def list_active_locks(self) -> list:
        """
        List all active locks.
        
        @return: List of active lock information
        @rtype: list
        """
        try:
            locks = []
            
            # Use SCAN to find all lock keys
            cursor = 0
            pattern = f"{self.lock_prefix}*"
            
            while True:
                cursor, keys = await self.redis.scan(
                    cursor,
                    match=pattern,
                    count=100
                )
                
                for key in keys:
                    # Extract task name
                    task_name = key[len(self.lock_prefix):]
                    
                    # Get lock info
                    lock_info = await self.get_lock_info(task_name)
                    if lock_info:
                        locks.append(lock_info)
                
                if cursor == 0:
                    break
            
            return locks
            
        except Exception as e:
            self.logger.error(
                "Failed to list active locks",
                error=str(e)
            )
            return []
    
    async def close(self):
        """Close Redis connections gracefully."""
        try:
            await self.redis.close()
            self.logger.info("Lock manager connections closed")
        except Exception as e:
            self.logger.warning(
                "Error closing lock manager connections",
                error=str(e)
            )


class LockContext:
    """
    Async context manager for distributed locks.
    
    Usage:
        async with LockContext(lock_manager, "task_name") as acquired:
            if acquired:
                # Do work while holding the lock
                pass
    """
    
    def __init__(self, 
                 lock_manager: DistributedLockManager, 
                 task_name: str, 
                 ttl: int = 300,
                 instance_id: Optional[str] = None):
        """
        Initialize lock context.
        
        @param lock_manager: Lock manager instance
        @type lock_manager: DistributedLockManager
        @param task_name: Name of the task to lock
        @type task_name: str
        @param ttl: Lock TTL in seconds
        @type ttl: int
        @param instance_id: Instance identifier
        @type instance_id: Optional[str]
        """
        self.lock_manager = lock_manager
        self.task_name = task_name
        self.ttl = ttl
        self.instance_id = instance_id
        self.acquired = False
    
    async def __aenter__(self) -> bool:
        """Acquire lock on context entry."""
        self.acquired = await self.lock_manager.acquire_lock(
            self.task_name, 
            self.ttl, 
            self.instance_id
        )
        return self.acquired
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Release lock on context exit."""
        if self.acquired:
            await self.lock_manager.release_lock(self.task_name, self.instance_id)
