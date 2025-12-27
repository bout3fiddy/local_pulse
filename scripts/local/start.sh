#!/bin/bash
set -e

cd "$(dirname "$0")/../.."

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[0;33m'
CYAN='\033[0;36m'
NC='\033[0m'

MODE="local"
if [[ "$1" == "--cloud" ]]; then
    MODE="cloud"
fi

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

check_supabase_cli() {
    if ! command -v supabase &> /dev/null; then
        echo -e "${RED}❌ Supabase CLI not found. Install it:${NC}"
        echo "   brew install supabase/tap/supabase"
        exit 1
    fi
}

check_docker() {
    if ! docker info &> /dev/null; then
        echo -e "${RED}❌ Docker is not running. Please start Docker Desktop.${NC}"
        exit 1
    fi
}

start_local_supabase() {
    echo -e "${CYAN}🔌 Starting Supabase local services...${NC}"
    
    if supabase status 2>/dev/null | grep -q "API URL"; then
        echo -e "${GREEN}✅ Supabase already running${NC}"
    else
        echo -e "${YELLOW}⏳ Starting Supabase (first time may take a few minutes)...${NC}"
        supabase start
    fi
    
    echo ""
    echo -e "${GREEN}📊 Supabase Services:${NC}"
    supabase status
    echo ""
}

get_local_supabase_env() {
    export SUPABASE_URL="http://localhost:54321"
    export SUPABASE_DATABASE_URL="postgresql://postgres:postgres@localhost:54322/postgres"
    
    local anon_key=$(supabase status -o json 2>/dev/null | grep -o '"anon_key":"[^"]*"' | cut -d'"' -f4)
    local service_key=$(supabase status -o json 2>/dev/null | grep -o '"service_role_key":"[^"]*"' | cut -d'"' -f4)
    
    if [ -z "$anon_key" ]; then
        echo -e "${YELLOW}⚠️  Could not extract Supabase keys. Using defaults.${NC}"
        anon_key="eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZS1kZW1vIiwicm9sZSI6ImFub24iLCJleHAiOjE5ODM4MTI5OTZ9.CRXP1A7WOeoJeXxjNni43kdQwgnWNReilDMblYTn_I0"
        service_key="eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZS1kZW1vIiwicm9sZSI6InNlcnZpY2Vfcm9sZSIsImV4cCI6MTk4MzgxMjk5Nn0.EGIM96RAZx35lJzdJsyH-qQwv8Hdp7fsn3W0YpN81IU"
    fi
    
    export SUPABASE_PUBLISHABLE_KEY="$anon_key"
    export SUPABASE_SECRET_KEY="$service_key"
    export SUPABASE_STORAGE_BUCKET="posters"
    export DATABASE_URL="$SUPABASE_DATABASE_URL"
}

validate_cloud_env() {
    if [ -z "$SUPABASE_DATABASE_URL" ]; then
        echo -e "${RED}❌ SUPABASE_DATABASE_URL not set in .env${NC}"
        exit 1
    fi
    if [ -z "$SUPABASE_STORAGE_BUCKET" ]; then
        echo -e "${RED}❌ SUPABASE_STORAGE_BUCKET not set in .env${NC}"
        echo "   Add: SUPABASE_STORAGE_BUCKET=posters"
        exit 1
    fi
    if [ -z "$SUPABASE_URL" ] || [ -z "$SUPABASE_SECRET_KEY" ]; then
        echo -e "${RED}❌ SUPABASE_URL or SUPABASE_SECRET_KEY not set in .env${NC}"
        exit 1
    fi
    export DATABASE_URL="$SUPABASE_DATABASE_URL"
}

if [ -f ".env" ]; then
    set -a
    source .env
    set +a
fi

unset USE_CLOUD_SQL_PROXY
unset LOCAL_MODE
unset POSTER_STORAGE_DIR

if [ "$MODE" == "local" ]; then
    echo -e "${CYAN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
    echo -e "${CYAN}  LOCAL PULSE - Local Development (Local Supabase)${NC}"
    echo -e "${CYAN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
    echo ""
    
    check_supabase_cli
    check_docker
    start_local_supabase
    get_local_supabase_env
    
    echo "════════════════════════════════════════════════════════"
    echo "  Configuration (Local)"
    echo "════════════════════════════════════════════════════════"
    echo -e "  Database:  ${GREEN}localhost:54322${NC}"
    echo -e "  Storage:   ${GREEN}localhost:54321/storage/v1${NC}"
    echo -e "  Auth:      ${GREEN}localhost:54321/auth/v1${NC}"
    echo "════════════════════════════════════════════════════════"
else
    echo -e "${CYAN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
    echo -e "${CYAN}  LOCAL PULSE - Local Development (Cloud Supabase)${NC}"
    echo -e "${CYAN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
    echo ""
    
    validate_cloud_env
    
    echo "════════════════════════════════════════════════════════"
    echo "  Configuration (Cloud)"
    echo "════════════════════════════════════════════════════════"
    echo "  Database: Supabase (${SUPABASE_URL})"
    echo "  Storage:  Supabase (bucket: ${SUPABASE_STORAGE_BUCKET})"
    echo "════════════════════════════════════════════════════════"
fi
echo ""

export MODEL_SERVICE_URL="http://localhost:8082"
export INGESTION_API_URL="http://localhost:8001"

clear_port 8000
clear_port 8001
clear_port 8082

echo -e "${CYAN}🧠 Starting model service...${NC}"
poetry run python -m uvicorn apps.model_service.main:app --reload --host 0.0.0.0 --port 8082 2>&1 | prefix_logs "MODEL" "$CYAN" &
MODEL_PID=$!
sleep 3

if ! kill -0 $MODEL_PID 2>/dev/null; then
    echo -e "${RED}❌ Model service failed to start${NC}"
    exit 1
fi

echo -e "${GREEN}📥 Starting ingestion API...${NC}"
poetry run python -m uvicorn apps.ingestion.main:app --reload --host 0.0.0.0 --port 8001 2>&1 | prefix_logs "INGEST" "$GREEN" &
INGESTION_PID=$!
sleep 2

if ! kill -0 $INGESTION_PID 2>/dev/null; then
    echo -e "${RED}❌ Ingestion API failed to start${NC}"
    kill $MODEL_PID 2>/dev/null || true
    exit 1
fi

cleanup() {
    echo ""
    echo -e "${YELLOW}🛑 Stopping services...${NC}"
    kill $INGESTION_PID $MODEL_PID 2>/dev/null || true
    wait $INGESTION_PID $MODEL_PID 2>/dev/null || true
    echo -e "${GREEN}✅ Application services stopped${NC}"
    if [ "$MODE" == "local" ]; then
        echo -e "${YELLOW}ℹ️  Supabase is still running. To stop: supabase stop${NC}"
    fi
    exit
}
trap cleanup EXIT INT TERM

echo ""
echo "════════════════════════════════════════════════════════"
echo "  Ready"
echo "════════════════════════════════════════════════════════"
echo -e "  🌐 Frontend:  ${GREEN}http://localhost:8000${NC}"
echo -e "  📥 Ingestion: ${GREEN}http://localhost:8001${NC}"
echo -e "  🧠 Model:     ${GREEN}http://localhost:8082${NC}"
echo ""
echo -e "  ${CYAN}[MODEL]${NC} ${GREEN}[INGEST]${NC} ${YELLOW}[FRONT]${NC}"
echo ""
echo "  Press Ctrl+C to stop"
echo "════════════════════════════════════════════════════════"
echo ""

poetry run python -m uvicorn apps.frontend.main:app --reload --host 0.0.0.0 --port 8000 2>&1 | prefix_logs "FRONT" "$YELLOW"
