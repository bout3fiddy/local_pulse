#!/bin/bash
set -e

LIB_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BASE_DIR="$(dirname "$LIB_DIR")"
SCRIPTS_DIR="$(dirname "$BASE_DIR")"
PROJECT_ROOT="$(dirname "$SCRIPTS_DIR")"

DEFAULT_ITERATIONS=3
DEFAULT_AGENTS=4
DEFAULT_MODEL="anthropic/claude-sonnet-4-5"
PAUSE_BETWEEN_DEFAULT=5

MODEL_OPTIONS=(
    "anthropic/claude-sonnet-4-5"
    "anthropic/claude-opus-4-5"
    "anthropic/claude-sonnet-4-20250514"
    "anthropic/claude-opus-4-20250514"
    "google-vertex/gemini-2.5-pro"
    "google-vertex/gemini-2.5-flash"
    "Custom..."
)

require_tool() {
    if ! command -v "$1" &>/dev/null; then
        echo "Error: $1 is required."
        exit 1
    fi
}

set_mode_config() {
    MODE="$1"
    case "$MODE" in
        testing)
            TITLE="TEST COVERAGE IMPROVEMENT"
            SUBTITLE="Iterative audit -> add tests -> verify loop"
            HELP_DESC="Interactive test coverage improvement tool."
            FLOW_1="  1. If pending items exist -> add tests for them first"
            FLOW_2="  2. Then iterate: audit -> add tests -> audit -> add tests..."
            FLOW_3="  3. Stop when audit finds nothing OR max iterations reached"
            EXPLAIN_1="  - Business logic behavior tests (inputs -> outputs)"
            EXPLAIN_2="  - Edge case tests (empty, None, boundary values)"
            EXPLAIN_3="  - Error handling tests (invalid input, exceptions)"
            EXCLUDE_1="  - Implementation detail tests (mock call counts)"
            EXCLUDE_2="  - Private method tests"
            EXCLUDE_3="  - Trivial getter/setter tests"
            ACCENT_COLOR=212
            AUDIT_COLOR=229
            ACTION_COLOR=120
            VERIFY_COLOR=141
            LOG_DIR_NAME="testing"
            DOC_PREFIX="testing"
            DOC_LABEL="testing"
            AUDIT_COMMAND_TEMPLATE="/test-audit"
            ACTION_COMMAND_TEMPLATE="/test-parallel"
            ACTION_LABEL="TEST PHASE"
            ACTION_ACTION="Adding tests for"
            ACTION_PAST="Added tests for"
            SUMMARY_TOTAL_LABEL="Tests added for"
            SUCCESS_TITLE="MODULE HAS GOOD TEST COVERAGE"
            PARTIAL_TITLE="items still need tests"
            VERIFY_ENABLED="true"
            ;;
        refactor)
            TITLE="DRY-SOLID REFACTORING"
            SUBTITLE="Iterative audit -> refactor -> audit loop"
            HELP_DESC="Interactive DRY-SOLID refactoring tool."
            FLOW_1="  1. If pending items exist -> refactor them first"
            FLOW_2="  2. Then iterate: audit -> refactor -> audit -> refactor..."
            FLOW_3="  3. Stop when audit finds nothing OR max iterations reached"
            EXPLAIN_1="  - DRY: Duplicated code"
            EXPLAIN_2="  - SRP: God classes, long functions"
            EXPLAIN_3="  - OCP/LSP/ISP/DIP violations"
            EXCLUDE_1="  - Skip unrelated refactors"
            EXCLUDE_2="  - Avoid changing public interfaces"
            EXCLUDE_3="  - Keep changes minimal"
            ACCENT_COLOR=141
            AUDIT_COLOR=229
            ACTION_COLOR=141
            VERIFY_COLOR=141
            LOG_DIR_NAME="refactor"
            DOC_PREFIX="refactor"
            DOC_LABEL="refactor"
            AUDIT_COMMAND_TEMPLATE="/refactor-audit"
            ACTION_COMMAND_TEMPLATE="/refactor-parallel"
            ACTION_LABEL="REFACTOR PHASE"
            ACTION_ACTION="Fixing"
            ACTION_PAST="Fixed"
            SUMMARY_TOTAL_LABEL="Total fixed"
            SUCCESS_TITLE="MODULE IS COMPLIANT"
            PARTIAL_TITLE="items remain"
            VERIFY_ENABLED="false"
            ;;
        *)
            echo "Unknown mode: $MODE"
            exit 1
            ;;
    esac
}

show_help() {
    gum style \
        --border rounded \
        --border-foreground "$ACCENT_COLOR" \
        --padding "1 2" \
        --margin "1" \
        "$(gum style --bold --foreground "$ACCENT_COLOR" "$TITLE")" \
        "" \
        "$(gum style --foreground 252 "$HELP_DESC")" \
        "" \
        "FLOW:" \
        "$FLOW_1" \
        "$FLOW_2" \
        "$FLOW_3" \
        "" \
        "PRIMARY FOCUS:" \
        "$EXPLAIN_1" \
        "$EXPLAIN_2" \
        "$EXPLAIN_3" \
        "" \
        "AVOID:" \
        "$EXCLUDE_1" \
        "$EXCLUDE_2" \
        "$EXCLUDE_3"
    exit 0
}

print_header() {
    clear
    gum style \
        --border double \
        --border-foreground "$ACCENT_COLOR" \
        --padding "1 4" \
        --margin "1 0" \
        --align center \
        --width 70 \
        "$(gum style --bold --foreground "$ACCENT_COLOR" "$TITLE")" \
        "" \
        "$(gum style --foreground 245 "$SUBTITLE")"
    echo ""
}

print_config() {
    gum style \
        --border rounded \
        --border-foreground 245 \
        --padding "1 2" \
        --margin "0 0" \
        "CONFIGURATION" \
        "" \
        "Folder:     $(gum style --foreground 120 "$TARGET_FOLDER")" \
        "Document:   $(gum style --foreground 120 "docs/${DOC_PREFIX}-${MODULE}.md")" \
        "Iterations: $(gum style --foreground 120 "$MAX_ITERATIONS")" \
        "Agents:     $(gum style --foreground 120 "$MAX_AGENTS")" \
        "Model:      $(gum style --foreground 120 "$MODEL")"
}

print_phase() {
    local label="$1"
    local desc="$2"
    local color="$3"
    echo ""
    gum style \
        --border rounded \
        --border-foreground "$color" \
        --padding "0 2" \
        "$(gum style --bold --foreground "$color" "$label")" \
        "$(gum style --foreground 245 "$desc")"
    echo ""
}

print_iteration() {
    local iteration="$1"
    echo ""
    gum style \
        --border double \
        --border-foreground "$ACCENT_COLOR" \
        --padding "0 2" \
        --align center \
        --width 60 \
        "$(gum style --bold --foreground "$ACCENT_COLOR" "ITERATION $iteration of $MAX_ITERATIONS")"
}

print_summary_header() {
    echo ""
    gum style \
        --border double \
        --border-foreground "$ACCENT_COLOR" \
        --padding "1 2" \
        --margin "1 0" \
        --align center \
        --width 70 \
        "$(gum style --bold --foreground "$ACCENT_COLOR" "SUMMARY")"
}

log() {
    local msg="[$(date '+%Y-%m-%d %H:%M:%S')] $1"
    echo "$msg" >> "$LOG_FILE"
    gum style --foreground 245 "$msg"
}

log_success() {
    local msg="[$(date '+%Y-%m-%d %H:%M:%S')] $1"
    echo "$msg" >> "$LOG_FILE"
    gum style --foreground 120 "OK  $1"
}

log_warn() {
    local msg="[$(date '+%Y-%m-%d %H:%M:%S')] $1"
    echo "$msg" >> "$LOG_FILE"
    gum style --foreground 229 "WARN  $1"
}

log_error() {
    local msg="[$(date '+%Y-%m-%d %H:%M:%S')] $1"
    echo "$msg" >> "$LOG_FILE"
    gum style --foreground 203 "FAIL  $1"
}

count_pending() {
    grep -c '\- \[ \]' "$DOC_PATH" 2>/dev/null || echo 0
}

validate_doc_path() {
    if [[ ! -f "$DOC_PATH" ]]; then
        log_error "Doc not found at: $DOC_PATH"
        local wrong_path="$PROJECT_ROOT/.opencode/${AUDIT_DOC_SLUG}-${MODULE}.md"
        if [[ -f "$wrong_path" ]]; then
            log_warn "Found doc at wrong path: $wrong_path"
            gum spin --spinner dot --title "Moving to correct location..." -- mv "$wrong_path" "$DOC_PATH"
            log_success "Moved to: $DOC_PATH"
            return 0
        fi
        return 1
    fi

    local pending
    pending=$(count_pending)
    if [[ "$pending" -eq 0 ]]; then
        log_warn "Doc exists but has 0 pending items"
    else
        log_success "Doc validated: $pending pending items"
    fi
    return 0
}

archive_doc() {
    local archive_dir="$PROJECT_ROOT/docs/archive"
    mkdir -p "$archive_dir"
    if [[ -f "$DOC_PATH" ]]; then
        cp "$DOC_PATH" "$archive_dir/${DOC_PREFIX}-${MODULE}-$(date +%Y%m%d_%H%M%S).md" && rm "$DOC_PATH"
    fi
    return 0
}

run_audit() {
    print_phase "AUDIT PHASE" "Finding ${DOC_LABEL} gaps..." "$AUDIT_COLOR"
    if opencode run -m "$MODEL" "${AUDIT_COMMAND_TEMPLATE} $TARGET_FOLDER" 2>&1 | tee -a "$LOG_FILE"; then
        log_success "Audit complete"
        return 0
    fi
    log_error "Audit failed"
    return 1
}

run_action() {
    local pending="$1"
    print_phase "$ACTION_LABEL" "$ACTION_ACTION $pending items with $MAX_AGENTS agents..." "$ACTION_COLOR"
    if opencode run -m "$MODEL" "${ACTION_COMMAND_TEMPLATE} $TARGET_FOLDER $MAX_AGENTS" 2>&1 | tee -a "$LOG_FILE"; then
        local after
        after=$(count_pending)
        log_success "$ACTION_PAST $((pending - after)) items. $after remaining."
        return 0
    fi
    log_error "$ACTION_LABEL failed"
    return 1
}

verify_tests() {
    print_phase "VERIFY PHASE" "Running tests..." "$VERIFY_COLOR"
    if uv run pytest "tests/test_${MODULE}"*.py -v 2>&1 | tee -a "$LOG_FILE"; then
        log_success "All tests passing"
        return 0
    fi
    log_warn "Some tests failed - review and fix"
    return 1
}

run_workflow() {
    local iteration=0
    local total=0
    local pending

    pending=$(count_pending)
    if [[ "$pending" -gt 0 ]]; then
        gum style --foreground 229 "Found $pending pending items from previous run. Continuing..."
        if ! run_action "$pending"; then
            log_error "Stopping due to action failure"
            exit 1
        fi
        local after
        after=$(count_pending)
        total=$((pending - after))
        log_success "Completed $total pending items"
        [[ "$after" -gt 0 ]] && log_warn "$after items still pending"
        sleep "$PAUSE_BETWEEN"
    fi

    while [[ $iteration -lt $MAX_ITERATIONS ]]; do
        iteration=$((iteration + 1))
        print_iteration "$iteration"

        if [[ $iteration -gt 1 || $(count_pending) -eq 0 ]]; then
            gum spin --spinner dot --title "Archiving previous doc..." -- bash -c "$(declare -f archive_doc); archive_doc"
        fi

        if ! run_audit; then
            log_error "Stopping due to audit failure"
            break
        fi

        if ! validate_doc_path; then
            log_error "Doc validation failed after audit"
            log_warn "Audit did not create doc at: $DOC_PATH"
            break
        fi

        pending=$(count_pending)
        gum style --foreground 245 "Found $(gum style --bold --foreground "$ACCENT_COLOR" "$pending") items"

        if [[ "$pending" -eq 0 ]]; then
            log_success "Audit found no gaps this iteration"
        else
            if ! run_action "$pending"; then
                log_error "Stopping due to action failure"
                break
            fi
            local after
            after=$(count_pending)
            local added
            added=$((pending - after))
            total=$((total + added))
            log_success "Iteration $iteration: ${ACTION_PAST} $added items"
        fi

        [[ $iteration -lt $MAX_ITERATIONS ]] && sleep "$PAUSE_BETWEEN"
    done

    local final
    final=$(count_pending)

    print_summary_header
    gum style \
        --border rounded \
        --border-foreground 245 \
        --padding "1 2" \
        "Iterations:      $(gum style --bold --foreground 120 "$iteration")" \
        "$SUMMARY_TOTAL_LABEL items: $(gum style --bold --foreground 120 "$total")" \
        "Remaining:       $(gum style --bold --foreground "$([ "$final" -eq 0 ] && echo 120 || echo 229)" "$final")"

    if [[ "$VERIFY_ENABLED" == "true" ]]; then
        gum spin --spinner dot --title "Running final verification..." -- sleep 1
        if verify_tests; then
            if [[ "$final" -eq 0 ]]; then
                gum style \
                    --border double \
                    --border-foreground 120 \
                    --padding "1 2" \
                    --align center \
                    --width 50 \
                    "$(gum style --bold --foreground 120 "$SUCCESS_TITLE")"
            else
                gum style \
                    --border rounded \
                    --border-foreground 229 \
                    --padding "1 2" \
                    --align center \
                    --width 50 \
                    "$(gum style --bold --foreground 229 "$final $PARTIAL_TITLE")" \
                    "Existing tests pass"
            fi
        else
            gum style \
                --border rounded \
                --border-foreground 203 \
                --padding "1 2" \
                --align center \
                --width 50 \
                "$(gum style --bold --foreground 203 "Some tests are failing")" \
                "Review output above"
        fi
    else
        if [[ "$final" -eq 0 ]]; then
            gum style \
                --border double \
                --border-foreground 120 \
                --padding "1 2" \
                --align center \
                --width 50 \
                "$(gum style --bold --foreground 120 "$SUCCESS_TITLE")"
        else
            gum style \
                --border rounded \
                --border-foreground 229 \
                --padding "1 2" \
                --align center \
                --width 50 \
                "$(gum style --bold --foreground 229 "$final $PARTIAL_TITLE")"
        fi
    fi

    echo ""
    gum style --foreground 245 "Log: $(gum style --foreground 99 "$LOG_FILE")"
    echo ""
}

run_app() {
    local mode="$1"
    shift

    set_mode_config "$mode"

    if [[ "$1" == "--help" || "$1" == "-h" ]]; then
        show_help
    fi

    require_tool gum
    require_tool opencode

    print_header

    local folders=()
    local dir
    for dir in "$PROJECT_ROOT"/apps/*/; do
        [[ -d "$dir" ]] && folders+=("apps/$(basename "$dir")")
    done

    if [[ ${#folders[@]} -eq 0 ]]; then
        echo "No apps/ folders found"
        exit 1
    fi

    gum style --foreground 245 "Select target folder:"
    TARGET_FOLDER=$(gum choose "${folders[@]}" --cursor.foreground "$ACCENT_COLOR" --selected.foreground "$ACCENT_COLOR")

    if [[ ! -d "$PROJECT_ROOT/$TARGET_FOLDER" ]]; then
        echo "Error: Folder '$TARGET_FOLDER' does not exist"
        exit 1
    fi

    MODULE=$(basename "$TARGET_FOLDER")

    gum style --foreground 245 "Number of iterations (audit cycles):"
    MAX_ITERATIONS=$(gum input --placeholder "$DEFAULT_ITERATIONS" --prompt "> " --cursor.foreground "$ACCENT_COLOR" --width 20)
    MAX_ITERATIONS="${MAX_ITERATIONS:-$DEFAULT_ITERATIONS}"

    gum style --foreground 245 "Number of parallel agents:"
    MAX_AGENTS=$(gum input --placeholder "$DEFAULT_AGENTS" --prompt "> " --cursor.foreground "$ACCENT_COLOR" --width 20)
    MAX_AGENTS="${MAX_AGENTS:-$DEFAULT_AGENTS}"

    gum style --foreground 245 "Select orchestration model:"
    MODEL=$(gum choose "${MODEL_OPTIONS[@]}" --cursor.foreground "$ACCENT_COLOR" --selected.foreground "$ACCENT_COLOR" --header "")
    if [[ "$MODEL" == "Custom..." ]]; then
        MODEL=$(gum input --placeholder "provider/model-name" --prompt "> " --cursor.foreground "$ACCENT_COLOR" --width 50)
    fi
    MODEL="${MODEL:-$DEFAULT_MODEL}"

    PAUSE_BETWEEN="${PAUSE_BETWEEN:-$PAUSE_BETWEEN_DEFAULT}"
    LOG_DIR="$PROJECT_ROOT/logs/$LOG_DIR_NAME"
    TIMESTAMP=$(date +%Y%m%d_%H%M%S)
    LOG_FILE="$LOG_DIR/${LOG_DIR_NAME}_${MODULE}_${TIMESTAMP}.log"
    DOC_PATH="$PROJECT_ROOT/docs/${DOC_PREFIX}-${MODULE}.md"
    AUDIT_DOC_SLUG="$AUDIT_COMMAND_TEMPLATE"
    AUDIT_DOC_SLUG="${AUDIT_DOC_SLUG#/}"

    mkdir -p "$LOG_DIR"

    echo ""
    print_config
    echo ""
    gum confirm "Start $TITLE?" --affirmative "Proceed" --negative "Cancel" || exit 0

    echo "" >> "$LOG_FILE"
    echo "================================================================" >> "$LOG_FILE"
    echo "$TITLE - $(date)" >> "$LOG_FILE"
    echo "Module: $MODULE | Iterations: $MAX_ITERATIONS | Agents: $MAX_AGENTS | Model: $MODEL" >> "$LOG_FILE"
    echo "================================================================" >> "$LOG_FILE"

    run_workflow
}
