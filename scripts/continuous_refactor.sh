#!/bin/bash
# =============================================================================
# Continuous Refactoring Loop (Parallel)
# =============================================================================
# Finds DRY-SOLID violations and fixes them using parallel background agents.
#
# Usage:
#   ./scripts/continuous_refactor.sh [module] [max_items] [max_agents]
#
# Arguments:
#   module:     ingestion | enrichment (default: enrichment)
#   max_items:  how many items to process total (default: 20)
#   max_agents: parallel agents per batch (default: 4, max: 4)
#
# Flow:
#   1. Audit: Find violations → write to docs/refactor-{module}.md
#   2. Batch: Group items by file, spawn up to 4 parallel agents
#   3. Wait: Collect results from all agents
#   4. Repeat: Until all items done or max reached
#   5. Re-audit: When done, run fresh audit for new violations
#   6. Done: When fresh audit finds nothing → module is compliant
#
# Examples:
#   ./scripts/continuous_refactor.sh enrichment 20     # 20 items, 4 agents
#   ./scripts/continuous_refactor.sh enrichment 50 2   # 50 items, 2 agents
# =============================================================================

set -e

MODULE="${1:-enrichment}"
MAX_ITEMS="${2:-20}"
MAX_AGENTS="${3:-4}"
PAUSE_BETWEEN="${PAUSE_BETWEEN:-5}"
MAX_REAUDITS="${MAX_REAUDITS:-5}"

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
LOG_FILE="$LOG_DIR/refactor_${MODULE}_${TIMESTAMP}.log"

if [ "$MODULE" == "ingestion" ]; then
    DOC_PATH="$PROJECT_ROOT/docs/refactor-ingestion-shared.md"
elif [ "$MODULE" == "enrichment" ]; then
    DOC_PATH="$PROJECT_ROOT/docs/refactor-enrichment.md"
else
    echo -e "${RED}Unknown module: $MODULE${NC}"
    echo "Usage: $0 [ingestion|enrichment] [max_items] [max_agents]"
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

doc_needs_audit() {
    local doc_size pending completed
    
    [ ! -f "$DOC_PATH" ] && return 0
    
    doc_size=$(wc -c < "$DOC_PATH" | tr -d '[:space:]')
    [ "$doc_size" -lt 100 ] && return 0
    
    pending=$(count_pending)
    completed=$(count_completed)
    [ "$pending" -eq 0 ] && [ "$completed" -eq 0 ] && return 0
    
    return 1
}

clear_doc_for_fresh_audit() {
    local archive_dir="$PROJECT_ROOT/docs/archive"
    local archive_name="refactor-${MODULE}-$(date +%Y%m%d_%H%M%S).md"
    
    mkdir -p "$archive_dir"
    
    if [ -f "$DOC_PATH" ]; then
        mv "$DOC_PATH" "$archive_dir/$archive_name"
        log "${CYAN}Archived previous doc to: $archive_dir/$archive_name${NC}"
    fi
}

run_audit() {
    log "${YELLOW}═══════════════════════════════════════════════════════════════${NC}"
    log "${YELLOW}Running DRY-SOLID audit for $MODULE...${NC}"
    log "${YELLOW}═══════════════════════════════════════════════════════════════${NC}"
    
    if opencode run "/refactor-audit $MODULE" 2>&1 | tee -a "$LOG_FILE"; then
        log "${GREEN}Audit complete.${NC}"
        return 0
    else
        log "${RED}Audit failed!${NC}"
        return 1
    fi
}

process_batch() {
    local batch_num=$1
    local pending=$2
    
    log ""
    log "${CYAN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
    log "${GREEN}Batch $batch_num: Processing up to $MAX_AGENTS files in parallel${NC}"
    log "${CYAN}$pending items remaining${NC}"
    log "${CYAN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
    
    local pending_before=$pending
    
    if [ "$pending_before" -eq 0 ]; then
        log "${GREEN}All items done!${NC}"
        return 1
    fi
    
    if opencode run "/refactor-parallel $MODULE $MAX_AGENTS" 2>&1 | tee -a "$LOG_FILE"; then
        local pending_after=$(count_pending)
        local completed=$((pending_before - pending_after))
        
        if [ "$pending_after" -lt "$pending_before" ]; then
            log "${GREEN}✓ Completed $completed items. $pending_after remaining.${NC}"
            return 0
        else
            log "${YELLOW}No items completed this batch.${NC}"
            return 0
        fi
    else
        log "${RED}Batch failed.${NC}"
        return 2
    fi
}



log ""
log "${BLUE}╔═══════════════════════════════════════════════════════════════╗${NC}"
log "${BLUE}║         DRY-SOLID REFACTORING (PARALLEL)                     ║${NC}"
log "${BLUE}╚═══════════════════════════════════════════════════════════════╝${NC}"
log ""
log "Module:      $MODULE"
log "Max items:   $MAX_ITEMS"
log "Max agents:  $MAX_AGENTS"
log "Doc:         $DOC_PATH"
log ""

if ! command -v opencode &> /dev/null; then
    log "${RED}Error: opencode command not found${NC}"
    exit 1
fi

if doc_needs_audit; then
    log "${YELLOW}Running audit to find violations...${NC}"
    if ! run_audit; then
        log "${RED}Audit failed.${NC}"
        exit 1
    fi
fi

TOTAL_ITEMS=$(count_pending)
log ""
log "Found ${CYAN}$TOTAL_ITEMS${NC} items to refactor."

if [ "$TOTAL_ITEMS" -eq 0 ]; then
    log "${GREEN}No violations found. Module is compliant!${NC}"
    exit 0
fi

log "Processing up to $MAX_ITEMS items..."

BATCHES_DONE=0
ITEMS_DONE=0
STALL_COUNT=0
REAUDIT_COUNT=0

while true; do
    PENDING=$(count_pending)
    
    if [ "$PENDING" -eq 0 ]; then
        if [ $REAUDIT_COUNT -ge $MAX_REAUDITS ]; then
            log "${YELLOW}Reached max re-audits ($MAX_REAUDITS). Stopping.${NC}"
            break
        fi
        
        log ""
        log "${CYAN}All items done. Running fresh audit...${NC}"
        clear_doc_for_fresh_audit
        
        if ! run_audit; then
            log "${RED}Audit failed.${NC}"
            break
        fi
        
        PENDING=$(count_pending)
        REAUDIT_COUNT=$((REAUDIT_COUNT + 1))
        
        if [ "$PENDING" -eq 0 ]; then
            log "${GREEN}No new violations found!${NC}"
            break
        fi
        
        TOTAL_ITEMS=$PENDING
        log "${YELLOW}Found $PENDING new items. Continuing...${NC}"
        STALL_COUNT=0
        continue
    fi
    
    if [ $ITEMS_DONE -ge $MAX_ITEMS ]; then
        log "${YELLOW}Reached max items ($MAX_ITEMS). Stopping.${NC}"
        break
    fi
    
    BATCHES_DONE=$((BATCHES_DONE + 1))
    PENDING_BEFORE=$PENDING
    
    process_batch $BATCHES_DONE $PENDING
    RESULT=$?
    
    case $RESULT in
        1) break ;;
        2) 
            log "${RED}Stopping due to error.${NC}"
            break 
            ;;
    esac
    
    PENDING_AFTER=$(count_pending)
    ITEMS_THIS_BATCH=$((PENDING_BEFORE - PENDING_AFTER))
    ITEMS_DONE=$((ITEMS_DONE + ITEMS_THIS_BATCH))
    
    if [ "$PENDING_AFTER" -eq "$PENDING_BEFORE" ]; then
        STALL_COUNT=$((STALL_COUNT + 1))
        if [ $STALL_COUNT -ge 3 ]; then
            log "${RED}3 batches failed in a row. Stopping.${NC}"
            break
        fi
    else
        STALL_COUNT=0
    fi
    
    sleep $PAUSE_BETWEEN
done

FINAL_PENDING=$(count_pending)

log ""
log "${BLUE}═══════════════════════════════════════════════════════════════${NC}"
log "${BLUE}                         DONE                                  ${NC}"
log "${BLUE}═══════════════════════════════════════════════════════════════${NC}"
log ""
log "Batches run:      $BATCHES_DONE"
log "Items processed:  $ITEMS_DONE"
log "Items remaining:  $FINAL_PENDING"
log ""

if [ "$FINAL_PENDING" -eq 0 ]; then
    log "${GREEN}✅ MODULE IS COMPLIANT${NC}"
    log ""
    log "Next:"
    log "  git diff"
    log "  poetry run pytest"
    log "  git add -A && git commit"
else
    log "${YELLOW}⚠️  $FINAL_PENDING items remain${NC}"
    log ""
    log "To continue:"
    log "  ./scripts/continuous_refactor.sh $MODULE $MAX_ITEMS $MAX_AGENTS"
fi

log ""
log "Log: $LOG_FILE"
