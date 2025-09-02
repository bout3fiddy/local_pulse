#!/usr/bin/env python3
"""
Firestore Database Management Script

This script provides utilities to inspect and manage Firestore collections
for the de_onderbuik application, including cache cleanup operations.
"""
import sys
import os
import argparse
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.append(str(project_root))
sys.path.append(str(project_root / 'de_onderbuik'))

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

from google.cloud import firestore


def check_firestore_collections():
    """Inspect current state of all Firestore collections."""
    print("🔍 Checking Firestore collections...")
    
    # Initialize Firestore client
    try:
        db = firestore.Client()
        print(f"✅ Connected to Firestore project: {db.project}")
    except Exception as e:
        print(f"❌ Failed to connect to Firestore: {e}")
        return
    
    # List all collections
    collections = [
        'raw_events',
        'enriched_events', 
        'cached_poster_detections',
        'cached_multimodal_analysis',
        'cached_queries',
        'orchestrator_cache',
        'tavily_search_cache',
        'cached_artists',
        'cached_venues',
        'processing_queue',
        'processed_images',
        'image_hashes'
    ]
    
    for collection_name in collections:
        try:
            collection = db.collection(collection_name)
            docs = list(collection.limit(5).stream())
            
            if docs:
                print(f"📊 {collection_name}: {len(docs)} documents (showing first 5)")
                for doc in docs:
                    doc_data = doc.to_dict()
                    print(f"  - Document ID: {doc.id}")
                    if isinstance(doc_data, dict):
                        print(f"    Keys: {list(doc_data.keys())}")
                        # Show timestamp if available
                        for timestamp_field in ['timestamp', 'created_at', 'enrichment_timestamp']:
                            if timestamp_field in doc_data:
                                print(f"    {timestamp_field}: {doc_data[timestamp_field]}")
                                break
                    print()
            else:
                print(f"❌ {collection_name}: No documents found")
        
        except Exception as e:
            print(f"❌ Error checking {collection_name}: {e}")
    
    print("🏁 Firestore check complete!")


def clear_cache_collections():
    """Clear cache collections to remove stale cached data."""
    print("🧹 Clearing cache collections...")
    
    # Initialize Firestore client
    try:
        db = firestore.Client()
        print(f"✅ Connected to Firestore project: {db.project}")
    except Exception as e:
        print(f"❌ Failed to connect to Firestore: {e}")
        return
    
    # Cache collections to clear
    cache_collections = [
        'cached_poster_detections',
        'cached_multimodal_analysis', 
        'cached_queries',
        'orchestrator_cache',
        'tavily_search_cache',
        'image_hashes'
    ]
    
    total_deleted = 0
    for collection_name in cache_collections:
        try:
            collection = db.collection(collection_name)
            docs = list(collection.stream())
            
            if docs:
                print(f"🗑️  Clearing {collection_name}: {len(docs)} documents")
                batch = db.batch()
                batch_count = 0
                
                for doc in docs:
                    batch.delete(doc.reference)
                    batch_count += 1
                    
                    # Commit in batches of 100
                    if batch_count >= 100:
                        batch.commit()
                        batch = db.batch()
                        batch_count = 0
                
                # Commit remaining
                if batch_count > 0:
                    batch.commit()
                
                total_deleted += len(docs)
                print(f"✅ Cleared {len(docs)} documents from {collection_name}")
            else:
                print(f"ℹ️  {collection_name}: No documents to clear")
        
        except Exception as e:
            print(f"❌ Error clearing {collection_name}: {e}")
    
    print(f"🏁 Cache clearing complete! Deleted {total_deleted} total documents")


def clear_all_data():
    """Clear all data including events (use with caution)."""
    print("⚠️  WARNING: This will clear ALL data including events!")
    confirm = input("Type 'YES' to confirm complete data deletion: ")
    
    if confirm != 'YES':
        print("❌ Operation cancelled")
        return
    
    print("🧹 Clearing all Firestore data...")
    
    # Initialize Firestore client
    try:
        db = firestore.Client()
        print(f"✅ Connected to Firestore project: {db.project}")
    except Exception as e:
        print(f"❌ Failed to connect to Firestore: {e}")
        return
    
    # All collections to clear
    all_collections = [
        'raw_events',
        'enriched_events',
        'cached_poster_detections',
        'cached_multimodal_analysis', 
        'cached_queries',
        'orchestrator_cache',
        'tavily_search_cache',
        'cached_artists',
        'cached_venues',
        'processing_queue',
        'processed_images',
        'image_hashes'
    ]
    
    total_deleted = 0
    for collection_name in all_collections:
        try:
            collection = db.collection(collection_name)
            docs = list(collection.stream())
            
            if docs:
                print(f"🗑️  Clearing {collection_name}: {len(docs)} documents")
                batch = db.batch()
                batch_count = 0
                
                for doc in docs:
                    batch.delete(doc.reference)
                    batch_count += 1
                    
                    # Commit in batches of 100
                    if batch_count >= 100:
                        batch.commit()
                        batch = db.batch()
                        batch_count = 0
                
                # Commit remaining
                if batch_count > 0:
                    batch.commit()
                
                total_deleted += len(docs)
                print(f"✅ Cleared {len(docs)} documents from {collection_name}")
            else:
                print(f"ℹ️  {collection_name}: No documents to clear")
        
        except Exception as e:
            print(f"❌ Error clearing {collection_name}: {e}")
    
    print(f"🏁 Complete data clearing finished! Deleted {total_deleted} total documents")


def main():
    parser = argparse.ArgumentParser(
        description="Firestore Database Management for de_onderbuik",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python firestore_manager.py                    # Check collections
  python firestore_manager.py --clear-cache     # Clear cache only
  python firestore_manager.py --clear-all       # Clear all data (with confirmation)
        """
    )
    
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--clear-cache', action='store_true', 
                       help='Clear cache collections only')
    group.add_argument('--clear-all', action='store_true',
                       help='Clear all data including events (requires confirmation)')
    
    args = parser.parse_args()
    
    if args.clear_cache:
        clear_cache_collections()
    elif args.clear_all:
        clear_all_data()
    else:
        check_firestore_collections()


if __name__ == "__main__":
    main()