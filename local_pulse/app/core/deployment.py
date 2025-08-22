"""
Deployment configuration for Local Pulse WhatsApp integration.

This module handles platform-specific configurations, including Railway deployment
and GCP service account authentication from environment variables.
"""

import os
import json
import tempfile
import logging
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)


def setup_railway_gcp_auth() -> Optional[str]:
    """
    Set up GCP authentication for Railway deployment.
    
    Railway doesn't support file-based authentication, so we need to:
    1. Read the service account JSON from environment variable
    2. Write it to a temporary file
    3. Set GOOGLE_APPLICATION_CREDENTIALS to point to that file
    
    Returns:
        str: Path to the temporary service account file, or None if not on Railway
    """
    # Check if we're running on Railway
    railway_env = os.getenv('RAILWAY_ENVIRONMENT')
    gcp_json = os.getenv('GOOGLE_APPLICATION_CREDENTIALS_JSON')
    
    if not gcp_json:
        logger.info("🏠 Not running on Railway or no GCP JSON provided, using local auth")
        return None
    
    try:
        # Parse the JSON to validate it
        service_account_data = json.loads(gcp_json)
        
        # Create a temporary file for the service account
        temp_file = tempfile.NamedTemporaryFile(
            mode='w',
            suffix='.json',
            prefix='gcp_service_account_',
            delete=False  # Don't delete on close, we need it for the app lifetime
        )
        
        # Write the service account data to the temp file
        json.dump(service_account_data, temp_file, indent=2)
        temp_file.close()
        
        # Set the environment variable for GCP client libraries
        os.environ['GOOGLE_APPLICATION_CREDENTIALS'] = temp_file.name
        
        logger.info(f"🚀 Railway GCP auth configured: {temp_file.name}")
        logger.info(f"   Project ID: {service_account_data.get('project_id', 'unknown')}")
        
        return temp_file.name
        
    except json.JSONDecodeError as e:
        logger.error(f"❌ Invalid GCP service account JSON: {e}")
        raise ValueError("GOOGLE_APPLICATION_CREDENTIALS_JSON contains invalid JSON")
    except Exception as e:
        logger.error(f"❌ Failed to setup Railway GCP auth: {e}")
        raise


def get_railway_port() -> int:
    """
    Get the port Railway provides for the service.
    
    Railway provides the PORT environment variable, defaulting to 8080 for local dev.
    
    Returns:
        int: Port number to bind the service to
    """
    port = os.getenv('PORT', '8080')
    try:
        return int(port)
    except ValueError:
        logger.warning(f"⚠️ Invalid PORT value '{port}', defaulting to 8080")
        return 8080


def is_railway_environment() -> bool:
    """
    Check if we're running in Railway environment.
    
    Returns:
        bool: True if running on Railway, False otherwise
    """
    return bool(os.getenv('RAILWAY_ENVIRONMENT') or os.getenv('RAILWAY_PROJECT_ID'))


def setup_deployment_environment():
    """
    Set up deployment-specific environment configuration.
    
    This function should be called at application startup to:
    1. Configure GCP authentication
    2. Set up any deployment-specific logging or monitoring
    3. Validate required environment variables
    """
    if is_railway_environment():
        logger.info("🚀 Configuring for Railway deployment...")
        
        # Set up GCP authentication
        gcp_auth_file = setup_railway_gcp_auth()
        
        # Log deployment info
        project_id = os.getenv('RAILWAY_PROJECT_ID', 'unknown')
        environment = os.getenv('RAILWAY_ENVIRONMENT', 'unknown')
        
        logger.info(f"   Railway Project: {project_id}")
        logger.info(f"   Railway Environment: {environment}")
        logger.info(f"   GCP Auth File: {gcp_auth_file or 'using local credentials'}")
        
        return gcp_auth_file
    else:
        logger.info("🏠 Running in local development mode")
        return None


def cleanup_deployment_temp_files(gcp_auth_file: Optional[str]):
    """
    Clean up temporary files created for deployment.
    
    Args:
        gcp_auth_file: Path to temporary GCP service account file to clean up
    """
    if gcp_auth_file and os.path.exists(gcp_auth_file):
        try:
            os.remove(gcp_auth_file)
            logger.info(f"🧹 Cleaned up temporary GCP auth file: {gcp_auth_file}")
        except Exception as e:
            logger.warning(f"⚠️ Failed to cleanup temp file {gcp_auth_file}: {e}")
