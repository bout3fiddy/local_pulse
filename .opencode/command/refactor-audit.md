---
description: Audit a folder for DRY-SOLID violations and update the refactor doc
argument-hint: "apps/enrichment | apps/ingestion | apps/frontend"
model: claude-opus-4-5
---

# DRY-SOLID Audit Command

Perform a comprehensive audit of the specified folder against DRY-SOLID principles.

---

## Step 0: MANDATORY - Load Coding Rules (DO THIS FIRST)

**Before ANY audit work, you MUST read these rule files:**

1. Read `.cursor/rules/dry-solid-principles.mdc` - **Primary reference** for all violations
2. Read `.cursor/rules/composition-over-inheritance.mdc` - **Inheritance anti-patterns**
3. Read `.cursor/rules/no-defensive-coding.mdc` - Defensive patterns to flag
4. Read `.cursor/rules/async-consistency.mdc` - Async/sync violations
5. Read `.cursor/rules/no-hardcoded-values.mdc` - Magic number violations
6. Read `.cursor/rules/type-hints-required.mdc` - Type hint requirements

**Use the Read tool to load each file NOW. Do not proceed until done.**

---

## Step 1: Identify Target

**Argument format**: `apps/folder_name` (e.g., `apps/enrichment`, `apps/ingestion`, `apps/frontend`)

Parse the argument:
- **TARGET_FOLDER** = the full path (e.g., `apps/enrichment`)
- **MODULE_NAME** = the folder name (e.g., `enrichment`)
- **DOC_PATH** = `docs/refactor-{MODULE_NAME}.md`

Examples:
- `apps/enrichment` → Audit `apps/enrichment/`, update `docs/refactor-enrichment.md`
- `apps/ingestion` → Audit `apps/ingestion/`, update `docs/refactor-ingestion.md`
- `apps/frontend` → Audit `apps/frontend/`, update `docs/refactor-frontend.md`

---

## Step 2: Spawn Audit Agents (Parallel)

**CRITICAL**: When spawning agents, include the rule file paths:

### Agent 1: God Class Detection
```
TASK: Find SRP violations (god classes, long functions)

MANDATORY - READ THESE FIRST:
- .cursor/rules/dry-solid-principles.mdc (see SRP section)

SEARCH FOR:
- Classes >500 LOC
- Functions >50 LOC  
- Classes with >5 unrelated public methods
- Files mixing multiple concerns (e.g., DB + HTTP + business logic)

REPORT: File path, line count, list of responsibilities
```

### Agent 2: Duplication Detection
```
TASK: Find DRY violations (duplicated code)

MANDATORY - READ THESE FIRST:
- .cursor/rules/dry-solid-principles.mdc (see DRY section)

SEARCH FOR:
- Code blocks >5 lines that appear in multiple files
- Similar patterns with minor variations
- Copy-pasted logic (same structure, different variables)

REPORT: File paths, line numbers, similarity description
```

### Agent 3: Pattern Violations
```
TASK: Find OCP/LSP/ISP/DIP violations

MANDATORY - READ THESE FIRST:
- .cursor/rules/dry-solid-principles.mdc (see SOLID sections)
- .cursor/rules/no-defensive-coding.mdc

SEARCH FOR:
- Long if/elif chains for type dispatch (OCP)
- Subclasses raising NotImplementedError (LSP)
- Large interfaces with unused methods (ISP)
- Direct instantiation of dependencies (DIP)
- try/except around required imports (defensive coding)

REPORT: File path, violation type, specific code pattern
```

### Agent 5: Inheritance Anti-Patterns
```
TASK: Find inheritance violations - prefer composition

MANDATORY - READ THESE FIRST:
- .cursor/rules/composition-over-inheritance.mdc

SEARCH FOR:
- Class hierarchies more than 2 levels deep (A -> B -> C)
- Mixin classes (class Foo(MixinA, MixinB))
- Inheritance used just for code reuse (not true IS-A)
- Methods that just call super().method() with minor changes
- isinstance() checks to determine behavior
- Protected methods (_method) being overridden in subclasses

PATTERNS TO FLAG:
- class Child(Parent): where Child overrides most Parent methods
- class Service(DatabaseMixin, LoggingMixin, CacheMixin)
- Deep hierarchies: BaseProcessor -> EnhancedProcessor -> SpecialProcessor

REPORT: 
- File path
- Class name and what it inherits from
- Depth of hierarchy
- Why it should be composition instead
- Proposed fix (inject dependency instead of inherit)
```

### Agent 4: Configuration Violations
```
TASK: Find hardcoded values and async issues

MANDATORY - READ THESE FIRST:
- .cursor/rules/no-hardcoded-values.mdc
- .cursor/rules/async-consistency.mdc

SEARCH FOR:
- Magic numbers (timeouts, limits, retry counts)
- Hardcoded URLs, bucket names, project IDs
- Sync HTTP/DB calls in async functions
- time.sleep() in async code

REPORT: File path, line number, the hardcoded value or sync call
```

---

## Step 3: Collect and Analyze Results

Wait for all agents to complete. Compile findings.

### Violation Definitions (from rule files):

| Violation | Definition | Threshold |
|-----------|------------|-----------|
| **DRY** | Same logic in 2+ places | >5 lines similar |
| **SRP** | Class/function does multiple things | >500 LOC or >5 responsibilities |
| **OCP** | Must modify code to extend | if/elif chains for types |
| **LSP** | Subtype can't substitute parent | NotImplementedError in override |
| **ISP** | Interface too broad | Unused methods in implementors |
| **DIP** | Depends on concretions | Direct `Class()` instead of injection |
| **Inheritance** | Using inheritance for code reuse | >2 level hierarchy, mixins, overrides |
| **Defensive** | Unnecessary error handling | try/except on required imports |
| **Hardcoded** | Magic values in code | Numbers, URLs, timeouts inline |
| **Async** | Blocking in async | sync HTTP/DB/sleep in async fn |

---

## Step 4: Prioritize Findings

| Priority | Criteria | LOC Impact |
|----------|----------|------------|
| 🔴 Critical | God classes, >200 LOC reduction, blocks other work | >200 |
| 🟠 High | Significant duplication, 50-200 LOC | 50-200 |
| 🟡 Medium | Interface issues, moderate duplication | 20-50 |
| 🟢 Low | Quick wins, config issues | <20 |

---

## Step 5: Update the Doc

Write/update the refactor document with this EXACT structure:

```markdown
# DRY-SOLID Audit Report: [Module Name]

## Executive Summary

| Metric | Value |
|--------|-------|
| Files Audited | X |
| Violations Found | Y |
| Total LOC Reduction Potential | ~Z lines |
| Compliance Rate | N% (X/Y files clean) |

---

## 🔴 CRITICAL PRIORITY

### 1. [file.py] — [Violation Type]

- [ ] **Status**: Pending

| Attribute | Details |
|-----------|---------|
| File | `path/to/file.py` |
| Violation | [DRY/SRP/OCP/LSP/ISP/DIP] |
| Problem | [Specific description from rule file] |
| Proposed Change | [Concrete fix] |
| LOC Impact | [-X lines] |
| Test Proposal | [What behavior tests to add] |

---

[Continue for all priorities: 🟠 HIGH, 🟡 MEDIUM, 🟢 LOW]

---

## Compliant Files

[List files with no violations]

---

## Summary by Priority

| Priority | Count | Est. LOC Impact |
|----------|-------|-----------------|
| 🔴 Critical | X | -Y |
| 🟠 High | X | -Y |
| 🟡 Medium | X | -Y |
| 🟢 Low | X | -Y |
| **TOTAL** | X | **-Y** |
```

---

## Step 6: Handle Existing Doc

If doc already exists:
1. **Preserve** `[x]` items - don't lose completed work
2. **Check** if `[ ]` items are still violations
3. **Add** any NEW violations found
4. **Remove** violations that were fixed outside this process
5. **Update** metrics to reflect current state

---

## Step 7: Report

```
## Audit Complete

**Module**: [name]
**Files Scanned**: X
**Violations Found**: Y total
  - New: X
  - Existing: Y  
  - Resolved: Z
**Estimated LOC Reduction**: ~Z lines
**Doc Updated**: docs/refactor-[module].md
```

---

## Hard Rules

1. **Read rule files FIRST** - Don't skip Step 0
2. **Pass rules to ALL agents** - Every spawned agent gets the rule file paths
3. **Use exact definitions** - Violations must match rule file definitions
4. **Preserve completed work** - Never uncheck `[x]` items
5. **Be specific** - Include file paths, line numbers, concrete descriptions
