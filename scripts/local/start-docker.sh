#!/bin/bash
set -e

cd "$(dirname "$0")/../.."

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[0;33m'
CYAN='\033[0;36m'
NC='\033[0m'

echo -e "${CYAN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
echo -e "${CYAN}  LOCAL PULSE - Docker Compose Mode (Full Infrastructure)${NC}"
echo -e "${CYAN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
echo ""

check_docker() {
    if ! docker info &> /dev/null; then
        echo -e "${RED}❌ Docker is not running. Please start Docker Desktop.${NC}"
        exit 1
    fi
}

check_supabase() {
    if ! command -v supabase &> /dev/null; then
        echo -e "${RED}❌ Supabase CLI not found. Install it:${NC}"
        echo "   brew install supabase/tap/supabase"
        exit 1
    fi

    if ! supabase status 2>/dev/null | grep -q "API URL"; then
        echo -e "${YELLOW}⏳ Starting local Supabase...${NC}"
        supabase start
    else
        echo -e "${GREEN}✅ Supabase already running${NC}"
    fi
}

get_supabase_env() {
    export SUPABASE_URL="http://host.docker.internal:54321"
    export SUPABASE_DATABASE_URL="postgresql://postgres:postgres@host.docker.internal:54322/postgres"  # pragma: allowlist secret

    local status_json=$(supabase status -o json 2>/dev/null)
    export SUPABASE_PUBLISHABLE_KEY=$(echo "$status_json" | grep -o '"anon_key":"[^"]*"' | cut -d'"' -f4)
    export SUPABASE_SECRET_KEY=$(echo "$status_json" | grep -o '"service_role_key":"[^"]*"' | cut -d'"' -f4)

    # Fallback to public Supabase demo keys (safe to commit - these are public default keys from Supabase CLI)
    # See: https://supabase.com/docs/guides/cli/local-development
    if [ -z "$SUPABASE_PUBLISHABLE_KEY" ]; then
        export SUPABASE_PUBLISHABLE_KEY="eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZS1kZW1vIiwicm9sZSI6ImFub24iLCJleHAiOjE5ODM4MTI5OTZ9.CRXP1A7WOeoJeXxjNni43kdQwgnWNReilDMblYTn_I0"  # gitleaks:allow  # pragma: allowlist secret
        export SUPABASE_SECRET_KEY="eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZS1kZW1vIiwicm9sZSI6InNlcnZpY2Vfcm9sZSIsImV4cCI6MTk4MzgxMjk5Nn0.EGIM96RAZx35lJzdJsyH-qQwv8Hdp7fsn3W0YpN81IU"  # gitleaks:allow  # pragma: allowlist secret
    fi
}

load_env() {
    if [ -f ".env" ]; then
        set -a
        source .env
        set +a
        echo -e "${GREEN}✅ Loaded .env file${NC}"
    fi
}

check_docker
check_supabase
load_env
get_supabase_env

echo ""
echo -e "${CYAN}🐳 Building and starting services...${NC}"
echo ""

docker compose up --build -d

echo ""
echo -e "${CYAN}⏳ Waiting for services to be healthy...${NC}"

wait_for_health() {
    local service=$1
    local port=$2
    local path=$3
    local max_attempts=30
    local attempt=0

    while [ $attempt -lt $max_attempts ]; do
        if curl -sf "http://localhost:${port}${path}" > /dev/null 2>&1; then
            echo -e "  ${GREEN}✓${NC} ${service} ready"
            return 0
        fi
        attempt=$((attempt + 1))
        sleep 2
    done

    echo -e "  ${RED}✗${NC} ${service} failed to start"
    return 1
}

wait_for_health "Model Service" 8082 "/health"
wait_for_health "Ingestion API" 8001 "/api/v1/health"
wait_for_health "Enrichment" 8083 "/health"
wait_for_health "Frontend" 8000 "/health"

echo ""
echo "════════════════════════════════════════════════════════"
echo -e "  ${GREEN}All Services Ready (Docker Compose)${NC}"
echo "════════════════════════════════════════════════════════"
echo -e "  🎨 Frontend:    ${YELLOW}http://localhost:8000${NC}"
echo -e "  📥 Ingestion:   ${GREEN}http://localhost:8001${NC}"
echo -e "  🧠 Model:       ${CYAN}http://localhost:8082${NC}"
echo -e "  🔄 Enrichment:  ${CYAN}http://localhost:8083${NC}"
echo -e "  📨 Pub/Sub:     ${CYAN}http://localhost:8085${NC}"
echo ""
echo "  Infrastructure:"
echo -e "  📦 Supabase:    ${CYAN}http://localhost:54321${NC}"
echo -e "  🗄️  Database:    ${CYAN}localhost:54322${NC}"
echo ""
echo "  Commands:"
echo "    docker compose logs -f          # View all logs"
echo "    docker compose logs -f ingestion # View specific service"
echo "    docker compose down             # Stop all services"
echo "════════════════════════════════════════════════════════"
echo ""
echo -e "${YELLOW}Following logs (Ctrl+C to detach, services keep running)...${NC}"
echo ""

docker compose logs -f
