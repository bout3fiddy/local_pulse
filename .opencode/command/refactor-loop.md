---
description: Run one iteration of DRY-SOLID refactoring loop
argument-hint: "ingestion | enrichment"
---

# DRY-SOLID Refactoring Loop - Single Iteration

Process ONE refactoring item from the doc, respecting dependencies.

---

## Step 0: Load Rules (MANDATORY)

Read these files first:
1. `.cursor/rules/dry-solid-principles.mdc`
2. `.cursor/rules/composition-over-inheritance.mdc`
3. `.cursor/rules/no-defensive-coding.mdc`
4. `.cursor/rules/no-hardcoded-values.mdc`

---

## Step 1: Load the Refactor Doc

Based on argument:
- `ingestion` → `docs/refactor-ingestion-shared.md`
- `enrichment` → `docs/refactor-enrichment.md`

If no argument, default to `enrichment`.

---

## Step 2: Select Next Item (Dependency-Aware)

Parse all `[ ]` (pending) items. Select the BEST next item using these rules:

### Priority Order:

1. **Highest priority first**: 🔴 Critical > 🟠 High > 🟡 Medium > 🟢 Low

2. **Within same priority, prefer items with no pending dependencies**:
   - If item A's file is imported by item B's file, do A first
   - Base classes before subclasses
   - Utilities before services
   - Repositories before processors

3. **Skip blocked items**: If an item depends on a failed/blocked item, skip it

### Quick Dependency Check:

```python
# For the selected item's file, check:
# 1. Does any OTHER pending item's file import this one?
#    → If yes, this item should wait (it's a dependency)
# 2. Does THIS file import any OTHER pending item's file?
#    → If yes, do those first

# Example: venue_resolver.py
# - Imported by: pre_enrichment.py (pending) ← pre_enrichment waits
# - Imports: base classes (already done) ← OK to proceed
```

If all items are `[x]`: Report "All refactoring complete for this module."

---

## Step 3: Execute the Refactor

### 3a. Read and Analyze

1. Read the target file completely
2. Identify the exact code that violates the principle
3. Find similar patterns in codebase to follow

### 3b. Plan the Fix

| Violation | Required Pattern |
|-----------|-----------------|
| **DRY** | Extract duplicated logic into reusable function/class |
| **SRP** | Split large class into focused classes (<200 LOC each) |
| **OCP** | Add Protocol/ABC for extension, use strategy pattern |
| **LSP** | Ensure subclasses fully honor parent contracts |
| **ISP** | Break large interface into smaller focused ones |
| **DIP** | Accept dependencies via constructor, use Protocols |
| **Inheritance** | Replace inheritance with composition (HAS-A not IS-A) |

### 3c. Implement

- Make MINIMAL changes - only fix this specific violation
- Do NOT refactor unrelated code (even if you see issues)
- Match existing code style and naming conventions
- No type suppressions (`as any`, `# type: ignore`)

### 3d. Add Tests (MANDATORY)

Location: `tests/test_{module_name}.py`

**DO test:**
- Business logic behavior (inputs → outputs)
- Edge cases (empty, None, boundary values)
- Error conditions (invalid input, expected failures)

**DO NOT test:**
- Private methods (`_method`)
- Implementation details / internal state
- Exact mock call counts
- Trivial code (getters, simple assignments)

```python
# GOOD: Tests behavior
def test_venue_finder_returns_none_when_not_found():
    finder = VenueFinder(mock_client)
    result = finder.find("nonexistent venue")
    assert result is None

# BAD: Tests implementation
def test_venue_finder_calls_api():
    finder = VenueFinder(mock_client)
    finder.find("test")
    assert mock_client.search.call_count == 1  # Too rigid!
```

---

## Step 4: Verify

Run `lsp_diagnostics` on ALL changed files. Must be clean (no errors).

If diagnostics fail:
1. Fix the issues
2. Re-run diagnostics
3. Do NOT proceed until clean

---

## Step 5: Update the Doc

In the refactor document:

1. Change `[ ]` to `[x]` for completed item
2. Add completion note:
   ```
   ✅ Completed: 2025-12-29
   - [Brief description of what was done]
   - Tests: test_function_name
   ```
3. If refactor revealed NEW violations, add them as new `[ ]` items
4. Update Executive Summary metrics if present

---

## Step 6: Report

```
## Refactoring Iteration Complete

**Item**: venue_resolver.py SRP
**Violation**: SRP - 717 lines with 5 responsibilities
**Fix**: Extracted VenueFinder class (180 lines)

**Files Changed**:
- apps/enrichment/services/venue_resolver.py (modified)
- apps/enrichment/services/venue_finder.py (new)
- tests/test_venue_finder.py (new)

**Tests Added**:
- test_venue_finder_searches_by_name
- test_venue_finder_returns_none_when_not_found
- test_venue_finder_handles_api_error

**LOC Impact**: -120 lines (moved to new file)
**Diagnostics**: ✅ Clean

**Remaining Items**: 11
**Next Item**: enrichment_service.py DRY (no dependencies)
```

---

## Hard Rules

1. **Read rules first** - Non-negotiable
2. **One item per iteration** - Complete fully before moving on
3. **Respect dependencies** - Don't refactor if dependencies are pending
4. **Tests are mandatory** - No refactor is complete without tests
5. **Update doc immediately** - Track progress as you go
6. **Verify with LSP** - Must pass diagnostics before marking complete
