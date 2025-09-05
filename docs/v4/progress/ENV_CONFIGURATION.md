# Environment Configuration Guide

## Required API Keys

The v4 system requires the following API keys to be configured in your `.env` file:

### 1. **OpenRouter API Key** (Required)

Used for all LLM operations except embeddings:

- Event extraction (Gemini 2.5 Flash Lite)
- Translation (Gemini 2.5 Flash Lite)
- Vision/poster analysis (Gemini 2.0 Flash Exp)
- Narrative generation

```bash
OPENROUTER_API_KEY="sk-or-v1-your-key-here"
```

Get your key at: https://openrouter.ai/keys

### 2. **OpenAI API Key** (Optional - for higher quality embeddings)

**Note: ChromaDB has FREE built-in embeddings!** You only need this for premium quality.

Used **ONLY** for embeddings if you want higher quality than ChromaDB's default:

- Model: text-embedding-3-small
- Purpose: Vector generation for semantic search (optional upgrade)
- ChromaDB default: all-MiniLM-L6-v2 (FREE, no API key needed)

```bash
OPENAI_API_KEY="sk-your-openai-key-here"  # Optional - only for premium embeddings
```

Get your key at: https://platform.openai.com/api-keys (only if needed)

### 3. **ChromaDB Configuration** (Required)

For unified vector and metadata storage:

```bash
# ChromaDB local persistence (default, no API key needed)
CHROMADB_PERSIST_DIRECTORY="./chromadb_data"

# Optional: For ChromaDB Cloud
# CHROMADB_HOST="your-chromadb-host"
# CHROMADB_PORT=8000
```

ChromaDB runs locally by default. For cloud: https://docs.trychroma.com/

### 4. **GCP Project** (Required)

For Firestore and other Google services:

```bash
GCP_PROJECT="your-gcp-project-id"
```

### 5. **Tavily API Key** (Optional but Recommended)

For web research and enrichment:

```bash
TAVILY_API_KEY="tvly-your-key-here"
```

Get your key at: https://tavily.com/

### 6. **Redis URL** (Optional)

For caching and session management:

```bash
REDIS_URL="redis://localhost:6379"  # Default value
```

## API Usage Breakdown

| Service             | Provider                     | Model                                      | Purpose            | Cost                         |
| ------------------- | ---------------------------- | ------------------------------------------ | ------------------ | ---------------------------- |
| **LLM Extraction**  | OpenRouter                   | google/gemini-2.5-flash-lite               | Extract event data | ~$0.001/call                 |
| **Vision Analysis** | OpenRouter                   | google/gemini-2.0-flash-exp                | Analyze posters    | ~$1.24/1000 images           |
| **Translation**     | OpenRouter                   | google/gemini-2.5-flash-lite               | Translate content  | ~$0.001/call                 |
| **Embeddings**      | ChromaDB (default) or OpenAI | all-MiniLM-L6-v2 or text-embedding-3-small | Generate vectors   | **FREE** or ~$0.02/1M tokens |

## Important Notes

1. **API Separation**: OpenRouter handles all LLM tasks, ChromaDB handles embeddings by default (FREE!)
2. **OpenAI is Optional**: ChromaDB's built-in embeddings work great for most use cases. Only add OpenAI for premium quality
3. **Cost Monitoring**: Set appropriate limits in the configuration:
   ```bash
   MAX_COST_PER_HOUR="10.0"
   COST_ALERT_THRESHOLD="5.0"
   ```

## Sample .env File

```bash
# LLM & AI Services
OPENROUTER_API_KEY="sk-or-v1-..."
OPENAI_API_KEY="sk-..."  # Required for embeddings!

# Database Services
CHROMADB_PERSIST_DIRECTORY="./chromadb_data"
GCP_PROJECT="your-project"

# Optional Services
TAVILY_API_KEY="tvly-..."
REDIS_URL="redis://localhost:6379"

# Environment
ENVIRONMENT="development"
DEBUG="false"
```

## Troubleshooting

### "OpenAI API key not found" Error (Only if using OpenAI embeddings)

This error only occurs if you explicitly configured OpenAI embeddings. ChromaDB's default embeddings don't need any API key!
If you want to use OpenAI embeddings, set `OPENAI_API_KEY` in your `.env` file.

### "Invalid API key" Error for Embeddings

If using OpenAI embeddings (optional), ensure you have a valid OpenAI API key.
For free embeddings, just use ChromaDB's default - no API key needed!

### High Costs

- Monitor usage through OpenRouter dashboard
- Monitor OpenAI usage separately for embeddings
- Adjust `MAX_COST_PER_HOUR` to set limits
