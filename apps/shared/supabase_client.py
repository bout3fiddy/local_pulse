"""
Supabase client singleton for auth and database operations.

This module provides a lazy-loaded Supabase client used for authentication
verification. Database operations use asyncpg directly for performance.

@summary: Supabase client factory for auth operations.
"""
import os
import logging
from typing import Optional

logger = logging.getLogger(__name__)

# Singleton client instance
_supabase_client = None


def _get_secret_from_gcp(secret_name: str) -> Optional[str]:
    """
    Fetch secret from Google Cloud Secret Manager.
    
    @type secret_name: str
    @param secret_name: Name of the secret
    
    @rtype: Optional[str]
    @return: Secret value or None
    """
    try:
        from google.cloud import secretmanager
        client = secretmanager.SecretManagerServiceClient()
        project_id = os.getenv("GCP_PROJECT") or os.getenv("GCLOUD_PROJECT") or "localpulse-469114"
        name = f"projects/{project_id}/secrets/{secret_name}/versions/latest"
        response = client.access_secret_version(request={"name": name})
        return response.payload.data.decode("UTF-8")
    except Exception as e:
        logger.debug(f"Secret '{secret_name}' not in Secret Manager: {e}")
        return None


def get_supabase_url() -> str:
    """
    Get Supabase URL from env or Secret Manager.
    
    @rtype: str
    @return: Supabase project URL
    @raises ValueError: If URL not found
    """
    url = os.getenv("SUPABASE_URL")
    if not url:
        url = _get_secret_from_gcp("SUPABASE_URL")
    if not url:
        raise ValueError("SUPABASE_URL not found in environment or Secret Manager")
    return url


def get_supabase_secret_key() -> str:
    """
    Get Supabase service role key from env or Secret Manager.
    
    @rtype: str
    @return: Supabase service role key
    @raises ValueError: If key not found
    """
    key = os.getenv("SUPABASE_SECRET_KEY")
    if not key:
        key = _get_secret_from_gcp("SUPABASE_SECRET_KEY")
    if not key:
        raise ValueError("SUPABASE_SECRET_KEY not found in environment or Secret Manager")
    return key


def get_supabase_client():
    """
    Get or create Supabase client singleton.
    
    Uses service role key for backend operations (bypasses RLS).
    Credentials loaded from environment or GCP Secret Manager.
    
    @rtype: supabase.Client
    @return: Supabase client instance
    @raises ValueError: If missing config
    """
    global _supabase_client
    
    if _supabase_client is not None:
        return _supabase_client
    
    url = get_supabase_url()
    key = get_supabase_secret_key()
    
    from supabase import create_client
    _supabase_client = create_client(url, key)
    
    # Log without exposing secrets
    logger.info(f"✅ Supabase client initialized: {url}")
    
    return _supabase_client


def get_supabase_anon_client():
    """
    Get Supabase client with anon/public key (for frontend-like operations).
    
    This client respects RLS policies.
    
    @rtype: supabase.Client
    @return: Supabase client with anon key
    """
    url = get_supabase_url()
    
    key = os.getenv("SUPABASE_PUBLISHABLE_KEY")
    if not key:
        key = _get_secret_from_gcp("SUPABASE_PUBLISHABLE_KEY")
    if not key:
        raise ValueError("SUPABASE_PUBLISHABLE_KEY not found")
    
    from supabase import create_client
    return create_client(url, key)
