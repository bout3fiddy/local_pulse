#!/usr/bin/env python3
"""
Pinecone Initialization Script for Phase 1 Foundation

This script initializes Pinecone vector database according to Phase 1 specifications:
- Dimension: 768 (for OpenAI text-embedding-3-small)
- Metric: cosine (for semantic similarity)
- Serverless configuration for development
- Proper namespace setup

Usage:
    poetry run python scripts/init_pinecone.py [--environment dev|staging|prod] [--force]

@author: De Onderbuik v3 Team
@version: 1.0.0
"""

import argparse
import asyncio
import os
import sys
from typing import Optional

from dotenv import load_dotenv
from pinecone import Pinecone, ServerlessSpec
import structlog

# Add the de_onderbuik_v3 directory to the path to import our modules
project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(project_root, "de_onderbuik_v3"))

from core.config.settings import Settings
from core.config.logging import setup_logging


logger = structlog.get_logger(__name__)


class PineconeInitializer:
    """
    Handles Pinecone index initialization with proper error handling and validation.
    
    This class provides methods to:
    - Create Pinecone indexes with correct specifications
    - Set up namespaces for different environments
    - Validate existing configurations
    - Handle errors gracefully with detailed logging
    """
    
    def __init__(self, settings: Settings):
        """
        Initialize the Pinecone client with provided settings.
        
        @param settings: Validated settings object containing API keys and configuration
        @type settings: Settings
        """
        self.settings = settings
        self.pc = Pinecone(api_key=settings.pinecone_api_key.get_secret_value())
        self.logger = logger.bind(
            service="pinecone_initializer",
            environment=settings.pinecone_namespace
        )
    
    async def check_existing_index(self) -> bool:
        """
        Check if the specified index already exists.
        
        @return: True if index exists, False otherwise
        @rtype: bool
        """
        try:
            existing_indexes = self.pc.list_indexes()
            index_names = [idx.name for idx in existing_indexes.indexes]
            
            exists = self.settings.pinecone_index_name in index_names
            
            self.logger.info(
                "Index existence check completed",
                index_name=self.settings.pinecone_index_name,
                exists=exists,
                total_indexes=len(index_names)
            )
            
            return exists
            
        except Exception as e:
            self.logger.error(
                "Failed to check existing indexes",
                error=str(e),
                error_type=type(e).__name__
            )
            raise
    
    async def create_index(self, force: bool = False) -> bool:
        """
        Create a new Pinecone index with Phase 1 specifications.
        
        @param force: If True, delete existing index before creating new one
        @type force: bool
        @return: True if index was created successfully
        @rtype: bool
        @raises: Exception if creation fails
        """
        index_name = self.settings.pinecone_index_name
        
        # Check if index already exists
        if await self.check_existing_index():
            if not force:
                self.logger.warning(
                    "Index already exists. Use --force to recreate",
                    index_name=index_name
                )
                return False
            else:
                self.logger.info("Deleting existing index", index_name=index_name)
                self.pc.delete_index(index_name)
                
                # Wait for deletion to complete
                import time
                while await self.check_existing_index():
                    self.logger.info("Waiting for index deletion to complete...")
                    time.sleep(2)
        
        try:
            # Create index with Phase 1 specifications
            self.logger.info(
                "Creating Pinecone index",
                index_name=index_name,
                dimensions=self.settings.vector_dimensions,
                metric="cosine",
                spec_type="serverless"
            )
            
            self.pc.create_index(
                name=index_name,
                dimension=self.settings.vector_dimensions,
                metric="cosine",
                spec=ServerlessSpec(
                    cloud="aws",
                    region="us-west-2"  # Default region for cost optimization
                )
            )
            
            self.logger.info(
                "Index created successfully",
                index_name=index_name,
                dimensions=self.settings.vector_dimensions
            )
            
            return True
            
        except Exception as e:
            self.logger.error(
                "Failed to create index",
                index_name=index_name,
                error=str(e),
                error_type=type(e).__name__
            )
            raise
    
    async def validate_index_config(self) -> bool:
        """
        Validate that the existing index matches Phase 1 specifications.
        
        @return: True if configuration is valid
        @rtype: bool
        """
        try:
            index_name = self.settings.pinecone_index_name
            
            if not await self.check_existing_index():
                self.logger.error("Index does not exist", index_name=index_name)
                return False
            
            # Get index description
            index_description = self.pc.describe_index(index_name)
            
            # Validate dimensions
            if index_description.dimension != self.settings.vector_dimensions:
                self.logger.error(
                    "Index dimension mismatch",
                    expected=self.settings.vector_dimensions,
                    actual=index_description.dimension
                )
                return False
            
            # Validate metric
            if index_description.metric != "cosine":
                self.logger.error(
                    "Index metric mismatch",
                    expected="cosine",
                    actual=index_description.metric
                )
                return False
            
            self.logger.info(
                "Index configuration validated successfully",
                index_name=index_name,
                dimensions=index_description.dimension,
                metric=index_description.metric
            )
            
            return True
            
        except Exception as e:
            self.logger.error(
                "Failed to validate index configuration",
                error=str(e),
                error_type=type(e).__name__
            )
            return False
    
    async def test_connection(self) -> bool:
        """
        Test basic connection and operations with the index.
        
        @return: True if connection test passes
        @rtype: bool
        """
        try:
            index_name = self.settings.pinecone_index_name
            
            # Connect to index
            index = self.pc.Index(index_name)
            
            # Get index stats
            stats = index.describe_index_stats()
            
            self.logger.info(
                "Connection test successful",
                index_name=index_name,
                total_vectors=stats.total_vector_count,
                namespaces=len(stats.namespaces) if stats.namespaces else 0
            )
            
            return True
            
        except Exception as e:
            self.logger.error(
                "Connection test failed",
                error=str(e),
                error_type=type(e).__name__
            )
            return False


async def main():
    """
    Main function to initialize Pinecone based on command line arguments.
    """
    parser = argparse.ArgumentParser(
        description="Initialize Pinecone vector database for Phase 1",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
    # Initialize for development
    poetry run python scripts/init_pinecone.py --environment dev
    
    # Force recreate production index
    poetry run python scripts/init_pinecone.py --environment prod --force
    
    # Validate existing configuration
    poetry run python scripts/init_pinecone.py --validate-only
        """
    )
    
    parser.add_argument(
        "--environment",
        choices=["dev", "staging", "prod"],
        default="dev",
        help="Target environment (affects namespace)"
    )
    
    parser.add_argument(
        "--force",
        action="store_true",
        help="Force recreate index if it already exists"
    )
    
    parser.add_argument(
        "--validate-only",
        action="store_true",
        help="Only validate existing configuration, don't create"
    )
    
    args = parser.parse_args()
    
    # Load environment variables
    load_dotenv()
    
    # Override namespace with command line argument
    os.environ["PINECONE_NAMESPACE"] = args.environment
    
    try:
        # Initialize settings and logging
        settings = Settings()
        setup_logging(settings)
        
        logger.info(
            "Starting Pinecone initialization",
            environment=args.environment,
            index_name=settings.pinecone_index_name,
            force=args.force,
            validate_only=args.validate_only
        )
        
        # Initialize Pinecone client
        initializer = PineconeInitializer(settings)
        
        if args.validate_only:
            # Only validate existing configuration
            if await initializer.validate_index_config():
                if await initializer.test_connection():
                    logger.info("✅ Pinecone configuration is valid and working")
                    return 0
                else:
                    logger.error("❌ Pinecone connection test failed")
                    return 1
            else:
                logger.error("❌ Pinecone configuration validation failed")
                return 1
        else:
            # Create or validate index
            if await initializer.create_index(force=args.force):
                logger.info("Index created successfully")
            
            # Validate configuration
            if await initializer.validate_index_config():
                logger.info("Configuration validated")
            else:
                logger.error("Configuration validation failed")
                return 1
            
            # Test connection
            if await initializer.test_connection():
                logger.info("✅ Pinecone setup completed successfully")
                return 0
            else:
                logger.error("❌ Connection test failed")
                return 1
                
    except Exception as e:
        logger.error(
            "Pinecone initialization failed",
            error=str(e),
            error_type=type(e).__name__
        )
        return 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
