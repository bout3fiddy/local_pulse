#!/bin/bash
set -euo pipefail

cd "$(dirname "$0")/../.."

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[0;33m'
CYAN='\033[0;36m'
MAGENTA='\033[0;35m'
NC='\033[0m'
_CLEANUP_RAN=0

prefix_logs() {
    local prefix="$1"
    local color="$2"
    while IFS= read -r line; do
        echo -e "${color}[${prefix}]${NC} $line"
    done
}

clear_port() {
    local port="$1"
    local pid
    pid="$(lsof -ti:"$port" 2>/dev/null || true)"
    if [ -n "${pid}" ]; then
        kill -9 "${pid}" 2>/dev/null || true
        sleep 1
    fi
}

resolve_local_postgres_port() {
    export LOCAL_POSTGRES_PORT="${LOCAL_POSTGRES_PORT:-55432}"
}

port_listening() {
    local port="$1"
    lsof -nP -iTCP:"$port" -sTCP:LISTEN >/dev/null 2>&1
}

wait_for_port() {
    local port="$1"
    local timeout_secs="$2"
    local elapsed=0
    while [ "${elapsed}" -lt "${timeout_secs}" ]; do
        if port_listening "${port}"; then
            return 0
        fi
        sleep 1
        elapsed=$((elapsed + 1))
    done
    return 1
}

check_bun() {
    if ! command -v bun >/dev/null 2>&1; then
        if [ -x "$HOME/.bun/bin/bun" ]; then
            export PATH="$HOME/.bun/bin:$PATH"
        fi
    fi
    if ! command -v bun >/dev/null 2>&1; then
        echo -e "${RED}Bun not found. Install it with:${NC}"
        echo "  curl -fsSL https://bun.sh/install | bash"
        exit 1
    fi
}

ensure_bun_install() {
    local app_dir="$1"
    local label="$2"
    local needs_install="false"

    if [ ! -d "${app_dir}/node_modules" ]; then
        needs_install="true"
    fi
    if [ -f "${app_dir}/bun.lock" ] && [ "${app_dir}/bun.lock" -nt "${app_dir}/node_modules" ]; then
        needs_install="true"
    fi
    if [ -f "${app_dir}/package.json" ] && [ "${app_dir}/package.json" -nt "${app_dir}/node_modules" ]; then
        needs_install="true"
    fi

    if [ "${needs_install}" = "true" ]; then
        echo -e "${CYAN}Installing ${label} dependencies (bun)...${NC}"
        (cd "${app_dir}" && bun install)
    fi
}

check_docker() {
    if ! docker info >/dev/null 2>&1; then
        echo -e "${RED}Docker is not running. Start Docker Desktop first.${NC}"
        exit 1
    fi
    if ! docker compose version >/dev/null 2>&1; then
        echo -e "${RED}docker compose is not available.${NC}"
        exit 1
    fi
}

start_local_infra() {
    local postgres_port="${LOCAL_POSTGRES_PORT}"
    echo -e "${CYAN}Starting local Postgres and MinIO via docker compose...${NC}"
    docker compose up -d postgres minio minio-setup >/dev/null

    if ! wait_for_port "${postgres_port}" 60; then
        echo -e "${RED}Postgres did not become ready on port ${postgres_port}.${NC}"
        exit 1
    fi
    if ! wait_for_port 9000 60; then
        echo -e "${RED}MinIO did not become ready on port 9000.${NC}"
        exit 1
    fi

    echo -e "${GREEN}Local infra ready (Postgres + MinIO).${NC}"
}

export_local_dev_env() {
    export DATABASE_URL="postgresql://postgres:postgres@127.0.0.1:${LOCAL_POSTGRES_PORT}/postgres"
    export R2_ACCOUNT_ID="local"
    export R2_ACCESS_KEY_ID="minioadmin"
    export R2_SECRET_ACCESS_KEY="minioadmin"
    export R2_BUCKET_NAME="posters"
    export R2_PUBLIC_URL="http://localhost:9000/posters"
    export AWS_ENDPOINT_URL="http://127.0.0.1:9000"
    export SITE_URL="http://localhost:8080"
    export LOCAL_MODE="true"
    export AUTH_BYPASS="true"
    export VITE_POSTER_DERIVATIVES="false"

    echo -e "${GREEN}Using local Postgres at 127.0.0.1:${LOCAL_POSTGRES_PORT}${NC}"
    echo -e "${GREEN}Using local object storage at 127.0.0.1:9000${NC}"
}

cleanup() {
    if [ "${_CLEANUP_RAN}" -eq 1 ]; then
        return
    fi
    _CLEANUP_RAN=1

    echo ""
    echo -e "${YELLOW}Stopping app processes...${NC}"
    for pid in "${SPA_PID:-}" "${API_PID:-}"; do
        if [ -n "${pid}" ]; then
            kill "${pid}" 2>/dev/null || true
        fi
    done
    for pid in "${SPA_PID:-}" "${API_PID:-}"; do
        if [ -n "${pid}" ]; then
            wait "${pid}" 2>/dev/null || true
        fi
    done
    echo -e "${GREEN}App processes stopped.${NC}"
    echo -e "${YELLOW}Stopping local infra...${NC}"
    docker compose down >/dev/null 2>&1 || true
    echo -e "${GREEN}Local infra stopped.${NC}"
    exit
}
trap cleanup EXIT INT TERM

echo -e "${CYAN}=================================================================${NC}"
echo -e "${CYAN}  LOCAL PULSE - Development Mode (TypeScript backend)${NC}"
echo -e "${CYAN}=================================================================${NC}"
echo ""

if [ -f ".env" ]; then
    set -a
    source .env
    set +a
fi

check_bun
check_docker
resolve_local_postgres_port
start_local_infra
export_local_dev_env

clear_port 3000
clear_port 8080

if port_listening 3000; then
    echo -e "${RED}Port 3000 is still occupied after local cleanup.${NC}"
    echo "  Stop the other frontend dev server and retry."
    exit 1
fi

# TS backend serves every /api/*, /mcp, /health, and the SEO surface on a
# single port. Migrations run on boot. The embedding model downloads on
# first search query (non-blocking).
echo ""
echo -e "${YELLOW}Starting TS backend (Hono on Bun)...${NC}"
ensure_bun_install "." "monorepo root"
ensure_bun_install "services/backend" "backend"
ensure_bun_install "libs/api-contracts" "api-contracts"
bun run --cwd services/backend dev 2>&1 | prefix_logs "API" "$YELLOW" &
API_PID=$!
sleep 3

if ! kill -0 "${API_PID}" 2>/dev/null; then
    echo -e "${RED}TS backend failed to start.${NC}"
    exit 1
fi

echo -e "${MAGENTA}Starting frontend dev server...${NC}"
ensure_bun_install "services/public-runtime" "frontend"
(cd services/public-runtime && bun run dev -- --port 3000 --strictPort 2>&1 | prefix_logs "FRONT" "$MAGENTA") &
SPA_PID=$!
sleep 2

if ! kill -0 "${SPA_PID}" 2>/dev/null; then
    echo -e "${RED}Frontend dev server failed to start.${NC}"
    exit 1
fi

echo ""
echo "================================================================="
echo -e "  ${GREEN}All Services Ready${NC}"
echo "================================================================="
echo -e "  Frontend:  ${MAGENTA}http://localhost:3000${NC}"
echo -e "  API:       ${YELLOW}http://localhost:8080${NC}  (health, events, drafts, MCP, CLI)"
echo ""
echo "Press Ctrl+C to stop."
echo "================================================================="
echo ""

wait
