---
description: Run one iteration of DRY-SOLID refactoring loop
argument-hint: "ingestion | enrichment"
---

# DRY-SOLID Refactoring Loop - Single Iteration

You are executing one cycle of the refactoring loop. Follow these steps precisely.

---

## Step 0: MANDATORY - Load Coding Rules (DO THIS FIRST)

**Before ANY other action, you MUST read and internalize these rule files:**

1. Read `.cursor/rules/dry-solid-principles.mdc` - Core DRY/SOLID definitions and patterns
2. Read `.cursor/rules/no-defensive-coding.mdc` - Patterns to avoid
3. Read `.cursor/rules/no-hardcoded-values.mdc` - Config/constant rules
4. Read `.cursor/rules/async-consistency.mdc` - Async patterns

**Use the Read tool to load each file. Do not proceed until you have read them.**

These rules define:
- What constitutes a violation
- Required patterns vs forbidden patterns
- Code examples of good vs bad

---

## Step 1: Identify Target Module

Based on the argument provided:
- `ingestion` → Read `docs/refactor-ingestion-shared.md`
- `enrichment` → Read `docs/refactor-enrichment.md`

If no argument, default to `enrichment`.

---

## Step 2: Parse the Refactor Doc

Read the refactor document and identify:
1. All items marked with `[ ]` (uncompleted)
2. Their priority (🔴 Critical > 🟠 High > 🟡 Medium > 🟢 Low)
3. Select the HIGHEST PRIORITY uncompleted item

If all items are `[x]` (completed), report: "All refactoring complete for this module."

---

## Step 3: Execute the Refactor

### 3a. Understand the Violation
- Read the file(s) mentioned in the violation
- Understand the specific violation based on the rules you loaded in Step 0
- Plan the minimal change that fixes it

### 3b. If Delegating to Background Agents

**CRITICAL**: When spawning explore/librarian agents, you MUST include:

```
MANDATORY CONTEXT FOR AGENT:
Before doing any work, READ these rule files and follow them strictly:
- .cursor/rules/dry-solid-principles.mdc
- .cursor/rules/no-defensive-coding.mdc  
- .cursor/rules/no-hardcoded-values.mdc

These define the coding standards. Violations of these rules will be rejected.
```

### 3c. Implement the Fix

Apply the patterns from `.cursor/rules/dry-solid-principles.mdc`:

| Violation | Required Fix Pattern |
|-----------|---------------------|
| DRY | Extract to reusable function/class, single source of truth |
| SRP | Split class/function to single responsibility, <200 LOC per class |
| OCP | Use abstractions (ABC, Protocol), strategy pattern for extension |
| LSP | Ensure subtypes honor parent contracts, no NotImplementedError |
| ISP | Small focused interfaces, clients don't depend on unused methods |
| DIP | Inject dependencies via constructor, depend on abstractions |

### 3d. Match Existing Patterns
- Use `explore` agent to find similar patterns in codebase
- Follow existing naming conventions
- Reuse existing utilities (check `apps/shared/`, `utils/` directories)

---

## Step 4: Add Tests (MANDATORY)

**Every refactor MUST include tests. But write GOOD tests, not busywork.**

### Philosophy: Test Behavior, Not Implementation

Tests should answer: "Does this code do what it's supposed to do?"
Tests should NOT answer: "Does this code do it exactly this way internally?"

### MUST Test:

| What | Why | Example |
|------|-----|---------|
| Business logic | Core value of the code | `test_cost_calculator_computes_total_correctly` |
| Edge cases | Boundaries break things | `test_handles_empty_input`, `test_handles_none` |
| Error conditions | Failures should be graceful | `test_raises_on_invalid_config` |
| Integration points | Components must work together | `test_processor_calls_repository` |

### MUST NOT Test:

| What | Why | Bad Example |
|------|-----|-------------|
| Private methods | Implementation detail | `test__internal_helper_returns_dict` |
| Exact mock call counts | Too rigid, breaks on refactor | `assert mock.call_count == 3` |
| Internal state | Implementation detail | `assert obj._private_cache == {...}` |
| Framework behavior | Not your code | `test_fastapi_returns_json` |
| Trivial code | No value | `test_getter_returns_value` |

### Test Code Quality:

```python
# GOOD: Tests behavior, readable, maintainable
class TestCostCalculator:
    def test_sums_costs_from_multiple_providers(self):
        calc = CostCalculator()
        calc.add_call(provider="openrouter", tokens=1000)
        calc.add_call(provider="spotify", requests=5)
        
        total = calc.total_cost()
        
        assert total == pytest.approx(0.05, rel=0.01)
    
    def test_returns_zero_for_no_calls(self):
        calc = CostCalculator()
        assert calc.total_cost() == 0.0

# BAD: Tests implementation, fragile, will break on refactor
class TestCostCalculatorBad:
    def test_internal_state(self):
        calc = CostCalculator()
        calc.add_call(provider="openrouter", tokens=1000)
        assert calc._calls[0]["provider"] == "openrouter"  # Private state!
        assert len(calc._calls) == 1  # Implementation detail!
```

### Test Location:
- Place in `tests/test_{module_name}.py`
- Follow existing test patterns (check `tests/` for examples)
- Use pytest fixtures for common setup

---

## Step 5: Verify the Refactor

1. Run `lsp_diagnostics` on ALL changed files - must be clean
2. Run tests: `poetry run pytest tests/ -x -q --tb=short`
3. If tests fail:
   - Fix the issue (don't delete tests!)
   - If pre-existing failure, note it but don't block

---

## Step 6: Update the Refactor Doc

In the refactor document:

1. Change `[ ]` to `[x]` for the completed item
2. Add completion note:
   ```
   ✅ Completed: YYYY-MM-DD
   - Extracted [X] to [Y]
   - Added tests: test_[name].py
   ```
3. If refactor revealed NEW violations, add them with `[ ]`
4. Update Executive Summary metrics

---

## Step 7: Report Summary

```
## Refactoring Iteration Complete

**Item**: [Name]
**Violation**: [Type]
**Files Changed**: [list]
**Tests Added**: [list with brief description of what each tests]
**LOC Impact**: [+/- lines]

**Status**: ✅ Complete / ⚠️ Needs Review / ❌ Failed

**Remaining Items**: [count]
```

---

## Hard Rules

1. **Read the rule files first** - Don't skip Step 0
2. **One item per iteration** - Don't batch
3. **Tests are mandatory** - No refactor is complete without tests
4. **Good tests only** - Don't write tests that test implementation
5. **Pass rules to agents** - Any spawned agent must receive rule file paths
6. **Update the doc** - Source of truth for progress
