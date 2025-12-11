"""
Secrets Management for Enrichment Worker

Purpose:
    Handles secrets loading with automatic detection of environment.
    - In Cloud Run: Fetches secrets directly from Google Secret Manager
    - Locally: Loads secrets from .env file using python-dotenv

This eliminates the need to pass secrets through deployment scripts.
"""

import logging
import os
from typing import Optional

logger = logging.getLogger(__name__)


def _is_cloud_run() -> bool:
    """
    Detect if running in Google Cloud Run.
    
    @return: True if running in Cloud Run, False otherwise
    @rtype: bool
    """
    # Cloud Run sets K_SERVICE environment variable
    return os.getenv("K_SERVICE") is not None


def _get_secret_from_gcp(secret_name: str, project_id: str = "localpulse-469114") -> Optional[str]:
    """
    Fetch secret from Google Cloud Secret Manager.
    
    @param secret_name: Name of the secret in Secret Manager
    @type secret_name: str
    @param project_id: GCP project ID
    @type project_id: str
    @return: Secret value or None if not found
    @rtype: Optional[str]
    """
    try:
        from google.cloud import secretmanager
        
        client = secretmanager.SecretManagerServiceClient()
        name = f"projects/{project_id}/secrets/{secret_name}/versions/latest"
        
        response = client.access_secret_version(request={"name": name})
        secret_value = response.payload.data.decode("UTF-8")
        
        logger.debug(f"✅ Loaded secret '{secret_name}' from Secret Manager")
        return secret_value
        
    except Exception as e:
        logger.warning(f"Failed to load secret '{secret_name}' from Secret Manager: {e}")
        # Return None instead of raising - allows optional secrets to be missing
        return None


def _load_env_file():
    """
    Load environment variables from .env file (for local development).
    """
    try:
        from dotenv import load_dotenv
        load_dotenv()
        logger.info("✅ Loaded secrets from .env file")
    except ImportError:
        # ACCEPTABLE: dotenv not installed is fine - we're in Cloud Run
        logger.warning("python-dotenv not installed, skipping .env file")
    except Exception as e:
        # ACCEPTABLE: .env file not found is fine - we're in Cloud Run
        logger.warning(f"Failed to load .env file: {e}")


def get_secret(secret_name: str, env_var_name: Optional[str] = None) -> Optional[str]:
    """
    Get secret value with automatic environment detection.
    
    Priority:
    1. Environment variable (if already set)
    2. Google Secret Manager (if running in Cloud Run)
    3. .env file (if running locally)
    
    Returns None if secret is not found or not accessible (for optional secrets).
    
    @param secret_name: Name of the secret in Secret Manager
    @type secret_name: str
    @param env_var_name: Name of environment variable (defaults to secret_name)
    @type env_var_name: Optional[str]
    @return: Secret value or None
    @rtype: Optional[str]
    
    Example:
        >>> api_key = get_secret("OPENROUTER_API_KEY")
        >>> places_key = get_secret("GOOGLE_PLACES_API_KEY")
    """
    if env_var_name is None:
        env_var_name = secret_name
    
    # Check if already set in environment
    value = os.getenv(env_var_name)
    if value:
        return value
    
    # Detect environment and fetch accordingly
    if _is_cloud_run():
        logger.debug(f"🔐 Fetching '{secret_name}' from Google Secret Manager")
        return _get_secret_from_gcp(secret_name)
    else:
        # Running locally - load from .env
        logger.debug(f"🔐 Loading secrets from .env file")
        _load_env_file()
        return os.getenv(env_var_name)


def load_all_secrets() -> dict[str, Optional[str]]:
    """
    Load all required secrets for enrichment worker.
    
    Fetches secrets from Secret Manager (Cloud Run) or .env (local),
    then sets them as environment variables for other parts of the code.
    
    @return: Dictionary of secret names to values
    @rtype: dict[str, Optional[str]]
    """
    # Detect environment once
    is_cloud = _is_cloud_run()
    
    if not is_cloud:
        # Load .env file once for local development
        _load_env_file()
        logger.info("💻 Running locally - loaded secrets from .env")
    else:
        logger.info("☁️  Running in Cloud Run - will fetch secrets from Secret Manager")
    
    # Use DATABASE_URL_LOCAL if LOCAL_MODE is enabled, otherwise use DATABASE_URL
    database_url = None
    if os.getenv('LOCAL_MODE') == 'true':
        database_url = os.getenv('DATABASE_URL_LOCAL') or get_secret("DATABASE_URL")
    else:
        database_url = get_secret("DATABASE_URL")
    
    secrets = {
        "DATABASE_URL": database_url,
        "OPENROUTER_API_KEY": get_secret("OPENROUTER_API_KEY"),
        "MULTIMODAL_MODEL": get_secret("MULTIMODAL_MODEL"),
        "GOOGLE_PLACES_API_KEY": get_secret("GOOGLE_PLACES_API_KEY"),
        "GOOGLE_CSE_API_KEY": get_secret("GOOGLE_CSE_API_KEY"),
        "GOOGLE_CSE_ID": get_secret("GOOGLE_CSE_ID"),
        "GOOGLE_KG_API_KEY": get_secret("GOOGLE_KG_API_KEY"),
        "SPOTIFY_CLIENT_ID": get_secret("SPOTIFY_CLIENT_ID"),
        "SPOTIFY_CLIENT_SECRET": get_secret("SPOTIFY_CLIENT_SECRET"),
        "EXA_API_KEY": get_secret("EXA_API_KEY"),
    }
    
    # Set loaded secrets as environment variables so other code can use os.getenv()
    for key, value in secrets.items():
        if value:
            os.environ[key] = value
    
    # Log which secrets were successfully loaded
    loaded = [k for k, v in secrets.items() if v]
    missing = [k for k, v in secrets.items() if not v]
    
    logger.info(f"✅ Loaded {len(loaded)} secrets: {', '.join(loaded)}")
    if missing:
        logger.warning(f"⚠️  Missing secrets: {', '.join(missing)}")
    
    return secrets

