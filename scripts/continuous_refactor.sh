#!/bin/bash
# =============================================================================
# Continuous Refactoring Loop
# =============================================================================
# Interactive script that runs DRY-SOLID refactoring cycles.
#
# Each audit cycle:
#   1. Agents investigate the folder, report to orchestrator
#   2. Orchestrator consolidates findings into docs/refactor-{folder}.md
#   3. Agents work through tasks concurrently (tick off checkboxes)
#   4. Once complete, archive to docs/archive/ with timestamp
#   5. Start fresh audit
#
# Usage:
#   ./scripts/continuous_refactor.sh
#
# =============================================================================

set -e

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
CYAN='\033[0;36m'
BOLD='\033[1m'
NC='\033[0m'

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"

# =============================================================================
# Helper Functions
# =============================================================================

print_header() {
    echo ""
    echo -e "${BLUE}╔═══════════════════════════════════════════════════════════════╗${NC}"
    echo -e "${BLUE}║${NC}${BOLD}         CONTINUOUS REFACTORING LOOP                          ${NC}${BLUE}║${NC}"
    echo -e "${BLUE}╚═══════════════════════════════════════════════════════════════╝${NC}"
    echo ""
}

print_cycle_header() {
    local cycle=$1
    local total=$2
    echo ""
    echo -e "${CYAN}═══════════════════════════════════════════════════════════════${NC}"
    echo -e "${CYAN}  AUDIT CYCLE $cycle of $total${NC}"
    echo -e "${CYAN}═══════════════════════════════════════════════════════════════${NC}"
    echo ""
}

get_refactor_targets() {
    local roots=()
    local root
    local dir

    if [ -d "$PROJECT_ROOT/apps" ]; then
        roots+=("$PROJECT_ROOT/apps")
    fi
    if [ -d "$PROJECT_ROOT/src/local_pulse" ]; then
        roots+=("$PROJECT_ROOT/src/local_pulse")
    fi

    for root in "${roots[@]}"; do
        for dir in "$root"/*/; do
            [ -d "$dir" ] || continue
            printf '%s\n' "${dir#$PROJECT_ROOT/}" | sed 's:/$::'
        done
    done | sort
}

count_pending() {
    local doc_path="$1"
    if [ -f "$doc_path" ]; then
        grep -c '\- \[ \]' "$doc_path" 2>/dev/null || echo "0"
    else
        echo "0"
    fi
}

count_completed() {
    local doc_path="$1"
    if [ -f "$doc_path" ]; then
        grep -ci '\- \[x\]' "$doc_path" 2>/dev/null || echo "0"
    else
        echo "0"
    fi
}

archive_doc() {
    local doc_path="$1"
    local folder="$2"

    if [ -f "$doc_path" ]; then
        local timestamp=$(date +%Y%m%d_%H%M%S)
        local archive_dir="$PROJECT_ROOT/docs/archive"
        local archive_name="refactor-${folder}-${timestamp}.md"

        mkdir -p "$archive_dir"
        cp "$doc_path" "$archive_dir/$archive_name"
        echo -e "${GREEN}Archived to: docs/archive/$archive_name${NC}"
    fi
}

# =============================================================================
# Interactive Prompts
# =============================================================================

print_header

# Get available folders
echo -e "${BOLD}Available refactor targets:${NC}"
echo ""
targets=($(get_refactor_targets))
for i in "${!targets[@]}"; do
    echo "  $((i+1)). ${targets[$i]}"
done
echo ""

# Ask for folder
while true; do
    read -p "Which target to refactor? [1-${#targets[@]}]: " folder_choice
    if [[ "$folder_choice" =~ ^[0-9]+$ ]] && [ "$folder_choice" -ge 1 ] && [ "$folder_choice" -le "${#targets[@]}" ]; then
        TARGET_PATH="${targets[$((folder_choice-1))]}"
        TARGET_SLUG="${TARGET_PATH//\//-}"
        break
    else
        echo -e "${RED}Invalid choice. Please enter a number between 1 and ${#targets[@]}.${NC}"
    fi
done

echo ""
echo -e "Selected: ${GREEN}$TARGET_PATH${NC}"
echo ""

# Ask for number of concurrent agents
while true; do
    read -p "How many concurrent agents? [1-5, default=3]: " agent_count
    agent_count="${agent_count:-3}"
    if [[ "$agent_count" =~ ^[0-9]+$ ]] && [ "$agent_count" -ge 1 ] && [ "$agent_count" -le 5 ]; then
        NUM_AGENTS="$agent_count"
        break
    else
        echo -e "${RED}Invalid. Please enter a number between 1 and 5.${NC}"
    fi
done

echo -e "Concurrent agents: ${GREEN}$NUM_AGENTS${NC}"
echo ""

# Ask for number of audit cycles
while true; do
    read -p "How many audit cycles? [1-10, default=3]: " cycle_count
    cycle_count="${cycle_count:-3}"
    if [[ "$cycle_count" =~ ^[0-9]+$ ]] && [ "$cycle_count" -ge 1 ] && [ "$cycle_count" -le 10 ]; then
        NUM_CYCLES="$cycle_count"
        break
    else
        echo -e "${RED}Invalid. Please enter a number between 1 and 10.${NC}"
    fi
done

echo -e "Audit cycles: ${GREEN}$NUM_CYCLES${NC}"
echo ""

# =============================================================================
# Pre-flight Checks
# =============================================================================

DOC_PATH="$PROJECT_ROOT/docs/refactor-${TARGET_SLUG}.md"

if ! command -v opencode &> /dev/null; then
    echo -e "${RED}Error: opencode command not found!${NC}"
    echo "Install opencode or ensure it's in your PATH."
    exit 1
fi

# Confirmation
echo -e "${YELLOW}┌─────────────────────────────────────────┐${NC}"
echo -e "${YELLOW}│  CONFIGURATION SUMMARY                  │${NC}"
echo -e "${YELLOW}├─────────────────────────────────────────┤${NC}"
echo -e "${YELLOW}│${NC}  Target:      ${BOLD}$TARGET_PATH${NC}"
echo -e "${YELLOW}│${NC}  Agents:      ${BOLD}$NUM_AGENTS${NC} concurrent"
echo -e "${YELLOW}│${NC}  Cycles:      ${BOLD}$NUM_CYCLES${NC} audit cycles"
echo -e "${YELLOW}│${NC}  Doc:         ${BOLD}docs/refactor-${TARGET_SLUG}.md${NC}"
echo -e "${YELLOW}└─────────────────────────────────────────┘${NC}"
echo ""

read -p "Start refactoring? [y/N]: " confirm
if [[ ! "$confirm" =~ ^[Yy]$ ]]; then
    echo "Aborted."
    exit 0
fi

# =============================================================================
# Main Loop
# =============================================================================

for ((cycle=1; cycle<=NUM_CYCLES; cycle++)); do
    print_cycle_header "$cycle" "$NUM_CYCLES"

    # Step 1: Archive existing doc if present
    if [ -f "$DOC_PATH" ]; then
        echo -e "${YELLOW}Archiving previous audit...${NC}"
        archive_doc "$DOC_PATH" "$TARGET_SLUG"
        rm -f "$DOC_PATH"
        echo ""
    fi

    # Step 2: Run audit (agents investigate, orchestrator consolidates)
    echo -e "${BLUE}[Phase 1] Running audit on $TARGET_PATH ...${NC}"
    echo -e "${CYAN}  → Agents investigating codebase${NC}"
    echo -e "${CYAN}  → Orchestrator will consolidate findings${NC}"
    echo ""

    if ! opencode "/refactor-audit $TARGET_PATH"; then
        echo -e "${RED}Audit failed! Stopping.${NC}"
        exit 1
    fi

    # Check if doc was created
    if [ ! -f "$DOC_PATH" ]; then
        echo -e "${YELLOW}No violations found or audit doc not created.${NC}"
        echo -e "${GREEN}Folder appears clean!${NC}"
        continue
    fi

    # Step 3: Show initial stats
    pending=$(count_pending "$DOC_PATH")
    echo ""
    echo -e "${BOLD}Audit complete:${NC} $pending items to fix"
    echo ""

    if [ "$pending" -eq 0 ]; then
        echo -e "${GREEN}No pending items! Folder is clean.${NC}"
        continue
    fi

    # Step 4: Run parallel agents to fix issues
    echo -e "${BLUE}[Phase 2] Agents working on fixes (${NUM_AGENTS} concurrent)...${NC}"
    echo ""

    # Loop until all items are done or no progress
    stall_count=0
    max_stalls=3

    while true; do
        pending_before=$(count_pending "$DOC_PATH")

        if [ "$pending_before" -eq 0 ]; then
            echo -e "${GREEN}All items completed!${NC}"
            break
        fi

        echo -e "${CYAN}  → $pending_before items remaining, dispatching agents...${NC}"

        if ! opencode "/refactor-parallel $TARGET_PATH $NUM_AGENTS"; then
            echo -e "${RED}Parallel refactor failed!${NC}"
            break
        fi

        pending_after=$(count_pending "$DOC_PATH")
        completed=$(count_completed "$DOC_PATH")
        items_done=$((pending_before - pending_after))

        if [ "$items_done" -gt 0 ]; then
            echo -e "${GREEN}  ✓ Completed $items_done items (total: $completed done, $pending_after remaining)${NC}"
            stall_count=0
        else
            stall_count=$((stall_count + 1))
            echo -e "${YELLOW}  ⚠ No progress this round ($stall_count/$max_stalls)${NC}"

            if [ "$stall_count" -ge "$max_stalls" ]; then
                echo -e "${RED}  Too many stalls. Moving to next cycle.${NC}"
                break
            fi
        fi

        echo ""
    done

    # Cycle summary
    final_pending=$(count_pending "$DOC_PATH")
    final_completed=$(count_completed "$DOC_PATH")

    echo ""
    echo -e "${BLUE}─────────────────────────────────────────${NC}"
    echo -e "${BOLD}Cycle $cycle Summary:${NC}"
    echo -e "  Completed: ${GREEN}$final_completed${NC}"
    echo -e "  Remaining: ${YELLOW}$final_pending${NC}"
    echo -e "${BLUE}─────────────────────────────────────────${NC}"

    # Pause between cycles
    if [ "$cycle" -lt "$NUM_CYCLES" ]; then
        echo ""
        echo -e "${CYAN}Starting next cycle in 3 seconds...${NC}"
        sleep 3
    fi
done

# =============================================================================
# Final Summary
# =============================================================================

echo ""
echo -e "${BLUE}╔═══════════════════════════════════════════════════════════════╗${NC}"
echo -e "${BLUE}║${NC}${BOLD}                    REFACTORING COMPLETE                        ${NC}${BLUE}║${NC}"
echo -e "${BLUE}╚═══════════════════════════════════════════════════════════════╝${NC}"
echo ""
echo -e "  Target:     ${BOLD}$TARGET_PATH${NC}"
echo -e "  Cycles:     ${BOLD}$NUM_CYCLES${NC}"

if [ -f "$DOC_PATH" ]; then
    final_pending=$(count_pending "$DOC_PATH")
    final_completed=$(count_completed "$DOC_PATH")
    echo -e "  Completed:  ${GREEN}$final_completed items${NC}"
    echo -e "  Remaining:  ${YELLOW}$final_pending items${NC}"
fi

echo ""
echo -e "${BOLD}Next steps:${NC}"
echo "  1. Review changes:  git diff"
echo "  2. Run tests:       uv run pytest"
echo "  3. Commit:          git add -A && git commit -m 'refactor: DRY-SOLID for $TARGET_SLUG'"
echo ""
