#!/bin/bash
# Deploy all services to Cloud Run in parallel
# Runs ingestion, frontend, and enrichment deployments concurrently

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LOG_DIR="${SCRIPT_DIR}/logs"
TIMESTAMP=$(date +%Y%m%d_%H%M%S)

# Create logs directory
mkdir -p "${LOG_DIR}"

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Services to deploy
SERVICES=("ingestion" "frontend" "enrichment")
PIDS=()
RESULTS=()

echo "=========================================="
echo "🚀 Parallel Deployment - All Services"
echo "=========================================="
echo ""
echo "Deploying:"
echo "  • Ingestion API"
echo "  • Frontend"
echo "  • Enrichment Worker"
echo ""
echo "Logs will be saved to: ${LOG_DIR}/"
echo ""

# Function to run deployment script and capture output
run_deployment() {
    local service=$1
    local script="${SCRIPT_DIR}/${service}.sh"
    local log_file="${LOG_DIR}/${service}_${TIMESTAMP}.log"
    
    echo "[${service}] Starting deployment..."
    echo "[${service}] Log: ${log_file}"
    
    # Run script in background, capture PID and output
    bash "${script}" > "${log_file}" 2>&1 &
    local pid=$!
    PIDS+=(${pid})
    
    echo "[${service}] PID: ${pid}"
    return 0
}

# Start all deployments in parallel
for service in "${SERVICES[@]}"; do
    run_deployment "${service}"
done

echo ""
echo "⏳ Waiting for all deployments to complete..."
echo ""

# Wait for all background processes and capture exit codes
FAILED=0
SUCCESS=0

for i in "${!SERVICES[@]}"; do
    service="${SERVICES[$i]}"
    pid="${PIDS[$i]}"
    log_file="${LOG_DIR}/${service}_${TIMESTAMP}.log"
    
    # Wait for process and capture exit code
    if wait "${pid}"; then
        RESULTS+=("SUCCESS")
        SUCCESS=$((SUCCESS + 1))
        echo -e "${GREEN}✅ [${service}] Deployment completed successfully${NC}"
    else
        RESULTS+=("FAILED")
        FAILED=$((FAILED + 1))
        echo -e "${RED}❌ [${service}] Deployment failed${NC}"
        echo -e "${YELLOW}   Check log: ${log_file}${NC}"
    fi
done

echo ""
echo "=========================================="
echo "📊 Deployment Summary"
echo "=========================================="
echo ""

# Print detailed results
for i in "${!SERVICES[@]}"; do
    service="${SERVICES[$i]}"
    status="${RESULTS[$i]}"
    log_file="${LOG_DIR}/${service}_${TIMESTAMP}.log"
    
    if [[ "${status}" == "SUCCESS" ]]; then
        echo -e "${GREEN}✅ ${service}: SUCCESS${NC}"
    else
        echo -e "${RED}❌ ${service}: FAILED${NC}"
        echo -e "${YELLOW}   Log: ${log_file}${NC}"
    fi
done

echo ""
echo "Total: ${SUCCESS} succeeded, ${FAILED} failed"
echo ""

# Show log file locations
echo "📋 Log files:"
for service in "${SERVICES[@]}"; do
    log_file="${LOG_DIR}/${service}_${TIMESTAMP}.log"
    if [[ -f "${log_file}" ]]; then
        echo "   ${service}: ${log_file}"
    fi
done

echo ""

# Exit with error if any deployment failed
if [[ ${FAILED} -gt 0 ]]; then
    echo -e "${RED}⚠️  Some deployments failed. Check logs above.${NC}"
    exit 1
else
    echo -e "${GREEN}🎉 All deployments completed successfully!${NC}"
    exit 0
fi
