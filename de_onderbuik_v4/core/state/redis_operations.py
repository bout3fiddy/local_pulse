# core/state/redis_operations.py

"""
Redis state operations with JSON serialization and error handling.
Separated from connection management for modularity.

Purpose: Provide high-level Redis operations with proper serialization
Critical Components: get/set/delete operations, JSON handling
Navigation: Uses RedisConnectionManager for all operations
Design Decisions: Separate operations from connection for testability
Dependencies: core.state.redis_connection
Example Usage:
    ops = RedisOperations(connection_manager)
    await ops.set("key", {"data": "value"})
"""

import json
from typing import Any, Optional, Dict, List
import logging

from core.state.redis_connection import RedisConnectionManager

logger = logging.getLogger(__name__)

class RedisOperations:
    """
    High-level Redis operations with proper error handling.
    
    Responsibilities:
    - JSON serialization/deserialization
    - Error handling and logging
    - Statistics tracking
    """
    
    def __init__(self, connection_manager: RedisConnectionManager):
        self.conn_manager = connection_manager
        self.stats = {
            'operations_total': 0,
            'operations_successful': 0,
            'operations_failed': 0
        }
    
    async def get(self, key: str, correlation_id: str = "") -> Optional[Any]:
        """Get value from Redis with JSON deserialization."""
        
        client = await self.conn_manager.get_client()
        if not client:
            return None
        
        self.stats['operations_total'] += 1
        
        try:
            raw_value = await client.get(key)
            
            if raw_value is None:
                return None
            
            value = json.loads(raw_value)
            self.stats['operations_successful'] += 1
            
            logger.debug(
                f"Redis GET successful: {key}",
                extra={"correlation_id": correlation_id}
            )
            return value
            
        except json.JSONDecodeError as e:
            logger.warning(
                f"JSON decode error for key {key}: {e}",
                extra={"correlation_id": correlation_id}
            )
            self.stats['operations_failed'] += 1
            return None
            
        except Exception as e:
            logger.error(
                f"Redis GET error for key {key}: {e}",
                extra={"correlation_id": correlation_id}
            )
            self.stats['operations_failed'] += 1
            return None
    
    async def set(
        self,
        key: str,
        value: Any,
        ttl: Optional[int] = None,
        correlation_id: str = ""
    ) -> bool:
        """Set value in Redis with JSON serialization."""
        
        client = await self.conn_manager.get_client()
        if not client:
            return False
        
        self.stats['operations_total'] += 1
        
        try:
            serialized = json.dumps(value, default=str)
            
            if ttl:
                await client.setex(key, ttl, serialized)
            else:
                await client.set(key, serialized)
            
            self.stats['operations_successful'] += 1
            
            logger.debug(
                f"Redis SET successful: {key} (TTL: {ttl})",
                extra={"correlation_id": correlation_id}
            )
            return True
            
        except Exception as e:
            logger.error(
                f"Redis SET error for key {key}: {e}",
                extra={"correlation_id": correlation_id}
            )
            self.stats['operations_failed'] += 1
            return False
    
    async def delete(self, key: str, correlation_id: str = "") -> bool:
        """Delete key from Redis."""
        
        client = await self.conn_manager.get_client()
        if not client:
            return False
        
        try:
            deleted_count = await client.delete(key)
            logger.debug(
                f"Redis DELETE: {key} (deleted: {deleted_count})",
                extra={"correlation_id": correlation_id}
            )
            return deleted_count > 0
            
        except Exception as e:
            logger.error(
                f"Redis DELETE error for key {key}: {e}",
                extra={"correlation_id": correlation_id}
            )
            return False
    
    async def increment(
        self,
        key: str,
        amount: int = 1,
        correlation_id: str = ""
    ) -> Optional[int]:
        """Increment counter in Redis."""
        
        client = await self.conn_manager.get_client()
        if not client:
            return None
        
        try:
            new_value = await client.incrby(key, amount)
            logger.debug(
                f"Redis INCREMENT: {key} += {amount} = {new_value}",
                extra={"correlation_id": correlation_id}
            )
            return new_value
            
        except Exception as e:
            logger.error(
                f"Redis INCREMENT error for key {key}: {e}",
                extra={"correlation_id": correlation_id}
            )
            return None
    
    async def get_multiple(
        self,
        keys: List[str],
        correlation_id: str = ""
    ) -> Dict[str, Any]:
        """Get multiple values from Redis efficiently."""
        
        client = await self.conn_manager.get_client()
        if not client:
            return {}
        
        if not keys:
            return {}
        
        try:
            raw_values = await client.mget(keys)
            result = {}
            
            for key, raw_value in zip(keys, raw_values):
                if raw_value is not None:
                    try:
                        result[key] = json.loads(raw_value)
                    except json.JSONDecodeError:
                        logger.warning(
                            f"JSON decode error for key {key}",
                            extra={"correlation_id": correlation_id}
                        )
            
            return result
            
        except Exception as e:
            logger.error(
                f"Redis MGET error: {e}",
                extra={"correlation_id": correlation_id}
            )
            return {}
    
    def get_stats(self) -> Dict[str, int]:
        """Get operation statistics."""
        return self.stats.copy()
