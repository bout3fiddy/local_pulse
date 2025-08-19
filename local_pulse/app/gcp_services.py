"""
Google Cloud Platform services integration for Local Pulse.

This module provides functionality for interacting with Google Cloud Storage
and Firestore for storing poster images and event data.
"""

import logging
from typing import Dict, Any, Optional
from google.cloud import storage, firestore

logger = logging.getLogger(__name__)

# Global client instances (initialized lazily)
_storage_client: Optional[storage.Client] = None
_firestore_client: Optional[firestore.Client] = None


def get_storage_client() -> storage.Client:
    """Get or create the Google Cloud Storage client."""
    global _storage_client
    if _storage_client is None:
        _storage_client = storage.Client()
    return _storage_client


def get_firestore_client() -> firestore.Client:
    """Get or create the Firestore client."""
    global _firestore_client
    if _firestore_client is None:
        _firestore_client = firestore.Client()
    return _firestore_client


def upload_to_gcs(bucket_name: str, source_file_name: str, destination_blob_name: str) -> str:
    """
    Upload a file to Google Cloud Storage bucket and return its public URL.
    
    Args:
        bucket_name: Name of the GCS bucket
        source_file_name: Path to the local file to upload
        destination_blob_name: Name for the file in the bucket
        
    Returns:
        str: Public URL of the uploaded file
        
    Raises:
        Exception: If upload fails
    """
    try:
        logger.info(f"📤 Uploading {source_file_name} to GCS bucket {bucket_name}")
        
        storage_client = get_storage_client()
        bucket = storage_client.bucket(bucket_name)
        blob = bucket.blob(destination_blob_name)
        blob.upload_from_filename(source_file_name)
        
        # Make the blob publicly accessible
        blob.make_public()
        
        logger.info(f"✅ Successfully uploaded {destination_blob_name} to GCS")
        return blob.public_url
        
    except Exception as e:
        logger.error(f"❌ Failed to upload {source_file_name} to GCS: {e}")
        raise


def save_event_to_firestore(collection_name: str, data: Dict[str, Any], document_id: str) -> str:
    """
    Save event data to Firestore database.
    
    Args:
        collection_name: Name of the Firestore collection
        data: Event data dictionary to save
        document_id: Document ID to use for the event
        
    Returns:
        str: Document ID of the saved event
        
    Raises:
        Exception: If save operation fails
    """
    try:
        logger.info(f"💾 Saving event data to Firestore collection {collection_name}")
        
        db = get_firestore_client()
        doc_ref = db.collection(collection_name).document(document_id)
        doc_ref.set(data)
        
        logger.info(f"✅ Successfully saved event {document_id} to Firestore")
        return doc_ref.id
        
    except Exception as e:
        logger.error(f"❌ Failed to save event {document_id} to Firestore: {e}")
        raise


def get_event_from_firestore(collection_name: str, document_id: str) -> Dict[str, Any]:
    """
    Retrieve event data from Firestore database.
    
    Args:
        collection_name: Name of the Firestore collection
        document_id: Document ID of the event to retrieve
        
    Returns:
        dict: Event data dictionary
        
    Raises:
        Exception: If retrieval fails or document doesn't exist
    """
    try:
        logger.info(f"🔍 Retrieving event {document_id} from Firestore")
        
        db = get_firestore_client()
        doc_ref = db.collection(collection_name).document(document_id)
        doc = doc_ref.get()
        
        if doc.exists:
            logger.info(f"✅ Successfully retrieved event {document_id}")
            return doc.to_dict()
        else:
            raise ValueError(f"Event {document_id} not found")
            
    except Exception as e:
        logger.error(f"❌ Failed to retrieve event {document_id}: {e}")
        raise
