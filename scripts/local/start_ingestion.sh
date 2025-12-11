#!/bin/bash
#
# Start local ingestion API server on port 8001.
#
# Usage:
#   ./scripts/local/start_ingestion.sh
#

set -e

echo "🚀 Starting local ingestion API server..."
echo ""

# Change to project root directory
cd "$(dirname "$0")/../.."

# Source .env file if it exists
if [ -f ".env" ]; then
    echo "📄 Loading .env file..."
    set -a  # Export all variables
    source .env
    set +a
fi

# Ensure LOCAL_MODE is set for local ingestion API
export LOCAL_MODE="true"
echo "🏠 LOCAL_MODE=true (authentication bypass enabled)"
echo ""

# Kill any process using port 8001
echo "🧹 Clearing port 8001..."
PORT=8001
PID=$(lsof -ti:$PORT 2>/dev/null || echo "")
if [ ! -z "$PID" ]; then
    echo "   Killing process $PID on port $PORT..."
    kill -9 $PID 2>/dev/null || true
    sleep 1
    echo "   ✅ Port cleared"
else
    echo "   ✅ Port 8001 is free"
fi
echo ""

# Check if DATABASE_URL_LOCAL is set
if [ -z "$DATABASE_URL_LOCAL" ]; then
    echo "⚠️  DATABASE_URL_LOCAL not set in .env"
    echo "   Using default: postgresql://swadhinnanda@localhost:5432/de_onderbuik_db"
    echo ""
    export DATABASE_URL_LOCAL="postgresql://swadhinnanda@localhost:5432/de_onderbuik_db"
fi

# Set DATABASE_URL to DATABASE_URL_LOCAL for ingestion API
unset DATABASE_URL
export DATABASE_URL="$DATABASE_URL_LOCAL"

# Also set GCS_BUCKET_NAME if not set
if [ -z "$GCS_BUCKET_NAME" ]; then
    export GCS_BUCKET_NAME="localpulse-posters"
fi

# Start ingestion API
echo "📊 Database: $DATABASE_URL"
echo "📦 GCS Bucket: $GCS_BUCKET_NAME"
echo ""
echo "🌐 Ingestion API will be available at: http://localhost:8001"
echo "📊 Health check: http://localhost:8001/api/v1/health"
echo ""
echo "Press Ctrl+C to stop the server"
echo ""

poetry run python -m uvicorn apps.ingestion.main:app --reload --host 0.0.0.0 --port 8001
