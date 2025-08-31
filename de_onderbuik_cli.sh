#!/bin/bash

# De Onderbuik v2 Interactive CLI Launcher
# This script starts the API server and launches the interactive CLI

set -e  # Exit on any error

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Project directories
PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DE_ONDERBUIK_DIR="$PROJECT_ROOT/de_onderbuik_v2"

echo -e "${BLUE}🚀 De Onderbuik v2 - Interactive CLI Launcher${NC}"
echo -e "${BLUE}=============================================${NC}"

# Check if we're in the right directory
if [ ! -d "$DE_ONDERBUIK_DIR" ]; then
    echo -e "${RED}❌ Error: de_onderbuik_v2 directory not found at $DE_ONDERBUIK_DIR${NC}"
    exit 1
fi

# Change to the de_onderbuik_v2 directory
cd "$DE_ONDERBUIK_DIR"

echo -e "${YELLOW}📁 Working directory: $DE_ONDERBUIK_DIR${NC}"

# Check if Poetry is available
if ! command -v poetry &> /dev/null; then
    echo -e "${RED}❌ Error: Poetry is not installed or not in PATH${NC}"
    echo -e "${YELLOW}💡 Install Poetry: https://python-poetry.org/docs/#installation${NC}"
    exit 1
fi

# Check if virtual environment is set up
if ! poetry env info &> /dev/null; then
    echo -e "${YELLOW}⚙️ Setting up Poetry virtual environment...${NC}"
    poetry install
fi

# Function to check if API server is running
check_api_server() {
    curl -s http://localhost:8000/api/health > /dev/null 2>&1
}

# Function to start API server
start_api_server() {
    echo -e "${YELLOW}🔧 Starting API server on port 8000...${NC}"
    
    # Kill any existing API server processes
    pkill -f "api.main" 2>/dev/null || true
    
    # Start the API server in background
    nohup poetry run uvicorn api.main:app --host 0.0.0.0 --port 8000 > api_server.log 2>&1 &
    API_PID=$!
    
    # Wait for server to start (max 30 seconds)
    echo -e "${YELLOW}⏳ Waiting for API server to start...${NC}"
    for i in {1..30}; do
        if check_api_server; then
            echo -e "${GREEN}✅ API server is running (PID: $API_PID)${NC}"
            return 0
        fi
        sleep 1
        echo -n "."
    done
    
    echo -e "\n${RED}❌ API server failed to start within 30 seconds${NC}"
    echo -e "${YELLOW}💡 Check api_server.log for details:${NC}"
    tail -10 api_server.log 2>/dev/null || echo "No log file found"
    exit 1
}

# Function to cleanup on exit
cleanup() {
    echo -e "\n${YELLOW}🧹 Cleaning up...${NC}"
    pkill -f "api.main" 2>/dev/null || true
    echo -e "${GREEN}👋 Goodbye!${NC}"
}

# Set trap to cleanup on script exit
trap cleanup EXIT INT TERM

# Check if API server is already running
if check_api_server; then
    echo -e "${GREEN}✅ API server is already running${NC}"
else
    start_api_server
fi

# Show server status
echo -e "${BLUE}📊 API Server Status:${NC}"
curl -s http://localhost:8000/api/health | python3 -m json.tool 2>/dev/null || echo "API server responding"

echo -e "\n${BLUE}🎯 Starting Interactive CLI...${NC}"
echo -e "${YELLOW}💡 Tips:${NC}"
echo -e "   • To analyze images: ${GREEN}analyze ../images/your-image.jpg${NC}"
echo -e "   • To query events: ${GREEN}electronic music this weekend${NC}"
echo -e "   • To exit safely: ${GREEN}quit${NC} or ${GREEN}exit${NC}"
echo -e "   • For help: ${GREEN}help${NC} or ${GREEN}?${NC}"

echo -e "\n${BLUE}Starting CLI in 3 seconds...${NC}"
sleep 3

# Launch the interactive CLI
poetry run python -m sdk.cli_client chat

# Note: cleanup() will be called automatically when the script exits
