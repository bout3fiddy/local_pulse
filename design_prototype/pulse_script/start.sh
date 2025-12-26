#!/bin/bash
# Start local HTTP server for Pulse Script renderer prototype

# Get the renderer directory (renderer subdirectory of this script's location)
RENDERER_DIR="$(cd "$(dirname "$0")/renderer" && pwd)"

echo "🚀 Starting Pulse Script renderer..."
echo "📁 Serving from: $RENDERER_DIR"
echo "🌐 Server: http://localhost:8000/"
echo ""
echo "Press Ctrl+C to stop the server"
echo ""

# Change to renderer directory and start server
cd "$RENDERER_DIR"

# Python's http.server automatically serves index.html if it exists
# Try Python 3 first, fall back to Python
if command -v python3 &> /dev/null; then
    python3 -m http.server 8000
elif command -v python &> /dev/null; then
    python -m http.server 8000
else
    echo "❌ Error: Python not found. Please install Python to run the server."
    exit 1
fi
