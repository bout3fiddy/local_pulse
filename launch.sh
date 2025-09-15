#!/bin/bash

# De Onderbuik v4 Complete Stack Launcher  
# Launches frontend + backend with ChromaDB, opens browser, returns to terminal

set -e

# Colors
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
CYAN='\033[0;36m'
RED='\033[0;31m'
NC='\033[0m'

echo -e "${BLUE}🚀 De Onderbuik v4 - Starting Complete Stack...${NC}"
echo -e "${CYAN}   Frontend: Chat Interface with Berkeley Mono${NC}"
echo -e "${CYAN}   Backend: ChromaDB + Event Search${NC}"
echo -e "${CYAN}   Database: Local ChromaDB (./chromadb_data)${NC}"

# Kill any existing server
pkill -f "de_onderbuik" 2>/dev/null || true
pkill -f "uvicorn" 2>/dev/null || true
pkill -f "launcher.py" 2>/dev/null || true
sleep 2

# Ensure sample data exists
if [ ! -f "./chromadb_data/chroma.sqlite3" ] || [ ! -s "./chromadb_data/chroma.sqlite3" ]; then
    echo -e "${PURPLE}🌱 Setting up sample data...${NC}"
    poetry run python de_onderbuik_v4/scripts/simple_populate.py --events 15 || {
        echo -e "${YELLOW}⚠️  Sample data setup failed, continuing anyway...${NC}"
    }
fi

# Start v4 server with worker pool in background
nohup poetry run uvicorn de_onderbuik_v4.api.app:app --host 127.0.0.1 --port 8000 > web_interface.log 2>&1 &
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
    echo ""
    echo -e "${GREEN}🎉 De Onderbuik v4 is ready!${NC}"
    echo -e "${GREEN}   Server PID: $SERVER_PID${NC}"
    echo -e "${GREEN}   Frontend: http://127.0.0.1:8000${NC}"
    echo -e "${GREEN}   API Info: http://127.0.0.1:8000/api/info${NC}"
    echo -e "${GREEN}   Health: http://127.0.0.1:8000/health${NC}"
    echo ""
    echo -e "${CYAN}💬 Features Available:${NC}"
    echo -e "${CYAN}   • Chat interface with Berkeley Mono styling${NC}"
    echo -e "${CYAN}   • Event discovery and search${NC}"
    echo -e "${CYAN}   • Local ChromaDB database${NC}"
    echo -e "${CYAN}   • Pattern-based responses${NC}"
    echo -e "${CYAN}   • No external API dependencies${NC}"
    echo ""
    echo -e "${CYAN}🛢️  Database: Local ChromaDB in ./chromadb_data${NC}"
    echo -e "${CYAN}📊 Logs: web_interface.log${NC}"
    echo ""
    
    # Auto-open browser
    if command -v open &> /dev/null; then
        echo -e "${GREEN}🌐 Opening browser...${NC}"
        sleep 1
        open "http://127.0.0.1:8000" 2>/dev/null
    else
        echo -e "${YELLOW}Please open http://127.0.0.1:8000 in your browser${NC}"
    fi
    
    echo ""
    echo -e "${GREEN}✅ Ready! Terminal is now available for other commands.${NC}"
    echo -e "${CYAN}💡 The server runs in the background. Use 'pkill -f \"de_onderbuik.*app\"' to stop.${NC}"
    echo ""
    
    # Show helpful commands
    echo -e "${PURPLE}📋 Useful commands:${NC}"
    echo -e "${PURPLE}   tail -f web_interface.log           # View live logs${NC}"
    echo -e "${PURPLE}   curl http://127.0.0.1:8000/health   # Check health${NC}"
    echo -e "${PURPLE}   curl http://127.0.0.1:8000/api/info # API endpoints${NC}"
    echo -e "${PURPLE}   pkill -f \"de_onderbuik.*app\"        # Stop server${NC}"
    echo ""
    
else
    echo -e "${RED}❌ Server failed to start. Check web_interface.log for details.${NC}"
    exit 1
fi
