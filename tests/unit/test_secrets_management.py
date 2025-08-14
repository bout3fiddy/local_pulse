#!/usr/bin/env python3
"""
Test suite for Secure Secrets Management System.

This module tests both local (.env) and production (Google Secret Manager)
secret loading mechanisms with comprehensive error handling scenarios.
"""

import os
import sys
import tempfile
import unittest
from unittest.mock import patch, MagicMock, mock_open
import pytest

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from app.core.config import Settings, get_settings
from app.core.clients.gcp_secret_manager import GCPSecretManagerClient


class TestSecretsManagement(unittest.TestCase):
    """Test suite for the secure secrets management system."""
    
    def setUp(self):
        """Set up test environment."""
        # Clear any cached settings
        get_settings.cache_clear()
        
        # Store original environment
        self.original_env = dict(os.environ)
    
    def tearDown(self):
        """Clean up test environment."""
        # Restore original environment
        os.environ.clear()
        os.environ.update(self.original_env)
        
        # Clear cached settings
        get_settings.cache_clear()
    
    def test_local_environment_loading(self):
        """Test loading secrets from local environment."""
        # Set up local environment
        os.environ.update({
            'APP_ENV': 'local',
            'GOOGLE_API_KEY': 'test_google_key',
            'REPLICATE_API_TOKEN': 'test_replicate_token',
            'HUGGINGFACE_API_TOKEN': 'test_hf_token'
        })
        
        with patch('app.core.config.load_dotenv', return_value=True):
            settings = Settings()
            
            # Verify environment detection
            self.assertEqual(settings.app_env, 'local')
            
            # Verify secrets loaded
            self.assertEqual(settings.google_api_key, 'test_google_key')
            self.assertEqual(settings.replicate_api_token, 'test_replicate_token')
            self.assertEqual(settings.huggingface_api_token, 'test_hf_token')
            
            # Verify model configs initialized
            self.assertIn('replicate', settings.YOLO_MODELS)
            self.assertIn('Token test_replicate_token', 
                         settings.YOLO_MODELS['replicate']['headers']['Authorization'])
    
    def test_production_environment_loading(self):
        """Test loading secrets from Google Secret Manager."""
        # Set up production environment
        os.environ.update({
            'APP_ENV': 'production',
            'GCP_PROJECT_ID': 'test-project-123'
        })
        
        # Mock the GCP Secret Manager client
        mock_client = MagicMock()
        mock_client.get_secret.side_effect = lambda secret_id: {
            'prod-google-api-key': 'prod_google_key',
            'prod-replicate-api-token': 'prod_replicate_token',
            'prod-huggingface-api-token': 'prod_hf_token'
        }[secret_id]
        
        with patch('app.core.config.GCPSecretManagerClient', return_value=mock_client):
            settings = Settings()
            
            # Verify environment detection
            self.assertEqual(settings.app_env, 'production')
            
            # Verify secrets loaded from Secret Manager
            self.assertEqual(settings.google_api_key, 'prod_google_key')
            self.assertEqual(settings.replicate_api_token, 'prod_replicate_token')
            self.assertEqual(settings.huggingface_api_token, 'prod_hf_token')
            
            # Verify Secret Manager client was called correctly
            mock_client.get_secret.assert_any_call('prod-google-api-key')
            mock_client.get_secret.assert_any_call('prod-replicate-api-token')
            mock_client.get_secret.assert_any_call('prod-huggingface-api-token')
    
    def test_production_missing_project_id(self):
        """Test production mode fails without GCP_PROJECT_ID."""
        os.environ.update({
            'APP_ENV': 'production'
            # Missing GCP_PROJECT_ID
        })
        
        with self.assertRaises(RuntimeError) as context:
            Settings()
        
        self.assertIn('GCP_PROJECT_ID environment variable required', str(context.exception))
    
    def test_production_secret_loading_failure(self):
        """Test production mode handles secret loading failures."""
        os.environ.update({
            'APP_ENV': 'production',
            'GCP_PROJECT_ID': 'test-project-123'
        })
        
        # Mock client that fails to load secrets
        mock_client = MagicMock()
        mock_client.get_secret.side_effect = Exception("Secret not found")
        
        with patch('app.core.config.GCPSecretManagerClient', return_value=mock_client):
            with self.assertRaises(RuntimeError) as context:
                Settings()
            
            self.assertIn('Failed to load critical production secrets', str(context.exception))
    
    def test_secret_property_accessors(self):
        """Test secure property accessors for secrets."""
        os.environ.update({
            'APP_ENV': 'local',
            'GOOGLE_API_KEY': 'test_key',
            'REPLICATE_API_TOKEN': 'test_token'
        })
        
        with patch('app.core.config.load_dotenv', return_value=True):
            settings = Settings()
            
            # Test property accessors
            self.assertEqual(settings.google_api_key, 'test_key')
            self.assertEqual(settings.replicate_api_token, 'test_token')
            self.assertIsNone(settings.huggingface_api_token)  # Not set
            
            # Test generic secret accessor
            self.assertEqual(settings.get_secret('GOOGLE_API_KEY'), 'test_key')
            self.assertIsNone(settings.get_secret('NONEXISTENT_SECRET'))
            
            # Test secret availability check
            self.assertTrue(settings.has_secret('GOOGLE_API_KEY'))
            self.assertFalse(settings.has_secret('NONEXISTENT_SECRET'))
    
    def test_config_summary(self):
        """Test configuration summary generation."""
        os.environ.update({
            'APP_ENV': 'local',
            'GCP_PROJECT_ID': 'test-project',
            'GOOGLE_API_KEY': 'test_key'
        })
        
        with patch('app.core.config.load_dotenv', return_value=True):
            settings = Settings()
            summary = settings.get_config_summary()
            
            # Verify summary contains expected fields
            self.assertEqual(summary['environment'], 'local')
            self.assertEqual(summary['project_id'], 'N/A')  # Not used in local
            self.assertEqual(summary['secrets_loaded'], 1)
            self.assertIn('GOOGLE_API_KEY', summary['available_secrets'])
            self.assertFalse(summary['secret_client_initialized'])
    
    def test_settings_singleton_caching(self):
        """Test that settings are cached as singleton."""
        os.environ.update({
            'APP_ENV': 'local',
            'GOOGLE_API_KEY': 'test_key'
        })
        
        with patch('app.core.config.load_dotenv', return_value=True):
            settings1 = get_settings()
            settings2 = get_settings()
            
            # Should be the same instance due to caching
            self.assertIs(settings1, settings2)
    
    def test_backward_compatibility_config(self):
        """Test backward compatibility with legacy Config class."""
        os.environ.update({
            'APP_ENV': 'local',
            'GOOGLE_API_KEY': 'test_google_key',
            'REPLICATE_API_TOKEN': 'test_replicate_token'
        })
        
        with patch('app.core.config.load_dotenv', return_value=True):
            from app.core.config import Config
            
            config = Config()
            
            # Test legacy property access
            self.assertEqual(config.GOOGLE_API_KEY, 'test_google_key')
            self.assertEqual(config.REPLICATE_API_TOKEN, 'test_replicate_token')
            self.assertIsNotNone(config.YOLO_MODELS)
            self.assertIsNotNone(config.TROCR_MODELS)
            self.assertIsNotNone(config.PIPELINE_CONFIG)


class TestGCPSecretManagerClient(unittest.TestCase):
    """Test suite for GCP Secret Manager client."""
    
    def setUp(self):
        """Set up test environment."""
        self.project_id = "test-project-123"
    
    def test_client_initialization(self):
        """Test client initialization."""
        with patch('app.core.clients.gcp_secret_manager.secretmanager.SecretManagerServiceClient'):
            client = GCPSecretManagerClient(self.project_id)
            self.assertEqual(client.project_id, self.project_id)
            self.assertEqual(client._cache, {})
    
    def test_client_initialization_invalid_project(self):
        """Test client initialization with invalid project ID."""
        with self.assertRaises(ValueError):
            GCPSecretManagerClient("")
        
        with self.assertRaises(ValueError):
            GCPSecretManagerClient(None)
    
    def test_get_secret_success(self):
        """Test successful secret retrieval."""
        mock_client = MagicMock()
        mock_response = MagicMock()
        mock_response.payload.data.decode.return_value = "secret_value"
        mock_client.access_secret_version.return_value = mock_response
        
        with patch('app.core.clients.gcp_secret_manager.secretmanager.SecretManagerServiceClient', 
                  return_value=mock_client):
            client = GCPSecretManagerClient(self.project_id)
            result = client.get_secret("test-secret")
            
            self.assertEqual(result, "secret_value")
            
            # Verify correct API call
            expected_name = f"projects/{self.project_id}/secrets/test-secret/versions/latest"
            mock_client.access_secret_version.assert_called_once_with(
                request={"name": expected_name}
            )
    
    def test_get_secret_caching(self):
        """Test secret caching functionality."""
        mock_client = MagicMock()
        mock_response = MagicMock()
        mock_response.payload.data.decode.return_value = "cached_secret"
        mock_client.access_secret_version.return_value = mock_response
        
        with patch('app.core.clients.gcp_secret_manager.secretmanager.SecretManagerServiceClient',
                  return_value=mock_client):
            client = GCPSecretManagerClient(self.project_id)
            
            # First call should hit the API
            result1 = client.get_secret("test-secret")
            self.assertEqual(result1, "cached_secret")
            
            # Second call should use cache
            result2 = client.get_secret("test-secret")
            self.assertEqual(result2, "cached_secret")
            
            # API should only be called once
            self.assertEqual(mock_client.access_secret_version.call_count, 1)
    
    def test_get_secret_invalid_input(self):
        """Test secret retrieval with invalid input."""
        with patch('app.core.clients.gcp_secret_manager.secretmanager.SecretManagerServiceClient'):
            client = GCPSecretManagerClient(self.project_id)
            
            with self.assertRaises(ValueError):
                client.get_secret("")
            
            with self.assertRaises(ValueError):
                client.get_secret(None)
    
    def test_get_multiple_secrets(self):
        """Test retrieving multiple secrets."""
        mock_client = MagicMock()
        
        def mock_get_secret(secret_id):
            return f"value_for_{secret_id}"
        
        with patch('app.core.clients.gcp_secret_manager.secretmanager.SecretManagerServiceClient',
                  return_value=mock_client):
            client = GCPSecretManagerClient(self.project_id)
            
            # Mock the get_secret method
            client.get_secret = MagicMock(side_effect=mock_get_secret)
            
            secrets = client.get_multiple_secrets(["secret1", "secret2", "secret3"])
            
            expected = {
                "secret1": "value_for_secret1",
                "secret2": "value_for_secret2", 
                "secret3": "value_for_secret3"
            }
            
            self.assertEqual(secrets, expected)
    
    def test_cache_management(self):
        """Test cache management functionality."""
        with patch('app.core.clients.gcp_secret_manager.secretmanager.SecretManagerServiceClient'):
            client = GCPSecretManagerClient(self.project_id)
            
            # Add some cache entries
            client._cache["secret1:latest"] = "value1"
            client._cache["secret2:latest"] = "value2"
            
            # Test cache stats
            stats = client.get_cache_stats()
            self.assertEqual(stats["cached_secrets"], 2)
            self.assertIn("secret1", stats["secret_ids"])
            self.assertIn("secret2", stats["secret_ids"])
            
            # Test cache clearing
            client.clear_cache()
            self.assertEqual(len(client._cache), 0)


if __name__ == '__main__':
    unittest.main()
