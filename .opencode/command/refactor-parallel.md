---
description: Parallel refactoring with task agents (max 4)
argument-hint: "ingestion | enrichment [max_agents]"
---

# Parallel DRY-SOLID Refactoring

Use task agents to refactor multiple files simultaneously. Groups items by file to avoid conflicts.

**IMPORTANT**: Use `task` tool (NOT background_task). Multiple task calls in ONE message run in parallel. Results return when all complete.

---

## Step 1: Parse Arguments & Load Doc

- Arg 1: Module (`ingestion` or `enrichment`, default: `enrichment`)
- Arg 2: Max parallel agents (default: 4, max: 4)

Load the refactor doc:
- `ingestion` -> `docs/refactor-ingestion-shared.md`
- `enrichment` -> `docs/refactor-enrichment.md`

Read rules first:
1. `.cursor/rules/dry-solid-principles.mdc`
2. `.cursor/rules/composition-over-inheritance.mdc`

---

## Step 2: Analyze & Group Items

Parse all `[ ]` (pending) items from the doc.

**Group by file** - items affecting the same file go in the same group:
```
Group 1: spotify_extractor.py (items 1, 3, 7)
Group 2: venue_resolver.py (items 2, 5)
Group 3: enrichment_service.py (item 4)
Group 4: pre_enrichment.py (items 6, 8)
```

**Conflict rule**: Two agents CANNOT work on the same file. One file = one agent.

Select up to N groups where N = max_agents.

---

## Step 3: Spawn Parallel Task Agents

Use the `task` tool with `subagent_type="refactor"` (custom agent at `.opencode/agent/refactor.md`).

**Multiple task calls in ONE message run in parallel.**

**Call ALL tasks in a single message block:**
```
task(subagent_type="refactor", description="Refactor file1.py", prompt="...")
task(subagent_type="refactor", description="Refactor file2.py", prompt="...")
task(subagent_type="refactor", description="Refactor file3.py", prompt="...")
task(subagent_type="refactor", description="Refactor file4.py", prompt="...")
# All 4 run in parallel, results returned when ALL complete
```

**Agent Prompt Template:**
```
You are refactoring {file_path} for DRY-SOLID compliance.

## Items to Fix:
{list of items from doc for this file}

## Rules:
1. Read the file first using Read tool
2. Fix each item with MINIMAL changes
3. Preserve behavior - this is refactoring, not rewriting
4. Run lsp_diagnostics after your changes
5. Return summary of what you changed

## Constraints:
- NO new files unless absolutely necessary
- NO renaming files
- NO changing public interfaces
- If stuck, explain why and move on

## Expected Output:
Return a JSON summary:
{
  "file": "path/to/file.py",
  "items_completed": ["item 1 description", "item 2 description"],
  "items_failed": [],
  "changes_made": ["Extracted method X", "Removed duplicate Y"]
}
```

---

## Step 4: Collect Results

Task agents are **synchronous** - they run to completion and return results directly.

When all 4 tasks complete, you'll receive 4 result messages. Parse each for:
- `items_completed` - mark these `[x]` in doc
- `items_failed` - leave as `[ ]`, note the failure reason
- `changes_made` - for the summary report

---

## Step 5: Update Doc & Report

For each completed item, update doc: `[ ]` → `[x]`

Report:
```
## Parallel Refactoring Complete

**Agents Used**: 4
**Items Completed**: 8
**Items Failed**: 1

### By Agent:
- Agent 1 (spotify_extractor.py): ✅ 3 items
- Agent 2 (venue_resolver.py): ✅ 2 items
- Agent 3 (enrichment_service.py): ✅ 1 item
- Agent 4 (pre_enrichment.py): ⚠️ 1 of 2 items (failed: DIP injection)

### Remaining: 12 items
```

---

## Key Points

1. **Use `task` with `refactor` agent** - Custom agent at `.opencode/agent/refactor.md`
2. **Max 4 agents** - All in ONE message for parallel execution
3. **One file per agent** - No conflicts between agents
4. **Prioritize by impact** - 🔴 Critical files first
5. **Synchronous results** - Tasks complete and return, no polling needed
6. **Update doc atomically** - All updates in one edit after all agents done
