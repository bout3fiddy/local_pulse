#!/bin/bash
set -e

cd "$(dirname "$0")/../.."

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[0;33m'
NC='\033[0m'

prefix_logs() {
    local prefix="$1"
    local color="$2"
    while IFS= read -r line; do
        echo -e "${color}[${prefix}]${NC} $line"
    done
}

clear_port() {
    local port=$1
    local pid=$(lsof -ti:$port 2>/dev/null || echo "")
    if [ ! -z "$pid" ]; then
        kill -9 $pid 2>/dev/null || true
        sleep 1
    fi
}

echo -e "${YELLOW}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
echo -e "${YELLOW}  LOCAL PULSE - Legacy Frontend (Jinja2 Templates)${NC}"
echo -e "${YELLOW}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
echo ""
echo -e "  ${GREEN}NOTE:${NC} Run start-spa.sh first to start Supabase and backend services."
echo ""

# Load .env for any needed environment variables
if [ -f ".env" ]; then
    set -a
    source .env
    set +a
fi

# Set local Supabase URLs (assumes start-spa.sh has started Supabase)
export SUPABASE_URL="${SUPABASE_URL:-http://127.0.0.1:54321}"
export SUPABASE_DATABASE_URL="${SUPABASE_DATABASE_URL:-postgresql://postgres:postgres@127.0.0.1:54322/postgres}"
export DATABASE_URL="$SUPABASE_DATABASE_URL"

clear_port 8000

cleanup() {
    echo ""
    echo -e "${YELLOW}🛑 Stopping legacy frontend...${NC}"
    exit
}
trap cleanup EXIT INT TERM

echo ""
echo "════════════════════════════════════════════════════════"
echo -e "  ${GREEN}Legacy Frontend Starting${NC}"
echo "════════════════════════════════════════════════════════"
echo -e "  🌐 Frontend:  ${YELLOW}http://localhost:8000${NC}"
echo ""
echo "  Press Ctrl+C to stop"
echo "════════════════════════════════════════════════════════"
echo ""

poetry run python -m uvicorn apps.frontend.main:app --reload --host 0.0.0.0 --port 8000 2>&1 | prefix_logs "FRONT" "$YELLOW"
