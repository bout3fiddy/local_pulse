"""
Google Cloud Secret Manager Client

This module provides a secure client for fetching secrets from Google Cloud Secret Manager.
Implements comprehensive error handling and logging for production environments.
"""

import logging
from typing import Optional, Dict, Any
from google.cloud import secretmanager
from google.api_core import exceptions as gcp_exceptions
from google.api_core.exceptions import NotFound, PermissionDenied

logger = logging.getLogger(__name__)


class GCPSecretManagerClient:
    """
    Client for Google Cloud Secret Manager.
    
    This client encapsulates all interaction with the Google Cloud Secret Manager API,
    providing secure access to secrets with comprehensive error handling and caching.
    
    Attributes:
        client: The Google Cloud Secret Manager service client
        project_id: The GCP project ID where secrets are stored
        _cache: Internal cache for fetched secrets
    """
    
    def __init__(self, project_id: str):
        """
        Initialize the GCP Secret Manager client.
        
        Args:
            project_id: The Google Cloud Project ID where secrets are stored
            
        Raises:
            ValueError: If project_id is empty or None
            Exception: If client initialization fails
        """
        if not project_id:
            raise ValueError("Project ID cannot be empty or None")
        
        self.project_id = project_id
        self._cache: Dict[str, str] = {}
        
        try:
            self.client = secretmanager.SecretManagerServiceClient()
            logger.info(f"GCP Secret Manager client initialized for project: {project_id}")
        except Exception as e:
            logger.critical(f"Failed to initialize Secret Manager client: {e}")
            raise
    
    def get_secret(self, secret_id: str, version: str = "latest", use_cache: bool = True) -> str:
        """
        Fetch a secret's value from Google Secret Manager.
        
        Args:
            secret_id: The ID of the secret to fetch
            version: The version of the secret (default: "latest")
            use_cache: Whether to use cached values (default: True)
            
        Returns:
            The secret value as a string
            
        Raises:
            ValueError: If secret_id is empty
            NotFound: If the secret doesn't exist
            PermissionDenied: If access is denied
            Exception: For other GCP API errors
        """
        if not secret_id:
            raise ValueError("Secret ID cannot be empty")
        
        cache_key = f"{secret_id}:{version}"
        
        # Return cached value if available and caching is enabled
        if use_cache and cache_key in self._cache:
            logger.debug(f"Returning cached secret: {secret_id}")
            return self._cache[cache_key]
        
        # Construct the secret name
        secret_name = f"projects/{self.project_id}/secrets/{secret_id}/versions/{version}"
        
        try:
            logger.debug(f"Fetching secret: {secret_id} (version: {version})")
            
            # Access the secret version
            response = self.client.access_secret_version(request={"name": secret_name})
            secret_value = response.payload.data.decode("UTF-8")
            
            # Cache the secret value
            if use_cache:
                self._cache[cache_key] = secret_value
            
            logger.info(f"Successfully fetched secret: {secret_id}")
            return secret_value
            
        except NotFound:
            error_msg = f"Secret '{secret_id}' not found in project '{self.project_id}'"
            logger.error(error_msg)
            raise NotFound(error_msg)
            
        except PermissionDenied:
            error_msg = f"Permission denied accessing secret '{secret_id}' in project '{self.project_id}'"
            logger.error(error_msg)
            raise PermissionDenied(error_msg)
            
        except gcp_exceptions.GoogleAPIError as e:
            error_msg = f"Google API error fetching secret '{secret_id}': {e}"
            logger.error(error_msg)
            raise Exception(error_msg) from e
            
        except Exception as e:
            error_msg = f"Unexpected error fetching secret '{secret_id}': {e}"
            logger.error(error_msg)
            raise Exception(error_msg) from e
    
    def get_multiple_secrets(self, secret_ids: list[str], version: str = "latest") -> Dict[str, str]:
        """
        Fetch multiple secrets efficiently.
        
        Args:
            secret_ids: List of secret IDs to fetch
            version: The version of the secrets (default: "latest")
            
        Returns:
            Dictionary mapping secret IDs to their values
            
        Raises:
            ValueError: If secret_ids is empty
            Exception: If any secret fetch fails
        """
        if not secret_ids:
            raise ValueError("Secret IDs list cannot be empty")
        
        secrets = {}
        failed_secrets = []
        
        for secret_id in secret_ids:
            try:
                secrets[secret_id] = self.get_secret(secret_id, version)
            except Exception as e:
                logger.error(f"Failed to fetch secret '{secret_id}': {e}")
                failed_secrets.append(secret_id)
        
        if failed_secrets:
            error_msg = f"Failed to fetch secrets: {failed_secrets}"
            logger.error(error_msg)
            raise Exception(error_msg)
        
        logger.info(f"Successfully fetched {len(secrets)} secrets")
        return secrets
    
    def clear_cache(self) -> None:
        """
        Clear the internal secrets cache.
        
        This method is useful for testing or when secrets have been rotated.
        """
        cache_size = len(self._cache)
        self._cache.clear()
        logger.info(f"Cleared secrets cache ({cache_size} entries)")
    
    def get_cache_stats(self) -> Dict[str, Any]:
        """
        Get statistics about the secrets cache.
        
        Returns:
            Dictionary with cache statistics
        """
        return {
            "cached_secrets": len(self._cache),
            "secret_ids": list(key.split(":")[0] for key in self._cache.keys())
        }
