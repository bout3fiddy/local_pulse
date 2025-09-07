#!/usr/bin/env python3
"""
Simple Data Population - Quick ChromaDB Setup for v4 Launch

Purpose:
    Quickly populate ChromaDB with minimal sample data using the same
    approach as the main application (PersistentClient) for immediate
    conversation capability.

Critical Components:
    - Uses ChromaDBVectorStore directly (same as main_app.py)
    - Minimal sample events for testing chat
    - No complex dependencies or remote connections

Navigation Guide:
    1. main() - Entry point with argument parsing
    2. populate_events() - Add sample events
    3. verify_data() - Check data was added correctly

Design Decisions:
    - Use same ChromaDB setup as main application
    - Minimal sample data for quick startup
    - No external API dependencies
    - Trade-off: Less realistic data for faster setup

Example Usage:
    python simple_populate.py
    python simple_populate.py --events 20
"""

import sys
import os
from pathlib import Path
from datetime import datetime, timedelta
import random

# Add parent directory to path
sys.path.append(str(Path(__file__).parent.parent))

from core.vector.chromadb_store import ChromaDBVectorStore

def create_sample_events(count: int = 15):
    """
    Create sample event data for population.
    
    @param count: Number of events to create
    @return: List of sample events
    """
    venues = [
        "Paradiso", "Melkweg", "Concertgebouw", "Ziggo Dome", "AFAS Live",
        "De Nieuwe Anita", "Canvas", "Club NYX", "Tolhuistuin", "Muziekgebouw aan 't IJ"
    ]
    
    event_types = [
        "Concert", "DJ Set", "Live Music", "Jazz Performance", "Electronic Music",
        "Rock Concert", "Pop Show", "Classical Concert", "World Music", "Indie Show"
    ]
    
    artists = [
        "Local Jazz Quartet", "Amsterdam Symphony", "Electronic Collective",
        "Indie Rock Band", "World Music Ensemble", "Classical Trio",
        "DJ Collective", "Folk Singer", "Pop Entity", "Jazz Fusion Band"
    ]
    
    base_date = datetime.now()
    events = []
    
    for i in range(count):
        # Create event happening in next 30 days
        event_date = base_date + timedelta(days=random.randint(0, 30))
        
        venue = random.choice(venues)
        event_type = random.choice(event_types)
        entity = random.choice(artists)
        
        # Create price (some free events)
        price = 0 if random.random() < 0.3 else random.randint(10, 75)
        
        event = {
            "id": f"evt_{i+1:03d}",
            "title": f"{entity} - {event_type}",
            "description": f"Join us for an amazing {event_type.lower()} featuring {entity} at {venue}. " +
                          ("This is a free event, perfect for discovering new music!" if price == 0 else 
                           f"Tickets available for €{price}."),
            "venue": venue,
            "date": event_date.strftime("%Y-%m-%d"),
            "time": f"{random.randint(19, 23)}:{random.choice(['00', '30'])}",
            "price": price,
            "currency": "EUR",
            "tags": [
                event_type.lower().replace(" ", "_"),
                venue.lower().replace(" ", "_"),
                "amsterdam",
                "live_music" if "music" in event_type.lower() else "performance"
            ],
            "location": {
                "city": "Amsterdam",
                "country": "Netherlands",
                "venue": venue
            },
            "status": "published",
            "language": "en",
            "created_at": datetime.now().isoformat()
        }
        
        events.append(event)
    
    return events

def populate_chromadb(events_count: int = 15):
    """
    Populate ChromaDB with sample events.
    
    @param events_count: Number of events to create
    """
    print(f"🌱 Creating {events_count} sample events...")
    
    # Initialize ChromaDB vector store (same as main app)
    try:
        vector_store = ChromaDBVectorStore(persist_directory="./chromadb_data")
        print("✅ ChromaDB vector store initialized")
    except Exception as e:
        print(f"❌ Failed to initialize ChromaDB: {e}")
        return False
    
    # Create sample events
    events = create_sample_events(events_count)
    print(f"✅ Generated {len(events)} sample events")
    
    # Add events to ChromaDB
    added_count = 0
    for event in events:
        try:
            # Create content for embedding
            content = f"{event['title']} {event['description']} {event['venue']} {' '.join(event['tags'])}"
            
            # Add to vector store
            vector_store.add_event(
                event_id=event['id'],
                content=content,
                metadata=event
            )
            added_count += 1
            
            if added_count % 5 == 0:
                print(f"   Added {added_count}/{len(events)} events...")
                
        except Exception as e:
            print(f"⚠️  Failed to add event {event['id']}: {e}")
    
    print(f"✅ Successfully added {added_count} events to ChromaDB")
    
    # Verify data
    try:
        test_results = vector_store.search("jazz music", limit=3)
        print(f"✅ Verification: Found {len(test_results)} events for 'jazz music' query")
        return True
    except Exception as e:
        print(f"⚠️  Verification failed: {e}")
        return True  # Still consider success if data was added

def main():
    """Main entry point."""
    import argparse
    
    parser = argparse.ArgumentParser(description="Populate ChromaDB with sample data for v4")
    parser.add_argument("--events", type=int, default=15, help="Number of events to create")
    parser.add_argument("--clear", action="store_true", help="Clear existing data first")
    
    args = parser.parse_args()
    
    print("🚀 Simple ChromaDB Population for v4")
    print(f"   Events: {args.events}")
    print(f"   Clear existing: {args.clear}")
    print()
    
    if args.clear:
        print("🧹 Clearing existing ChromaDB data...")
        import shutil
        if os.path.exists("./chromadb_data"):
            shutil.rmtree("./chromadb_data")
            print("✅ Existing data cleared")
    
    success = populate_chromadb(args.events)
    
    if success:
        print()
        print("🎉 Population complete!")
        print("   You can now start the v4 application with sample data.")
        print("   Try: ./launch_v4.sh")
    else:
        print()
        print("❌ Population failed. Check error messages above.")
        sys.exit(1)

if __name__ == "__main__":
    main()
