#!/bin/bash
set -e

cd "$(dirname "$0")/../.."

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[0;33m'
CYAN='\033[0;36m'
MAGENTA='\033[0;35m'
NC='\033[0m'
ANALYTICS_ROLLUP_INTERVAL_SECONDS="${ANALYTICS_ROLLUP_INTERVAL_SECONDS:-900}"

PORT_FRONTEND=3000
PORT_API=8000
PORT_ADMIN_UI=3100
PORT_ADMIN_API=8002
PORT_INGESTION=8001
PORT_MODEL=8082
LOCAL_SITE_URL="http://localhost:${PORT_FRONTEND}"
INGESTION_API_URL_LOCAL="http://localhost:${PORT_INGESTION}"
MODEL_SERVICE_URL_LOCAL="http://localhost:${PORT_MODEL}"

prefix_logs() {
    local prefix="$1"
    local color="$2"
    while IFS= read -r line; do
        echo -e "${color}[${prefix}]${NC} $line"
    done
}

start_analytics_rollups() {
    while true; do
        uv run python scripts/analytics/run_rollups.py 2>&1 | prefix_logs "ANALYTICS" "$CYAN"
        sleep "$ANALYTICS_ROLLUP_INTERVAL_SECONDS"
    done
}

clear_port() {
    local port=$1
    local pid
    pid=$(lsof -ti:$port 2>/dev/null || echo "")
    if [ -n "$pid" ]; then
        kill -9 $pid 2>/dev/null || true
        sleep 1
    fi
}

check_bun() {
    if ! command -v bun &> /dev/null; then
        echo -e "${RED}❌ Bun not found. Install it:${NC}"
        echo "   curl -fsSL https://bun.sh/install | bash"
        exit 1
    fi
}

check_uv() {
    if ! command -v uv &> /dev/null; then
        echo -e "${RED}❌ uv not found. Install it:${NC}"
        echo "   curl -LsSf https://astral.sh/uv/install.sh | sh"
        exit 1
    fi
}

load_env_file() {
    if [ -f ".env" ]; then
        set -a
        source .env
        set +a
    fi
}

map_prod_env() {
    local name
    local base
    for name in $(env | cut -d= -f1 | grep '_PROD$'); do
        base="${name%_PROD}"
        if [ -n "${!name:-}" ]; then
            export "${base}=${!name}"
        fi
    done
}

require_env() {
    local name="$1"
    if [ -z "${!name:-}" ]; then
        echo -e "${RED}❌ Missing ${name}. Set it in your shell or .env${NC}"
        exit 1
    fi
}

echo -e "${CYAN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
echo -e "${CYAN}  LOCAL PULSE - Cloud DB Mode${NC}"
echo -e "${CYAN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
echo ""

load_env_file
map_prod_env

check_bun
check_uv

require_env SUPABASE_URL
require_env SUPABASE_DATABASE_URL
require_env SUPABASE_PUBLISHABLE_KEY
require_env SUPABASE_SECRET_KEY
require_env SUPABASE_STORAGE_BUCKET

export SUPABASE_BROWSER_URL="${SUPABASE_BROWSER_URL:-$SUPABASE_URL}"
export DATABASE_URL="$SUPABASE_DATABASE_URL"
export LOCAL_MODE="false"
export AUTH_BYPASS="false"
export ALLOW_LOCAL_URLS="false"
export SITE_URL="${SITE_URL:-$LOCAL_SITE_URL}"
export INGESTION_API_URL="$INGESTION_API_URL_LOCAL"
export MODEL_SERVICE_URL="$MODEL_SERVICE_URL_LOCAL"

clear_port "$PORT_FRONTEND"
clear_port "$PORT_API"
clear_port "$PORT_ADMIN_UI"
clear_port "$PORT_ADMIN_API"
clear_port "$PORT_INGESTION"
clear_port "$PORT_MODEL"

echo ""
echo -e "${CYAN}🧠 Starting model service...${NC}"
DYLD_LIBRARY_PATH="/opt/homebrew/lib:${DYLD_LIBRARY_PATH:-}" \
  uv run python -m uvicorn apps.model_service.main:app --reload --host 0.0.0.0 --port "$PORT_MODEL" 2>&1 | prefix_logs "MODEL" "$CYAN" &
MODEL_PID=$!
sleep 3

if ! kill -0 $MODEL_PID 2>/dev/null; then
    echo -e "${RED}❌ Model service failed to start${NC}"
    exit 1
fi

echo -e "${GREEN}📥 Starting ingestion API...${NC}"
uv run python -m uvicorn apps.ingestion.main:app --reload --host 0.0.0.0 --port "$PORT_INGESTION" 2>&1 | prefix_logs "INGEST" "$GREEN" &
INGESTION_PID=$!
sleep 2

if ! kill -0 $INGESTION_PID 2>/dev/null; then
    echo -e "${RED}❌ Ingestion API failed to start${NC}"
    kill $MODEL_PID 2>/dev/null || true
    exit 1
fi

echo -e "${YELLOW}🔌 Starting API backend...${NC}"
uv run python -m uvicorn apps.frontend.main:app --reload --host 0.0.0.0 --port "$PORT_API" 2>&1 | prefix_logs "API" "$YELLOW" &
API_PID=$!
sleep 2

if ! kill -0 $API_PID 2>/dev/null; then
    echo -e "${RED}❌ API backend failed to start${NC}"
    kill $MODEL_PID $INGESTION_PID 2>/dev/null || true
    exit 1
fi

echo -e "${CYAN}📊 Starting admin analytics API...${NC}"
uv run python -m uvicorn apps.admin_platform.main:app --reload --host 0.0.0.0 --port "$PORT_ADMIN_API" 2>&1 | prefix_logs "ADMIN-API" "$CYAN" &
ADMIN_API_PID=$!
sleep 2

if ! kill -0 $ADMIN_API_PID 2>/dev/null; then
    echo -e "${RED}❌ Admin analytics API failed to start${NC}"
    kill $MODEL_PID $INGESTION_PID $API_PID 2>/dev/null || true
    exit 1
fi

echo -e "${CYAN}📡 Starting analytics rollup worker...${NC}"
start_analytics_rollups &
ANALYTICS_ROLLUP_PID=$!
sleep 2

if ! kill -0 $ANALYTICS_ROLLUP_PID 2>/dev/null; then
    echo -e "${RED}❌ Analytics rollup worker failed to start${NC}"
    kill $MODEL_PID $INGESTION_PID $API_PID $ADMIN_API_PID 2>/dev/null || true
    exit 1
fi

echo -e "${MAGENTA}🎨 Starting frontend dev server...${NC}"
if [ ! -d "apps/frontend/node_modules" ]; then
    echo -e "${CYAN}📦 Installing frontend dependencies (bun)...${NC}"
    (cd apps/frontend && bun install)
fi
cd apps/frontend && bun run dev 2>&1 | prefix_logs "FRONT" "$MAGENTA" &
SPA_PID=$!
cd - > /dev/null
sleep 2

if ! kill -0 $SPA_PID 2>/dev/null; then
    echo -e "${RED}❌ Frontend dev server failed to start${NC}"
    kill $MODEL_PID $INGESTION_PID $API_PID 2>/dev/null || true
    exit 1
fi

echo -e "${MAGENTA}📈 Starting admin analytics dev server...${NC}"
if [ ! -d "apps/admin_platform/node_modules" ]; then
    echo -e "${CYAN}📦 Installing admin analytics dependencies (bun)...${NC}"
    (cd apps/admin_platform && bun install)
fi
cd apps/admin_platform && bun run dev 2>&1 | prefix_logs "ADMIN" "$MAGENTA" &
ADMIN_SPA_PID=$!
cd - > /dev/null
sleep 2

if ! kill -0 $ADMIN_SPA_PID 2>/dev/null; then
    echo -e "${RED}❌ Admin analytics dev server failed to start${NC}"
    kill $MODEL_PID $INGESTION_PID $API_PID $ADMIN_API_PID $SPA_PID 2>/dev/null || true
    exit 1
fi

cleanup() {
    echo ""
    echo -e "${YELLOW}🛑 Stopping services...${NC}"
    kill $SPA_PID $ADMIN_SPA_PID $API_PID $ADMIN_API_PID $INGESTION_PID $MODEL_PID $ANALYTICS_ROLLUP_PID 2>/dev/null || true
    wait $SPA_PID $ADMIN_SPA_PID $API_PID $ADMIN_API_PID $INGESTION_PID $MODEL_PID $ANALYTICS_ROLLUP_PID 2>/dev/null || true
    echo -e "${GREEN}✅ Services stopped${NC}"
    exit
}
trap cleanup EXIT INT TERM

echo ""
echo "════════════════════════════════════════════════════════"
echo -e "  ${GREEN}All Services Ready (Cloud DB Mode)${NC}"
echo "════════════════════════════════════════════════════════"
echo -e "  🎨 Frontend:  ${MAGENTA}http://localhost:${PORT_FRONTEND}${NC}"
echo -e "  📈 Admin UI:  ${MAGENTA}http://localhost:${PORT_ADMIN_UI}${NC}"
echo -e "  🔌 API:       ${YELLOW}http://localhost:${PORT_API}${NC}"
echo -e "  📊 Admin API: ${CYAN}http://localhost:${PORT_ADMIN_API}${NC}"
echo -e "  📡 Analytics: ${CYAN}rollup worker running${NC}"
echo -e "  📥 Ingestion: ${GREEN}http://localhost:${PORT_INGESTION}${NC}"
echo -e "  🧠 Model:     ${CYAN}http://localhost:${PORT_MODEL}${NC}"
echo ""
echo "  Press Ctrl+C to stop all services"
echo "════════════════════════════════════════════════════════"
echo ""

wait
