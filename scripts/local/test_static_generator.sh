#!/bin/bash
# Generate Static Site and Serve Locally

set -e

# Configuration
OUTPUT_DIR="/tmp/static_site"
PORT=8000
SERVER_PID_FILE="/tmp/static_site_server.pid"

# Cleanup function
cleanup() {
    echo ""
    echo "🛑 Shutting down server..."
    if [ -f "$SERVER_PID_FILE" ]; then
        SERVER_PID=$(cat "$SERVER_PID_FILE")
        if ps -p "$SERVER_PID" > /dev/null 2>&1; then
            kill "$SERVER_PID" 2>/dev/null || true
            wait "$SERVER_PID" 2>/dev/null || true
        fi
        rm -f "$SERVER_PID_FILE"
    fi
    echo "👋 Goodbye!"
    exit 0
}

# Trap Ctrl+C and cleanup
trap cleanup INT TERM

echo "🧪 Generating Static Site and Starting Local Server..."
echo ""

# Check if DATABASE_URL_LOCAL is set
if [ -z "$DATABASE_URL_LOCAL" ]; then
    echo "⚠️  DATABASE_URL_LOCAL not set. Checking for Cloud SQL Proxy..."
    
    # Check if Cloud SQL Proxy is running
    if ! lsof -i :5433 > /dev/null 2>&1; then
        echo "❌ Cloud SQL Proxy is not running on port 5433"
        echo ""
        echo "Please either:"
        echo "  1. Set DATABASE_URL_LOCAL environment variable, or"
        echo "  2. Start Cloud SQL Proxy:"
        echo "     cloud-sql-proxy localpulse-469114:europe-west1:de-onderbuik-db --port 5433"
        exit 1
    else
        echo "✅ Cloud SQL Proxy is running"
        export USE_CLOUD_SQL_PROXY=true
    fi
else
    echo "✅ Using DATABASE_URL_LOCAL"
    export USE_CLOUD_SQL_PROXY=false
fi

# Set environment variables for local testing
export SKIP_GCS_UPLOAD=true
export STATIC_SITE_BUCKET=localpulse-static  # Not used when SKIP_GCS_UPLOAD=true

echo ""
echo "🚀 Running static generator..."
echo ""

# Run the static generator
cd "$(dirname "$0")/../.."
poetry run python -m apps.frontend.static_generator

if [ ! -d "$OUTPUT_DIR" ]; then
    echo "❌ Error: Output directory $OUTPUT_DIR not found after generation"
    exit 1
fi

echo ""
echo "✅ Static site generation complete!"
echo ""

# Check if port is already in use
if lsof -i :$PORT > /dev/null 2>&1; then
    echo "⚠️  Port $PORT is already in use. Trying to kill existing process..."
    OLD_PID=$(lsof -ti :$PORT)
    if [ -n "$OLD_PID" ]; then
        kill "$OLD_PID" 2>/dev/null || true
        sleep 1
    fi
fi

# Start HTTP server in background
echo "🌐 Starting local HTTP server on port $PORT..."
cd "$OUTPUT_DIR"
python3 -m http.server $PORT > /dev/null 2>&1 &
SERVER_PID=$!
echo $SERVER_PID > "$SERVER_PID_FILE"

# Wait a moment for server to start
sleep 1

# Check if server is running
if ps -p "$SERVER_PID" > /dev/null 2>&1; then
    echo ""
    echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
    echo ""
    echo "✅ Server is running!"
    echo ""
    echo "📁 Generated files: $OUTPUT_DIR"
    echo "🌐 Local URL:        http://localhost:$PORT"
    echo ""
    echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
    echo ""
    echo "Press Ctrl+C to stop the server"
    echo ""
    
    # Keep script running and wait for server
    wait $SERVER_PID
else
    echo "❌ Failed to start server on port $PORT"
    exit 1
fi

