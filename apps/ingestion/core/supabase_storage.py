"""
Supabase Storage Backend for Poster Storage

Purpose:
    Provides storage backend using Supabase Storage buckets.
    Replaces GCS storage for unified Supabase infrastructure.
"""

import logging
import os
from typing import Optional

from supabase import Client, create_client

logger = logging.getLogger(__name__)


class SupabaseStorageBackend:
    """Supabase Storage backend for poster files."""

    def __init__(self, bucket_name: str = "posters"):
        """
        Initialize Supabase Storage backend.

        @param bucket_name: Name of the storage bucket
        """
        self.bucket_name = bucket_name
        self._client: Optional[Client] = None

        # Get Supabase credentials from environment
        self.supabase_url = os.getenv("SUPABASE_URL", "")
        self.supabase_key = os.getenv("SUPABASE_SECRET_KEY", "")

        if not self.supabase_url or not self.supabase_key:
            raise ValueError(
                "SUPABASE_URL and SUPABASE_SECRET_KEY environment variables are required"
            )

        logger.info(f"Supabase Storage initialized: bucket={bucket_name}")

    @property
    def client(self) -> Client:
        """Lazy-load Supabase client."""
        if self._client is None:
            self._client = create_client(self.supabase_url, self.supabase_key)
        return self._client

    def store_file(self, source_path: str, destination_key: str) -> str:
        """
        Upload file to Supabase Storage.

        @param source_path: Local file path to upload
        @param destination_key: Destination path in bucket (e.g., "accepted/filename.jpg")
        @return: Public URL of the uploaded file
        """
        try:
            with open(source_path, "rb") as f:
                file_data = f.read()

            # Determine content type
            content_type = "image/jpeg"
            if source_path.lower().endswith(".png"):
                content_type = "image/png"
            elif source_path.lower().endswith(".webp"):
                content_type = "image/webp"

            # Upload to Supabase Storage
            self.client.storage.from_(self.bucket_name).upload(
                destination_key,
                file_data,
                {"content-type": content_type},
            )

            # Return the public URL
            public_url = self.get_public_url(destination_key)
            logger.info(f"Uploaded to Supabase Storage: {destination_key}")

            return public_url

        except Exception as e:
            # Check if file already exists (duplicate upload)
            if "Duplicate" in str(e) or "already exists" in str(e).lower():
                logger.warning(f"File already exists in storage: {destination_key}")
                return self.get_public_url(destination_key)
            logger.error(f"Failed to upload to Supabase Storage: {e}")
            raise

    def get_public_url(self, file_path: str) -> str:
        """
        Get public URL for a file in storage.

        @param file_path: Path to file in bucket
        @return: Public URL
        """
        return self.client.storage.from_(self.bucket_name).get_public_url(file_path)

    def delete_file(self, file_path: str) -> bool:
        """
        Delete a file from storage.

        @param file_path: Path to file in bucket
        @return: True if deleted successfully
        """
        try:
            self.client.storage.from_(self.bucket_name).remove([file_path])
            logger.info(f"Deleted from Supabase Storage: {file_path}")
            return True
        except Exception as e:
            logger.error(f"Failed to delete from Supabase Storage: {e}")
            return False

    def file_exists(self, file_path: str) -> bool:
        """
        Check if a file exists in storage.

        @param file_path: Path to file in bucket
        @return: True if file exists
        """
        try:
            # List files in the directory
            directory = "/".join(file_path.split("/")[:-1]) or ""
            filename = file_path.split("/")[-1]

            files = self.client.storage.from_(self.bucket_name).list(directory)
            return any(f["name"] == filename for f in files)
        except Exception:
            return False
