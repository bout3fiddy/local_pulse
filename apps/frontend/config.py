"""
Frontend configuration.

@summary: Configuration for the De Onderbuik frontend web application.
"""

import os
import logging
from typing import Optional
from pydantic_settings import BaseSettings
from google.cloud import secretmanager

logger = logging.getLogger(__name__)

PROJECT_ID = "localpulse-469114"


def get_secret_from_gcp(secret_name: str, project_id: str = PROJECT_ID) -> Optional[str]:
    """
    Fetch secret from Google Cloud Secret Manager.
    
    @type secret_name: str
    @param secret_name: Name of the secret in Secret Manager
    
    @type project_id: str
    @param project_id: GCP project ID
    
    @rtype: Optional[str]
    @return: Secret value or None if not found
    """
    try:
        client = secretmanager.SecretManagerServiceClient()
        name = f"projects/{project_id}/secrets/{secret_name}/versions/latest"
        response = client.access_secret_version(request={"name": name})
        secret_value = response.payload.data.decode("UTF-8")
        logger.info(f"✅ Loaded secret '{secret_name}' from Secret Manager")
        return secret_value
    except Exception as e:
        logger.warning(f"⚠️  Failed to load secret '{secret_name}': {e}")
        return None


class Settings(BaseSettings):
    """
    Application settings.
    
    @type database_url: str
    @ivar database_url: PostgreSQL connection string
    
    @type use_cloud_sql_proxy: bool
    @ivar use_cloud_sql_proxy: Whether to use Cloud SQL Proxy (port 5433)
    
    @type gcs_bucket: str
    @ivar gcs_bucket: Google Cloud Storage bucket name for posters
    """
    
    # Database configuration
    database_url: Optional[str] = None
    use_cloud_sql_proxy: bool = True
    
    # Google Cloud Storage
    gcs_bucket: str = "localpulse-posters"
    
    # Application
    app_name: str = "Local Pulse"
    site_url: str = os.getenv("SITE_URL", "https://www.localpulse.nl")
    ingestion_api_url: str = os.getenv(
        "INGESTION_API_URL",
        "http://localhost:8001" if os.getenv("LOCAL_MODE") == "true"
        else "https://ingestion-api-940133235587.europe-west1.run.app"
    )
    debug: bool = True
    
    class Config:
        env_file = ".env"
        case_sensitive = False
        extra = "ignore"  # Ignore extra fields from .env


def parse_database_url_for_proxy(database_url: str) -> str:
    """
    Parse DATABASE_URL and rebuild for Cloud SQL Proxy connection.
    
    @type database_url: str
    @param database_url: PostgreSQL connection URL from Secret Manager
    
    @rtype: str
    @return: Modified connection URL for localhost:5433
    """
    # Handle Cloud SQL Unix socket format
    if '?host=/cloudsql/' in database_url:
        # Extract credentials
        parts = database_url.split('?')[0]
        parts = parts.replace('postgresql://', '').replace('postgres://', '')
        user_pass, db_part = parts.split('@/')
        user, password = user_pass.split(':')
        database = db_part
        
        # Rebuild for proxy
        return f"postgresql://{user}:{password}@localhost:5433/{database}"
    else:
        # Standard TCP format - extract and rebuild
        parts = database_url.replace('postgresql://', '').replace('postgres://', '')
        user_pass, rest = parts.split('@')
        
        if '/' in rest:
            database = rest.split('/')[-1].split('?')[0]
        else:
            database = 'postgres'
        
        # Rebuild for proxy
        return f"postgresql://{user_pass}@localhost:5433/{database}"


def get_settings() -> Settings:
    """
    Get application settings with database URL from Secret Manager.
    
    @rtype: Settings
    @return: Application settings instance
    """
    # If DATABASE_URL_LOCAL is set, use it directly (for local development)
    # This bypasses Cloud SQL Proxy and Secret Manager
    # Check environment variable BEFORE creating Settings instance to override .env
    database_url_local = os.getenv('DATABASE_URL_LOCAL')
    if database_url_local:
        # Temporarily unset DATABASE_URL to prevent BaseSettings from loading it from .env
        original_db_url = os.environ.pop('DATABASE_URL', None)
        try:
            settings = Settings()
            settings.database_url = database_url_local
            settings.use_cloud_sql_proxy = False  # Disable Cloud SQL Proxy for local DB
            logger.info(f"✅ Using DATABASE_URL_LOCAL: {database_url_local.split('@')[1] if '@' in database_url_local else 'local'}")
            return settings
        finally:
            # Restore original DATABASE_URL if it existed
            if original_db_url:
                os.environ['DATABASE_URL'] = original_db_url
    
    settings = Settings()
    
    # Try to get DATABASE_URL from environment first, then Secret Manager
    if not settings.database_url:
        settings.database_url = os.getenv('DATABASE_URL')
    
    if not settings.database_url:
        logger.info("🔐 Fetching DATABASE_URL from Secret Manager...")
        settings.database_url = get_secret_from_gcp("DATABASE_URL")
    
    if not settings.database_url:
        raise ValueError("DATABASE_URL not found in environment or Secret Manager")
    
    # Override for Cloud SQL Proxy if enabled
    if settings.use_cloud_sql_proxy or os.getenv('USE_CLOUD_SQL_PROXY', '').lower() == 'true':
        settings.database_url = parse_database_url_for_proxy(settings.database_url)
        logger.info(f"🔌 Using Cloud SQL Proxy connection: localhost:5433")
    
    return settings

