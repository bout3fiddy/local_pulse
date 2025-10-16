#!/bin/bash
#
# Run Cloud Pipeline End-to-End with automatic proxy management
#
# Usage:
#   ./scripts/run_cloud_pipeline.sh <poster_image_path>
#   ./scripts/run_cloud_pipeline.sh images/A70DFB79-3896-47AB-BF75-DD7C3EADAFEC_4_5005_c.jpeg
#
# If no image path is provided, picks a random poster from images/ folder
#

set -e  # Exit on error

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
PROJECT_ROOT="$( cd "$SCRIPT_DIR/.." && pwd )"

PROXY_PORT=5433
PROXY_INSTANCE="localpulse-469114:europe-west1:de-onderbuik-db"

echo -e "${BLUE}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
echo -e "${BLUE}  LOCAL PULSE - Cloud Pipeline Runner${NC}"
echo -e "${BLUE}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
echo ""

# Check if poster path provided
POSTER_PATH="${1:-}"
if [ -z "$POSTER_PATH" ]; then
    echo -e "${YELLOW}ℹ No poster path provided. Python script will pick random poster.${NC}"
    POSTER_ARGS=""
else
    POSTER_ARGS="$POSTER_PATH"
    echo -e "${GREEN}📸 Poster: $POSTER_PATH${NC}"
fi
echo ""

# Check if proxy is already running
if lsof -Pi :$PROXY_PORT -sTCP:LISTEN -t >/dev/null 2>&1 ; then
    echo -e "${GREEN}✅ Cloud SQL Proxy already running on port $PROXY_PORT${NC}"
    STARTED_PROXY=false
else
    echo -e "${BLUE}🔌 Starting Cloud SQL Proxy...${NC}"
    echo -e "   Instance: $PROXY_INSTANCE"
    echo -e "   Port: $PROXY_PORT"
    echo ""
    
    # Unset service account credentials to use ADC
    unset GOOGLE_APPLICATION_CREDENTIALS
    
    # Start proxy in background
    cloud-sql-proxy $PROXY_INSTANCE --port $PROXY_PORT > /tmp/cloud-sql-proxy.log 2>&1 &
    PROXY_PID=$!
    STARTED_PROXY=true
    
    # Wait for proxy to be ready (max 10 seconds)
    echo -e "${YELLOW}⏳ Waiting for proxy to start...${NC}"
    for i in {1..10}; do
        if lsof -Pi :$PROXY_PORT -sTCP:LISTEN -t >/dev/null 2>&1 ; then
            echo -e "${GREEN}✅ Proxy started successfully!${NC}"
            sleep 1  # Give it one more second to fully initialize
            break
        fi
        if [ $i -eq 10 ]; then
            echo -e "${RED}❌ Proxy failed to start within 10 seconds${NC}"
            echo -e "${YELLOW}Check logs: tail /tmp/cloud-sql-proxy.log${NC}"
            exit 1
        fi
        sleep 1
    done
fi

echo ""
echo -e "${BLUE}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
echo -e "${BLUE}  Running Python Pipeline${NC}"
echo -e "${BLUE}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
echo ""

# Run the Python pipeline
cd "$PROJECT_ROOT"
USE_CLOUD_SQL_PROXY=true python scripts/run_cloud_pipeline_end_to_end.py $POSTER_ARGS
PIPELINE_EXIT_CODE=$?

echo ""

# Cleanup if we started the proxy
if [ "$STARTED_PROXY" = true ]; then
    echo -e "${YELLOW}🛑 Stopping Cloud SQL Proxy (PID: $PROXY_PID)...${NC}"
    kill $PROXY_PID 2>/dev/null || true
    wait $PROXY_PID 2>/dev/null || true
    echo -e "${GREEN}✅ Proxy stopped${NC}"
fi

echo ""
if [ $PIPELINE_EXIT_CODE -eq 0 ]; then
    echo -e "${GREEN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
    echo -e "${GREEN}  ✅ Pipeline completed successfully!${NC}"
    echo -e "${GREEN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
else
    echo -e "${RED}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
    echo -e "${RED}  ❌ Pipeline failed with exit code $PIPELINE_EXIT_CODE${NC}"
    echo -e "${RED}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
fi

exit $PIPELINE_EXIT_CODE

