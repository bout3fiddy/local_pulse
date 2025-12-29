#!/bin/bash
# =============================================================================
# Continuous Refactoring Loop
# =============================================================================
# Finds DRY-SOLID violations and fixes them one by one.
#
# Usage:
#   ./scripts/continuous_refactor.sh [module] [max_items]
#
# Arguments:
#   module:    ingestion | enrichment (default: enrichment)
#   max_items: how many items to process (default: 20)
#
# What it does:
#   1. Audit: Find violations → write to docs/refactor-{module}.md
#   2. Fix: Process items one by one until done or max reached
#   3. Re-audit: When all items done, run fresh audit
#   4. Repeat: If fresh audit finds more → fix those too
#   5. Done: When fresh audit finds nothing → module is compliant
#
# Examples:
#   ./scripts/continuous_refactor.sh enrichment 10   # Fix up to 10 items
#   ./scripts/continuous_refactor.sh enrichment 50   # Fix up to 50 items
# =============================================================================

set -e

MODULE="${1:-enrichment}"
MAX_ITEMS="${2:-20}"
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

process_one_item() {
    local item_num=$1
    local total=$2
    
    log ""
    log "${CYAN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
    log "${GREEN}Processing item $item_num of $total${NC}"
    log "${CYAN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
    
    local pending_before=$(count_pending)
    
    if [ "$pending_before" -eq 0 ]; then
        log "${GREEN}All items done!${NC}"
        return 1
    fi
    
    if opencode run "/refactor-loop $MODULE" 2>&1 | tee -a "$LOG_FILE"; then
        local pending_after=$(count_pending)
        
        if [ "$pending_after" -lt "$pending_before" ]; then
            log "${GREEN}✓ Done. $pending_after items remaining.${NC}"
            return 0
        else
            log "${YELLOW}Item not completed (may need manual fix).${NC}"
            return 0
        fi
    else
        log "${RED}Failed to process item.${NC}"
        return 2
    fi
}



log ""
log "${BLUE}╔═══════════════════════════════════════════════════════════════╗${NC}"
log "${BLUE}║         DRY-SOLID REFACTORING                                ║${NC}"
log "${BLUE}╚═══════════════════════════════════════════════════════════════╝${NC}"
log ""
log "Module:     $MODULE"
log "Max items:  $MAX_ITEMS"
log "Doc:        $DOC_PATH"
log "Log:        $LOG_FILE"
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

echo ""
echo -e "Will process up to ${CYAN}$MAX_ITEMS${NC} items."
echo ""
read -p "Start? [y/N] " -n 1 -r
echo ""
if [[ ! $REPLY =~ ^[Yy]$ ]]; then
    log "Aborted."
    exit 0
fi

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
    
    ITEMS_DONE=$((ITEMS_DONE + 1))
    PENDING_BEFORE=$PENDING
    
    process_one_item $ITEMS_DONE $TOTAL_ITEMS
    RESULT=$?
    
    case $RESULT in
        1) break ;;
        2) 
            log "${RED}Stopping due to error.${NC}"
            break 
            ;;
    esac
    
    PENDING_AFTER=$(count_pending)
    if [ "$PENDING_AFTER" -eq "$PENDING_BEFORE" ]; then
        STALL_COUNT=$((STALL_COUNT + 1))
        if [ $STALL_COUNT -ge 3 ]; then
            log "${RED}3 items failed in a row. Stopping.${NC}"
            break
        fi
    else
        STALL_COUNT=0
    fi
    
    sleep $PAUSE_BETWEEN
done

# =============================================================================
# Summary
# =============================================================================

FINAL_PENDING=$(count_pending)
FINAL_COMPLETED=$(count_completed)

log ""
log "${BLUE}═══════════════════════════════════════════════════════════════${NC}"
log "${BLUE}                    REFACTORING SUMMARY                        ${NC}"
log "${BLUE}═══════════════════════════════════════════════════════════════${NC}"
log ""
log "Module:              $MODULE"
log "Mode:                $MODE"
log "Audit Cycles:        $AUDIT_CYCLE"
log "Total Iterations:    $ITERATION"
log "Items Refactored:    $TOTAL_ITEMS_DONE (this session)"
log "Remaining:           $FINAL_PENDING"
log ""

if [ "$FINAL_PENDING" -eq 0 ]; then
    log "${GREEN}✅ MODULE IS DRY-SOLID COMPLIANT!${NC}"
    log ""
    log "The audit found no more violations after $AUDIT_CYCLE cycle(s)."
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
log "Archived docs: $PROJECT_ROOT/docs/archive/"
