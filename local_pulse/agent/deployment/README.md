# Local Pulse Agent Deployment

This directory contains deployment configurations for the Local Pulse MCP + LangGraph agent architecture.

## Files

- `Dockerfile.mcp` - Docker container for MCP server with our agents
- `railway.json` - Railway deployment configuration
- `.env.agent.example` - Environment variables template for agent deployment

## Deployment Options

### 1. Railway Deployment (Recommended)

The agent can be deployed alongside the main Local Pulse application or as a separate service.

#### As a Separate Service:

1. Create a new Railway service
2. Connect your GitHub repository
3. Set the root directory to `/`
4. Set custom build command:
   ```bash
   docker build -f local_pulse/agent/deployment/Dockerfile.mcp -t mcp-agent .
   ```
5. Configure environment variables (see below)
6. Deploy

#### Environment Variables Required:

```bash
# Core Configuration
GCP_PROJECT_ID=your-project-id
FIRESTORE_COLLECTION=events

# LLM Configuration
OPENROUTER_API_KEY=your-openrouter-key
OPENROUTER_BASE_URL=https://openrouter.ai/api/v1
AGENT_MODEL=gpt-3.5-turbo  # or gpt-4 for better quality

# Optional: Tavily for web search
TAVILY_API_KEY=your-tavily-key

# Optional: LangSmith for observability
LANGSMITH_ENABLED=false
LANGCHAIN_API_KEY=your-langsmith-key
LANGCHAIN_TRACING_V2=true
LANGCHAIN_PROJECT=local-pulse-agent

# MCP Server Configuration
ENVIRONMENT=production
PORT=8080
```

### 2. Docker Deployment

Build and run the container locally:

```bash
# Build the container
docker build -f local_pulse/agent/deployment/Dockerfile.mcp -t local-pulse-agent .

# Run with environment file
docker run -p 8080:8080 --env-file .env.agent local-pulse-agent
```

### 3. Cloud Run Deployment

Deploy to Google Cloud Run:

```bash
# Build and push to Container Registry
gcloud builds submit --tag gcr.io/YOUR_PROJECT/local-pulse-agent \
  --file local_pulse/agent/deployment/Dockerfile.mcp

# Deploy to Cloud Run
gcloud run deploy local-pulse-agent \
  --image gcr.io/YOUR_PROJECT/local-pulse-agent \
  --platform managed \
  --region us-central1 \
  --allow-unauthenticated \
  --set-env-vars="GCP_PROJECT_ID=YOUR_PROJECT,..."
```

## API Endpoints

Once deployed, the MCP server provides these endpoints:

- `POST /discover` - Event discovery agent
- `POST /research` - Research agent
- `GET /health` - Health check
- `GET /docs` - API documentation (Swagger UI)
- `GET /metrics` - Prometheus metrics

## Testing the Deployment

Test the discovery endpoint:

```bash
curl -X POST https://your-agent-url/discover \
  -H "Content-Type: application/json" \
  -d '{
    "query": "Find jazz concerts this weekend"
  }'
```

Test the research endpoint:

```bash
curl -X POST https://your-agent-url/research \
  -H "Content-Type: application/json" \
  -d '{
    "query": "Tell me about techno events at Melkweg",
    "include_enrichment": true,
    "search_web": true
  }'
```

## Monitoring

### With LangSmith (Recommended)

1. Sign up at [langsmith.com](https://langsmith.com)
2. Create a project for Local Pulse
3. Set the environment variables:
   - `LANGSMITH_ENABLED=true`
   - `LANGCHAIN_API_KEY=your-key`
4. View traces at `https://smith.langchain.com/`

### Without LangSmith

- Check application logs in Railway/Cloud Run console
- Monitor the `/metrics` endpoint for Prometheus metrics
- Use the `/health` endpoint for uptime monitoring

## Security Considerations

1. **API Keys**: Never commit API keys. Use environment variables.
2. **Authentication**: Consider enabling OAuth2 in production (configure in `mcp.yaml`)
3. **Rate Limiting**: Configured by default, adjust in `mcp.yaml` as needed
4. **CORS**: Configure allowed origins in `mcp.yaml`

## Troubleshooting

### Common Issues

1. **"Tool not found" errors**

   - Ensure all dependencies are installed
   - Check that tools are properly imported in `__init__.py`

2. **LLM timeouts**

   - Increase `request_timeout` in `mcp.yaml`
   - Consider using a faster model for testing

3. **Memory issues**

   - Increase container memory allocation
   - Reduce worker count in `mcp.yaml`

4. **Database connection errors**
   - Verify GCP_PROJECT_ID is correct
   - Ensure service account has Firestore access

## Development vs Production

### Development Settings

- Debug mode enabled
- Verbose logging
- No rate limiting
- Single worker

### Production Settings

- Debug mode disabled
- JSON logging
- Rate limiting enabled
- Multiple workers
- Health checks enabled

## Scaling

The MCP server automatically handles:

- Connection pooling
- Request queuing
- Graceful shutdowns
- Health checks

For high traffic:

1. Increase replica count in Railway
2. Upgrade to larger memory/CPU allocation
3. Consider caching frequently accessed data
4. Use CDN for static assets

## Cost Optimization

1. **Use cheaper models for simple queries**: Configure fallback to gpt-3.5-turbo
2. **Cache tool results**: Redis caching can be enabled in `mcp.yaml`
3. **Batch similar requests**: The MCP server can batch process
4. **Monitor usage**: Use LangSmith to identify expensive operations
