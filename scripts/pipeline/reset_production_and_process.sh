#!/bin/bash
#
# Reset Production Database & Process All GCS Posters
#
# This script:
# 1. Manages Cloud SQL Proxy connection
# 2. Drops and recreates production database schema
# 3. Scans GCS bucket for all poster images
# 4. Creates poster records with pending_vision status
# 5. Triggers vision and enrichment processing
# 6. Verifies results

set -e

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
CYAN='\033[0;36m'
NC='\033[0m'

SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
PROJECT_ROOT="$( cd "$SCRIPT_DIR/../.." && pwd )"

PROXY_PORT=5433
PROXY_INSTANCE="localpulse-469114:europe-west1:de-onderbuik-db"
GCS_BUCKET="localpulse-posters"

echo -e "${CYAN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
echo -e "${CYAN}  PRODUCTION DATABASE RESET & PROCESS ALL POSTERS${NC}"
echo -e "${CYAN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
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
    
    unset GOOGLE_APPLICATION_CREDENTIALS
    
    cloud-sql-proxy $PROXY_INSTANCE --port $PROXY_PORT > /tmp/cloud-sql-proxy-reset.log 2>&1 &
    PROXY_PID=$!
    STARTED_PROXY=true
    
    echo -e "${YELLOW}⏳ Waiting for proxy to start...${NC}"
    for i in {1..10}; do
        if lsof -Pi :$PROXY_PORT -sTCP:LISTEN -t >/dev/null 2>&1 ; then
            echo -e "${GREEN}✅ Proxy started successfully!${NC}"
            sleep 2
            break
        fi
        if [ $i -eq 10 ]; then
            echo -e "${RED}❌ Proxy failed to start${NC}"
            exit 1
        fi
        sleep 1
    done
fi

echo ""
echo -e "${BLUE}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
echo -e "${BLUE}  Running Reset & Population Script${NC}"
echo -e "${BLUE}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
echo ""

cd "$PROJECT_ROOT"
python scripts/pipeline/reset_production_database.py
RESET_EXIT_CODE=$?

echo ""

# Cleanup if we started the proxy
if [ "$STARTED_PROXY" = true ]; then
    echo -e "${YELLOW}🛑 Stopping Cloud SQL Proxy...${NC}"
    kill $PROXY_PID 2>/dev/null || true
    wait $PROXY_PID 2>/dev/null || true
    echo -e "${GREEN}✅ Proxy stopped${NC}"
fi

echo ""
if [ $RESET_EXIT_CODE -eq 0 ]; then
    echo -e "${GREEN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
    echo -e "${GREEN}  ✅ Production reset & population complete!${NC}"
    echo -e "${GREEN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
    echo ""
    echo -e "${CYAN}Next steps:${NC}"
    echo -e "  1. Trigger vision processing:"
    echo -e "     curl -X POST https://vision-worker-940133235587.europe-west1.run.app/process"
    echo ""
    echo -e "  2. Trigger enrichment:"
    echo -e "     curl -X POST https://enrichment-worker-940133235587.europe-west1.run.app/process"
    echo ""
    echo -e "  3. Check results:"
    echo -e "     python scripts/util/compile_enriched_json.py --latest --local"
else
    echo -e "${RED}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
    echo -e "${RED}  ❌ Reset failed with exit code $RESET_EXIT_CODE${NC}"
    echo -e "${RED}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
fi

exit $RESET_EXIT_CODE

