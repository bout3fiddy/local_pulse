#!/bin/bash
set -e

cd "$(dirname "$0")/../.."

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[0;33m'
CYAN='\033[0;36m'
NC='\033[0m'

echo -e "${CYAN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
echo -e "${CYAN}  LOCAL PULSE - Full Infrastructure${NC}"
echo -e "${CYAN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
echo ""

if ! docker info &> /dev/null; then
    echo -e "${RED}Docker is not running. Please start Docker Desktop.${NC}"
    exit 1
fi

if [ -f ".env" ]; then
    set -a
    source .env
    set +a
    echo -e "${GREEN}Loaded .env file${NC}"
fi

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
    local max_attempts=60
    local attempt=0

    printf "  %-20s" "${service}..."

    while [ $attempt -lt $max_attempts ]; do
        if curl -sf "http://localhost:${port}${path}" > /dev/null 2>&1; then
            echo -e "${GREEN}ready${NC}"
            return 0
        fi
        attempt=$((attempt + 1))
        sleep 2
    done

    echo -e "${RED}failed${NC}"
    return 1
}

wait_for_health "PostgreSQL" 54322 "" || true
wait_for_health "Supabase API" 54321 "/rest/v1/" || true
wait_for_health "Model Service" 8082 "/health"
wait_for_health "Ingestion API" 8001 "/api/v1/health"
wait_for_health "Enrichment" 8083 "/health"
wait_for_health "Frontend" 8000 "/health"

echo ""
echo "════════════════════════════════════════════════════════════════════"
echo -e "  ${GREEN}All Services Ready${NC}"
echo "════════════════════════════════════════════════════════════════════"
echo ""
echo "  Application:"
echo -e "    Frontend:      ${YELLOW}http://localhost:8000${NC}"
echo -e "    Ingestion API: ${GREEN}http://localhost:8001${NC}"
echo -e "    Model Service: ${CYAN}http://localhost:8082${NC}"
echo -e "    Enrichment:    ${CYAN}http://localhost:8083${NC}"
echo ""
echo "  Infrastructure:"
echo -e "    Supabase API:  ${CYAN}http://localhost:54321${NC}"
echo -e "    PostgreSQL:    ${CYAN}localhost:54322${NC} (user: postgres, pass: postgres)"
echo -e "    Pub/Sub:       ${CYAN}http://localhost:8085${NC}"
echo ""
echo "  Commands:"
echo "    docker compose logs -f            # View all logs"
echo "    docker compose logs -f ingestion  # View specific service"
echo "    docker compose down               # Stop all"
echo "    docker compose down -v            # Stop all + delete data"
echo "════════════════════════════════════════════════════════════════════"
echo ""
echo -e "${YELLOW}Following logs (Ctrl+C to detach, services keep running)...${NC}"
echo ""

docker compose logs -f
