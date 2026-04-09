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
LOCAL_EMBEDDING_MODEL_DIR="$(pwd)/.local/models/minilm-onnx"
LOCAL_HF_HOME="$(pwd)/.local/huggingface"
UV_SYNC_STAMP=".venv/.local-pulse-sync-stamp"
EMBEDDING_MODEL_NAME="sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
API_UV_EXTRA_ARGS=()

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

check_uv_python() {
    if [ -n "${UV_PYTHON:-}" ]; then
        return 0
    fi

    if [ -f ".python-version" ]; then
        local pinned_version
        pinned_version="$(tr -d '[:space:]' < .python-version)"
        if [ -n "${pinned_version}" ]; then
            echo -e "${GREEN}Using .python-version (${pinned_version}) for uv run${NC}"
            return 0
        fi
    fi

    local candidate
    for candidate in python3.14 python3.12 python3.11 python3.10; do
        if command -v "${candidate}" >/dev/null 2>&1; then
            export UV_PYTHON="${candidate}"
            echo -e "${GREEN}Using ${candidate} for uv run${NC}"
            return 0
        fi
    done

    echo -e "${RED}Compatible Python not found (3.10-3.14).${NC}"
    echo "  brew install python@3.14"
    echo "  uv python install 3.14"
    exit 1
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

ensure_uv_sync() {
    local needs_sync="false"

    if [ ! -f "${UV_SYNC_STAMP}" ]; then
        needs_sync="true"
    elif [ "pyproject.toml" -nt "${UV_SYNC_STAMP}" ] || [ "uv.lock" -nt "${UV_SYNC_STAMP}" ]; then
        needs_sync="true"
    elif ! uv run --no-sync python -c "import onnxruntime, tokenizers" >/dev/null 2>&1; then
        needs_sync="true"
    fi

    if [ "${needs_sync}" = "true" ]; then
        echo -e "${CYAN}Syncing Python dependencies (uv)...${NC}"
        uv sync --locked
        mkdir -p "$(dirname "${UV_SYNC_STAMP}")"
        touch "${UV_SYNC_STAMP}"
    fi
}

ensure_local_embedding_model() {
    local max_attempts=3
    local attempt
    local sleep_secs=5

    export EMBEDDING_MODEL_DIR="${LOCAL_EMBEDDING_MODEL_DIR}"
    export HF_HOME="${LOCAL_HF_HOME}"
    export HF_HUB_CACHE="${LOCAL_HF_HOME}/hub"

    if [ -f "${EMBEDDING_MODEL_DIR}/model.onnx" ] && [ -f "${EMBEDDING_MODEL_DIR}/tokenizer.json" ]; then
        echo -e "${GREEN}Using local embedding model at ${EMBEDDING_MODEL_DIR}${NC}"
        return 0
    fi

    echo -e "${CYAN}Bootstrapping local ONNX embedding model...${NC}"
    mkdir -p "$(dirname "${EMBEDDING_MODEL_DIR}")" "${HF_HUB_CACHE}"

    for attempt in $(seq 1 "${max_attempts}"); do
        rm -rf "${EMBEDDING_MODEL_DIR}"
        if uv run --with "optimum[onnxruntime]" \
            optimum-cli export onnx \
            --model "${EMBEDDING_MODEL_NAME}" \
            "${EMBEDDING_MODEL_DIR}"; then
            break
        fi

        if [ "${attempt}" -lt "${max_attempts}" ]; then
            echo -e "${YELLOW}Embedding model export failed (attempt ${attempt}/${max_attempts}); retrying in ${sleep_secs}s...${NC}"
            sleep "${sleep_secs}"
            sleep_secs=$((sleep_secs * 2))
        fi
    done

    if [ ! -f "${EMBEDDING_MODEL_DIR}/model.onnx" ] || [ ! -f "${EMBEDDING_MODEL_DIR}/tokenizer.json" ]; then
        echo -e "${YELLOW}Failed to provision local ONNX embedding model at ${EMBEDDING_MODEL_DIR}.${NC}"
        echo -e "${YELLOW}Falling back to sentence-transformers for this session. The ONNX model will be retried on the next start.${NC}"
        API_UV_EXTRA_ARGS=(--with sentence-transformers)
        return 0
    fi

    echo -e "${GREEN}Local embedding model ready at ${EMBEDDING_MODEL_DIR}${NC}"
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
    export SITE_URL="http://localhost:8000"
    export INGESTION_API_URL="http://localhost:8001"
    export MCP_API_URL="http://localhost:8004"
    export ALLOW_LOCAL_URLS="true"
    # Local poster seeding currently copies original objects only, not responsive derivatives.
    # Disable derivative URL generation so the Vite app renders the available originals.
    export VITE_POSTER_DERIVATIVES="false"
    # Force the synchronous PublishService in local dev.
    export PUBLISH_V2_ENABLED="true"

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
    for pid in "${SPA_PID:-}" "${API_PID:-}" "${MCP_PID:-}" "${INGESTION_PID:-}"; do
        if [ -n "${pid}" ]; then
            kill "${pid}" 2>/dev/null || true
        fi
    done
    for pid in "${SPA_PID:-}" "${API_PID:-}" "${MCP_PID:-}" "${INGESTION_PID:-}"; do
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
echo -e "${CYAN}  LOCAL PULSE - Development Mode${NC}"
echo -e "${CYAN}=================================================================${NC}"
echo ""

if [ -f ".env" ]; then
    set -a
    source .env
    set +a
fi

check_bun
check_uv_python
ensure_uv_sync
ensure_local_embedding_model
check_docker
resolve_local_postgres_port
start_local_infra
export_local_dev_env

clear_port 3000
clear_port 8000
clear_port 8001
clear_port 8004

if port_listening 3000; then
    echo -e "${RED}Port 3000 is still occupied after local cleanup.${NC}"
    echo "  Stop the other frontend dev server and retry."
    exit 1
fi

echo ""
echo -e "${GREEN}Starting ingestion API...${NC}"
uv run python -m uvicorn local_pulse.ingestion.main:app --reload --host 0.0.0.0 --port 8001 2>&1 | prefix_logs "INGEST" "$GREEN" &
INGESTION_PID=$!
sleep 2

if ! kill -0 "${INGESTION_PID}" 2>/dev/null; then
    echo -e "${RED}Ingestion API failed to start.${NC}"
    exit 1
fi

# No queue worker: publishing runs synchronously inside the API backend.

echo -e "${YELLOW}Starting API backend...${NC}"
uv run ${API_UV_EXTRA_ARGS[@]+"${API_UV_EXTRA_ARGS[@]}"} python -m uvicorn local_pulse.public_runtime.main:app --reload --host 0.0.0.0 --port 8000 2>&1 | prefix_logs "API" "$YELLOW" &
API_PID=$!
sleep 2

if ! kill -0 "${API_PID}" 2>/dev/null; then
    echo -e "${RED}API backend failed to start.${NC}"
    exit 1
fi

echo -e "${YELLOW}Starting MCP service...${NC}"
uv run python -m uvicorn local_pulse.mcp.main:app --reload --host 0.0.0.0 --port 8004 2>&1 | prefix_logs "MCP" "$YELLOW" &
MCP_PID=$!
sleep 2

if ! kill -0 "${MCP_PID}" 2>/dev/null; then
    echo -e "${RED}MCP service failed to start.${NC}"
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
echo -e "  API:       ${YELLOW}http://localhost:8000${NC}"
echo -e "  MCP:       ${YELLOW}http://localhost:8004/mcp${NC}"
echo -e "  Ingestion: ${GREEN}http://localhost:8001${NC}"
echo ""
echo "Press Ctrl+C to stop the app processes."
echo "================================================================="
echo ""

wait
