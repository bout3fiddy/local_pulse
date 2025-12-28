#!/bin/bash
# =============================================================================
# Continuous Refactoring Loop
# =============================================================================
# Runs the DRY-SOLID refactoring loop until complete.
#
# Usage:
#   ./scripts/continuous_refactor.sh [module] [max_iterations] [mode]
#
# Arguments:
#   module:         ingestion | enrichment (default: enrichment)
#   max_iterations: number (default: 20)
#   mode:           sequential | parallel (default: sequential)
#
# Examples:
#   ./scripts/continuous_refactor.sh enrichment 10
#   ./scripts/continuous_refactor.sh enrichment 10 parallel
#   ./scripts/continuous_refactor.sh ingestion 5 sequential
# =============================================================================

set -e

MODULE="${1:-enrichment}"
MAX_ITERATIONS="${2:-20}"
MODE="${3:-sequential}"
PAUSE_BETWEEN="${PAUSE_BETWEEN:-5}"
MAX_CONCURRENT="${MAX_CONCURRENT:-3}"

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
CYAN='\033[0;36m'
NC='\033[0m'

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"
LOG_DIR="$PROJECT_ROOT/logs/refactor"
TIMESTAMP=$(date +%Y%m%d_%H%M%S)
LOG_FILE="$LOG_DIR/refactor_${MODULE}_${MODE}_${TIMESTAMP}.log"

if [ "$MODULE" == "ingestion" ]; then
    DOC_PATH="$PROJECT_ROOT/docs/refactor-ingestion-shared.md"
elif [ "$MODULE" == "enrichment" ]; then
    DOC_PATH="$PROJECT_ROOT/docs/refactor-enrichment.md"
else
    echo -e "${RED}Unknown module: $MODULE${NC}"
    echo "Usage: $0 [ingestion|enrichment] [max_iterations] [sequential|parallel]"
    exit 1
fi

mkdir -p "$LOG_DIR"

log() {
    local message="$1"
    local timestamp=$(date '+%Y-%m-%d %H:%M:%S')
    echo -e "[$timestamp] $message" | tee -a "$LOG_FILE"
}

count_pending() {
    local count
    count=$(grep -c '\- \[ \]' "$DOC_PATH" 2>/dev/null || true)
    echo "${count:-0}" | tr -d '[:space:]'
}

count_completed() {
    local count
    count=$(grep -ci '\- \[x\]' "$DOC_PATH" 2>/dev/null || true)
    echo "${count:-0}" | tr -d '[:space:]'
}

run_sequential_iteration() {
    local iteration=$1
    log "${BLUE}═══════════════════════════════════════════════════════════════${NC}"
    log "${GREEN}ITERATION $iteration of $MAX_ITERATIONS (sequential)${NC}"
    log "${BLUE}═══════════════════════════════════════════════════════════════${NC}"
    
    local pending_before=$(count_pending)
    log "Pending items: $pending_before"
    
    if [ "$pending_before" -eq 0 ]; then
        log "${GREEN}No pending items! Refactoring complete.${NC}"
        return 1
    fi
    
    log "${YELLOW}Running /refactor-loop $MODULE ...${NC}"
    
    if opencode run "/refactor-loop $MODULE" 2>&1 | tee -a "$LOG_FILE"; then
        local pending_after=$(count_pending)
        local completed=$(count_completed)
        
        if [ "$pending_after" -lt "$pending_before" ]; then
            log "${GREEN}Progress! Pending: $pending_before -> $pending_after${NC}"
            log "${GREEN}Completed: $completed items${NC}"
            return 0
        else
            log "${YELLOW}No progress made this iteration.${NC}"
            return 0
        fi
    else
        log "${RED}Refactor iteration failed!${NC}"
        return 2
    fi
}

run_parallel_iteration() {
    local iteration=$1
    log "${BLUE}═══════════════════════════════════════════════════════════════${NC}"
    log "${CYAN}ITERATION $iteration of $MAX_ITERATIONS (parallel, max $MAX_CONCURRENT)${NC}"
    log "${BLUE}═══════════════════════════════════════════════════════════════${NC}"
    
    local pending_before=$(count_pending)
    log "Pending items: $pending_before"
    
    if [ "$pending_before" -eq 0 ]; then
        log "${GREEN}No pending items! Refactoring complete.${NC}"
        return 1
    fi
    
    log "${CYAN}Running /refactor-parallel $MODULE $MAX_CONCURRENT ...${NC}"
    
    if opencode run "/refactor-parallel $MODULE $MAX_CONCURRENT" 2>&1 | tee -a "$LOG_FILE"; then
        local pending_after=$(count_pending)
        local completed=$(count_completed)
        local items_done=$((pending_before - pending_after))
        
        if [ "$pending_after" -lt "$pending_before" ]; then
            log "${GREEN}Progress! Completed $items_done items this iteration${NC}"
            log "${GREEN}Pending: $pending_before -> $pending_after${NC}"
            return 0
        else
            log "${YELLOW}No progress made this iteration.${NC}"
            return 0
        fi
    else
        log "${RED}Parallel refactor iteration failed!${NC}"
        return 2
    fi
}

# =============================================================================
# Pre-flight Checks
# =============================================================================

log "${BLUE}╔═══════════════════════════════════════════════════════════════╗${NC}"
log "${BLUE}║         CONTINUOUS REFACTORING LOOP                          ║${NC}"
log "${BLUE}╚═══════════════════════════════════════════════════════════════╝${NC}"
log ""
log "Module:          $MODULE"
log "Max Iterations:  $MAX_ITERATIONS"
log "Mode:            $MODE"
if [ "$MODE" == "parallel" ]; then
    log "Max Concurrent:  $MAX_CONCURRENT"
fi
log "Doc Path:        $DOC_PATH"
log "Log File:        $LOG_FILE"
log ""

if [ ! -f "$DOC_PATH" ]; then
    log "${RED}Refactor doc not found: $DOC_PATH${NC}"
    log "Run audit first: opencode run \"/refactor-audit $MODULE\""
    exit 1
fi

if ! command -v opencode &> /dev/null; then
    log "${RED}opencode command not found!${NC}"
    exit 1
fi

INITIAL_PENDING=$(count_pending)
INITIAL_COMPLETED=$(count_completed)
log "Initial state: $INITIAL_PENDING pending, $INITIAL_COMPLETED completed"

if [ "$INITIAL_PENDING" -eq 0 ]; then
    log "${GREEN}All items already complete! Nothing to do.${NC}"
    exit 0
fi

echo ""
echo -e "${YELLOW}This will run up to $MAX_ITERATIONS refactoring iterations.${NC}"
echo -e "${YELLOW}Mode: $MODE${NC}"
if [ "$MODE" == "parallel" ]; then
    echo -e "${CYAN}Parallel mode will spawn up to $MAX_CONCURRENT agents per iteration.${NC}"
fi
echo ""
read -p "Continue? [y/N] " -n 1 -r
echo ""
if [[ ! $REPLY =~ ^[Yy]$ ]]; then
    log "Aborted by user."
    exit 0
fi

# =============================================================================
# Main Loop
# =============================================================================

ITERATION=0
STALL_COUNT=0
MAX_STALLS=3

while [ $ITERATION -lt $MAX_ITERATIONS ]; do
    ITERATION=$((ITERATION + 1))
    
    PENDING_BEFORE=$(count_pending)
    
    if [ "$MODE" == "parallel" ]; then
        run_parallel_iteration $ITERATION
    else
        run_sequential_iteration $ITERATION
    fi
    RESULT=$?
    
    case $RESULT in
        0)
            PENDING_AFTER=$(count_pending)
            if [ "$PENDING_AFTER" -eq "$PENDING_BEFORE" ]; then
                STALL_COUNT=$((STALL_COUNT + 1))
                log "${YELLOW}Stall detected ($STALL_COUNT/$MAX_STALLS)${NC}"
                if [ $STALL_COUNT -ge $MAX_STALLS ]; then
                    log "${RED}Too many stalls. Stopping.${NC}"
                    break
                fi
            else
                STALL_COUNT=0
            fi
            ;;
        1)
            log "${GREEN}Refactoring complete!${NC}"
            break
            ;;
        2)
            log "${RED}Refactor failed. Stopping.${NC}"
            break
            ;;
    esac
    
    if [ $ITERATION -lt $MAX_ITERATIONS ]; then
        log "Pausing ${PAUSE_BETWEEN}s before next iteration..."
        sleep $PAUSE_BETWEEN
    fi
done

# =============================================================================
# Summary
# =============================================================================

FINAL_PENDING=$(count_pending)
FINAL_COMPLETED=$(count_completed)
ITEMS_DONE=$((FINAL_COMPLETED - INITIAL_COMPLETED))

log ""
log "${BLUE}═══════════════════════════════════════════════════════════════${NC}"
log "${BLUE}                    REFACTORING SUMMARY                        ${NC}"
log "${BLUE}═══════════════════════════════════════════════════════════════${NC}"
log ""
log "Module:              $MODULE"
log "Mode:                $MODE"
log "Iterations Run:      $ITERATION"
log "Items Completed:     $ITEMS_DONE (this session)"
log "Total Completed:     $FINAL_COMPLETED"
log "Remaining:           $FINAL_PENDING"
log ""

if [ "$FINAL_PENDING" -eq 0 ]; then
    log "${GREEN}✅ ALL REFACTORING COMPLETE!${NC}"
    log ""
    log "Next steps:"
    log "  1. Review changes: git diff"
    log "  2. Run full test suite: poetry run pytest"
    log "  3. Commit: git add -A && git commit -m 'refactor: DRY-SOLID compliance for $MODULE'"
else
    log "${YELLOW}⚠️  Refactoring incomplete. $FINAL_PENDING items remain.${NC}"
    log ""
    log "To continue:"
    log "  ./scripts/continuous_refactor.sh $MODULE $MAX_ITERATIONS $MODE"
fi

log ""
log "Full log: $LOG_FILE"
