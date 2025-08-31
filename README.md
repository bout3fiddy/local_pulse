# De Onderbuik v2 - Event Intelligence System

An AI-powered system that extracts event information from posters and enables natural language queries about local events.

## 🎯 What it does

- **Analyzes event posters** - Extract event details from images using AI
- **Answers questions** - Natural language queries about events
- **Deduplicates** - Avoids reprocessing the same poster
- **Tracks costs** - Monitors API usage and expenses

## 🚀 Quick Start

### Prerequisites

- Python 3.11+
- Poetry
- Google Cloud Project with Firestore
- OpenRouter API key

### Setup

1. **Clone and install**

```bash
git clone <repo>
cd local_pulse
cd de_onderbuik_v2
poetry install
```

2. **Configure environment**

```bash
cp example.env .env
# Edit .env with your API keys:
# - OPENROUTER_API_KEY
# - GOOGLE_CLOUD_PROJECT
# - GOOGLE_APPLICATION_CREDENTIALS
```

3. **Start the system**

```bash
# From repository root
./de_onderbuik_cli.sh
```

## 💬 Usage Examples

In the interactive CLI:

```bash
# Analyze an event poster
analyze ../images/poster.jpg

# Search for events
events in utrecht
electronic music this weekend
LOOSE ENDS festival

# Get help
help
```

## 🏗️ Architecture

```
User → CLI → API → Processing Pipeline → Database
                    ↓
              AI Services (OpenRouter, Replicate)
```

**Key Components:**

- `api/` - FastAPI application
- `tools/` - Functional processing tools
- `sdk/` - CLI and client libraries
- `workflows/` - Processing pipelines
- `config/` - System configuration

## 📁 Project Structure

```
local_pulse/
├── de_onderbuik_v2/     # Main application
│   ├── api/             # REST API
│   ├── tools/           # Processing tools
│   ├── sdk/             # Client SDKs
│   └── docs/            # Documentation
├── images/              # Test images
└── de_onderbuik_cli.sh  # CLI launcher
```

## 🧪 Development

### Run tests

```bash
cd de_onderbuik_v2
poetry run pytest tests/ -v
```

### Start API server

```bash
cd de_onderbuik_v2
poetry run uvicorn api.main:app --reload
```

### Populate database

```bash
cd de_onderbuik_v2
poetry run python scripts/populate_enriched_events.py
```

## 📊 Current Status

✅ **Working:**

- Image analysis with deduplication
- Text-based event search
- Cost tracking

⚠️ **In Progress:**

- Conversation memory (cannot handle "where is this event?")
- Structured queries (need Firestore indexes)
- Automatic enrichment pipeline

## 📚 Documentation

- [Codebase Navigation Guide](de_onderbuik_v2/docs/CODEBASE_NAVIGATION_GUIDE.md) - Complete developer guide
- [Implementation Plan](de_onderbuik_v2/docs/IMPLEMENTATION_PLAN.md) - Current priorities
- [Testing Guide](de_onderbuik_v2/docs/testing/TESTING_GUIDE.md) - Test documentation

## 🔧 Troubleshooting

**No events found?**

```bash
cd de_onderbuik_v2
poetry run python scripts/populate_enriched_events.py
```

**API connection error?**

```bash
# Ensure API is running
cd de_onderbuik_v2
poetry run uvicorn api.main:app --port 8000
```

**Query needs index?**

- Follow the Firebase Console link in the error message

## 🤝 Contributing

1. Check [IMPLEMENTATION_PLAN.md](de_onderbuik_v2/docs/IMPLEMENTATION_PLAN.md) for priorities
2. Follow functional programming patterns
3. Write tests for new features
4. Update documentation

## 📝 License

[License details]

## 🔗 Links

- [API Documentation](http://localhost:8000/docs) (when running)
- [Firebase Console](https://console.firebase.google.com)
- [OpenRouter](https://openrouter.ai)
