---
description: Parallel refactoring - spawn agents for concurrent work
argument-hint: "ingestion | enrichment [max_concurrent]"
---

# Parallel DRY-SOLID Refactoring

Spawn multiple background agents to refactor items concurrently.

---

## Step 0: MANDATORY - Load Rules First

**Read these rule files NOW before any other action:**

1. `.cursor/rules/dry-solid-principles.mdc`
2. `.cursor/rules/no-defensive-coding.mdc`
3. `.cursor/rules/no-hardcoded-values.mdc`

---

## Step 1: Parse Arguments & Load Doc

- Arg 1: Module (`ingestion` or `enrichment`, default: `enrichment`)
- Arg 2: Max concurrent agents (default: 3)

Load the refactor doc:
- `ingestion` → `docs/refactor-ingestion-shared.md`
- `enrichment` → `docs/refactor-enrichment.md`

---

## Step 2: Identify Parallelizable Items

Read the doc and extract all `[ ]` (pending) items.

### Conflict Detection

Group items by the files they touch. Items that touch the SAME file cannot run in parallel.

```
Example:
- Item 1: combined_processor.py (SRP) ─┐
- Item 2: combined_processor.py (OCP) ─┼── CONFLICT GROUP A (sequential)
- Item 3: combined_processor.py (DIP) ─┘
- Item 4: spotify_extractor.py ──────── INDEPENDENT (can parallelize)
- Item 5: google_places_extractor.py ── INDEPENDENT (can parallelize)
- Item 6: event_repository.py ───────── INDEPENDENT (can parallelize)
```

### Selection Strategy

1. Pick items from DIFFERENT files first (true parallelism)
2. Prioritize by: 🔴 Critical > 🟠 High > 🟡 Medium > 🟢 Low
3. Limit to max_concurrent agents

---

## Step 3: Spawn Background Agents

For each selected item, spawn a background agent using `background_task`:

```python
background_task(
    agent="general",
    description=f"Refactor: {item_name}",
    prompt=REFACTOR_AGENT_PROMPT.format(
        item=item_details,
        file_path=file_path,
        violation_type=violation,
        proposed_change=proposed_change,
        test_proposal=test_proposal
    )
)
```

### REFACTOR_AGENT_PROMPT (use this exactly):

```
# Refactoring Task: {item_name}

You are a background refactoring agent. Complete this single refactoring task.

---

## MANDATORY FIRST STEP - Read Rules

Before ANY code changes, you MUST read these files using the Read tool:

1. .cursor/rules/dry-solid-principles.mdc - REQUIRED
2. .cursor/rules/no-defensive-coding.mdc - REQUIRED
3. .cursor/rules/no-hardcoded-values.mdc - REQUIRED

These define what good code looks like. Do not proceed until you have read them.

---

## Your Task

| Attribute | Value |
|-----------|-------|
| File | {file_path} |
| Violation | {violation_type} |
| Problem | {problem_description} |
| Proposed Change | {proposed_change} |

---

## Instructions

### 1. Read the Target File
Use Read tool to load `{file_path}` completely.

### 2. Understand the Violation
Based on the rules you read, identify exactly what violates the principle.

### 3. Implement the Fix
- Apply the patterns from dry-solid-principles.mdc
- Make MINIMAL changes - only fix this specific violation
- Do NOT refactor unrelated code
- Match existing code style and patterns

### 4. Add Tests (MANDATORY)

You MUST add tests. Follow these rules:

**DO test:**
- Business logic behavior
- Edge cases (empty, null, boundaries)
- Error conditions

**DO NOT test:**
- Private methods directly
- Implementation details / internal state
- Exact mock call counts
- Trivial getters/setters

Place tests in: `tests/test_{module_name}.py`

### 5. Verify
Run: `lsp_diagnostics` on all files you changed

### 6. Report Back

Return a JSON report:

```json
{{
  "item": "{item_name}",
  "status": "success" | "failed" | "blocked",
  "files_changed": ["path/to/file.py", ...],
  "tests_added": ["test_function_name", ...],
  "loc_impact": "+/-N lines",
  "notes": "Any issues or observations",
  "new_violations_found": []
}}
```

---

## Hard Rules

1. READ THE RULES FIRST - Non-negotiable
2. ONE ITEM ONLY - Do not touch other violations
3. TESTS REQUIRED - No exceptions
4. MINIMAL CHANGES - Only fix what's assigned
5. REPORT JSON - Must return structured report
```

---

## Step 4: Monitor Progress

Track spawned agents:

```
| Task ID | Item | Status |
|---------|------|--------|
| task_1  | spotify_extractor DRY | running |
| task_2  | google_places_extractor DRY | running |
| task_3  | event_repository SRP | running |
```

Use `background_output(task_id=...)` to check completion.

---

## Step 5: Collect Results

When all agents complete (or timeout after 10 minutes):

1. Collect JSON reports from each agent
2. Parse success/failure status
3. Note any conflicts or issues

---

## Step 6: Update the Doc

For each successful refactor:
1. Change `[ ]` to `[x]}` for that item
2. Add completion note with date
3. Add any new violations agents discovered

For failed/blocked items:
1. Keep `[ ]` 
2. Add note about what went wrong

Update Executive Summary metrics.

---

## Step 7: Run Integration Verification

After all agents complete:

```bash
poetry run pytest tests/ -x -q --tb=short
```

If tests fail, note which agent's changes caused it.

---

## Step 8: Report Summary

```
## Parallel Refactoring Complete

**Module**: {module}
**Agents Spawned**: {count}
**Successful**: {success_count}
**Failed**: {failed_count}
**Blocked**: {blocked_count}

### Results:
| Item | Status | Files Changed | Tests Added |
|------|--------|---------------|-------------|
| ... | ✅/❌/⚠️ | ... | ... |

**Total LOC Impact**: {sum}
**Remaining Items**: {count}
**Test Suite**: ✅ Passing / ❌ Failing

### New Violations Discovered:
[List any new issues found during refactoring]
```

---

## Conflict Handling

If two items MUST touch the same file:

1. **Option A**: Run them sequentially (agent 1 finishes, then agent 2)
2. **Option B**: Assign to single agent as combined task
3. **Option C**: Skip the conflicting item for this iteration

Default: Option A (sequential for same-file items)

---

## Example Execution

```
Module: enrichment
Max Concurrent: 3
Pending Items: 8

Conflict Analysis:
- pre_enrichment.py: 1 item (can parallelize)
- spotify_extractor.py: 1 item (can parallelize)  
- google_places_extractor.py: 1 item (can parallelize)
- deep_enrichment.py: 1 item (can parallelize)
- cost_calculator.py: 1 item (can parallelize)

Spawning 3 agents for first batch:
- Agent 1: pre_enrichment.py SRP
- Agent 2: spotify_extractor.py DRY
- Agent 3: deep_enrichment.py SRP

[Wait for completion...]

Spawning 2 agents for second batch:
- Agent 4: google_places_extractor.py DRY
- Agent 5: cost_calculator.py SRP

[Wait for completion...]

All done. 5 items refactored, 3 remaining.
```
