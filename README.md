# De Onderbuik v3 - Event Intelligence System

An AI-powered system that extracts event information from posters and enables natural language queries about local events through a retro sci-fi terminal web interface.

## 🎯 What it does

- **Analyzes event posters** - Extract event details from images using AI
- **Terminal interface** - Retro sci-fi web interface with Berkeley Mono typography
- **Real-time chat** - Direct terminal-style conversation with the AI system
- **Live logging** - Streaming logs with typewriter effects for authentic terminal feel
- **Auto-shutdown** - Server automatically stops when browser tab is closed

## 🚀 Quick Start

### Prerequisites

- Python 3.11+
- Poetry
- OpenRouter API key
- Pinecone API key (for vector database)
- Google Cloud Project with Firestore (optional)

### Setup

1. **Clone and install**

```bash
git clone <repo>
cd local_pulse
poetry install
```

2. **Configure environment**

```bash
# Edit .env with your API keys:
# - OPENROUTER_API_KEY
# - PINECONE_API_KEY
# - PINECONE_INDEX_NAME=contexts
# - PINECONE_NAMESPACE="" (empty for default)
```

3. **Start the web interface**

```bash
# From repository root
./de_onderbuik_webapp.sh
```

## 💬 Usage Examples

In the terminal web interface:

```bash
# Upload and register event poster
# Use the "REGISTER EVENT" button to upload images

# Chat directly in terminal
user@de-onderbuik:~$ events in utrecht
user@de-onderbuik:~$ electronic music this weekend
user@de-onderbuik:~$ what events are happening tonight?

# Monitor live logs
# Watch real-time system activity in the logs panel
```

## 🏗️ Architecture

```
User → Web Interface → FastAPI → Processing Pipeline → Vector DB
                         ↓
                   AI Services (OpenRouter)
                         ↓
                   Storage (Pinecone + Firestore)
```

**Key Components:**

- `de_onderbuik_v3/` - Main v3 application
- `api/` - FastAPI web server
- `interfaces/web/` - Terminal-style web interface
- `ai/` - AI processing and model management
- `core/` - Configuration and job management
- `workers/` - Background processing (disabled by default)

## 📁 Project Structure

```
local_pulse/
├── de_onderbuik_v3/           # Main v3 application
│   ├── api/                   # FastAPI routes
│   ├── interfaces/web/        # Terminal web interface
│   ├── ai/                    # AI processing & models
│   ├── core/                  # Configuration & jobs
│   └── workers/               # Background processing
├── api/                       # Main FastAPI app
├── images/                    # Test images
├── fonts/                     # Berkeley Mono fonts
└── de_onderbuik_webapp.sh     # Web interface launcher
```

## 🧪 Development

### Run tests

```bash
poetry run pytest tests/ -v
```

### Start web interface

```bash
./de_onderbuik_webapp.sh
```

### Manual server start

```bash
poetry run uvicorn api.main:app --host 127.0.0.1 --port 8000
```

## 📊 Current Status

✅ **Working:**

- Retro sci-fi terminal web interface with Berkeley Mono typography
- Image upload and event registration
- Real-time terminal chat with typewriter effects
- Live streaming logs with session history
- Auto-shutdown when browser tab closes
- HTMX-powered dynamic interactions

⚠️ **In Progress:**

- Event extraction pipeline integration
- Vector database search functionality
- Background enrichment workers (currently disabled)

## 📚 Documentation

- [Phase 7 Implementation Summary](docs/v3/build_summary/PHASE7_IMPLEMENTATION_SUMMARY.md) - Web interface details
- [Font Protection Guide](docs/FONT_PROTECTION_GUIDE.md) - Berkeley Mono setup
- [Product Requirements](docs/PRODUCT_REQUIREMENTS.md) - System specifications

## 🔧 Troubleshooting

**Server won't start?**

```bash
# Check the logs
tail -20 web_interface.log

# Kill existing processes
pkill -f "api.main"
```

**Upload not working?**

```bash
# Ensure HTMX routes are enabled
# Check web_interface.log for errors
```

**Font not loading?**

```bash
# Verify Berkeley Mono fonts are in fonts/ directory
ls fonts/250901L8NX359W8L/TX-02-4J26KV9W/
```

## 🤝 Contributing

1. Check [IMPLEMENTATION_PLAN.md](de_onderbuik_v2/docs/IMPLEMENTATION_PLAN.md) for priorities
2. Follow functional programming patterns
3. Write tests for new features
4. Update documentation

## 📝 License

[License details]

## 🔗 Links

- [Web Interface](http://127.0.0.1:8000) (when running)
- [API Documentation](http://127.0.0.1:8000/api/docs) (when running)
- [OpenRouter](https://openrouter.ai)
- [Pinecone](https://pinecone.io)
