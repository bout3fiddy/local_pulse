#!/bin/bash

# Simple De Onderbuik v3 Web Interface Launcher
# Launches server, opens browser, returns to terminal

set -e

# Colors
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
CYAN='\033[0;36m'
RED='\033[0;31m'
NC='\033[0m'

echo -e "${BLUE}🚀 De Onderbuik v3 - Starting Web Interface...${NC}"

# Kill any existing server
pkill -f "de_onderbuik_v3.app.main" 2>/dev/null || true
pkill -f "launcher.py" 2>/dev/null || true
sleep 1

# Start server in background
nohup poetry run uvicorn de_onderbuik_v3.app.main:app --host 127.0.0.1 --port 8000 > web_interface.log 2>&1 &
SERVER_PID=$!

# Wait for server to start
echo -e "${YELLOW}⏳ Starting server...${NC}"

# Wait for server with retries
MAX_TRIES=10
COUNTER=0
while [ $COUNTER -lt $MAX_TRIES ]; do
    if curl -s --max-time 2 http://127.0.0.1:8000/health > /dev/null 2>&1; then
        break
    fi
    COUNTER=$((COUNTER + 1))
    sleep 1
done

# Check if server is running
if [ $COUNTER -lt $MAX_TRIES ]; then
    echo -e "${GREEN}✅ Server running at http://127.0.0.1:8000 (PID: $SERVER_PID)${NC}"
    echo -e "${CYAN}💡 Server will auto-shutdown when you close the browser tab${NC}"
    
    # Auto-open browser
    if command -v open &> /dev/null; then
        echo -e "${GREEN}🌐 Opening browser...${NC}"
        open "http://127.0.0.1:8000" 2>/dev/null
    else
        echo -e "${YELLOW}Please open http://127.0.0.1:8000 in your browser${NC}"
    fi
    
    echo -e "${GREEN}✅ Ready! Terminal is now available for other commands.${NC}"
else
    echo -e "${RED}❌ Server failed to start. Check web_interface.log for details.${NC}"
    exit 1
fi
