# Demo Scripts for Local Pulse

This directory contains demonstration scripts that showcase the complete Local Pulse experience for both organizers and users.

## 🎭 Organizer Demo (`organizer_demo.py`)

### Overview

Complete demonstration of the organizer experience: upload poster → AI vision extraction → deduplication → enrichment → searchable event. Shows every step with beautiful, human-readable output.

### Key Features

- **🚀 Live Server**: Starts actual production server with background workers
- **👁️ Real Vision Data**: Shows actual AI extraction results from your poster
- **🔍 Real Deduplication**: Live duplicate detection against existing events in database
- **🌐 Real Enrichment**: Actual API calls to Google KG, Places, Tavily with real costs
- **💾 Real Storage**: Shows actual data stored in ChromaDB production database
- **📊 Human-Readable Output**: Beautiful, clear progress updates (no technical logs!)
- **⚡ Real Processing**: Actual workers process jobs with real API calls

### Usage

```bash
# Complete organizer demo with local image
poetry run python scripts/organizer_demo.py images/poster.jpg

# Demo with image from URL
poetry run python scripts/organizer_demo.py https://example.com/poster.jpg

# Use existing server (don't start new one)
poetry run python scripts/organizer_demo.py images/poster.jpg --no-server --port 8000
```

### Sample Output

```
🚀 Starting Live Server
✅ Server Ready: Server running on http://localhost:8000
ℹ️  Components: Workers: 3

📁 Image Loading
✅ File Loaded: Read 324,966 bytes from disk

📤 Poster Upload
✅ Upload Success: Job queued with ID: abc123...
ℹ️  Queue Position: Position 1 in queue

👁️ Raw Vision Extraction
ℹ️  AI Confidence: 85% confidence in extraction
ℹ️  Model Used: google/gemini-2.5-flash-image-preview
Raw Text Detected: "VILLAGE COFFEE PRESENTS JAZZ NIGHT..."

🔍 Deduplication Check
✅ Similar Events: Found 0 similar events
✅ Decision: Unique Event

🌐 Enrichment Process
✅ Google Knowledge Graph: 340ms, 5 data points, $0.001
✅ Tavily Web Search: 1200ms, 12 data points, $0.003
✅ Places API: 280ms, 8 data points, $0.002

💾 Final Stored Data
ℹ️  Event ID: evt_abc123
ℹ️  Metadata Fields: 24 fields stored
ℹ️  Document Length: 450 characters

🔍 Search Test
✅ Search Test: 'jazz night' → 3 results found
✅ Demo Complete!
```

---

## 🔍 User Demo (`user_demo.py`)

### Overview

Demonstrates the user experience: search for events → see enriched results → discover recommendations. Shows how enrichment makes events easily discoverable.

### Key Features

- **🔍 Smart Search**: Multiple search strategies and queries
- **📊 Rich Results**: Shows how enriched data improves search quality
- **🎯 Event Details**: Deep dive into specific events with all enriched information
- **🤝 Recommendations**: AI-powered similar event suggestions
- **💡 Search Intelligence**: Demonstrates how enrichment helps discovery
- **🎮 Interactive Mode**: Let users try their own searches

### Usage

```bash
# Full preset demo
poetry run python scripts/user_demo.py

# Search for specific events
poetry run python scripts/user_demo.py --query "jazz music"

# Interactive mode - try your own searches
poetry run python scripts/user_demo.py --interactive

# Connect to different server
poetry run python scripts/user_demo.py --port 8001
```

### Sample Output

```
🔍 User Demo - Event discovery and search experience

✅ Server Status: Connected to http://localhost:8000

🔍 Search Demo - Demonstrating different search queries

Searching: 'jazz music tonight'
🔍 Search Query: 'jazz music tonight'
✅ Results Found: 3 events match your search

🎯 Event Details - Complete information with enriched data

📅 Event Information
Event         Jazz Night at Village Coffee
Venue         Village Coffee
Date          August 16, 2025
Time          8:00 PM
Price         €15-25
Location      Amsterdam, Netherlands

🌟 Enhanced Information (from external sources)
Venue Rating     4.5/5 stars
Capacity         50 people
Phone            +31 20 123 4567
Accessibility    Wheelchair accessible

🤝 Recommendations - Events you might also like
1. Blues & Brunch
   📍 Café Central • 📅 August 23, 2025
   🎯 Similar genre (jazz/blues)
   Match: ████████░░ 85%

💡 Search Intelligence - How enrichment helps you find events
🔍 'wheelchair accessible events'
   💡 Uses: Enriched accessibility data
   ✨ Result: Finds events with detailed accessibility information
```

---

## 🔧 Technical Demo (`end_to_end_poster_processor.py`)

### Overview

Technical script for testing the production infrastructure without a live server. Uses TestClient to verify the complete pipeline works correctly.

### Usage

```bash
# Test with local image
poetry run python scripts/end_to_end_poster_processor.py images/poster.jpg

# Test with URL
poetry run python scripts/end_to_end_poster_processor.py https://example.com/poster.jpg
```

**Note**: This script demonstrates job queuing but times out because TestClient doesn't run background workers. Use the organizer demo for complete processing.

---

## 🚀 Quick Start

1. **For Organizers** (complete poster processing):

   ```bash
   poetry run python scripts/organizer_demo.py images/poster.jpg
   ```

2. **For Users** (event discovery):

   ```bash
   # Start organizer demo first to populate events
   poetry run python scripts/organizer_demo.py images/poster.jpg

   # Then run user demo
   poetry run python scripts/user_demo.py --interactive
   ```

3. **For Developers** (infrastructure testing):
   ```bash
   poetry run python scripts/end_to_end_poster_processor.py images/poster.jpg
   ```

## 📋 Requirements

- **Poetry**: All scripts use Poetry for dependency management
- **Environment**: Proper `.env` file with API keys (OpenRouter, Google KG, Tavily)
- **Images**: Sample poster images in the `images/` directory
- **Server**: Live server for organizer/user demos (auto-started by organizer demo)

## 🎯 Demo Flow

1. **Organizer uploads poster** → AI extracts event data → External APIs enrich data → Event stored and searchable
2. **User searches for events** → Enriched data provides better matches → Recommendations based on preferences
3. **Complete ecosystem** → Organizers get powerful tools, users get great discovery experience

These demos show the complete Local Pulse value proposition: making events easily discoverable through intelligent processing and enrichment.
