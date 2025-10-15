"""
Database Migration Endpoint (Temporary - for initial setup only)

Purpose:
    One-time endpoint to run database migrations on Railway.
    Should be removed or protected after initial deployment.
"""

import logging
from pathlib import Path

from asyncpg import Pool
from fastapi import APIRouter, Depends, HTTPException

from apps.ingestion.api.dependencies import get_db_pool

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("/run-migrations")
async def run_migrations(db_pool: Pool = Depends(get_db_pool)):
    """
    Run database migrations.
    
    WARNING: This is a temporary endpoint for initial setup.
    Remove or protect this endpoint in production.
    """
    try:
        # Run required migrations
        # Use simple version without pgvector (Railway doesn't have it installed)
        migrations = [
            'migrations/004_add_sscd_embeddings_simple.sql',
            'migrations/005_add_status_field.sql',
            'migrations/006_add_provider_columns.sql'
        ]
        
        results = []
        
        async with db_pool.acquire() as conn:
            for migration_file in migrations:
                migration_path = Path(migration_file)
                
                if not migration_path.exists():
                    results.append({
                        "file": migration_file,
                        "status": "skipped",
                        "reason": "file not found"
                    })
                    continue
                
                logger.info(f"📋 Running {migration_file}...")
                
                try:
                    sql = migration_path.read_text()
                    await conn.execute(sql)
                    
                    results.append({
                        "file": migration_file,
                        "status": "success"
                    })
                    
                    logger.info(f"✅ {migration_file} complete")
                    
                except Exception as e:
                    error_msg = str(e)
                    # Check if error is due to already existing objects
                    if "already exists" in error_msg or "duplicate" in error_msg.lower():
                        results.append({
                            "file": migration_file,
                            "status": "already_applied",
                            "message": "Migration already applied or objects exist"
                        })
                        logger.info(f"⚠️  {migration_file} - already applied")
                    else:
                        results.append({
                            "file": migration_file,
                            "status": "failed",
                            "error": error_msg
                        })
                        logger.error(f"❌ {migration_file} failed: {e}")
                        # Continue with next migration instead of failing completely
            
            # Verify tables
            tables = await conn.fetch("""
                SELECT tablename 
                FROM pg_tables 
                WHERE schemaname = 'public'
                ORDER BY tablename
            """)
            
            table_names = [t['tablename'] for t in tables]
        
        return {
            "status": "success",
            "migrations": results,
            "tables_created": table_names
        }
        
    except Exception as e:
        logger.error(f"❌ Migration failed: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"Migration failed: {str(e)}"
        )

