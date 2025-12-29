---
description: Process multiple refactoring items in one session (batch mode)
argument-hint: "ingestion | enrichment [batch_size]"
---

# Batch DRY-SOLID Refactoring

Process multiple refactoring items sequentially in ONE session. No background agents.

This is just `/refactor-loop` repeated N times in a single invocation.

---

## Step 0: Load Rules (MANDATORY)

Read these files first:
1. `.cursor/rules/dry-solid-principles.mdc`
2. `.cursor/rules/composition-over-inheritance.mdc`
3. `.cursor/rules/no-defensive-coding.mdc`
4. `.cursor/rules/no-hardcoded-values.mdc`

---

## Step 1: Parse Arguments & Load Doc

- Arg 1: Module (`ingestion` or `enrichment`, default: `enrichment`)
- Arg 2: Batch size - number of items to process (default: 3)

Load the refactor doc:
- `ingestion` -> `docs/refactor-ingestion-shared.md`
- `enrichment` -> `docs/refactor-enrichment.md`

---

## Step 2: Get Pending Items

Parse all `[ ]` (pending) items from the doc.

Order by:
1. Priority: 🔴 Critical > 🟠 High > 🟡 Medium > 🟢 Low
2. Dependencies: Base classes before subclasses, utilities before services

Select up to N items where N = batch_size.

---

## Step 3: Process Each Item Sequentially

For each selected item, do the full refactor cycle:

### For Item 1:
1. Read the target file
2. Understand the violation
3. Implement the fix (minimal changes)
4. Add tests
5. Run `lsp_diagnostics` - must be clean
6. Update doc: `[ ]` → `[x]`

### For Item 2:
(same steps)

### For Item 3:
(same steps)

... continue until batch complete or error.

---

## Step 4: Verify All Changes

After processing all items:

```bash
lsp_diagnostics on all changed files
```

If any diagnostics fail, fix before proceeding.

---

## Step 5: Report Summary

```
## Batch Refactoring Complete

**Module**: enrichment
**Items Processed**: 3
**Successful**: 3
**Failed**: 0

### Completed This Batch:
1. ✅ venue_resolver.py SRP - Extracted VenueFinder
2. ✅ enrichment_service.py DRY - Unified stage execution  
3. ✅ pre_enrichment.py DIP - Added dependency injection

**Remaining Items**: 9
**Next Batch**: Run again to continue
```

---

## Key Points

1. **No background agents** - Everything runs in main session
2. **Sequential processing** - One item at a time, fully complete before next
3. **Immediate doc updates** - Mark `[x]` after each item
4. **Stop on failure** - If one item fails, stop and report
5. **Dependency order** - Process foundations before dependents
