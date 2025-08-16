"""
Database Migration System for Segmented Poster Validation

This module provides database migration utilities for the segmented poster
validation system, ensuring proper database schema initialization and upgrades.

@author: AI Assistant
@version: 1.0.0
@since: 2024-12
"""

import asyncio
import logging
from typing import List, Dict, Any, Optional
from pathlib import Path
import json
from datetime import datetime

logger = logging.getLogger(__name__)


class DatabaseMigration:
    """
    Simple database migration system for segmented poster validation.
    
    This class handles:
    - Database schema initialization
    - Migration tracking  
    - Version management
    - Rollback capabilities (basic)
    
    @ivar db_path: Path to database file
    @ivar migrations_applied: List of applied migration versions
    """
    
    def __init__(self, db_path: str = "data/segmented_poster_hashes.db"):
        """
        Initialize database migration system.
        
        @param db_path: Path to SQLite database file
        """
        self.db_path = db_path
        self.migrations_applied: List[str] = []
        self.current_version = "1.0.0"
        
    async def initialize_database_with_migration(self) -> bool:
        """
        Initialize database with migration tracking.
        
        @return: True if initialization successful, False otherwise
        """
        try:
            from ..validators import SegmentedHashDatabase
            
            # Initialize the database
            db = SegmentedHashDatabase(self.db_path)
            await db.initialize_database()
            
            # Set up migration tracking
            await self._setup_migration_tracking(db)
            
            # Apply initial migration
            await self._apply_initial_migration(db)
            
            logger.info("Database initialized with migration tracking")
            return True
            
        except Exception as e:
            logger.error(f"Failed to initialize database with migration: {e}")
            return False
    
    async def _setup_migration_tracking(self, db: 'SegmentedHashDatabase') -> None:
        """
        Set up migration tracking table.
        
        @param db: Database instance
        """
        try:
            import aiosqlite
            
            async with aiosqlite.connect(self.db_path) as conn:
                # Create migrations table
                await conn.execute("""
                    CREATE TABLE IF NOT EXISTS database_migrations (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        version TEXT UNIQUE NOT NULL,
                        description TEXT,
                        applied_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        migration_data TEXT -- JSON metadata
                    )
                """)
                
                await conn.commit()
                logger.debug("Migration tracking table created")
                
        except Exception as e:
            logger.error(f"Failed to setup migration tracking: {e}")
            raise
    
    async def _apply_initial_migration(self, db: 'SegmentedHashDatabase') -> None:
        """
        Apply the initial migration for segmented poster validation.
        
        @param db: Database instance
        """
        try:
            import aiosqlite
            
            migration_version = "1.0.0"
            
            async with aiosqlite.connect(self.db_path) as conn:
                # Check if migration already applied
                async with conn.execute(
                    "SELECT COUNT(*) FROM database_migrations WHERE version = ?",
                    (migration_version,)
                ) as cursor:
                    count = (await cursor.fetchone())[0]
                    
                if count > 0:
                    logger.debug(f"Migration {migration_version} already applied")
                    return
                
                # Record the migration
                migration_data = {
                    "tables_created": ["segmented_poster_hashes"],
                    "indexes_created": [
                        "idx_segmented_phash",
                        "idx_source_hash", 
                        "idx_quality_score",
                        "idx_created_at",
                        "idx_detection_confidence"
                    ],
                    "features_added": [
                        "perceptual_hash_storage",
                        "similarity_search",
                        "metadata_tracking",
                        "quality_metrics"
                    ]
                }
                
                await conn.execute("""
                    INSERT INTO database_migrations (version, description, migration_data)
                    VALUES (?, ?, ?)
                """, (
                    migration_version,
                    "Initial segmented poster validation database schema",
                    json.dumps(migration_data)
                ))
                
                await conn.commit()
                self.migrations_applied.append(migration_version)
                
                logger.info(f"Applied initial migration {migration_version}")
                
        except Exception as e:
            logger.error(f"Failed to apply initial migration: {e}")
            raise
    
    async def get_migration_status(self) -> Dict[str, Any]:
        """
        Get current database migration status.
        
        @return: Dictionary with migration status information
        """
        try:
            import aiosqlite
            
            status = {
                "current_version": self.current_version,
                "database_exists": Path(self.db_path).exists(),
                "migrations_applied": [],
                "last_migration": None,
                "database_size_mb": 0.0
            }
            
            if not status["database_exists"]:
                return status
            
            # Get file size
            status["database_size_mb"] = round(Path(self.db_path).stat().st_size / (1024 * 1024), 2)
            
            # Get applied migrations
            async with aiosqlite.connect(self.db_path) as conn:
                try:
                    async with conn.execute("""
                        SELECT version, description, applied_at, migration_data
                        FROM database_migrations
                        ORDER BY applied_at ASC
                    """) as cursor:
                        migrations = await cursor.fetchall()
                        
                        for version, description, applied_at, data in migrations:
                            migration_info = {
                                "version": version,
                                "description": description,
                                "applied_at": applied_at,
                                "data": json.loads(data) if data else {}
                            }
                            status["migrations_applied"].append(migration_info)
                        
                        if migrations:
                            status["last_migration"] = status["migrations_applied"][-1]
                            
                except Exception:
                    # Migration table doesn't exist yet
                    logger.debug("Migration table not found - database needs initialization")
            
            return status
            
        except Exception as e:
            logger.error(f"Failed to get migration status: {e}")
            return {"error": str(e)}
    
    async def verify_database_integrity(self) -> Dict[str, Any]:
        """
        Verify database integrity and schema correctness.
        
        @return: Dictionary with integrity check results
        """
        try:
            import aiosqlite
            
            integrity_result = {
                "schema_valid": False,
                "indexes_valid": False,
                "data_accessible": False,
                "record_count": 0,
                "issues": []
            }
            
            if not Path(self.db_path).exists():
                integrity_result["issues"].append("Database file does not exist")
                return integrity_result
            
            async with aiosqlite.connect(self.db_path) as conn:
                # Check schema
                try:
                    async with conn.execute("""
                        SELECT sql FROM sqlite_master 
                        WHERE type='table' AND name='segmented_poster_hashes'
                    """) as cursor:
                        schema = await cursor.fetchone()
                        if schema:
                            integrity_result["schema_valid"] = True
                        else:
                            integrity_result["issues"].append("segmented_poster_hashes table missing")
                            
                except Exception as e:
                    integrity_result["issues"].append(f"Schema check failed: {e}")
                
                # Check indexes
                try:
                    async with conn.execute("""
                        SELECT name FROM sqlite_master 
                        WHERE type='index' AND name LIKE 'idx_segmented%'
                    """) as cursor:
                        indexes = await cursor.fetchall()
                        if len(indexes) >= 3:  # Should have at least 3 indexes
                            integrity_result["indexes_valid"] = True
                        else:
                            integrity_result["issues"].append(f"Missing indexes: found {len(indexes)}, expected >= 3")
                            
                except Exception as e:
                    integrity_result["issues"].append(f"Index check failed: {e}")
                
                # Check data accessibility
                try:
                    async with conn.execute("""
                        SELECT COUNT(*) FROM segmented_poster_hashes
                    """) as cursor:
                        count = (await cursor.fetchone())[0]
                        integrity_result["record_count"] = count
                        integrity_result["data_accessible"] = True
                        
                except Exception as e:
                    integrity_result["issues"].append(f"Data access failed: {e}")
            
            integrity_result["overall_status"] = (
                integrity_result["schema_valid"] and 
                integrity_result["indexes_valid"] and 
                integrity_result["data_accessible"]
            )
            
            return integrity_result
            
        except Exception as e:
            logger.error(f"Database integrity check failed: {e}")
            return {"error": str(e), "overall_status": False}
    
    async def cleanup_old_data(self, days_old: int = 30) -> Dict[str, Any]:
        """
        Clean up old data from the database.
        
        @param days_old: Remove records older than this many days
        @return: Cleanup results
        """
        try:
            from ..validators import SegmentedHashDatabase
            
            db = SegmentedHashDatabase(self.db_path)
            removed_count = await db.cleanup_old_entries(days_old)
            
            result = {
                "success": True,
                "records_removed": removed_count,
                "days_threshold": days_old,
                "cleanup_time": datetime.now().isoformat()
            }
            
            logger.info(f"Database cleanup completed: {removed_count} records removed")
            return result
            
        except Exception as e:
            logger.error(f"Database cleanup failed: {e}")
            return {"success": False, "error": str(e)}


async def initialize_segmented_poster_database(db_path: str = "data/segmented_poster_hashes.db") -> bool:
    """
    Initialize the segmented poster validation database with migration support.
    
    @param db_path: Path to database file
    @return: True if initialization successful
    """
    try:
        migration = DatabaseMigration(db_path)
        result = await migration.initialize_database_with_migration()
        
        if result:
            logger.info("Segmented poster database initialized successfully")
        else:
            logger.error("Segmented poster database initialization failed")
        
        return result
        
    except Exception as e:
        logger.error(f"Database initialization error: {e}")
        return False


async def get_database_status(db_path: str = "data/segmented_poster_hashes.db") -> Dict[str, Any]:
    """
    Get comprehensive database status information.
    
    @param db_path: Path to database file
    @return: Status information dictionary
    """
    try:
        migration = DatabaseMigration(db_path)
        
        # Get migration status
        status = await migration.get_migration_status()
        
        # Get integrity check
        integrity = await migration.verify_database_integrity()
        
        # Combine results
        combined_status = {
            **status,
            "integrity_check": integrity,
            "status_check_time": datetime.now().isoformat()
        }
        
        return combined_status
        
    except Exception as e:
        logger.error(f"Failed to get database status: {e}")
        return {"error": str(e)}


if __name__ == "__main__":
    # CLI interface for database operations
    import sys
    
    async def main():
        if len(sys.argv) < 2:
            print("Usage: python -m app.core.database_migration [init|status|cleanup] [db_path]")
            sys.exit(1)
        
        command = sys.argv[1]
        db_path = sys.argv[2] if len(sys.argv) > 2 else "data/segmented_poster_hashes.db"
        
        if command == "init":
            success = await initialize_segmented_poster_database(db_path)
            if success:
                print(f"✅ Database initialized: {db_path}")
                sys.exit(0)
            else:
                print(f"❌ Database initialization failed: {db_path}")
                sys.exit(1)
                
        elif command == "status":
            status = await get_database_status(db_path)
            print(json.dumps(status, indent=2))
            
        elif command == "cleanup":
            migration = DatabaseMigration(db_path)
            result = await migration.cleanup_old_data()
            print(json.dumps(result, indent=2))
            
        else:
            print(f"Unknown command: {command}")
            sys.exit(1)
    
    asyncio.run(main())
