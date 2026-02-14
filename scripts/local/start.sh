#!/bin/bash
set -e

cd "$(dirname "$0")/../.."

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[0;33m'
CYAN='\033[0;36m'
MAGENTA='\033[0;35m'
NC='\033[0m'

prefix_logs() {
    local prefix="$1"
    local color="$2"
    while IFS= read -r line; do
        echo -e "${color}[${prefix}]${NC} $line"
    done
}

run_with_timeout() {
    local timeout_secs="$1"
    shift
    "$@" &
    local cmd_pid=$!
    local elapsed=0
    while kill -0 "$cmd_pid" 2>/dev/null; do
        if [ "$elapsed" -ge "$timeout_secs" ]; then
            kill "$cmd_pid" 2>/dev/null || true
            wait "$cmd_pid" 2>/dev/null || true
            return 124
        fi
        sleep 1
        elapsed=$((elapsed + 1))
    done
    wait "$cmd_pid"
}

stream_supabase_logs() {
    local containers="supabase_db_local_pulse supabase_storage_local_pulse supabase_auth_local_pulse"

    for container in $containers; do
        if docker ps --format '{{.Names}}' | grep -q "^${container}$"; then
            local short_name="${container#supabase_}"
            short_name="${short_name%_local_pulse}"
            short_name=$(echo "$short_name" | tr '[:lower:]' '[:upper:]')
            (docker logs --tail 0 -f "$container" 2>&1 | while IFS= read -r line; do
                if echo "$line" | grep -qiE "(error|warn|fatal|fail|exception|violates)"; then
                    echo -e "${RED}[SUPA:${short_name}]${NC} $line"
                fi
            done) &
        fi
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

port_listening() {
    local port=$1
    lsof -nP -iTCP:"$port" -sTCP:LISTEN >/dev/null 2>&1
}

wait_for_port() {
    local port=$1
    local timeout_secs=$2
    local elapsed=0
    while [ "$elapsed" -lt "$timeout_secs" ]; do
        if port_listening "$port"; then
            return 0
        fi
        sleep 1
        elapsed=$((elapsed + 1))
    done
    return 1
}

monitor_supabase_db() {
    local interval_secs=30
    while true; do
        sleep "$interval_secs"
        if ! port_listening 54322; then
            echo -e "${YELLOW}⚠️  Supabase DB stopped. Restarting...${NC}"
            supabase start >/dev/null 2>&1 || true
            if wait_for_port 54322 30; then
                echo -e "${GREEN}✅ Supabase DB back online${NC}"
            else
                echo -e "${RED}❌ Supabase DB still not reachable on port 54322${NC}"
            fi
        fi
    done
}

check_supabase_cli() {
    if ! command -v supabase &> /dev/null; then
        echo -e "${RED}❌ Supabase CLI not found. Install it:${NC}"
        echo "   brew install supabase/tap/supabase"
        exit 1
    fi
}

check_bun() {
    if ! command -v bun &> /dev/null; then
        if [ -x "$HOME/.bun/bin/bun" ]; then
            export PATH="$HOME/.bun/bin:$PATH"
        fi
    fi
    if ! command -v bun &> /dev/null; then
        echo -e "${RED}❌ Bun not found. Install it:${NC}"
        echo "   curl -fsSL https://bun.sh/install | bash"
        exit 1
    fi
}

check_uv_python() {
    if [ -n "${UV_PYTHON:-}" ]; then
        return 0
    fi

    if [ -f ".python-version" ]; then
        local pinned_version=""
        pinned_version=$(tr -d '[:space:]' < .python-version)
        if [ -n "$pinned_version" ]; then
            echo -e "${GREEN}✅ Using .python-version (${pinned_version}) for uv run${NC}"
            return 0
        fi
    fi

    local candidate=""
    for candidate in python3.14 python3.12 python3.11 python3.10; do
        if command -v "$candidate" &> /dev/null; then
            export UV_PYTHON="$candidate"
            echo -e "${GREEN}✅ Using ${candidate} for uv run${NC}"
            return 0
        fi
    done

    echo -e "${RED}❌ Compatible Python not found (3.10–3.14).${NC}"
    echo -e "${YELLOW}   Install Python 3.14 (or 3.12 for scipy compatibility):${NC}"
    echo "   brew install python@3.14"
    echo "   uv python install 3.14"
    exit 1
}

ensure_bun_install() {
    local app_dir="$1"
    local label="$2"
    local needs_install="false"

    if [ ! -d "$app_dir/node_modules" ]; then
        needs_install="true"
    fi
    if [ -f "$app_dir/bun.lock" ] && [ "$app_dir/bun.lock" -nt "$app_dir/node_modules" ]; then
        needs_install="true"
    fi
    if [ -f "$app_dir/package.json" ] && [ "$app_dir/package.json" -nt "$app_dir/node_modules" ]; then
        needs_install="true"
    fi

    if [ "$needs_install" = "true" ]; then
        echo -e "${CYAN}📦 Installing ${label} dependencies (bun)...${NC}"
        (cd "$app_dir" && bun install)
    fi
}

start_extension_build_watch() {
    if [ "${LP_EXTENSION_WATCH:-1}" != "1" ]; then
        return 0
    fi

    ensure_bun_install "apps/agent/extension" "agent extension"
    echo -e "${MAGENTA}🧩 Watching extension builds...${NC}"
    (cd "apps/agent/extension" && bun run build:ui -- --watch 2>&1 | prefix_logs "EXT-UI" "$MAGENTA") &
    EXT_UI_PID=$!
    (cd "apps/agent/extension" && bun run build:scripts -- --watch 2>&1 | prefix_logs "EXT-SCRIPTS" "$MAGENTA") &
    EXT_SCRIPTS_PID=$!
}

build_agent_runtime() {
    if [ "${LP_AGENT_RUNTIME_BUILD:-1}" != "1" ]; then
        return 0
    fi

    ensure_bun_install "apps/agent/runtime" "agent runtime"
    echo -e "${MAGENTA}🧩 Building agent runtime...${NC}"
    (cd "apps/agent/runtime" && bun run build 2>&1 | prefix_logs "RUNTIME" "$MAGENTA")
}

check_docker() {
    if ! docker info &> /dev/null; then
        echo -e "${RED}❌ Docker is not running. Please start Docker Desktop.${NC}"
        exit 1
    fi
}

start_local_supabase() {
    echo -e "${CYAN}🔌 Checking Supabase...${NC}"

    if supabase status 2>/dev/null | grep -q "API URL"; then
        echo -e "${GREEN}✅ Supabase already running${NC}"
    else
        echo -e "${YELLOW}⏳ Starting Supabase...${NC}"
        supabase start
    fi

    # Guard against Docker pausing/stopping the DB container after idle.
    if ! wait_for_port 54322 10; then
        echo -e "${YELLOW}⚠️  Supabase DB not reachable. Restarting Supabase...${NC}"
        supabase start
    fi

    if ! wait_for_port 54322 30; then
        echo -e "${RED}❌ Supabase DB did not become ready on port 54322${NC}"
        exit 1
    fi
}

ensure_storage_buckets() {
    echo -e "${CYAN}📦 Ensuring storage buckets exist...${NC}"
    if ! run_with_timeout 20 supabase seed buckets --local --yes; then
        if [ $? -eq 124 ]; then
            echo -e "${YELLOW}⚠️  Bucket setup timed out. Continue without it.${NC}"
        else
            echo -e "${YELLOW}⚠️  Bucket setup failed. Continue without it.${NC}"
        fi
        return 0
    fi
    echo -e "${GREEN}✅ Storage buckets ready${NC}"
}

get_local_supabase_env() {
    export SUPABASE_URL="http://127.0.0.1:54321"
    export SUPABASE_DATABASE_URL="postgresql://postgres:postgres@127.0.0.1:54322/postgres"

    # Get keys from supabase status JSON (keys are UPPERCASE in output)
    local status_json=$(supabase status -o json 2>/dev/null)
    local anon_key=$(echo "$status_json" | grep -o '"ANON_KEY": *"[^"]*"' | sed 's/.*: *"//' | sed 's/"$//')
    local service_key=$(echo "$status_json" | grep -o '"SERVICE_ROLE_KEY": *"[^"]*"' | sed 's/.*: *"//' | sed 's/"$//')

    # Fallback to hardcoded local Supabase demo keys if extraction fails
    if [ -z "$anon_key" ]; then
        echo -e "${YELLOW}⚠️  Could not extract keys from supabase status, using defaults${NC}"
        anon_key="eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZS1kZW1vIiwicm9sZSI6ImFub24iLCJleHAiOjE5ODM4MTI5OTZ9.CRXP1A7WOeoJeXxjNni43kdQwgnWNReilDMblYTn_I0"
        service_key="eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZS1kZW1vIiwicm9sZSI6InNlcnZpY2Vfcm9sZSIsImV4cCI6MTk4MzgxMjk5Nn0.EGIM96RAZx35lJzdJsyH-qQwv8Hdp7fsn3W0YpN81IU"
    fi

    export SUPABASE_PUBLISHABLE_KEY="$anon_key"
    export SUPABASE_SECRET_KEY="$service_key"
    export SUPABASE_STORAGE_BUCKET="posters"
    export DATABASE_URL="$SUPABASE_DATABASE_URL"

    echo -e "${GREEN}✅ Using local Supabase at 127.0.0.1:54321${NC}"
    echo -e "${GREEN}   Service key: ${service_key:0:20}...${NC}"
}

echo -e "${CYAN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
echo -e "${CYAN}  LOCAL PULSE - Development Mode${NC}"
echo -e "${CYAN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
echo ""

# Load .env but will override with local values
if [ -f ".env" ]; then
    set -a
    source .env
    set +a
fi

check_supabase_cli
check_bun
check_uv_python
check_docker
start_local_supabase
ensure_storage_buckets
get_local_supabase_env
build_agent_runtime
start_extension_build_watch

echo -e "${CYAN}📋 Streaming Supabase error logs...${NC}"
stream_supabase_logs

monitor_supabase_db &
SUPA_MONITOR_PID=$!

export MODEL_SERVICE_URL="http://localhost:8082"
export INGESTION_API_URL="http://localhost:8001"
export ALLOW_LOCAL_URLS="true"  # Allow localhost URLs for local Supabase storage

cleanup() {
    echo ""
    echo -e "${YELLOW}🛑 Stopping services...${NC}"
    for pid in "$SPA_PID" "$ADMIN_SPA_PID" "$ASTRO_SEO_PID" "$API_PID" "$ADMIN_API_PID" "$AGENTIC_PID" "$INGESTION_PID" "$MODEL_PID" "$SUPA_MONITOR_PID" "$EXT_UI_PID" "$EXT_SCRIPTS_PID" "$RUNTIME_BUILD_PID"; do
        if [ -n "${pid:-}" ]; then
            kill "$pid" 2>/dev/null || true
        fi
    done
    pkill -f "docker logs -f supabase_" 2>/dev/null || true
    for pid in "$SPA_PID" "$ADMIN_SPA_PID" "$ASTRO_SEO_PID" "$API_PID" "$ADMIN_API_PID" "$AGENTIC_PID" "$INGESTION_PID" "$MODEL_PID"; do
        if [ -n "${pid:-}" ]; then
            wait "$pid" 2>/dev/null || true
        fi
    done
    echo -e "${GREEN}✅ Services stopped${NC}"
    echo -e "${YELLOW}ℹ️  Supabase still running. To stop: supabase stop${NC}"
    exit
}
trap cleanup EXIT INT TERM

clear_port 3000
clear_port 3100
clear_port 4321
clear_port 8000
clear_port 8002
clear_port 8001
clear_port 8003
clear_port 8082

echo ""
echo -e "${CYAN}🧠 Starting model service...${NC}"
# Add Homebrew lib path for zbar on Apple Silicon Macs
DYLD_LIBRARY_PATH="/opt/homebrew/lib:${DYLD_LIBRARY_PATH:-}" uv run python -m uvicorn apps.model_service.main:app --reload --host 0.0.0.0 --port 8082 2>&1 | prefix_logs "MODEL" "$CYAN" &
MODEL_PID=$!
sleep 3

if ! kill -0 $MODEL_PID 2>/dev/null; then
    echo -e "${RED}❌ Model service failed to start${NC}"
    exit 1
fi

echo -e "${GREEN}📥 Starting ingestion API...${NC}"
uv run python -m uvicorn apps.ingestion.main:app --reload --host 0.0.0.0 --port 8001 2>&1 | prefix_logs "INGEST" "$GREEN" &
INGESTION_PID=$!
sleep 2

if ! kill -0 $INGESTION_PID 2>/dev/null; then
    echo -e "${RED}❌ Ingestion API failed to start${NC}"
    kill $MODEL_PID 2>/dev/null || true
    exit 1
fi

echo -e "${YELLOW}🔌 Starting API backend...${NC}"
uv run python -m uvicorn apps.frontend.main:app --reload --host 0.0.0.0 --port 8000 2>&1 | prefix_logs "API" "$YELLOW" &
API_PID=$!
sleep 2

if ! kill -0 $API_PID 2>/dev/null; then
    echo -e "${RED}❌ API backend failed to start${NC}"
    kill $MODEL_PID $INGESTION_PID 2>/dev/null || true
    exit 1
fi

echo -e "${CYAN}📊 Starting admin analytics API...${NC}"
uv run python -m uvicorn apps.admin_platform.main:app --reload --host 0.0.0.0 --port 8002 2>&1 | prefix_logs "ADMIN-API" "$CYAN" &
ADMIN_API_PID=$!
sleep 2

if ! kill -0 $ADMIN_API_PID 2>/dev/null; then
    echo -e "${RED}❌ Admin analytics API failed to start${NC}"
    kill $MODEL_PID $INGESTION_PID $API_PID 2>/dev/null || true
    exit 1
fi

echo -e "${CYAN}🧩 Starting agent service (extension API)...${NC}"
# start_extension.sh used to be a thin wrapper around this; keep start.sh self-contained.
uv run uvicorn apps.agent.main:app --reload --host 0.0.0.0 --port 8003 2>&1 | prefix_logs "AGENTIC" "$CYAN" &
AGENTIC_PID=$!
sleep 2

if ! kill -0 $AGENTIC_PID 2>/dev/null; then
    echo -e "${RED}❌ Agent service failed to start${NC}"
    kill $MODEL_PID $INGESTION_PID $API_PID $ADMIN_API_PID 2>/dev/null || true
    exit 1
fi

echo -e "${MAGENTA}🎨 Starting frontend dev server...${NC}"
ensure_bun_install "apps/frontend" "frontend"
cd apps/frontend && bun run dev 2>&1 | prefix_logs "FRONT" "$MAGENTA" &
SPA_PID=$!
cd - > /dev/null
sleep 2

if ! kill -0 $SPA_PID 2>/dev/null; then
    echo -e "${RED}❌ Frontend dev server failed to start${NC}"
    kill $MODEL_PID $INGESTION_PID $API_PID 2>/dev/null || true
    exit 1
fi

echo -e "${MAGENTA}🌐 Starting Astro SEO dev server...${NC}"
ensure_bun_install "apps/seo_site" "astro seo"
cd apps/seo_site && FRONTEND_API_URL="http://127.0.0.1:8000" SITE_URL="http://localhost:4321" bun run dev 2>&1 | prefix_logs "ASTRO" "$MAGENTA" &
ASTRO_SEO_PID=$!
cd - > /dev/null
sleep 2

if ! kill -0 $ASTRO_SEO_PID 2>/dev/null; then
    echo -e "${RED}❌ Astro SEO dev server failed to start${NC}"
    kill $MODEL_PID $INGESTION_PID $API_PID $SPA_PID 2>/dev/null || true
    exit 1
fi

echo -e "${MAGENTA}📈 Starting admin analytics dev server...${NC}"
ensure_bun_install "apps/admin_platform" "admin analytics"
cd apps/admin_platform && bun run dev 2>&1 | prefix_logs "ADMIN" "$MAGENTA" &
ADMIN_SPA_PID=$!
cd - > /dev/null
sleep 2

if ! kill -0 $ADMIN_SPA_PID 2>/dev/null; then
    echo -e "${RED}❌ Admin analytics dev server failed to start${NC}"
    kill $MODEL_PID $INGESTION_PID $API_PID $ADMIN_API_PID $SPA_PID 2>/dev/null || true
    exit 1
fi

echo ""
echo "════════════════════════════════════════════════════════"
echo -e "  ${GREEN}All Services Ready${NC}"
echo "════════════════════════════════════════════════════════"
echo -e "  🎨 Frontend:  ${MAGENTA}http://localhost:3000${NC}"
echo -e "  🌐 Astro SEO: ${MAGENTA}http://localhost:4321${NC}"
echo -e "  📈 Admin UI:  ${MAGENTA}http://localhost:3100${NC}"
echo -e "  🔌 API:       ${YELLOW}http://localhost:8000${NC}"
echo -e "  🧩 Agentic:   ${CYAN}http://localhost:8003${NC}"
echo -e "  📊 Admin API: ${CYAN}http://localhost:8002${NC}"
echo -e "  📡 Analytics: ${CYAN}sync via admin dashboard${NC}"
echo -e "  📥 Ingestion: ${GREEN}http://localhost:8001${NC}"
echo -e "  🧠 Model:     ${CYAN}http://localhost:8082${NC}"
echo ""
echo "  Press Ctrl+C to stop all services"
echo "════════════════════════════════════════════════════════"
echo ""

wait
