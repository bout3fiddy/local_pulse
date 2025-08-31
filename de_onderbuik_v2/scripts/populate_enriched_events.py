#!/usr/bin/env python3
"""
Script to populate enriched_events collection from raw_events.

This script processes raw events and creates properly structured enriched events
that can be queried by the natural language query system.
"""

import asyncio
import os
from datetime import datetime, timedelta
from google.cloud import firestore
from dotenv import load_dotenv
import re

# Load environment variables
load_dotenv()


def parse_date_string(date_str: str, reference_date: datetime = None) -> tuple:
    """Parse various date formats into datetime objects.
    
    Returns:
        tuple: (start_date, end_date) for date ranges
    """
    if not date_str:
        return None, None
    
    if reference_date is None:
        reference_date = datetime.now()
    
    date_str = date_str.lower().strip()
    
    # Handle date ranges like "11-14 SEP"
    range_pattern = r'(\d{1,2})-(\d{1,2})\s+([a-zA-Z]+)'
    match = re.match(range_pattern, date_str)
    if match:
        start_day = int(match.group(1))
        end_day = int(match.group(2))
        month_str = match.group(3)
        
        # Map month abbreviations
        months = {
            'jan': 1, 'january': 1,
            'feb': 2, 'february': 2,
            'mar': 3, 'march': 3,
            'apr': 4, 'april': 4,
            'may': 5,
            'jun': 6, 'june': 6,
            'jul': 7, 'july': 7,
            'aug': 8, 'august': 8,
            'sep': 9, 'sept': 9, 'september': 9,
            'oct': 10, 'october': 10,
            'nov': 11, 'november': 11,
            'dec': 12, 'december': 12
        }
        
        month = months.get(month_str[:3])
        if month:
            year = reference_date.year
            # If the month has passed, assume next year
            if month < reference_date.month:
                year += 1
            
            start_date = datetime(year, month, start_day)
            end_date = datetime(year, month, end_day, 23, 59, 59)
            return start_date, end_date
    
    # Handle single dates like "Saturday 23 August"
    single_pattern = r'(?:\w+\s+)?(\d{1,2})\s+([a-zA-Z]+)'
    match = re.match(single_pattern, date_str)
    if match:
        day = int(match.group(1))
        month_str = match.group(2)
        
        months = {
            'jan': 1, 'january': 1,
            'feb': 2, 'february': 2,
            'mar': 3, 'march': 3,
            'apr': 4, 'april': 4,
            'may': 5,
            'jun': 6, 'june': 6,
            'jul': 7, 'july': 7,
            'aug': 8, 'august': 8,
            'sep': 9, 'sept': 9, 'september': 9,
            'oct': 10, 'october': 10,
            'nov': 11, 'november': 11,
            'dec': 12, 'december': 12
        }
        
        month = months.get(month_str[:3].lower())
        if month:
            year = reference_date.year
            # If the month has passed, assume next year
            if month < reference_date.month or (month == reference_date.month and day < reference_date.day):
                year += 1
            
            event_date = datetime(year, month, day)
            return event_date, event_date
    
    return None, None


def extract_price(price_str: str) -> float:
    """Extract numeric price from string."""
    if not price_str:
        return None
    
    price_str = str(price_str).lower()
    
    if 'free' in price_str or 'gratis' in price_str:
        return 0.0
    
    if 'no tickets' in price_str:
        return None
    
    # Extract numeric value
    match = re.search(r'(\d+(?:\.\d+)?)', price_str)
    if match:
        return float(match.group(1))
    
    return None


def extract_venue_info(venue_str: str, location_str: str) -> dict:
    """Extract venue name and city from venue and location strings."""
    result = {
        'venue_name': None,
        'venue_city': None,
        'venue_address': None
    }
    
    if venue_str:
        result['venue_name'] = venue_str.strip()
    
    if location_str:
        location = location_str.strip()
        
        # Check if it's a city name
        cities = ['amsterdam', 'utrecht', 'rotterdam', 'den haag', 'eindhoven', 'groningen']
        for city in cities:
            if city in location.lower():
                result['venue_city'] = city.title()
                break
        
        # If no city found, treat as address or city
        if not result['venue_city']:
            # If it looks like an address (contains numbers), store as address
            if re.search(r'\d', location):
                result['venue_address'] = location
            else:
                # Otherwise treat as city name
                result['venue_city'] = location.title()
    
    return result


async def process_raw_event(doc_id: str, raw_data: dict, db_client: firestore.AsyncClient):
    """Process a raw event and create an enriched event."""
    
    event_data = raw_data.get('event_data', {})
    extracted = event_data.get('extracted_data', {})
    
    # Parse dates
    date_str = extracted.get('date', '')
    start_date, end_date = parse_date_string(date_str)
    
    # Extract venue information
    venue_info = extract_venue_info(
        extracted.get('venue'), 
        extracted.get('location')
    )
    
    # Extract price
    price_amount = extract_price(extracted.get('price'))
    
    # Build enriched document
    enriched_doc = {
        # Basic event info
        'event_name': extracted.get('event_name', 'Unknown Event'),
        'event_date': start_date,
        'event_date_end': end_date,
        'event_date_raw': date_str,
        
        # Venue info
        'venue_name': venue_info['venue_name'],
        'venue_city': venue_info['venue_city'],
        'venue_address': venue_info['venue_address'],
        
        # Artists and genres
        'artists': extracted.get('artists', []),
        'genres': extracted.get('genres', []),
        
        # Price info
        'price_amount': price_amount,
        'price_currency': 'EUR' if price_amount is not None else None,
        'price_raw': extracted.get('price'),
        
        # Additional info
        'website': extracted.get('website'),
        'confidence': extracted.get('confidence', 0),
        
        # Search text for text queries
        'search_text': f"{extracted.get('event_name', '')} {' '.join(extracted.get('artists', []))} {venue_info.get('venue_name', '')} {venue_info.get('venue_city', '')}".lower(),
        
        # Metadata
        'raw_event_id': doc_id,
        'perceptual_hash': raw_data.get('perceptual_hash'),
        'created_at': firestore.SERVER_TIMESTAMP,
        'enriched_at': firestore.SERVER_TIMESTAMP,
        
        # Category (derived from context)
        'event_category': 'music' if extracted.get('artists') else 'general',
    }
    
    # Store in enriched_events collection
    await db_client.collection('enriched_events').document(doc_id).set(enriched_doc)
    
    return enriched_doc


async def populate_enriched_events():
    """Main function to populate enriched_events from raw_events."""
    
    # Initialize Firestore
    project_id = os.getenv('GCP_PROJECT_ID') or os.getenv('GOOGLE_CLOUD_PROJECT')
    print(f"Using project: {project_id}")
    
    db = firestore.AsyncClient(project=project_id)
    
    # Get all raw events
    raw_docs = await db.collection('raw_events').get()
    print(f"Found {len(raw_docs)} raw events to process")
    
    # Process each raw event
    for doc in raw_docs:
        doc_id = doc.id
        raw_data = doc.to_dict()
        
        print(f"\nProcessing event: {doc_id}")
        
        try:
            enriched = await process_raw_event(doc_id, raw_data, db)
            print(f"  ✓ Created enriched event: {enriched['event_name']}")
            print(f"    - Date: {enriched['event_date_raw']}")
            print(f"    - Venue: {enriched['venue_name']} in {enriched['venue_city']}")
            print(f"    - Artists: {', '.join(enriched['artists'][:3])}...")
            
        except Exception as e:
            print(f"  ✗ Error processing event: {e}")
    
    # Verify enriched events
    print("\n" + "="*50)
    print("Verifying enriched_events collection...")
    
    enriched_docs = await db.collection('enriched_events').get()
    print(f"Total enriched events: {len(enriched_docs)}")
    
    # Show sample queries that should now work
    print("\n" + "="*50)
    print("Sample queries that should now work:")
    
    for doc in enriched_docs:
        data = doc.to_dict()
        if data.get('venue_city'):
            print(f"  - 'events in {data['venue_city'].lower()}'")
        if data.get('event_date'):
            date_str = data['event_date_raw']
            print(f"  - 'events on {date_str}'")
        if data.get('artists'):
            print(f"  - 'events with {data['artists'][0]}'")
        break  # Just show examples from first event
    
    print("\n✅ Done! The enriched_events collection is now populated.")
    print("You can now use natural language queries to search for events.")


if __name__ == "__main__":
    asyncio.run(populate_enriched_events())
