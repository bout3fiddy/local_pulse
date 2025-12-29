#!/bin/bash
set -e

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
CYAN='\033[0;36m'
NC='\033[0m'

show_help() {
    echo "Usage: ./scripts/codebase_maintenance/add_testing.sh [--help]"
    echo ""
    echo "Interactive test coverage improvement tool."
    echo ""
    echo "Flow:"
    echo "  1. If pending items exist → add tests for them first"
    echo "  2. Then iterate: audit → add tests → audit → add tests..."
    echo "  3. Stop when audit finds nothing OR max iterations reached"
    echo ""
    echo "Tests added:"
    echo "  - Business logic behavior tests (inputs → outputs)"
    echo "  - Edge case tests (empty, None, boundary values)"
    echo "  - Error handling tests (invalid input, exceptions)"
    echo ""
    echo "Tests NOT added:"
    echo "  - Implementation detail tests (mock call counts)"
    echo "  - Private method tests"
    echo "  - Trivial getter/setter tests"
    exit 0
}

[[ "$1" == "--help" || "$1" == "-h" ]] && show_help

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$(dirname "$SCRIPT_DIR")")"

echo ""
echo -e "${BLUE}╔═══════════════════════════════════════════════════════════════╗${NC}"
echo -e "${BLUE}║         TEST COVERAGE IMPROVEMENT (ITERATION-BASED)          ║${NC}"
echo -e "${BLUE}╚═══════════════════════════════════════════════════════════════╝${NC}"
echo ""

echo -e "${CYAN}Available folders:${NC}"
echo ""
for dir in "$PROJECT_ROOT"/apps/*/; do
    [[ -d "$dir" ]] && basename "$dir" | sed 's/^/  apps\//'
done
echo ""

echo -e "${GREEN}Which folder to add tests for?${NC}"
echo -e "${YELLOW}(e.g., apps/enrichment, apps/ingestion, apps/frontend)${NC}"
read -p "> " TARGET_FOLDER
TARGET_FOLDER="${TARGET_FOLDER:-apps/enrichment}"

[[ ! -d "$PROJECT_ROOT/$TARGET_FOLDER" ]] && echo -e "${RED}Error: Folder '$TARGET_FOLDER' does not exist${NC}" && exit 1

MODULE=$(basename "$TARGET_FOLDER")

echo ""
echo -e "${GREEN}How many iterations (audit → add tests cycles)?${NC}"
echo -e "${YELLOW}(default: 3)${NC}"
read -p "> " MAX_ITERATIONS
MAX_ITERATIONS="${MAX_ITERATIONS:-3}"

echo ""
echo -e "${GREEN}Number of parallel agents?${NC}"
echo -e "${YELLOW}(default: 4)${NC}"
read -p "> " MAX_AGENTS
MAX_AGENTS="${MAX_AGENTS:-4}"

PAUSE_BETWEEN="${PAUSE_BETWEEN:-5}"
LOG_DIR="$PROJECT_ROOT/logs/testing"
TIMESTAMP=$(date +%Y%m%d_%H%M%S)
LOG_FILE="$LOG_DIR/testing_${MODULE}_${TIMESTAMP}.log"
DOC_PATH="$PROJECT_ROOT/docs/testing-${MODULE}.md"

mkdir -p "$LOG_DIR"

echo ""
echo -e "${CYAN}Configuration:${NC}"
echo -e "  Folder:      ${GREEN}$TARGET_FOLDER${NC}"
echo -e "  Doc:         ${GREEN}docs/testing-${MODULE}.md${NC}"
echo -e "  Iterations:  ${GREEN}$MAX_ITERATIONS${NC}"
echo -e "  Agents:      ${GREEN}$MAX_AGENTS${NC}"
echo ""

read -p "Start adding tests? [y/N] " -n 1 -r
echo ""
[[ ! $REPLY =~ ^[Yy]$ ]] && echo "Aborted." && exit 0

echo ""

log() {
    echo -e "[$(date '+%Y-%m-%d %H:%M:%S')] $1" | tee -a "$LOG_FILE"
}

count_pending() {
    grep -c '\- \[ \]' "$DOC_PATH" 2>/dev/null || echo 0
}

archive_doc() {
    local archive_dir="$PROJECT_ROOT/docs/archive"
    mkdir -p "$archive_dir"
    if [[ -f "$DOC_PATH" ]]; then
        cp "$DOC_PATH" "$archive_dir/testing-${MODULE}-$(date +%Y%m%d_%H%M%S).md" && rm "$DOC_PATH"
    fi
    return 0
}

run_audit() {
    log "${YELLOW}══════════════════════════════════════════════════════════════${NC}"
    log "${YELLOW}AUDIT PHASE: Finding missing test coverage...${NC}"
    log "${YELLOW}══════════════════════════════════════════════════════════════${NC}"

    if opencode run "/test-audit $TARGET_FOLDER" 2>&1 | tee -a "$LOG_FILE"; then
        log "${GREEN}Audit complete.${NC}"
        return 0
    else
        log "${RED}Audit failed!${NC}"
        return 1
    fi
}

run_add_tests() {
    local pending=$1
    log "${CYAN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
    log "${GREEN}TEST PHASE: Adding tests for $pending items with $MAX_AGENTS agents${NC}"
    log "${CYAN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"

    if opencode run "/test-parallel $TARGET_FOLDER $MAX_AGENTS" 2>&1 | tee -a "$LOG_FILE"; then
        local after=$(count_pending)
        log "${GREEN}✓ Added tests for $((pending - after)) items. $after remaining.${NC}"
        return 0
    else
        log "${RED}Test addition phase failed.${NC}"
        return 1
    fi
}

verify_tests() {
    log "${CYAN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
    log "${GREEN}VERIFY PHASE: Running all tests...${NC}"
    log "${CYAN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"

    if uv run pytest "tests/test_${MODULE}"*.py -v 2>&1 | tee -a "$LOG_FILE"; then
        log "${GREEN}✓ All tests passing${NC}"
        return 0
    else
        log "${YELLOW}⚠ Some tests failed - review and fix${NC}"
        return 1
    fi
}

log ""
log "${BLUE}╔═══════════════════════════════════════════════════════════════╗${NC}"
log "${BLUE}║         TEST COVERAGE IMPROVEMENT                            ║${NC}"
log "${BLUE}╚═══════════════════════════════════════════════════════════════╝${NC}"
log ""
log "Module:      $MODULE"
log "Iterations:  $MAX_ITERATIONS"
log "Agents:      $MAX_AGENTS"
log ""

command -v opencode &>/dev/null || { log "${RED}Error: opencode not found${NC}"; exit 1; }

ITERATION=0
TOTAL_ADDED=0

PENDING=$(count_pending)
if [[ "$PENDING" -gt 0 ]]; then
    log "${YELLOW}Found $PENDING pending items from previous run. Continuing...${NC}"
    log ""

    BEFORE=$PENDING
    if ! run_add_tests "$PENDING"; then
        log "${RED}Stopping due to test addition failure.${NC}"
        exit 1
    fi

    AFTER=$(count_pending)
    TOTAL_ADDED=$((BEFORE - AFTER))
    log "${GREEN}Completed $TOTAL_ADDED pending items.${NC}"

    [[ "$AFTER" -gt 0 ]] && log "${YELLOW}$AFTER items still pending.${NC}"

    sleep "$PAUSE_BETWEEN"
fi

while [[ $ITERATION -lt $MAX_ITERATIONS ]]; do
    ITERATION=$((ITERATION + 1))

    log ""
    log "${BLUE}═══════════════════════════════════════════════════════════════${NC}"
    log "${BLUE}              ITERATION $ITERATION of $MAX_ITERATIONS${NC}"
    log "${BLUE}═══════════════════════════════════════════════════════════════${NC}"

    if [[ $ITERATION -gt 1 || $(count_pending) -eq 0 ]]; then
        archive_doc
    fi

    if ! run_audit; then
        log "${RED}Stopping due to audit failure.${NC}"
        break
    fi

    PENDING=$(count_pending)
    log "Found ${CYAN}$PENDING${NC} untested items."

    if [[ "$PENDING" -eq 0 ]]; then
        log "${GREEN}Audit found no gaps this iteration.${NC}"
        # Don't break - continue to next iteration for fresh audit
        # Fresh eyes might find new gaps
    else
        BEFORE=$PENDING
        if ! run_add_tests "$PENDING"; then
            log "${RED}Stopping due to test addition failure.${NC}"
            break
        fi

        AFTER=$(count_pending)
        ADDED=$((BEFORE - AFTER))
        TOTAL_ADDED=$((TOTAL_ADDED + ADDED))

        log "${GREEN}Iteration $ITERATION: Added tests for $ADDED items${NC}"
    fi

    [[ $ITERATION -lt $MAX_ITERATIONS ]] && sleep "$PAUSE_BETWEEN"
done

FINAL=$(count_pending)

log ""
log "${BLUE}═══════════════════════════════════════════════════════════════${NC}"
log "${BLUE}                         SUMMARY                               ${NC}"
log "${BLUE}═══════════════════════════════════════════════════════════════${NC}"
log ""
log "Iterations:      $ITERATION"
log "Tests added for: $TOTAL_ADDED items"
log "Remaining:       $FINAL"
log ""

# Run final verification
log "Running final test verification..."
if verify_tests; then
    log ""
    if [[ "$FINAL" -eq 0 ]]; then
        log "${GREEN}[OK] MODULE HAS GOOD TEST COVERAGE${NC}"
    else
        log "${YELLOW}[!] $FINAL items still need tests, but existing tests pass${NC}"
    fi
else
    log "${YELLOW}[!] Some tests are failing - review output above${NC}"
fi

log ""
log "Next: git diff && git add tests/ && git commit -m 'Add tests for $MODULE'"
log ""
log "Log: $LOG_FILE"
