#!/bin/bash
#
# Start local frontend server with DATABASE_URL_LOCAL.
#
# Usage:
#   ./scripts/local/start_frontend.sh
#

set -e

echo "🚀 Starting local frontend server..."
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

# Ensure LOCAL_MODE is set for local frontend
export LOCAL_MODE="true"
echo "🏠 LOCAL_MODE=true (local poster storage enabled)"
echo ""

# Kill any process using port 8000
echo "🧹 Clearing port 8000..."
PORT=8000
PID=$(lsof -ti:$PORT 2>/dev/null || echo "")
if [ ! -z "$PID" ]; then
    echo "   Killing process $PID on port $PORT..."
    kill -9 $PID 2>/dev/null || true
    sleep 1
    echo "   ✅ Port cleared"
else
    echo "   ✅ Port 8000 is free"
fi
echo ""

# Check if DATABASE_URL_LOCAL is set
if [ -z "$DATABASE_URL_LOCAL" ]; then
    echo "⚠️  DATABASE_URL_LOCAL not set in .env"
    echo "   Using default: postgresql://swadhinnanda@localhost:5432/de_onderbuik_db"
    echo ""
    export DATABASE_URL_LOCAL="postgresql://swadhinnanda@localhost:5432/de_onderbuik_db"
fi

# Set DATABASE_URL to DATABASE_URL_LOCAL for frontend
# IMPORTANT: Unset DATABASE_URL first to prevent it from overriding DATABASE_URL_LOCAL
unset DATABASE_URL
export DATABASE_URL="$DATABASE_URL_LOCAL"

# Also set GCS_BUCKET_NAME if not set (for poster URLs)
if [ -z "$GCS_BUCKET_NAME" ]; then
    export GCS_BUCKET_NAME="localpulse-posters"
fi

# Start frontend
echo "📊 Database: $DATABASE_URL"
echo "📦 GCS Bucket: $GCS_BUCKET_NAME"
echo ""
echo "🌐 Frontend will be available at: http://localhost:8000"
echo ""

poetry run python -m uvicorn apps.frontend.main:app --reload --host 0.0.0.0 --port 8000

