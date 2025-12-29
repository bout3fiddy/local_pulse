---
description: Parallel refactoring with task agents
argument-hint: "ingestion | enrichment [num_agents]"
---

# Parallel DRY-SOLID Refactoring

Use task agents to refactor multiple files simultaneously. Groups items by file to avoid conflicts.

**IMPORTANT**: Use `task` tool (NOT background_task). Multiple task calls in ONE message run in parallel. Results return when all complete.

---

## Step 1: Parse Arguments & Load Doc

**Arguments:**
- Arg 1: Folder path (e.g., `apps/enrichment`, `apps/ingestion`)
- Arg 2: Number of parallel agents (default: 4)

**Parse the folder path:**
- **TARGET_FOLDER** = the full path (e.g., `apps/enrichment`)
- **MODULE_NAME** = basename (e.g., `enrichment`)
- **DOC_PATH** = `docs/refactor-{MODULE_NAME}.md`

Example: `apps/enrichment 6` → Read `docs/refactor-enrichment.md`, spawn 6 agents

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

Use the `task` tool with `subagent_type="refactor"` (custom agent at `.claude/agents/refactor.md`).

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

## Refactor Doc Path:
{doc_path}  (e.g., docs/refactor-enrichment.md)

## Items to Fix:
{list of items from doc for this file, including item numbers}

## Rules:
1. Read the file first using Read tool
2. Fix each item with MINIMAL changes
3. Preserve behavior - this is refactoring, not rewriting
4. Run lsp_diagnostics after your changes
5. Run ruff check --fix and ruff format on changed Python files
6. **UPDATE THE DOC** - Mark each completed item as [x] in the refactor doc

## Constraints:
- NO new files unless absolutely necessary
- NO renaming files  
- NO changing public interfaces
- NO git operations
- If stuck, explain why and move on

## Expected Output:
Return a JSON summary:
{
  "file": "path/to/file.py",
  "items_completed": ["Item 7: DIP fix"],
  "items_failed": [],
  "changes_made": ["Made VenueFinder injectable"],
  "doc_updated": true
}
```

---

## Step 4: Collect Results

Task agents are **synchronous** - they run to completion and return results directly.

When all tasks complete, you'll receive result messages. Parse each for:
- `items_completed` - which items were fixed
- `items_failed` - which items couldn't be fixed
- `changes_made` - what was changed

---

## Step 5: Verify Doc Updates

Each agent is responsible for updating the doc after completing their items.

**Verify the doc was updated:**
1. Read the refactor doc
2. Check that completed items show `- [x] **Status**: Completed`
3. If any agent failed to update the doc, do it now using Edit

**If an agent didn't update the doc, do it yourself:**
```
Edit(
  filePath="docs/refactor-enrichment.md",
  oldString="### 7. `venue_resolver.py` — SRP + DIP Violations\n\n- [ ] **Status**: Pending",
  newString="### 7. `venue_resolver.py` — SRP + DIP Violations\n\n- [x] **Status**: Completed (2025-12-29) — Made dependencies injectable"
)
```

---

## Step 6: Report

After updating the doc, report:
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

1. **Use `task` with `refactor` agent** - Custom agent at `.claude/agents/refactor.md`
2. **All agents in ONE message** - Parallel execution, results when all complete
3. **One file per agent** - No conflicts between agents
4. **Agents update doc** - Each agent marks their items `[x]` after completing
5. **Orchestrator verifies** - Check doc was updated, fix if agents missed it
6. **Include doc path in prompt** - Agents need to know where to update
